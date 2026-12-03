#!/usr/bin/env python3
# Generates the Stranded 2.5 terrain texture set.
#
#   python tools/texgen/generate.py                 # everything, 1024 px
#   python tools/texgen/generate.py --only snow mud # some materials
#   python tools/texgen/generate.py --size 2048     # bigger masters
#
# For every material it writes:
#   masters (tools/texgen/out/<name>/, not in git, reproducible):
#     <name>_basecolor.png   sRGB albedo, no lighting baked in
#     <name>_normal.png      tangent space, OpenGL (+Y up, TextureBlend 6)
#     <name>_height.png      16 bit, 0..1 = 0..depth_m (see manifest)
#     <name>_roughness.png   linear
#     <name>_ao.png          linear
#     <name>_metallic.png    linear (all zero: terrain has no bare metal)
#     <name>_orm.png         R = AO, G = roughness, B = metallic (glTF order)
#   game files (mods/Stranded II/gfx/terrain/, BC compressed DDS with mip maps):
#     <name>_diffuse.dds     BC7, full mip chain averaged in linear light
#     <name>_normal.dds      BC7, mip chain renormalised
#     <name>_ao.dds          BC4, half resolution
#   and preview sheets in tools/texgen/out/.
#
# Output is deterministic for a given seed, size and version of this script.

import argparse
import hashlib
import json
import math
import os
import struct
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from materials import MATERIALS  # noqa: E402
from noise import blur  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
GAME_DIR = os.path.join(REPO, "mods", "Stranded II", "gfx", "terrain")
OUT_DIR = os.path.join(HERE, "out")
GENERATOR_VERSION = 8


# ------------------------------------------------------------------ derived maps

def material_seed(seed, name):
	h = hashlib.sha256(f"{seed}:{name}:{GENERATOR_VERSION}".encode()).digest()
	return int.from_bytes(h[:8], "little")


def normal_map(h, px_m, strength=1.0):
	"""Tangent space normal from a height field in metres. OpenGL convention:
	green points up in the picture (towards row 0)."""
	dhx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * px_m)
	dhrow = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * px_m)
	nx = -dhx * strength
	ny = dhrow * strength  # up in the picture is towards smaller rows
	nz = np.ones_like(h)
	ln = np.sqrt(nx * nx + ny * ny + nz * nz)
	return np.stack([nx / ln, ny / ln, nz / ln], -1)


def ambient_occlusion(h, px_m, strength=1.0):
	"""Horizon based AO: for 16 directions find the highest horizon angle within
	a few centimetres, the occluded share of the sky dome is 1 - mean(cos)."""
	S = h.shape[0]
	radii = [1, 2, 3, 5, 8, 12, 18, 27, 40]
	radii = [r * S / 1024 for r in radii]
	dirs = 16
	occ = np.zeros_like(h)
	for k in range(dirs):
		a = 2 * math.pi * k / dirs
		best = np.zeros_like(h)
		for r in radii:
			dx = math.cos(a) * r
			dy = math.sin(a) * r
			# Integer shift plus bilinear blend keeps it periodic.
			ix, iy = int(math.floor(dx)), int(math.floor(dy))
			fx, fy = dx - ix, dy - iy
			s00 = np.roll(h, (-iy, -ix), (0, 1))
			s10 = np.roll(h, (-iy, -ix - 1), (0, 1))
			s01 = np.roll(h, (-iy - 1, -ix), (0, 1))
			s11 = np.roll(h, (-iy - 1, -ix - 1), (0, 1))
			s = (s00 * (1 - fx) + s10 * fx) * (1 - fy) + (s01 * (1 - fx) + s11 * fx) * fy
			slope = (s - h) / (r * px_m)
			best = np.maximum(best, slope)
		occ += 1.0 - np.cos(np.arctan(best))  # 0 open, 1 fully blocked (90 deg horizon)
	occ /= dirs
	ao = np.clip(1.0 - occ * 2.0 * strength, 0.0, 1.0)
	return blur(ao, 0.6 * S / 1024)


# ------------------------------------------------------------------ macro variation
# The tiles are kept tonally neutral, so their repeat does not show. Large scale
# variation comes from one big tileable noise, mapped per material between a
# dark and a light colour multiplier and multiplied on top (TextureBlend 5).

