# Terrain texture generator

Procedurally generates the Stranded 2.5 terrain material set: original, seamless
textures from the beach to the mountain tops, made entirely by these scripts
(no photos or third party assets). The output depends only on the seed, the
size and `GENERATOR_VERSION`, so anyone can rebuild the exact same files.

```sh
pip install -r tools/texgen/requirements.txt
python tools/texgen/generate.py                  # all materials, 1024 px (about 80 s on 4 cores)
python tools/texgen/generate.py --only snow mud  # some materials
python tools/texgen/generate.py --size 2048      # 2048 px masters, game files stay 1024
```

## Output

Game files, committed, in `mods/Stranded II/gfx/terrain/`:

| File | Format | Use in BlitzLLVM today |
|---|---|---|
| `<name>_normal.dds` | BC7, 1024 px, full mip chain (renormalised) | layer 0, `TextureBlend 6` (OpenGL, green up). Load without flag 2048. |
| `<name>_diffuse.dds` | BC7, 1024 px, full mip chain averaged in linear light | layer 1, multiply |
| `<name>_ao.dds` | BC4, 512 px, full mip chain | layer 2, multiply |
| `<name>_macro.dds` | BC7, 256 px, covers 64 m | layer 3, `TextureBlend 5` (multiply x2): large scale colour variation |
| `macro_noise.dds` | BC4, 256 px, covers 64 m | the shared noise behind the macro textures, for other uses |
| `terrain.json` | manifest | tile size in metres, relief depth, biome, macro colours |

The tiles are made tonally neutral (tone changes larger than an eighth of the
tile are removed), so the repeat does not show. Large scale variation comes
from the macro layer instead: one tileable noise mapped between a dark and a
light colour multiplier per material (`macro_dark`/`macro_light` in the
manifest). With splatting in a later shader renderer, the same noise and
colours can be applied there.

All three stay block compressed on the GPU (BC5 would be decoded on load, so
normals use BC7). One material costs about 3.5 MB of video memory with mips,
all sixteen about 55 MB.

PBR masters, not committed (rebuild with the command above), in `tools/texgen/out/<name>/`:
`basecolor` (sRGB), `normal` (OpenGL), `height` (16 bit, 0..1 = 0..`depth_m`),
`roughness`, `ao`, `metallic` (zero: terrain has no bare metal) and `orm`
(R = AO, G = roughness, B = metallic, glTF order). These are for a future
shader based renderer (parallax/height blending, specular from roughness).

`out/preview_sheet.png` shows every map per material, the first column lit
from the normal map and tiled 2x2 to show the seams are gone.
`out/preview_closeups.png` shows a full resolution crop of each.

## Materials

From the waterline upwards (16 materials), matching the biomes of the world generation plan:

| Name | Tile | Biome |
|---|---|---|
| wet_sand | 2 m | beach waterline, shallow sea floor |
| beach_sand | 2 m | beach above the waterline |
| shore_pebbles | 1.5 m | rocky shore, river beds and banks |
| gravel_bank | 2 m | river bed, dirt beach, gravel paths |
| mud | 2 m | swamp, riverbank, lake shore |
| moss | 1.5 m | swamp, damp forest |
| grass_lush | 1.5 m | plains |
| grass_dry | 1.5 m | dry area / savanna |
| soil | 2 m | bare earth, paths, fields |
| forest_floor | 2 m | dense forest |
| dry_cracked | 2 m | dry flats, desert preset, dried river beds |
| desert_sand | 3 m | desert preset, dunes |
| rocky_ground | 4 m | rocky hills (moderate slope), bedrock and scree |
| rock_cliff | 4 m | rocky hills steep slopes, cliffs |
| rock_mountain | 4 m | mountains, bare peaks |
| snow | 3 m | snow caps, snow preset |

## How it works

- `noise.py`: periodic gradient noise, fBm, ridged noise, cellular (Worley)
  noise, domain warp and FFT blur. Every frequency is a whole number of
  periods per tile, so everything wraps.
- `canvas.py`: a tile with height in metres, albedo and roughness; stones are
  stamped with numpy, blades/leaves/twigs drawn with Pillow at 2x and folded
  back, all with wrap around.
- `materials.py`: one recipe per material, sizes in metres.
- `generate.py`: normal maps from the height (central differences), horizon
  based AO (16 directions), mip chains and DDS writing (etcpak), previews.

To change a material, edit its recipe and bump `GENERATOR_VERSION` when the
output of existing materials changes.

## In-engine preview

`preview_scene.bb` renders every material on a hilly 160 m patch in BlitzLLVM
with a low sun, per-pixel lighting, normal map, diffuse, AO and macro
variation, one PNG each:

```sh
blitzcc -o preview_scene tools/texgen/preview_scene.bb
./preview_scene "mods/Stranded II/gfx/terrain/" out/ wet_sand:2,beach_sand:2,snow:3
```

The number after each name is its tile size in metres (from `terrain.json`).
