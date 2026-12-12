; Renders each terrain material on a hilly 3D patch: sun light, per-pixel
; lighting, normal map (blend 6) layer 0, diffuse layer 1, AO multiply layer 2,
; large scale colour variation (macro, multiply x2, 64 m) layer 3.
; Usage: scene <texture dir> <out dir> name:tile_m,name:tile_m,...
Graphics3D 960, 540, 0, 2
SetBuffer BackBuffer()
Local args:String = CommandLine()
Local p1 = Instr(args, " ")
Local p2 = Instr(args, " ", p1 + 1)
Local dir:String = Left(args, p1 - 1)
Local outdir:String = Mid(args, p1 + 1, p2 - p1 - 1)
Local list:String = Mid(args, p2 + 1)
Const UNITS:Float32 = 10.0 ; units per metre

Local cam = CreateCamera()
CameraRange cam, 1, 2000
CameraClsColor cam, 150, 180, 215
CameraFogMode cam, 1
CameraFogRange cam, 400, 1600
CameraFogColor cam, 150, 180, 215
PositionEntity cam, 0, 25, -10
RotateEntity cam, 22, 0, 0
AmbientLight 80, 84, 96
Local sun = CreateLight(1)
RotateEntity sun, 28, -55, 0
LightColor sun, 255, 236, 205

; Hilly ground mesh, 160 x 160 m, 1 vertex per 0.8 m.
Local mesh = CreateMesh()
Local surf = CreateSurface(mesh)
Local n = 200, x, z
Local size:Float32 = 160.0 * UNITS
For z = 0 To n
	For x = 0 To n
		Local wx:Float32 = (Float32(x) / n - 0.5) * size
		Local wz:Float32 = (Float32(z) / n) * size - 100.0
		Local h:Float32 = Sin(wx * 0.35) * 20 + Sin(wz * 0.28 + 40) * 25 + Sin((wx + wz) * 0.9) * 6 + Sin(wx * 2.1 - wz * 1.7) * 1.5
		AddVertex surf, wx, h, wz, wx / UNITS, -wz / UNITS
	Next
Next
For z = 0 To n - 1
	For x = 0 To n - 1
		Local v = z * (n + 1) + x
		AddTriangle surf, v, v + n + 1, v + 1
		AddTriangle surf, v + 1, v + n + 1, v + n + 2
	Next
Next
UpdateNormals mesh
EntityLighting mesh, 1

While list <> ""
	Local c = Instr(list, ",")
	Local item:String
	If c = 0 Then item = list : list = "" Else item = Left(list, c - 1) : list = Mid(list, c + 1)
	Local k = Instr(item, ":")
	Local name:String = Left(item, k - 1)
	Local tile:Float32 = Float32(Mid(item, k + 1))
	Local tn = LoadTexture(dir + name + "_normal.dds", 1)
	Local td = LoadTexture(dir + name + "_diffuse.dds", 1)
	Local ta = LoadTexture(dir + name + "_ao.dds", 1)
	Local tm = LoadTexture(dir + name + "_macro.dds", 1)
	TextureBlend tm, 5
	ScaleTexture tm, 64, 64
	TextureBlend tn, 6
	TextureBlend td, 2
	TextureBlend ta, 2
	ScaleTexture tn, tile, tile
	ScaleTexture td, tile, tile
	ScaleTexture ta, tile, tile
	EntityTexture mesh, tn, 0, 0
	EntityTexture mesh, td, 0, 1
	EntityTexture mesh, ta, 0, 2
	EntityTexture mesh, tm, 0, 3
	RenderWorld
	RenderWorld
	SaveBuffer BackBuffer(), outdir + name + ".png"
	Flip
	FreeTexture tn : FreeTexture td : FreeTexture ta : FreeTexture tm
Wend
End