MACRO_TILE_M = 64.0
MACRO_SIZE = 512
MACRO_GAME_SIZE = 256
MACRO_DEFAULT = ((0.86, 0.86, 0.88), (1.10, 1.08, 1.04))


def neutralise(albedo, sigma_px):
	"""Remove tone changes larger than sigma_px, keep the mean colour."""
	if sigma_px <= 0:
		return albedo
	lin = srgb_to_linear(albedo)
	local = blur(lin, sigma_px)
	mean = lin.reshape(-1, 3).mean(0)
	return linear_to_srgb(np.clip(lin / np.maximum(local, 1e-4) * mean, 0, 1))


def macro_noise(seed):
	from noise import fbm, normalize
	rng = np.random.default_rng(material_seed(seed, "macro"))
	n = fbm(MACRO_SIZE, 3, 6, rng, gain=0.55)
	n = normalize(n)
	# Spread the values so both colours show up, but keep soft transitions.
	return np.clip((n - 0.5) * 1.4 + 0.5, 0, 1)


def write_macro(seed, write_game):
	n = macro_noise(seed)
	Image.fromarray(to8(n)).save(os.path.join(OUT_DIR, "macro_noise.png"), optimize=True)
	if not write_game:
		return
	os.makedirs(GAME_DIR, exist_ok=True)
	skip = int(round(math.log2(MACRO_SIZE / MACRO_GAME_SIZE)))
	write_dds(os.path.join(GAME_DIR, "macro_noise.dds"), mip_chain(n, "linear")[skip:], "bc4")
	for m in MATERIALS:
		dark, light = m.get("macro", MACRO_DEFAULT)
		dark = np.array(dark)
		light = np.array(light)
		mul = dark + (light - dark) * n[..., None]
		# TextureBlend 5 multiplies by twice the texel, so 0.5 is neutral.
		levels = mip_chain(np.clip(mul * 0.5, 0, 1), "linear")
		write_dds(os.path.join(GAME_DIR, f"{m['name']}_macro.dds"), levels[skip:], "bc7")


# ------------------------------------------------------------------ colour space

def srgb_to_linear(c):
	return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
	c = np.clip(c, 0, 1)
	return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def to8(a):
	return np.clip(np.floor(a * 255.0 + 0.5), 0, 255).astype(np.uint8)


# ------------------------------------------------------------------ mip maps / DDS

