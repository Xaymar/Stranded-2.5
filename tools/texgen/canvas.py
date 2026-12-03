# Drawing surfaces for the terrain texture generator.
#
# A Canvas holds the height (metres), albedo (sRGB 0..1) and roughness of one
# tile. Shapes are drawn with wrap around so the tile stays seamless:
# - stamp_stone() places rounded or angular stones with numpy (soft edges),
# - VectorLayer draws polygons (grass blades, leaves, twigs) with Pillow at
#   2x resolution, later shapes on top of earlier ones.

import math

import numpy as np
from PIL import Image, ImageDraw


class Canvas:
	def __init__(self, size, tile_m):
		self.size = size
		self.tile_m = tile_m
		self.m2px = size / tile_m  # pixels per metre
		self.h = np.zeros((size, size))
		self.c = np.zeros((size, size, 3))
		self.r = np.full((size, size), 0.9)

	def px(self, metres):
		return metres * self.m2px

	def stamp_stone(self, rng, cx, cy, radius_m, colour, rough, height_m, bury=0.3,
			aspect=1.0, angularity=0.2, roundness=0.6, flat_top=0.0, detail=None,
			detail_amp=0.08, colour_jitter=0.06, height_noise=0.15):
		"""Place one stone centred at pixel (cx, cy).

		radius_m: half the short axis in metres; aspect stretches the long axis.
		height_m: how far the stone rises above the local ground before burying.
		bury: fraction of height_m sunk into the ground.
		angularity: 0 = smooth ellipse outline, 1 = blocky, faceted outline.
		roundness: exponent of the dome profile (0.5 round, 0.2 flat-topped boulder).
		"""
		S = self.size
		r = max(1.0, self.px(radius_m))
		R = int(math.ceil(r * max(aspect, 1.0) * 1.35)) + 2
		a = np.arange(-R, R + 1, dtype=np.float64)
		X, Y = np.meshgrid(a, a)
		ang = rng.random() * 2.0 * math.pi
		ca, sa = math.cos(ang), math.sin(ang)
		u = (X * ca + Y * sa) / (r * aspect)
		v = (-X * sa + Y * ca) / r
		theta = np.arctan2(v, u)
		# Outline: low harmonics for lumpy pebbles, more for angular stones.
		b = np.ones_like(theta)
		kmax = 3 + int(angularity * 4)
		for k in range(2, kmax + 1):
			amp = (0.05 + 0.12 * (1.0 - angularity)) / k
			b += amp * rng.standard_normal() * np.cos(k * theta + rng.random() * 2 * math.pi)
		if angularity > 0.0:
			# Facets: pull the outline onto a few straight edges.
			n_f = 4 + int(rng.integers(0, 4))
			f0 = rng.random() * 2 * math.pi
			seg = 2 * math.pi / n_f
			local = np.mod(theta - f0, seg) - seg / 2
			facet = math.cos(seg / 2) / np.cos(local)
			b = b * (1 - angularity) + b * facet * angularity
		d = np.sqrt(u * u + v * v) / np.maximum(b, 0.3)
		inside = np.clip(1.0 - d * d, 0.0, 1.0)
		prof = inside ** roundness
		if flat_top > 0:
			prof = np.minimum(prof * (1.0 + flat_top), 1.0)
		ys = (int(cy) + np.arange(-R, R + 1)) % S
		xs = (int(cx) + np.arange(-R, R + 1)) % S
		iy, ix = np.ix_(ys, xs)
		if detail is not None:
			sx, sy = rng.integers(0, S, 2)
			det = detail[(iy + sy) % S, (ix + sx) % S]
		else:
			det = np.zeros_like(prof)
		ground = self.h[int(cy) % S, int(cx) % S]
		hh = ground + height_m * ((1.0 + height_noise * det) * prof - bury)
		cur = self.h[iy, ix]
		edge = np.clip((1.0 - d) * r * 0.9, 0.0, 1.0)
		win = (hh > cur) & (d < 1.0)
		alpha = np.where(win, edge, 0.0)
		col = np.array(colour, dtype=np.float64)
		# Mostly brightness variation, only a little hue shift.
		col = col * (1.0 + colour_jitter * rng.standard_normal()) * (1.0 + colour_jitter * 0.15 * rng.standard_normal(3))
		pc = col[None, None, :] * (1.0 + detail_amp * det[..., None])
		# Slightly lighter, dust-free top where the stone is highest.
		pc = pc * (0.94 + 0.08 * prof[..., None])
		al = alpha[..., None]
		self.c[iy, ix] = self.c[iy, ix] * (1 - al) + np.clip(pc, 0, 1) * al
		self.r[iy, ix] = self.r[iy, ix] * (1 - alpha) + rough * alpha
		self.h[iy, ix] = np.where(win, cur * (1 - alpha) + hh * alpha, cur)


