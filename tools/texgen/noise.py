# Tileable (periodic) noise and image helpers for the terrain texture generator.
#
# Everything here wraps around at the image border, so every result tiles
# seamlessly. Frequencies are whole numbers of periods per tile for that reason.

import numpy as np


def coords(size):
	"""Pixel centre grid, x to the right, y down, both in [0, size)."""
	a = np.arange(size, dtype=np.float64)
	return np.meshgrid(a, a)


def _fade(t):
	return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def perlin(size, fx, fy, rng):
	"""Periodic gradient noise with fx by fy lattice cells per tile, about [-1, 1]."""
	fx = max(1, int(fx))
	fy = max(1, int(fy))
	ang = rng.random((fy, fx)) * 2.0 * np.pi
	gx = np.cos(ang)
	gy = np.sin(ang)
	x = (np.arange(size) + 0.5) * fx / size
	y = (np.arange(size) + 0.5) * fy / size
	xi = np.floor(x).astype(np.int64)
	yi = np.floor(y).astype(np.int64)
	xf = x - xi
	yf = y - yi
	x0 = xi % fx
	x1 = (xi + 1) % fx
	y0 = yi % fy
	y1 = (yi + 1) % fy
	X0, Y0 = np.meshgrid(x0, y0)
	X1, Y1 = np.meshgrid(x1, y1)
	XF, YF = np.meshgrid(xf, yf)

	def corner(Xc, Yc, dx, dy):
		return gx[Yc, Xc] * dx + gy[Yc, Xc] * dy

	n00 = corner(X0, Y0, XF, YF)
	n10 = corner(X1, Y0, XF - 1.0, YF)
	n01 = corner(X0, Y1, XF, YF - 1.0)
	n11 = corner(X1, Y1, XF - 1.0, YF - 1.0)
	u = _fade(XF)
	v = _fade(YF)
	a = n00 + (n10 - n00) * u
	b = n01 + (n11 - n01) * u
	return (a + (b - a) * v) * 1.4142


def fbm(size, freq, octaves, rng, gain=0.5, lacunarity=2, aspect=1.0):
	"""Fractal sum of periodic gradient noise, normalised to about [-1, 1].

	aspect stretches the noise: >1 makes features longer along x."""
	total = np.zeros((size, size))
	amp = 1.0
	norm = 0.0
	f = float(freq)
	for _ in range(octaves):
		fx = max(1, int(round(f / aspect)))
		fy = max(1, int(round(f)))
		if fx > size // 2 or fy > size // 2:
			break
		total += perlin(size, fx, fy, rng) * amp
		norm += amp
		amp *= gain
		f *= lacunarity
	return total / max(norm, 1e-9)


def ridged(size, freq, octaves, rng, gain=0.5, lacunarity=2):
	"""Ridged multifractal style noise in [0, 1]: sharp crests, soft valleys."""
	total = np.zeros((size, size))
	amp = 1.0
	norm = 0.0
	f = float(freq)
	for _ in range(octaves):
		fi = max(1, int(round(f)))
		if fi > size // 2:
			break
		n = 1.0 - np.abs(perlin(size, fi, fi, rng))
		total += n * n * amp
		norm += amp
		amp *= gain
		f *= lacunarity
	return total / max(norm, 1e-9)


def sample(img, xs, ys):
	"""Bilinear lookup with wrap around. xs and ys are pixel coordinates."""
	h, w = img.shape[:2]
	x0 = np.floor(xs).astype(np.int64)
	y0 = np.floor(ys).astype(np.int64)
	fx = xs - x0
	fy = ys - y0
	x0 %= w
	y0 %= h
	x1 = (x0 + 1) % w
	y1 = (y0 + 1) % h
	if img.ndim == 3:
		fx = fx[..., None]
		fy = fy[..., None]
	a = img[y0, x0] * (1 - fx) + img[y0, x1] * fx
	b = img[y1, x0] * (1 - fx) + img[y1, x1] * fx
	return a * (1 - fy) + b * fy