def down2(a):
	h, w = a.shape[:2]
	if h == 1 and w == 1:
		return a
	h2, w2 = max(1, h // 2), max(1, w // 2)
	a = a[:h2 * 2, :w2 * 2] if h > 1 and w > 1 else a
	if h == 1:
		return a.reshape(1, w2, 2, *a.shape[2:]).mean(axis=2)
	if w == 1:
		return a.reshape(h2, 2, 1, *a.shape[2:]).mean(axis=1)
	return a.reshape(h2, 2, w2, 2, *a.shape[2:]).mean(axis=(1, 3))


def mip_chain(img, kind):
	"""kind: 'srgb' (average in linear light), 'normal' (renormalise), 'linear'."""
	levels = []
	if kind == "srgb":
		cur = srgb_to_linear(img)
		while True:
			levels.append(linear_to_srgb(cur))
			if cur.shape[0] == 1:
				break
			cur = down2(cur)
	elif kind == "normal":
		cur = img  # unit vectors in [-1, 1]
		while True:
			ln = np.sqrt((cur ** 2).sum(-1, keepdims=True))
			unit = cur / np.maximum(ln, 1e-6)
			levels.append(unit * 0.5 + 0.5)
			if cur.shape[0] == 1:
				break
			cur = down2(unit)
	else:
		cur = img
		while True:
			levels.append(cur)
			if cur.shape[0] == 1:
				break
			cur = down2(cur)
	return levels


def _blocks_rgba(img8):
	"""etcpak wants whole 4x4 blocks: tile levels smaller than 4 pixels."""
	h, w = img8.shape[:2]
	if h < 4 or w < 4:
		img8 = np.tile(img8, (int(math.ceil(4 / h)), int(math.ceil(4 / w)), 1))[:max(h, 4), :max(w, 4)]
	return np.ascontiguousarray(img8), max(w, 4), max(h, 4)


def write_dds(path, levels, fmt):
	"""fmt 'bc7' (DX10 header, BC7_UNORM) or 'bc4' (BC4U). levels are float 0..1."""
	import etcpak

	data = []
	for lv in levels:
		if lv.ndim == 2:
			rgba = np.stack([lv, lv, lv, np.ones_like(lv)], -1)
		else:
			rgba = np.concatenate([lv, np.ones(lv.shape[:2] + (1,))], -1)
		img8, w, h = _blocks_rgba(to8(rgba))
		if fmt == "bc7":
			params = etcpak.BC7CompressBlockParams()
			params.init_perceptual_weights() if path.endswith("_diffuse.dds") else params.init_linear_weights()
			data.append(etcpak.compress_bc7(img8.tobytes(), w, h, params))
		else:
			data.append(etcpak.compress_bc4(img8.tobytes(), w, h))
	H, W = levels[0].shape[:2]
	block = 16 if fmt == "bc7" else 8
	linear_size = max(1, (W + 3) // 4) * max(1, (H + 3) // 4) * block
	flags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000 | 0x80000
	if fmt == "bc7":
		fourcc = b"DX10"
	else:
		fourcc = b"BC4U"
	pixfmt = struct.pack("<II4sIIIII", 32, 0x4, fourcc, 0, 0, 0, 0, 0)
	caps = 0x1000 | 0x400000 | 0x8
	header = struct.pack("<IIIIIII", 124, flags, H, W, linear_size, 0, len(levels))
	header += b"\0" * 44 + pixfmt + struct.pack("<IIIII", caps, 0, 0, 0, 0)
	with open(path, "wb") as f:
		f.write(b"DDS ")
		f.write(header)
		if fmt == "bc7":
			f.write(struct.pack("<IIIII", 98, 3, 0, 1, 0))  # BC7_UNORM, TEXTURE2D
		for d in data:
			f.write(d)


# ------------------------------------------------------------------ one material

def build(args):
	mat_index, size, seed, game_size, write_game = args
	m = MATERIALS[mat_index]
	name = m["name"]
	t0 = time.time()
	rng = np.random.default_rng(material_seed(seed, name))
	cv = m["fn"](size, rng)
	px_m = cv.tile_m / size
	h = cv.h - cv.h.min()
	depth = float(h.max())
	h01 = h / max(depth, 1e-9)
	albedo = neutralise(np.clip(cv.c, 0, 1), m.get("neutral_sigma", 0.125) * size)
	rough = np.clip(cv.r, 0, 1)
	# A slight blur keeps drawn shapes (blades, leaves) from turning into
	# one-pixel cliffs, which alias and block compress badly.
	normal = normal_map(blur(h, m.get("normal_blur", 0.6) * size / 1024), px_m, m.get("normal", 1.0))
	ao = ambient_occlusion(h, px_m, m.get("ao", 1.0))
	metal = np.zeros_like(rough)

	mdir = os.path.join(OUT_DIR, name)
	os.makedirs(mdir, exist_ok=True)
	Image.fromarray(to8(albedo)).save(os.path.join(mdir, f"{name}_basecolor.png"), optimize=True)
	Image.fromarray(to8(normal * 0.5 + 0.5)).save(os.path.join(mdir, f"{name}_normal.png"), optimize=True)
	h16 = np.clip(np.floor(h01 * 65535 + 0.5), 0, 65535).astype(np.uint16)
	Image.fromarray(h16).save(os.path.join(mdir, f"{name}_height.png"))
	Image.fromarray(to8(rough)).save(os.path.join(mdir, f"{name}_roughness.png"), optimize=True)
	Image.fromarray(to8(ao)).save(os.path.join(mdir, f"{name}_ao.png"), optimize=True)
	Image.fromarray(to8(metal)).save(os.path.join(mdir, f"{name}_metallic.png"), optimize=True)
	Image.fromarray(to8(np.stack([ao, rough, metal], -1))).save(
			os.path.join(mdir, f"{name}_orm.png"), optimize=True)

	if write_game:
		os.makedirs(GAME_DIR, exist_ok=True)
		# Start the chains at the game size (masters can be larger).
		dif = mip_chain(albedo, "srgb")
		nor = mip_chain(normal, "normal")
		aol = mip_chain(ao, "linear")
		skip = int(round(math.log2(size / game_size)))
		write_dds(os.path.join(GAME_DIR, f"{name}_diffuse.dds"), dif[skip:], "bc7")
		write_dds(os.path.join(GAME_DIR, f"{name}_normal.dds"), nor[skip:], "bc7")
		write_dds(os.path.join(GAME_DIR, f"{name}_ao.dds"), aol[skip + 1:], "bc4")

	info = dict(name=name, title=m["title"], biome=m["biome"], tile_m=cv.tile_m,
			depth_m=round(depth, 5), mean_roughness=round(float(rough.mean()), 3),
			mean_albedo_srgb=[int(v) for v in to8(albedo.reshape(-1, 3).mean(0))],
			macro_dark=list(m.get("macro", MACRO_DEFAULT)[0]), macro_light=list(m.get("macro", MACRO_DEFAULT)[1]),
			seconds=round(time.time() - t0, 1))
	return info


# ------------------------------------------------------------------ preview

def lit(albedo, normal, ao, light=(-0.45, 0.55, 0.70)):
	"""Rough idea of the in-game look: per-pixel lambert from the normal map,
	times the colour, times AO, plus some ambient."""
	L = np.array(light)
	L = L / np.linalg.norm(L)
	nd = np.clip((normal * L).sum(-1), 0, 1)
	shade = 0.35 + 0.85 * nd
	lin = srgb_to_linear(albedo) * (shade * ao)[..., None]
	return linear_to_srgb(lin)


def preview(names, size_thumb=256):
	font = None
	for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf", "arial.ttf"):
		try:
			font = ImageFont.truetype(f, 18)
			small = ImageFont.truetype(f, 13)
			break
		except OSError:
			continue
	if font is None:
		font = small = ImageFont.load_default()
	cols = ["lit (2x2 tiles)", "base colour", "normal", "ambient occlusion", "roughness", "height"]
	T = size_thumb
	label_w = 220
	pad = 8
	head = 34
	W = label_w + len(cols) * (T + pad) + pad
	H = head + len(names) * (T + pad) + pad
	sheet = Image.new("RGB", (W, H), (28, 30, 32))
	d = ImageDraw.Draw(sheet)
	for i, c in enumerate(cols):
		d.text((label_w + pad + i * (T + pad), 8), c, fill=(220, 220, 220), font=font)
	manifest = {m["name"]: m for m in json.load(open(os.path.join(OUT_DIR, "manifest.json")))["materials"]}
	for row, name in enumerate(names):
		mdir = os.path.join(OUT_DIR, name)
		ld = lambda s, mode=None: Image.open(os.path.join(mdir, f"{name}_{s}.png"))  # noqa: E731
		base = np.asarray(ld("basecolor"), dtype=np.float64) / 255.0
		nor = np.asarray(ld("normal"), dtype=np.float64) / 255.0 * 2 - 1
		ao = np.asarray(ld("ao"), dtype=np.float64) / 255.0
		img_lit = Image.fromarray(to8(lit(base, nor, ao)))
		tiles = Image.new("RGB", (img_lit.width * 2, img_lit.height * 2))
		for ty in range(2):
			for tx in range(2):
				tiles.paste(img_lit, (tx * img_lit.width, ty * img_lit.height))
		hgt = np.asarray(ld("height"), dtype=np.float64)
		hgt = Image.fromarray(to8(hgt / max(hgt.max(), 1)))
		thumbs = [tiles, ld("basecolor"), ld("normal"), ld("ao"), ld("roughness"), hgt]
		y = head + row * (T + pad)
		info = manifest[name]
		d.text((pad, y + 6), info["title"], fill=(240, 240, 240), font=font)
		yy = y + 34
		for line in _wrap(info["biome"], 26):
			d.text((pad, yy), line, fill=(170, 170, 170), font=small)
			yy += 17
		d.text((pad, y + T - 38), f"tile {info['tile_m']} m", fill=(140, 140, 140), font=small)
		d.text((pad, y + T - 20), f"relief {info['depth_m'] * 100:.1f} cm", fill=(140, 140, 140), font=small)
		for i, im in enumerate(thumbs):
			im = im.convert("RGB").resize((T, T), Image.LANCZOS)
			sheet.paste(im, (label_w + pad + i * (T + pad), y))
	return sheet


def closeups(names, crop=512):
	"""Full resolution crops of the lit result, 4 per row, for judging detail."""
	per_row = 4
	pad = 6
	rows = int(math.ceil(len(names) / per_row))
	sheet = Image.new("RGB", (per_row * (crop + pad) + pad, rows * (crop + pad + 26) + pad), (28, 30, 32))
	d = ImageDraw.Draw(sheet)
	try:
		font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
	except OSError:
		font = ImageFont.load_default()
	for i, name in enumerate(names):
		mdir = os.path.join(OUT_DIR, name)
		base = np.asarray(Image.open(os.path.join(mdir, f"{name}_basecolor.png")), dtype=np.float64) / 255.0
		nor = np.asarray(Image.open(os.path.join(mdir, f"{name}_normal.png")), dtype=np.float64) / 255.0 * 2 - 1
		ao = np.asarray(Image.open(os.path.join(mdir, f"{name}_ao.png")), dtype=np.float64) / 255.0
		img = Image.fromarray(to8(lit(base, nor, ao)))
		s = img.width
		if s > crop:
			o = (s - crop) // 2
			img = img.crop((o, o, o + crop, o + crop))
		else:
			img = img.resize((crop, crop), Image.LANCZOS)
		x = pad + (i % per_row) * (crop + pad)
		y = pad + (i // per_row) * (crop + pad + 26)
		d.text((x, y), name, fill=(230, 230, 230), font=font)
		sheet.paste(img, (x, y + 26))
	return sheet


def _wrap(text, n):
	words = text.split()
	lines = []
	cur = ""
	for w in words:
		if len(cur) + len(w) + 1 > n and cur:
			lines.append(cur)
			cur = w
		else:
			cur = (cur + " " + w).strip()
	if cur:
		lines.append(cur)
	return lines


# ------------------------------------------------------------------ main

def main():
	ap = argparse.ArgumentParser(description=__doc__)
	ap.add_argument("--size", type=int, default=1024, help="master resolution (power of two)")
	ap.add_argument("--game-size", type=int, default=1024, help="top mip level of the game DDS files")
	ap.add_argument("--seed", type=int, default=2026)
	ap.add_argument("--only", nargs="*", help="material names to build")
	ap.add_argument("--no-game", action="store_true", help="do not write the game DDS files")
	ap.add_argument("--jobs", type=int, default=os.cpu_count())
	ap.add_argument("--preview-only", action="store_true")
	args = ap.parse_args()
	if args.game_size > args.size:
		ap.error("--game-size cannot be larger than --size")

	names = [m["name"] for m in MATERIALS]
	idx = [i for i, m in enumerate(MATERIALS) if not args.only or m["name"] in args.only]
	os.makedirs(OUT_DIR, exist_ok=True)
	man_path = os.path.join(OUT_DIR, "manifest.json")

	if not args.preview_only:
		jobs = [(i, args.size, args.seed, args.game_size, not args.no_game) for i in idx]
		with ProcessPoolExecutor(max_workers=args.jobs) as ex:
			results = list(ex.map(build, jobs))
		write_macro(args.seed, not args.no_game)
		for r in results:
			print(f"{r['name']:>14}: relief {r['depth_m'] * 100:5.1f} cm, roughness {r['mean_roughness']:.2f}, "
					f"{r['seconds']} s")
		old = {}
		if os.path.exists(man_path):
			old = {m["name"]: m for m in json.load(open(man_path)).get("materials", [])}
			for m in old.values():
				m.pop("seconds", None)
		for r in results:
			r = dict(r)
			r.pop("seconds")  # keep the manifest reproducible
			old[r["name"]] = r
		manifest = dict(generator_version=GENERATOR_VERSION, seed=args.seed, size=args.size,
				game_size=args.game_size, normal_convention="OpenGL (+Y up), TextureBlend 6",
				macro=dict(tile_m=MACRO_TILE_M, file="<name>_macro.dds", blend=5,
					noise="macro_noise.dds"),
				materials=[old[n] for n in names if n in old])
		with open(man_path, "w") as f:
			json.dump(manifest, f, indent=1)
		# The game directory gets the same manifest so the engine side can read tile sizes.
		if not args.no_game:
			with open(os.path.join(GAME_DIR, "terrain.json"), "w") as f:
				json.dump(manifest, f, indent=1)

	built = [n for n in names if os.path.exists(os.path.join(OUT_DIR, n, f"{n}_basecolor.png"))]
	preview(built).save(os.path.join(OUT_DIR, "preview_sheet.png"), optimize=True)
	closeups(built).save(os.path.join(OUT_DIR, "preview_closeups.png"), optimize=True)
	print("preview:", os.path.join(OUT_DIR, "preview_sheet.png"))


if __name__ == "__main__":
	main()
