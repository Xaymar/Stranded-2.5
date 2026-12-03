# Terrain material recipes.
#
# Each recipe fills a Canvas with height (metres), albedo (sRGB 0..1) and
# roughness. Sizes are given in metres and converted with Canvas.px(), so the
# look does not change with the output resolution. The order of MATERIALS
# runs from the sea up to the mountain tops.

import math

import numpy as np

from canvas import Canvas, VectorLayer
from noise import (blur, fbm, mix, normalize, perlin, ramp, rgb, ridged, smoothstep,
		warp, worley, coords)


# ---------------------------------------------------------------- shared parts

def sand_base(cv, rng, ripple_m, ripple_h, colours, grain_amp=0.06, undulate_h=0.015,
		ripple_dir=0.0):
	"""Sand: low undulation, wind ripples with darker troughs, fine grain, specks."""
	S = cv.size
	X, Y = coords(S)
	low = fbm(S, 2, 3, rng)
	mid = fbm(S, 4, 4, rng)
	# Ripples: whole number of waves per tile, bent by a periodic warp.
	waves = max(1, int(round(cv.tile_m / ripple_m)))
	wx = math.cos(ripple_dir)
	wy = math.sin(ripple_dir)
	kx = int(round(waves * wy))
	ky = int(round(waves * wx))
	bend = fbm(S, 3, 3, rng) * 1.6 + fbm(S, 8, 2, rng) * 0.25
	phase = 2 * math.pi * (kx * X / S + ky * Y / S) + bend * 2 * math.pi
	# Asymmetric ripple: gentle windward side, steeper lee side.
	rip = np.sin(phase) + 0.35 * np.sin(2 * phase + 0.6)
	rip_mask = smoothstep(-0.4, 0.5, perlin(S, 3, 3, rng) + 0.3 * mid)
	grain = fbm(S, S // 6, 2, rng)
	soft = fbm(S, 6, 4, rng)  # gentle wind-shaped bumps, no lines
	cv.h = undulate_h * low + 0.25 * undulate_h * soft + ripple_h * rip * rip_mask * 0.5 + 0.0006 * grain
	t = normalize(low * 0.6 + mid * 0.4)
	cv.c = ramp(t, colours)
	# Darker heavy minerals collect in ripple troughs.
	if ripple_h > 0:
		trough = smoothstep(0.2, -1.0, rip) * rip_mask
		cv.c = cv.c * (1.0 - 0.10 * trough[..., None])
	cv.c = cv.c * (1.0 + grain_amp * grain[..., None])
	# Dark mineral grains and light shell grit.
	speck = perlin(S, S // 4, S // 4, rng)
	dark = smoothstep(0.55, 0.85, speck)
	light = smoothstep(-0.6, -0.85, speck) * smoothstep(-0.2, 0.6, perlin(S, 16, 16, rng))
	cv.c = mix(cv.c, cv.c * 0.45, dark * 0.8)
	cv.c = mix(cv.c, np.minimum(cv.c * 1.25 + 0.05, 1.0), light)
	return rip, low, mid


def soil_base(cv, rng, colours, clod_m=0.05, clod_h=0.012, grain=0.06):
	"""Bare earth: soft crumbly lumps from noise, colour taken from the same
	height so the normal map and the diffuse agree."""
	S = cv.size
	f = max(2, int(round(cv.tile_m / clod_m)))
	low = fbm(S, 2, 4, rng)
	dx = fbm(S, f // 2 + 1, 3, rng) * (S / f) * 0.5
	dy = fbm(S, f // 2 + 1, 3, rng) * (S / f) * 0.5
	lumps = warp(fbm(S, f, 3, rng, gain=0.45), dx, dy)
	crumbs = fbm(S, f * 4, 2, rng)
	fine = fbm(S, S // 16, 3, rng)
	clod = normalize(lumps)
	cv.h = clod_h * (lumps + 0.35 * crumbs) + 0.02 * low + 0.0015 * fine
	# Higher, drier lumps are lighter; hollows are darker and damper.
	t = normalize(0.5 * low + 0.35 * lumps + 0.15 * crumbs)
	cv.c = ramp(t, colours)
	cv.c = cv.c * (1.0 + grain * fine[..., None])
	bits = smoothstep(0.6, 0.8, perlin(S, S // 8, S // 8, rng))
	cv.c = mix(cv.c, cv.c * 0.6, bits * 0.5)
	cv.r[:] = np.clip(0.9 - 0.08 * (1 - clod), 0, 1)
	return low


def scatter_stones(cv, rng, count, r_min, r_max, palette, rough, h_scale=0.8, bury=0.35,
		angularity=0.3, roundness=0.6, aspect_max=1.6, detail=None, colour_jitter=0.08,
		skew=2.0):
	"""Scatter stones, small ones far more common than big ones (skew)."""
	S = cv.size
	sizes = r_min + (r_max - r_min) * rng.random(count) ** skew
	order = np.argsort(sizes)  # small first, big ones end on top
	for i in order:
		r = sizes[i]
		col = palette[int(rng.integers(0, len(palette)))]
		cv.stamp_stone(rng, rng.random() * S, rng.random() * S, r, rgb(col), rough,
				height_m=r * h_scale, bury=bury, aspect=1.0 + rng.random() * (aspect_max - 1.0),
				angularity=angularity, roundness=roundness, detail=detail,
				colour_jitter=colour_jitter)


def blade(vl, rng, x, y, length_px, width_px, angle, curve, base_h, top_h, c_base, c_tip,
		rough, segments=4):
	"""One grass blade seen from above: a tapered, slightly bent strip."""
	pts_l = []
	pts_r = []
	for s in range(segments + 1):
		t = s / segments
		a = angle + curve * t
		px = x + math.cos(angle) * length_px * t + math.cos(a + math.pi / 2) * curve * length_px * 0.15 * t * t
		py = y + math.sin(angle) * length_px * t + math.sin(a + math.pi / 2) * curve * length_px * 0.15 * t * t
		w = width_px * (1.0 - t * 0.92) * 0.5
		nx, ny = -math.sin(a) * w, math.cos(a) * w
		pts_l.append((px + nx, py + ny))
		pts_r.append((px - nx, py - ny))
	for s in range(segments):
		t = (s + 0.5) / segments
		col = c_base + (c_tip - c_base) * t
		h = base_h + (top_h - base_h) * t
		vl.poly([pts_l[s], pts_l[s + 1], pts_r[s + 1], pts_r[s]], h, col, rough)


def grass_field(cv, rng, count, len_m, wid_m, palette, dead_palette, dead_ratio, h_m,
		rough=0.65, lean=0.35):
	"""Grass blades in clumps over whatever ground the canvas holds."""
	S = cv.size
	ground_top = cv.h.max()
	clump = normalize(fbm(S, 6, 3, rng))
	wind = fbm(S, 2, 2, rng) * 0.8 + rng.random() * 2 * math.pi
	blades = []
	tries = 0
	while len(blades) < count and tries < count * 6:
		tries += 1
		x, y = rng.random() * S, rng.random() * S
		if rng.random() > 0.25 + 0.75 * clump[int(y), int(x)]:
			continue
		blades.append((x, y))
	vl = VectorLayer(cv)
	tops = rng.random(len(blades))
	order = np.argsort(tops)
	for i in order:
		x, y = blades[i]
		top = tops[i]
		dead = rng.random() < dead_ratio
		pal = dead_palette if dead else palette
		cb = rgb(pal[int(rng.integers(0, len(pal)))])
		ct = np.minimum(cb * (1.15 + 0.2 * rng.random()) + 0.03, 1.0)
		cb = cb * (0.72 + 0.15 * rng.random())  # base sits in shade of the sward
		L = cv.px(len_m[0] + (len_m[1] - len_m[0]) * rng.random()) * (0.5 + 0.5 * top)
		W = max(1.4, cv.px(wid_m[0] + (wid_m[1] - wid_m[0]) * rng.random()))
		ang = wind[int(y), int(x)] + rng.normal(0, lean * 2.5)
		curve = rng.normal(0, 0.5)
		blade(vl, rng, x, y, L, W, ang, curve, ground_top + h_m * top * 0.3,
				ground_top + h_m * (0.4 + 0.6 * top), cb, ct, rough + 0.1 * rng.standard_normal())
	vl.finish()


# ------------------------------------------------------------------- recipes

def beach_sand(S, rng):
	cv = Canvas(S, 2.0)
	sand_base(cv, rng, ripple_m=0.09, ripple_h=0.0, colours=[
		(0.0, (206, 186, 146)), (0.5, (222, 205, 166)), (1.0, (234, 220, 186))], undulate_h=0.02)
	# A few broken shells and bits of driftwood.
	pal = [(240, 232, 220), (226, 206, 190), (250, 246, 238), (205, 190, 175)]
	scatter_stones(cv, rng, 140, 0.003, 0.012, pal, 0.55, h_scale=0.25, bury=0.4,
			angularity=0.7, roundness=0.3, aspect_max=2.4)
	cv.r = np.clip(0.88 + 0.06 * perlin(S, 64, 64, rng), 0, 1) * np.where(cv.r < 0.6, 0.7, 1.0)
	return cv


def wet_sand(S, rng):
	"""Smoothed-out wet sand: no ripples, a thin water film, glossy."""
	cv = Canvas(S, 2.0)
	rip, low, mid = sand_base(cv, rng, ripple_m=0.07, ripple_h=0.0, colours=[
		(0.0, (128, 110, 82)), (0.5, (146, 126, 95)), (1.0, (160, 140, 108))],
		grain_amp=0.03, undulate_h=0.006)
	cv.h = blur(cv.h, cv.px(0.002))
	# The water film is a little deeper in the low ground: darker and glossier,
	# blended softly so it never forms a visible patch.
	film = smoothstep(0.7, 0.1, normalize(blur(cv.h, cv.px(0.03))))
	cv.c = mix(cv.c, cv.c * 0.9, film * 0.6)
	cv.r = np.clip(0.4 - 0.06 * mid - 0.2 * film + 0.04 * perlin(S, 64, 64, rng), 0.08, 1)
	return cv


def desert_sand(S, rng):
	cv = Canvas(S, 3.0)
	sand_base(cv, rng, ripple_m=0.16, ripple_h=0.0, colours=[
		(0.0, (196, 146, 92)), (0.5, (214, 166, 108)), (1.0, (228, 186, 130))],
		undulate_h=0.035)
	cv.r = np.clip(0.9 + 0.05 * perlin(S, 64, 64, rng), 0, 1)
	return cv


def shore_pebbles(S, rng):
	cv = Canvas(S, 1.5)
	sand_base(cv, rng, ripple_m=0.08, ripple_h=0.002, colours=[
		(0.0, (150, 132, 104)), (1.0, (178, 160, 128))], undulate_h=0.01)
	cv.r[:] = 0.8
	detail = fbm(S, S // 32, 3, rng)
	pal = [(120, 118, 112), (98, 96, 92), (150, 144, 134), (176, 168, 152), (82, 74, 66),
		(140, 120, 98), (196, 190, 178), (64, 64, 66), (128, 108, 92)]
	scatter_stones(cv, rng, 1600, 0.010, 0.050, pal, 0.55, h_scale=0.7, bury=0.3,
			angularity=0.05, roundness=0.45, aspect_max=1.7, detail=detail, skew=1.6)
	return cv


def mud(S, rng):
	cv = Canvas(S, 2.0)
	X, Y = coords(S)
	low = fbm(S, 3, 5, rng)
	dx = fbm(S, 4, 3, rng) * 25
	dy = fbm(S, 4, 3, rng) * 25
	smear = warp(fbm(S, 24, 3, rng, aspect=3.0), dx, dy)
	cv.h = 0.03 * low + 0.004 * smear + 0.0008 * fbm(S, S // 8, 2, rng)
	wetness = smoothstep(0.45, 0.15, normalize(cv.h))
	t = normalize(low * 0.6 + smear * 0.3)
	cv.c = ramp(t, [(0.0, (70, 54, 38)), (0.5, (92, 72, 50)), (1.0, (122, 100, 74))])
	cv.c = mix(cv.c, cv.c * 0.88, wetness)
	cv.r = np.clip(0.72 - 0.4 * wetness + 0.05 * smear, 0.12, 1)
	# A few rotting grass stalks and twigs pressed into the mud.
	vl = VectorLayer(cv)
	top = cv.h.max()
	for _ in range(35):
		x, y = rng.random() * S, rng.random() * S
		a = rng.random() * 2 * math.pi
		L = cv.px(0.03 + 0.12 * rng.random())
		c = rgb((96, 82, 56)) * (0.7 + 0.5 * rng.random())
		vl.line((x, y), (x + math.cos(a) * L, y + math.sin(a) * L), max(1.0, cv.px(0.0015)),
				top + 0.001, mix(c, rgb((80, 64, 46)), 0.5), 0.6)
	vl.finish()
	return cv


def moss(S, rng):
	"""Moss carpet: many small cushions of mixed size, little tone change
	across the tile so the repeat does not show (macro colour comes later)."""
	cv = Canvas(S, 1.5)
	dx = fbm(S, 12, 3, rng) * cv.px(0.02)
	dy = fbm(S, 12, 3, rng) * cv.px(0.02)
	a1, _, ca = worley(S, 22, rng, jitter=1.0)
	b1, _, cb = worley(S, 37, rng, jitter=1.0)
	ia = (ca * 2654435761 % 997) / 997.0
	ib = (cb * 2654435761 % 997) / 997.0
	big = np.clip(1.0 - warp(a1, dx, dy) * (0.9 + 0.3 * ia), 0, 1)
	small = np.clip(1.0 - warp(b1, dx, dy) * (0.9 + 0.3 * ib), 0, 1) * 0.8
	cushion = blur(np.maximum(big, small), cv.px(0.004)) ** 0.5
	fuzz = fbm(S, S // 6, 2, rng) + 0.5 * fbm(S, S // 16, 2, rng)
	cv.h = 0.015 * cushion + 0.003 * fuzz * cushion + 0.002 * fbm(S, 3, 3, rng)
	t = np.clip(0.5 + 0.18 * (blur(np.where(big >= small, ia, ib), cv.px(0.006)) - 0.5) + 0.25 * fuzz, 0, 1)
	cv.c = ramp(t, [(0.0, (62, 80, 30)), (0.5, (86, 106, 38)), (1.0, (112, 128, 48))])
	gap = smoothstep(0.2, 0.0, cushion)
	cv.c = mix(cv.c, rgb((52, 46, 30)), gap * 0.7)
	cv.c = cv.c * (1.0 + 0.10 * fuzz[..., None])
	# Tiny sporophyte tips: light specks on top of the cushions.
	tips = smoothstep(0.72, 0.9, perlin(S, S // 4, S // 4, rng)) * (1 - gap)
	cv.c = mix(cv.c, rgb((160, 150, 76)), tips * 0.5)
	cv.r = np.clip(0.82 + 0.08 * fuzz - 0.1 * gap, 0, 1)
	return cv


GRASS_GREEN = [(74, 112, 34), (88, 128, 40), (104, 140, 46), (66, 100, 30), (96, 120, 38), (116, 146, 56)]
GRASS_DEAD = [(150, 136, 86), (168, 150, 98), (128, 112, 70)]
GRASS_DRY = [(184, 160, 98), (196, 174, 112), (170, 146, 88), (206, 186, 128), (160, 138, 84)]
GRASS_DRY_GREEN = [(132, 136, 70), (146, 146, 80)]


def grass_lush(S, rng):
	cv = Canvas(S, 1.5)
	soil_base(cv, rng, [(0.0, (56, 44, 30)), (1.0, (84, 66, 44))], clod_m=0.03, clod_h=0.004)
	area = 1.5 * 1.5
	grass_field(cv, rng, int(area * 5200), (0.04, 0.10), (0.005, 0.009), GRASS_GREEN, GRASS_DEAD,
			0.06, 0.05, rough=0.6)
	return cv


def grass_dry(S, rng):
	cv = Canvas(S, 1.5)
	soil_base(cv, rng, [(0.0, (124, 100, 70)), (1.0, (158, 132, 96))], clod_m=0.04, clod_h=0.005)
	scatter_stones(cv, rng, 60, 0.004, 0.02, [(150, 136, 116), (126, 114, 98)], 0.85,
			angularity=0.5, roundness=0.4)
	area = 1.5 * 1.5
	grass_field(cv, rng, int(area * 3000), (0.04, 0.10), (0.004, 0.007), GRASS_DRY,
			GRASS_DRY_GREEN, 0.15, 0.04, rough=0.75, lean=0.5)
	return cv


def soil(S, rng):
	cv = Canvas(S, 2.0)
	soil_base(cv, rng, [(0.0, (82, 62, 42)), (0.5, (104, 80, 56)), (1.0, (128, 102, 74))],
			clod_m=0.045, clod_h=0.012)
	detail = fbm(S, S // 32, 3, rng)
	scatter_stones(cv, rng, 160, 0.004, 0.025, [(132, 120, 104), (110, 98, 84), (150, 140, 124)],
			0.8, angularity=0.5, roundness=0.4, detail=detail)
	return cv


LEAF_COLOURS = [(120, 78, 38), (140, 92, 44), (96, 62, 34), (156, 110, 52), (110, 58, 30),
		(84, 58, 36), (128, 104, 56), (72, 50, 30), (150, 70, 36)]


def forest_floor(S, rng):
	cv = Canvas(S, 2.0)
	soil_base(cv, rng, [(0.0, (40, 30, 22)), (1.0, (62, 46, 32))], clod_m=0.03, clod_h=0.004)
	vl = VectorLayer(cv)
	top = cv.h.max()
	n_leaves = 2600
	heights = np.sort(rng.random(n_leaves))
	needle_c = rgb((118, 86, 50))
	for i, hv in enumerate(heights):
		x, y = rng.random() * S, rng.random() * S
		kind = rng.random()
		h = top + 0.002 + hv * 0.025
		if kind < 0.12:
			# Twig.
			a = rng.random() * 2 * math.pi
			L = cv.px(0.04 + 0.22 * rng.random() ** 2)
			c = rgb((70, 52, 36)) * (0.7 + 0.5 * rng.random())
			vl.line((x, y), (x + math.cos(a) * L, y + math.sin(a) * L),
					max(1.5, cv.px(0.003 + 0.006 * rng.random())), h, c, 0.8)
		elif kind < 0.32:
			# Needles in small bunches.
			for _ in range(4):
				a = rng.random() * 2 * math.pi
				L = cv.px(0.02 + 0.03 * rng.random())
				x2, y2 = x + rng.normal(0, 3), y + rng.normal(0, 3)
				vl.line((x2, y2), (x2 + math.cos(a) * L, y2 + math.sin(a) * L), 1.1, h,
						needle_c * (0.7 + 0.5 * rng.random()), 0.7)
		else:
			# Leaf: pointed oval with a darker midrib.
			a = rng.random() * 2 * math.pi
			L = cv.px(0.025 + 0.045 * rng.random())
			W = L * (0.35 + 0.25 * rng.random())
			col = rgb(LEAF_COLOURS[int(rng.integers(0, len(LEAF_COLOURS)))]) * (0.75 + 0.4 * rng.random())
			col = col * (0.6 + 0.4 * hv)  # leaves deeper in the litter are darker, wetter
			pts = []
			for k in range(14):
				t = k / 13.0 * 2 * math.pi
				px_ = math.cos(t) * L * 0.5
				py_ = math.sin(t) * W * 0.5 * (1 - 0.35 * math.cos(t))
				pts.append((x + px_ * math.cos(a) - py_ * math.sin(a), y + px_ * math.sin(a) + py_ * math.cos(a)))
			vl.poly(pts, h, np.clip(col, 0, 1), 0.7 - 0.2 * (1 - hv))
			vl.line((x - math.cos(a) * L * 0.5, y - math.sin(a) * L * 0.5),
					(x + math.cos(a) * L * 0.5, y + math.sin(a) * L * 0.5), 1.1, h + 0.0005, col * 0.72, 0.7)
	vl.finish()
	moss_spots = smoothstep(0.55, 0.8, fbm(S, 8, 4, rng))
	cv.c = mix(cv.c, cv.c * 0.6 + rgb((60, 78, 30)) * 0.5, moss_spots * 0.5)
	return cv


def dry_cracked(S, rng):
	cv = Canvas(S, 2.0)
	X, Y = coords(S)
	dx = fbm(S, 6, 3, rng) * cv.px(0.02)
	dy = fbm(S, 6, 3, rng) * cv.px(0.02)
	f1, f2, cid = worley(S, 14, rng, jitter=0.9)
	edge = warp(f2 - f1, dx, dy)
	f1w = warp(f1, dx, dy)
	# A finer second generation of cracks inside the big plates.
	g1, g2, _ = worley(S, 38, rng, jitter=0.9)
	edge2 = warp(g2 - g1, dx, dy)
	width = 0.035 + 0.03 * normalize(fbm(S, 8, 2, rng))
	crack = smoothstep(width, width * 0.3, edge)
	crack2 = smoothstep(0.05, 0.015, edge2) * smoothstep(-0.2, 0.4, perlin(S, 6, 6, rng))
	plate = smoothstep(width * 0.3, width * 3.0, edge) * (1.0 - crack2 * 0.6)
	curl = smoothstep(width, width * 3.0, edge) * (1 - smoothstep(0.2, 0.6, edge))  # raised plate rims
	fine = fbm(S, S // 16, 3, rng)
	low = fbm(S, 2, 3, rng)
	cv.h = 0.02 * plate + 0.005 * curl + 0.0012 * fine + 0.006 * low
	t = normalize(low * 0.5 + fine * 0.3 + ((cid * 2654435761 % 101) / 101.0 - 0.5) * 0.2)
	cv.c = ramp(t, [(0.0, (176, 150, 112)), (0.5, (196, 172, 132)), (1.0, (212, 192, 154))])
	cv.c = mix(cv.c, rgb((92, 74, 54)), np.maximum(crack, crack2 * 0.5) * 0.9)
	cv.c = cv.c * (1 + 0.05 * fine[..., None])
	cv.r = np.clip(0.93 - 0.05 * crack, 0, 1)
	return cv


def rocky_ground(S, rng):
	"""Rocky hills: thin dry soil with bedrock breaking through, angular
	rocks of all sizes and loose chips."""
	cv = Canvas(S, 4.0)
	soil_base(cv, rng, [(0.0, (116, 100, 80)), (1.0, (138, 120, 96))], clod_m=0.06, clod_h=0.006)
	# Bedrock: broad, slightly ridged slabs where a noise field is high.
	field = fbm(S, 4, 5, rng)
	mask = smoothstep(0.05, 0.3, field)
	slab = ridged(S, 10, 4, rng)
	# Distorted cell edges read as natural cracks rather than paving joints.
	wx = fbm(S, 4, 3, rng) * cv.px(0.3) + fbm(S, 16, 3, rng) * cv.px(0.05)
	wy = fbm(S, 4, 3, rng) * cv.px(0.3) + fbm(S, 16, 3, rng) * cv.px(0.05)
	f1, f2, _ = worley(S, 9, rng, jitter=0.9, wx=wx, wy=wy)
	cw = 0.025 + 0.025 * normalize(fbm(S, 10, 2, rng))
	joint = smoothstep(cw, cw * 0.25, f2 - f1)
	rock_h = 0.05 * mask + 0.025 * slab * mask - 0.012 * joint * mask
	rock = mask > 0.02
	cv.h = np.where(rock, np.maximum(cv.h, cv.h.mean() + rock_h), cv.h)
	tone = 0.5 + 0.25 * slab + 0.1 * fbm(S, S // 16, 2, rng)
	rock_c = ramp(np.clip(tone, 0, 1), [(0.0, (104, 100, 94)), (0.5, (128, 124, 116)), (1.0, (150, 146, 138))])
	rock_c = mix(rock_c, rock_c * 0.6, joint)
	w = smoothstep(0.02, 0.15, mask)
	cv.c = mix(cv.c, rock_c, w)
	cv.r = cv.r * (1 - w) + 0.8 * w
	detail = fbm(S, S // 32, 3, rng)
	pal = [(126, 122, 116), (110, 106, 100), (144, 138, 128), (98, 94, 88)]
	scatter_stones(cv, rng, 140, 0.04, 0.22, pal, 0.8, h_scale=0.45, bury=0.45,
			angularity=0.5, roundness=0.25, aspect_max=1.7, detail=detail, skew=2.0)
	scatter_stones(cv, rng, 1400, 0.004, 0.02, pal, 0.85, h_scale=0.5, bury=0.4,
			angularity=0.5, roundness=0.255, aspect_max=1.8, detail=detail, skew=1.5)
	return cv


def gravel_bank(S, rng):
	cv = Canvas(S, 2.0)
	soil_base(cv, rng, [(0.0, (112, 96, 76)), (1.0, (140, 124, 102))], clod_m=0.05, clod_h=0.006)
	detail = fbm(S, S // 32, 3, rng)
	pal = [(126, 122, 116), (108, 104, 98), (146, 140, 130), (96, 90, 84), (136, 120, 102)]
	scatter_stones(cv, rng, 900, 0.006, 0.07, pal, 0.75, h_scale=0.6, bury=0.4,
			angularity=0.95, roundness=0.25, aspect_max=1.9, detail=detail, skew=2.4)
	return cv


def rock_cliff(S, rng):
	"""Layered sedimentary rock for steep slopes and rocky hills."""
	cv = Canvas(S, 4.0)
	X, Y = coords(S)
	dx = fbm(S, 3, 4, rng) * cv.px(0.25)
	dy = fbm(S, 2, 3, rng) * cv.px(0.3)
	# Strata: noise that changes along y only (stretched lattice), then warped.
	layers = warp(fbm(S, 24, 4, rng, aspect=24.0), dx, dy)
	steps = np.floor(normalize(layers) * 9) / 9
	strata = layers * 0.4 + steps * 0.6
	# Joints: tall cells, mostly vertical cracks.
	f1, f2, cid = worley(S, 6, rng, jitter=0.8, aspect=0.45)
	joint = smoothstep(0.05, 0.0, warp(f2 - f1, dx * 0.3, dy * 0.3))
	joint = joint * smoothstep(0.0, 0.5, fbm(S, 5, 3, rng) + 0.15)
	joint = joint * 0.0  # no cracks: the strata carry the look (review 2026-12-03)
	block = blur(normalize((cid * 2654435761 % 1013) / 1013.0 + 0.0 * X), cv.px(0.05)) * 0.5
	rough_s = ridged(S, 8, 5, rng)
	fine = fbm(S, S // 16, 3, rng)
	cv.h = 0.08 * strata + 0.06 * block * (1 - joint) + 0.05 * rough_s + 0.004 * fine - 0.05 * joint
	t = normalize(steps + 0.15 * layers)
	cv.c = ramp(t, [(0.0, (124, 112, 96)), (0.25, (158, 140, 112)), (0.5, (138, 126, 108)),
			(0.7, (174, 156, 126)), (1.0, (150, 136, 116))])
	cv.c = cv.c * (0.9 + 0.12 * rough_s[..., None]) * (1 + 0.06 * fine[..., None])
	cv.c = mix(cv.c, cv.c * 0.7, joint * 0.5)
	# Dark water streaks down the face and a little lichen.
	streak = smoothstep(0.4, 0.8, fbm(S, 10, 3, rng, aspect=0.12)) * 0.35
	cv.c = cv.c * (1 - streak[..., None])
	lich = smoothstep(0.62, 0.8, fbm(S, 12, 4, rng))
	cv.c = mix(cv.c, rgb((150, 150, 110)), lich * 0.5)
	cv.r = np.clip(0.82 + 0.1 * fine - 0.1 * streak, 0, 1)
	return cv


def rock_mountain(S, rng):
	"""Weathered granite for mountains: blocky, cracked, speckled, lichen."""
	cv = Canvas(S, 4.0)
	dx = fbm(S, 4, 3, rng) * cv.px(0.15)
	dy = fbm(S, 4, 3, rng) * cv.px(0.15)
	# Blocks are Voronoi cells: every cell edge is a joint, each block gets its
	# own height and tilt and a rounded, weathered rim.
	X, Y = coords(S)
	# Warp the lookup at two scales so joints bend and wobble, never straight.
	wx = fbm(S, 3, 3, rng) * cv.px(0.35) + fbm(S, 12, 3, rng) * cv.px(0.06)
	wy = fbm(S, 3, 3, rng) * cv.px(0.35) + fbm(S, 12, 3, rng) * cv.px(0.06)
	f1, f2, cid = worley(S, 6, rng, jitter=0.85, wx=wx, wy=wy)
	edge = f2 - f1
	nb = int(cid.max()) + 1
	cell_h = rng.random(nb)[cid]
	ph_x = (rng.random(nb) * 2 * math.pi)[cid]
	ph_y = (rng.random(nb) * 2 * math.pi)[cid]
	tilt = np.sin(2 * math.pi * X / S + ph_x) + np.sin(2 * math.pi * Y / S + ph_y)
	ids = cell_h
	crack = smoothstep(0.035, 0.012, edge)
	crack2 = np.zeros_like(crack)
	# Rounded over the whole block: rises from the joint to the middle.
	# A spherical cap around each block's seed, softened towards the joint,
	# so blocks are rounded right into the middle without ridge lines.
	# Height is simply the distance to the nearest joint, so every block rises
	# from its edges all the way to its middle; smoothed afterwards so the
	# inner ridge lines of the distance field soften.
	bevel = np.clip(edge / np.percentile(edge, 98), 0, 1) ** 0.8
	dome = bevel
	ridge = ridged(S, 8, 5, rng)
	fine = fbm(S, S // 16, 3, rng)
	macro = fbm(S, 4, 5, rng)
	cv.h = (0.035 * cell_h + 0.015 * tilt + 0.12 * bevel) * (0.85 + 0.15 * macro) \
			+ 0.012 * ridge + 0.0025 * fine - 0.015 * crack
	cv.h = blur(cv.h, 3.0 * S / 1024)
	base = ramp(normalize(ridge * 0.6 + ids * 0.4),
			[(0.0, (98, 98, 98)), (0.5, (124, 122, 118)), (1.0, (148, 144, 138))])
	# Granite grains: dark mica, pink feldspar, white quartz.
	g = perlin(S, S // 4, S // 4, rng)
	g2 = perlin(S, S // 4, S // 4, rng)
	mica = smoothstep(0.45, 0.75, g)
	feld = smoothstep(0.5, 0.8, g2)
	quartz = smoothstep(-0.55, -0.8, g)
	cv.c = mix(base, rgb((52, 50, 50)), mica * 0.8)
	cv.c = mix(cv.c, rgb((176, 140, 124)), feld * 0.5)
	cv.c = mix(cv.c, rgb((214, 212, 206)), quartz * 0.7)
	cv.c = mix(cv.c, cv.c * 0.45, np.maximum(crack, crack2))
	lich = smoothstep(0.6, 0.75, fbm(S, 10, 5, rng)) * smoothstep(0.3, 0.6, dome)
	lich2 = smoothstep(0.66, 0.8, fbm(S, 14, 5, rng))
	cv.c = mix(cv.c, rgb((176, 132, 56)), lich * 0.6)
	cv.c = mix(cv.c, rgb((150, 160, 130)), lich2 * 0.55)
	cv.r = np.clip(0.78 + 0.08 * fine + 0.1 * lich - 0.06 * quartz, 0, 1)
	return cv


def snow(S, rng):
	cv = Canvas(S, 3.0)
	X, Y = coords(S)
	low = fbm(S, 2, 4, rng)
	bumps = fbm(S, 8, 4, rng)
	smask = np.zeros_like(low)
	sastrugi = np.zeros_like(low)
	fine = fbm(S, S // 16, 3, rng)
	cv.h = 0.05 * low + 0.008 * bumps + 0.0015 * fine
	t = normalize(cv.h)
	cv.c = ramp(t, [(0.0, (214, 224, 236)), (0.5, (232, 238, 244)), (1.0, (246, 248, 250))])
	cv.c = cv.c * (1 + 0.02 * fine[..., None])
	sparkle = smoothstep(0.75, 0.95, perlin(S, S // 2, S // 2, rng))
	cv.r = np.clip(0.7 - 0.08 * smask * sastrugi - 0.35 * sparkle, 0, 1)
	# Icy crust patches are smoother and a bit grey-blue.
	crust = smoothstep(0.55, 0.75, fbm(S, 4, 4, rng))
	cv.c = mix(cv.c, rgb((210, 222, 232)), crust * 0.5)
	cv.r = np.clip(cv.r - 0.3 * crust, 0.05, 1)
	return cv


# ------------------------------------------------------------------- catalogue
# name: recipe, title, where it goes, ao strength, normal strength.
# Order runs from the waterline up to the peaks.

MATERIALS = [
	dict(name="wet_sand", macro=((0.88, 0.88, 0.90), (1.06, 1.05, 1.02)), fn=wet_sand, title="Wet sand",
		biome="Beach: waterline and shallow sea floor", ao=0.6, normal=1.0),
	dict(name="beach_sand", macro=((0.90, 0.89, 0.88), (1.06, 1.05, 1.02)), fn=beach_sand, title="Beach sand",
		biome="Beach / shore above the waterline", ao=0.6, normal=1.0),
	dict(name="shore_pebbles", fn=shore_pebbles, title="Shore pebbles",
		biome="Rocky shore, river beds and banks", ao=1.0, normal=1.0),
	dict(name="gravel_bank", fn=gravel_bank, title="Gravel bank",
		biome="River bed, dirt beach, gravel paths", ao=1.0, normal=1.0),
	dict(name="mud", fn=mud, title="Mud",
		biome="Swamp, riverbank, lake shore", ao=0.6, normal=1.0),
	dict(name="moss", macro=((0.82, 0.90, 0.84), (1.12, 1.08, 0.90)), fn=moss, title="Moss",
		biome="Swamp, damp forest, north faces near water", ao=0.9, normal=1.0),
	dict(name="grass_lush", macro=((0.80, 0.90, 0.86), (1.12, 1.08, 0.86)), fn=grass_lush, title="Lush grass",
		biome="Plains (mid humidity)", ao=0.45, normal=0.3, normal_blur=1.2),
	dict(name="grass_dry", macro=((0.86, 0.88, 0.86), (1.10, 1.06, 0.94)), fn=grass_dry, title="Dry grass",
		biome="Dry area / savanna", ao=0.45, normal=0.3, normal_blur=1.2),
	dict(name="soil", fn=soil, title="Soil",
		biome="Bare earth, paths, fields, under-layer for grass", ao=0.8, normal=1.0),
	dict(name="forest_floor", macro=((0.80, 0.82, 0.82), (1.14, 1.08, 1.00)), fn=forest_floor, title="Forest floor",
		biome="Dense forest", ao=1.0, normal=0.5, normal_blur=1.0),
	dict(name="dry_cracked", fn=dry_cracked, title="Cracked dry earth",
		biome="Dry area flats, desert preset, dried river beds", ao=0.9, normal=1.0),
	dict(name="desert_sand", macro=((0.88, 0.86, 0.86), (1.08, 1.06, 1.00)), fn=desert_sand, title="Desert sand",
		biome="Desert preset, dunes", ao=0.6, normal=1.0),
	dict(name="rocky_ground", fn=rocky_ground, title="Rocky ground",
		biome="Rocky hills (moderate slope), scree", ao=1.0, normal=1.0),
	dict(name="rock_cliff", macro=((0.84, 0.82, 0.80), (1.12, 1.08, 1.02)), fn=rock_cliff, title="Layered rock",
		biome="Rocky hills steep slopes, cliffs", ao=1.0, normal=1.0),
	dict(name="rock_mountain", macro=((0.82, 0.82, 0.84), (1.12, 1.10, 1.06)), fn=rock_mountain, title="Mountain rock",
		biome="Mountains, bare peaks", ao=1.0, normal=1.0),
	dict(name="snow", macro=((0.94, 0.96, 1.00), (1.03, 1.03, 1.02)), fn=snow, title="Snow",
		biome="Snow caps when cold, snow preset", ao=0.5, normal=1.0),
]