def warp(img, dx, dy):
	"""Move every pixel by (dx, dy) pixels, read with wrap around."""
	size = img.shape[0]
	X, Y = coords(size)
	return sample(img, X + dx, Y + dy)


def worley(size, cells, rng, jitter=1.0, aspect=1.0, wx=None, wy=None):
	"""Periodic cellular noise on a cells by cells grid of jittered points.

	Returns F1, F2 (distances in cell units) and the cell id of the nearest point.
	wx, wy: optional periodic offsets in pixels added to the lookup position.
	aspect > 1 stretches cells along x."""
	n = max(1, int(cells))
	ny = n
	nx = max(1, int(round(n / aspect)))
	jx = 0.5 + (rng.random((ny, nx)) - 0.5) * jitter
	jy = 0.5 + (rng.random((ny, nx)) - 0.5) * jitter
	X, Y = coords(size)
	# Optional domain warp (pixels, periodic): bends the cell edges.
	if wx is not None:
		X = X + wx
	if wy is not None:
		Y = Y + wy
	px = (X + 0.5) * nx / size
	py = (Y + 0.5) * ny / size
	cx = np.floor(px).astype(np.int64)
	cy = np.floor(py).astype(np.int64)
	f1 = np.full((size, size), 1e9)
	f2 = np.full((size, size), 1e9)
	cid = np.zeros((size, size), dtype=np.int64)
	for oy in (-1, 0, 1):
		for ox in (-1, 0, 1):
			gx = cx + ox
			gy = cy + oy
			wx = gx % nx
			wy = gy % ny
			qx = gx + jx[wy, wx]
			qy = gy + jy[wy, wx]
			# Distances measured in cell units along y, so stretched cells stay round in y.
			d = np.sqrt(((px - qx) * nx / n * aspect) ** 2 + (py - qy) ** 2)
			ids = wy * nx + wx
			closer = d < f1
			f2 = np.where(closer, f1, np.minimum(f2, d))
			cid = np.where(closer, ids, cid)
			f1 = np.where(closer, d, f1)
	return f1, f2, cid


def blur(img, sigma):
	"""Periodic gaussian blur through the FFT. sigma in pixels."""
	if sigma <= 0:
		return img.copy()
	size = img.shape[0]
	f = np.fft.fftfreq(size)
	FX, FY = np.meshgrid(f, f)
	kernel = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (FX ** 2 + FY ** 2))
	if img.ndim == 3:
		out = np.empty_like(img)
		for c in range(img.shape[2]):
			out[..., c] = np.real(np.fft.ifft2(np.fft.fft2(img[..., c]) * kernel))
		return out
	return np.real(np.fft.ifft2(np.fft.fft2(img) * kernel))


def normalize(a, lo=0.0, hi=1.0):
	mn = a.min()
	mx = a.max()
	if mx - mn < 1e-12:
		return np.full_like(a, (lo + hi) * 0.5)
	return lo + (a - mn) / (mx - mn) * (hi - lo)


def smoothstep(e0, e1, x):
	t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
	return t * t * (3.0 - 2.0 * t)


def ramp(t, stops):
	"""Map t in [0, 1] through colour stops [(pos, (r, g, b)), ...] given in 0..255 sRGB."""
	pos = np.array([s[0] for s in stops], dtype=np.float64)
	cols = np.array([s[1] for s in stops], dtype=np.float64) / 255.0
	out = np.empty(t.shape + (3,))
	for c in range(3):
		out[..., c] = np.interp(t, pos, cols[:, c])
	return out


def rgb(c):
	return np.array(c, dtype=np.float64) / 255.0


def mix(a, b, t):
	if np.ndim(t) == 2 and np.ndim(a) == 3 or np.ndim(t) == 2 and np.ndim(b) == 3:
		t = t[..., None]
	return a + (b - a) * t
