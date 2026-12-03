;TEMPORARY foliage benchmark (not committed). Env FOLIAGE_BENCH=<out dir>: after the menu map loads, picks the densest object
;cluster, renders 4 views around it (and 1 overview) without vsync, writes frame times + Stats3D and a screenshot per view, ends.

Type TBenchView
	Field x#,y#,z#,pitch#,yaw#
End Type

Function BenchRun()
	Local outDir$=GetEnv$("FOLIAGE_BENCH")
	If outDir$="" Then Return
	Local warm=Int(GetEnv$("BENCH_WARM")):If warm<=0 Then warm=3
	Local secs=Int(GetEnv$("BENCH_SECS")):If secs<=0 Then secs=10
	Local grass=Int(GetEnv$("BENCH_GRASS")):If grass<=0 Then grass=4
	set_grass=grass
	grass_map()
	grass_heightmap()
	;Densest object (objects within 200 units)
	Local best.Tobject=Null, bestCount=-1
	For a.Tobject=Each Tobject
		Local n=0
		For b.Tobject=Each Tobject
			If Abs(EntityX(a\h)-EntityX(b\h))<200 And Abs(EntityZ(a\h)-EntityZ(b\h))<200 Then n=n+1
		Next
		If n>bestCount Then bestCount=n:best=a
	Next
	Local cx#=0,cz#=0
	If best<>Null Then cx=EntityX(best\h):cz=EntityZ(best\h)
	Local logFile=WriteFile(outDir$+"/bench.txt")
	WriteLine logFile,"objects="+CountObjectsBench()+" cluster="+bestCount+" at "+cx+","+cz+" grass="+grass
	For v=0 To 4
		Local px#,pz#,py#,pitch#,yaw#
		If v<4 Then
			yaw=v*90
			px=cx+Sin(yaw)*260:pz=cz-Cos(yaw)*260
			py=e_tery(px,pz):If py<0 Then py=0
			py=py+18:pitch=4
		Else
			yaw=0:px=cx:pz=cz-450:py=e_tery(px,pz):If py<0 Then py=0
			py=py+120:pitch=18
		EndIf
		;yaw: face the cluster
		Local fy#=ATan2(-(cx-px),(cz-pz))
		Local frames=0,minFt=2147483647,maxFt=0
		Local total:UInt64=0
		Local start:UInt64=Microseconds()
		Local warmUs:UInt64=warm*1000000
		Local endUs:UInt64=(warm+secs)*1000000
		Local dc#=0,pc#=0,tc#=0,tris=0
		Repeat
			PositionEntity cam,px,py,pz
			RotateEntity cam,pitch,fy,0
			Local fs:UInt64=Microseconds()
			UpdateWorld(f#)
			cull()
			grass_spread()
			e_environment_update()
			PostFxBegin()
			RenderWorld()
			PostFxEnd()
			dc=Stats3D(1000):pc=Stats3D(1001):tc=Stats3D(1002):tris=TrisRendered()
			UiRenderFrame()
			Flip 0
			Local ft=Int(Microseconds()-fs)
			If Microseconds()-start>warmUs Then
				frames=frames+1:total=total+ft
				If ft<minFt Then minFt=ft
				If ft>maxFt Then maxFt=ft
			EndIf
		Until Microseconds()-start>endUs
		UpdateWorld(f#):cull():grass_spread():e_environment_update()
		PostFxBegin():RenderWorld():PostFxEnd()
		SaveBuffer BackBuffer(),outDir$+"/view"+v+".png"
		UiRenderFrame():Flip 0
		WriteLine logFile,"view"+v+" frames="+frames+" avg_ms="+(Float(total)/frames/1000.0)+" min_ms="+(minFt/1000.0)+" max_ms="+(maxFt/1000.0)+" draws="+Int(dc)+" pipes="+Int(pc)+" texchg="+Int(tc)+" tris="+tris
	Next
	CloseFile logFile
	End
End Function

Function CountObjectsBench()
	Local n=0
	For o.Tobject=Each Tobject:n=n+1:Next
	Return n
End Function
