;############################################ Parser Math


;### Parse Math String
Function ParseMath#(txt$)
	;Kill Whitespaces
	txt$=Replace(txt$," ","")
	;Scan (scans brackets and presence of math operators)
	Local bro
	Local brc
	Local l,i,s
	Local req=0
	l=Len(txt$)
	For i=1 To l
		s=Asc(Mid(txt$,i,1))
		If (s<48 Or s>57) Then			;No Number?
			If s<>46 Then				;No .
				req=1
				Select s
					Case 40 bro=bro+1	;( Opening
					Case 41 brc=brc+1	;) Closing
				End Select
			EndIf
		EndIf
	Next
	;No Math Scan required!
	If req=0 Then Return Float(txt$)
	DebugLog ""
	DebugLog "Parse Math: "+txt$
	If bro<>brc Then ParseError("brackets")
	;No Brackets -> Simple Term Function
	If bro=0 Then
		;Calc
		Return ParseMathSt#(txt$)
	;Brackets -> Split
	Else
		Local depth,maxDepth
		;Dissolve all brackets
		While Instr(txt$,"(")>0 
			DebugLog ""
			DebugLog "Dissolving: "+txt$
			l=Len(txt$)
			;Find "deepest" bracket
			depth=0
			maxDepth=0
			For i=1 To l
				s=Asc(Mid(txt$,i,1))
				If s=40 Or s=41 Then
					If s=40 Then
						depth=depth+1
						If depth>maxDepth Then maxDepth=depth
					Else
						depth=depth-1
					EndIf
				EndIf
			Next
			DebugLog "Bracket depth: "+maxDepth
			;Extract deepest bracket
			depth=0
			Local brs	;Bracket start
			Local bre	;Bracket end
			For i=1 To l
				s=Asc(Mid(txt$,i,1))
				If s=40 Or s=41 Then
					If s=40 Then
						depth=depth+1
						If depth=maxDepth Then brs=i+1
						
					Else
						If depth=maxDepth Then bre=i-1:Exit
						depth=depth-1
					EndIf
				EndIf
			Next
			Local deepc$=Mid(txt$,brs,(bre+1)-brs)
			;Replace
			DebugLog "Bracket cont.: "+deepc$
			Local deepv#=ParseMathSt#(deepc$)
			;Beginning - just replace
			If brs-1=1 Then
				txt$=Mid(txt$,Len(deepc$)+3,-1)
				txt$=Str(deepv#)+txt$
			;Replace
			Else
				txt$=Replace(txt$,Mid(txt$,brs-2,1)+"("+deepc$+")",Mid(txt$,brs-2,1)+Str(deepv#))
			EndIf
		Wend
		;Calc
		Return ParseMathSt#(txt$)
	EndIf
End Function






;### Final "Simple Term" Calculation (Used for Terms without brackets)
Function ParseMathSt#(txt$)
	DebugLog ""
	DebugLog "Calc -> Term: "+txt$
	Local l=Len(txt$)
	Local i
	
	;Get Base
	For i=1 To l
		If i=1 And Mid(txt$,1,1)="-" Then i=2
		If ParseMathOp(Mid(txt$,i,3))>0 Or i=l Then
			pMBase#=Float(Mid(txt$,1,i))
			If i=l Then Return pMBase#
			Exit
		EndIf
	Next
	
	;Extract Stuff
	For tPm.TPm=Each TPm
		Delete tPm
	Next
	Local pos
	Local op			;Operators
	Local ns,ne			;Number Start/Number End
	Local number#		;Number
	For i=(i-1) To l
		op=ParseMathOp(Mid(txt$,i,3))
		If op>0 Or i=l Then
			;Determine Start
			If ns=0 Then
				;Set Start
				ns=i
				;If not at End
				If i+Len(pMO$)<l Then
					If ParseMathOp(Mid(txt$,i+Len(pMO$),3))>0 Then
						i=i+Len(pMO$)
						If Mid(txt$,i,1)<>"-" Then ParseError("operators")
					EndIf
				EndIf
			;Determine End
			Else
				;Set End
				ne=i-1
				If i=l Then ne=l
				;Get Operator (and change Start in relation to its length)
				ParseMathOp(Mid(txt$,ns,3))
				ns=ns+Len(pMO$)
				;Extract Value / Var
				If Mid(txt$,ns,1)="$" Then
					number#=Float(VarGet$( Mid(txt$,ns+1,(ne+1)-(ns+1)) ))
				Else
					number#=Float( Mid(txt$,ns,(ne+1)-(ns)) )
				EndIf
				;Create Type
				pos=pos+1
				tPm.TPm=New TPm
				tPm\pos=pos
				tPm\txt$=pMO$ ;Mid(txt$,ns,1)
				tPm\value#=number#
				ns=0
				;Exit on End
				If i=l Then Exit
				i=i-1
			EndIf
		EndIf
	Next
	
	;Calc
	pMValue#=pMBase#
	Local prev#
	
	;Calc for * and / Operators
	For tPm.TPm=Each TPm
		Select tPm\txt$
			Case "*"
				prev#=ParseMathPrev(tPm\pos)
				If pMBasec=0 Then
					DebugLog "Calc -> Operation: "+pMValue#+"+"+prev#+"*"+tPm\value#
					pMValue#=pMValue#+(prev*tPm\value#)
				Else
					DebugLog "Calc -> Operation: "+pMValue#+"*"+tPm\value#
					pMValue#=(prev*tPm\value#)
				EndIf
				Delete tPm
			Case "/"
				prev#=ParseMathPrev(tPm\pos)
				If tPm\value#=0 Then ParseError("zerodiv","'"+prev#+"/"+tPm\value#+"'")
				If pMBasec=0 Then
					DebugLog "Calc -> Operation: "+pMValue#+"+"+prev#+"/"+tPm\value#
					pMValue#=pMValue#+(prev#/tPm\value#)
				Else
					DebugLog "Calc -> Operation: "+prev#+"/"+tPm\value#
					pMValue#=(prev/tPm\value#)
				EndIf
				Delete tPm
		End Select
	Next
	
	;Calc for + and - Operators
	For tPm.TPm=Each TPm
		Select tPm\txt$
			Case "+"
				DebugLog "Calc -> Operation: "+pMValue#+"+"+tPm\value#
				pMValue#=pMValue#+tPm\value#
				Delete tPm
			Case "-"
				DebugLog "Calc -> Operation: "+pMValue#+"-"+tPm\value#
				pMValue#=pMValue#-tPm\value#
				Delete tPm
		End Select
	Next
	
	;Calc for logical Operators
	For tPm.TPm=Each TPm
		Select tPm\txt$
			Case "=="
				DebugLog "Calc -> Operation: "+pMValue#+" == "+tPm\value#
				If pMValue#=tPm\value# Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case "!="
				DebugLog "Calc -> Operation: "+pMValue#+" != "+tPm\value#
				If pMValue#<>tPm\value# Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case ">"
				DebugLog "Calc -> Operation: "+pMValue#+" > "+tPm\value#
				If pMValue#>tPm\value# Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case "<"
				DebugLog "Calc -> Operation: "+pMValue#+" < "+tPm\value#
				If pMValue#>tPm\value# Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf	
				Delete tPm
			Case ">=","=>"
				DebugLog "Calc -> Operation: "+pMValue#+" >= "+tPm\value#
				If pMValue#>=tPm\value# Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case "<=","=<"
				DebugLog "Calc -> Operation: "+pMValue#+" <= "+tPm\value#
				If pMValue#<=tPm\value# Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case "&&","and"
				DebugLog "Calc -> Operation: "+pMValue#+" and "+tPm\value#
				If (pMValue#>0) And (tPm\value#>0) Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case "||","or"
				DebugLog "Calc -> Operation: "+pMValue#+" or "+tPm\value#
				If (pMValue#>0) Or (tPm\value#>0) Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm
			Case "xor"
				DebugLog "Calc -> Operation: "+pMValue#+" xor "+tPm\value#
				If (pMValue#>0) Xor (tPm\value#>0) Then
					pMValue#=1
				Else
					pMValue#=0
				EndIf
				Delete tPm	
			Default
				DebugLog "Calc -> Operation: UNKNOWN! '"+tPm\txt$+"'"
		End Select
	Next
	
	;Return Value
	DebugLog "Calc -> Result: "+pMValue#
	Return pMValue#
End Function


;### Is String an Operator?
Function ParseMathOp(txt$)
	;Check Length 1
	Local sub$=Left(txt$,1)
	pMO$=sub$
	Select sub$
		Case "+" Return 1
		Case "-" Return 2
		Case "*" Return 3
		Case "/" Return 4
		Case ">" Return 5
		Case "<" Return 5
	End Select
	;Check Length 2
	sub$=Left(txt$,2)
	pMO$=sub$
	Select sub$
		Case "==" Return 5
		Case "!=" Return 5
		Case ">=" Return 5
		Case "=>" Return 5
		Case "<=" Return 5
		Case "=<" Return 5
		Case "&&" Return 5
		Case "||" Return 5
		Case "or" Return 5
	End Select
	;Check Length 3
	sub$=Left(txt$,3)
	pMO$=sub$
	Select sub$
		Case "and" Return 5
		Case "xor" Return 5
	End Select
	;None
	pMO$=""
	Return 0
End Function

;### Prev. Tpm (Get previous part of a term for * or / and delete it)
Function ParseMathPrev(pos)
	Local temp#
	Local tpos=pos-1
	;Use Sub Value 
	For tPm.TPm=Each TPm
		If tPm\typ=0 Then
			If tPm\pos=tpos Then
				pMBasec=0
				temp#=tPm\value#
				Delete tPm
				Return temp#
			EndIf
		EndIf
	Next
	;Use Base Value
	pMBasec=1
	Return pMValue#
End Function