class VectorLayer:
	"""Pillow drawing at SS times the tile size, folded back down afterwards.

	Shapes overwrite what is below them, so draw from lowest to highest."""

	SS = 2

	def __init__(self, canvas):
		self.cv = canvas
		S = canvas.size * self.SS
		self.S = S
		up = lambda a: np.kron(a, np.ones((self.SS, self.SS)))  # noqa: E731
		h = up(canvas.h).astype(np.float32)
		c = np.clip(np.stack([up(canvas.c[..., i]) for i in range(3)], -1) * 255.0 + 0.5, 0, 255).astype(np.uint8)
		r = np.clip(up(canvas.r) * 255.0 + 0.5, 0, 255).astype(np.uint8)
		self.ih = Image.fromarray(h)
		self.ic = Image.fromarray(c)
		self.ir = Image.fromarray(r)
		self.dh = ImageDraw.Draw(self.ih)
		self.dc = ImageDraw.Draw(self.ic)
		self.dr = ImageDraw.Draw(self.ir)

	def poly(self, pts_px, height, colour, rough):
		"""pts_px: list of (x, y) in tile pixels (may run past the edges)."""
		ss = self.SS
		S = self.S
		pts = [(x * ss, y * ss) for x, y in pts_px]
		xs = [p[0] for p in pts]
		ys = [p[1] for p in pts]
		col = tuple(int(max(0, min(255, round(v * 255)))) for v in colour)
		rv = int(max(0, min(255, round(rough * 255))))
		ox_list = [0]
		oy_list = [0]
		if min(xs) < 0:
			ox_list.append(S)
		if max(xs) >= S:
			ox_list.append(-S)
		if min(ys) < 0:
			oy_list.append(S)
		if max(ys) >= S:
			oy_list.append(-S)
		for ox in ox_list:
			for oy in oy_list:
				p = [(x + ox, y + oy) for x, y in pts]
				self.dh.polygon(p, fill=float(height))
				self.dc.polygon(p, fill=col)
				self.dr.polygon(p, fill=rv)

	def line(self, a, b, width_px, height, colour, rough):
		"""A straight stroke as a quad, so it wraps like poly()."""
		ax, ay = a
		bx, by = b
		dx, dy = bx - ax, by - ay
		ln = math.hypot(dx, dy) or 1.0
		nx, ny = -dy / ln * width_px * 0.5, dx / ln * width_px * 0.5
		self.poly([(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)],
				height, colour, rough)

	def finish(self):
		"""Fold the drawing back into the canvas (box filter)."""
		ss = self.SS
		S = self.cv.size

		def down(a):
			a = a.reshape(S, ss, S, ss, *a.shape[2:])
			return a.mean(axis=(1, 3))

		self.cv.h = down(np.asarray(self.ih, dtype=np.float64))
		c = np.asarray(self.ic, dtype=np.float64) / 255.0
		self.cv.c = down(c)
		self.cv.r = down(np.asarray(self.ir, dtype=np.float64) / 255.0)
