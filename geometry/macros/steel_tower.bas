Attribute VB_Name = "steel_tower_solid"
'==================================================================
' Preheater STEEL TOWER (columns, beams, support rings, braces,
' ladders)  ->  SLDPRT + STEP
'
' NOT a CFD input and not a fabrication drawing: one simple envelope
' box per member (section width x depth x length), from the member
' list the structural check sized (geometry/tower_steel.json through
' tools/steel_tower.py members_text -> geometry/tower_members.txt, one
' line per member: name|start|R (3x3)|w|h|L|V|extent|rgb). Design
' document: docs/superpowers/specs/2026-11-29-preheater-steel-tower-
' design.md. Frame: SolidWorks' (y up) as plant_assembly.bas: plant (x, y, z)
' -> (x, z, -y); string 1 on +x, string 2 its mirror. Section area is not built (an I-section is smaller than its
' envelope); steel mass comes from tools/steel_check.py.
'
' Every body is made as a temporary box of SolidWorks' modeler, turned
' and moved to its place (both readings of the transform's row
' convention are tried, the extent decides), made a body of the part,
' and after all are made named in order and checked: volume and exact
' extent against the file's.
'
' Optional: geometry\output\tower_hide_braces.flag (any content) leaves the braces (the orange X) out of
' the part, to make the frame and the equipment easier to read; the member list, the check and the design
' keep them. Delete the file for the full tower. Checks of the count and volume are skipped then.
' Optional: geometry\output\tower_limit.txt holding one integer builds
' only the first n members (a timing run; the count check is skipped).
'
' SI ONLY. The SolidWorks API is always metres and radians.
'
' To run: python3 tools/sw_run.py steel_tower_solid.main, then steel_tower_solid.sheet.
' Outputs geometry\output\2500\steel_tower.SLDPRT, .step and
' steel_tower_build.log.
'==================================================================

Option Explicit

Const PART_NAME As String = "steel_tower"
Const LINE_KEY As String = "2500"

' BEGIN GENERATED (tools/gen_geometry.py) -- do not edit by hand.
' From geometry/plant_geometry.yaml through geometry/plant_geometry.py;
' change the source and run: python3 tools/gen_geometry.py
Const N_MEMBERS                    As Double  = 496          ' members in the part [derived]
Const V_TOTAL                      As Double  = 1520.8882    ' envelope volume of all members [m3] [derived]
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"
Const DRAW_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\drawings\"
Const SHEET_W As Double = 0.841   ' the A1 sheet [m]
Const SHEET_H As Double = 0.594
Const IN_FILE As String = "C:\Users\engin\carbon_intelligence\geometry\tower_members.txt"

Const VOL_TOL As Double = 0.001   ' relative, on each body's volume
Const BOX_TOL As Double = 0.001   ' absolute [m], on each body's extent

Dim swApp   As SldWorks.SldWorks
Dim swModel As SldWorks.ModelDoc2
Dim swPart  As SldWorks.PartDoc
Dim md      As SldWorks.Modeler
Dim mu      As SldWorks.MathUtility

Dim nB As Long
Dim bName() As String
Dim bP() As Double       ' start point (3), rotation rows (9), w, h, L
Dim bV() As Double, bBox() As Double, bRGB() As Double

Dim boxSwap As Boolean, boxBase As Boolean
Dim rowReading As Long    ' 0 or 1: the transform reading that worked, kept for the next member

Dim buildLog As String
Dim phase As String
Dim exportPrefsTouched As Boolean
Dim oldStepAP As Long, oldStepAppear As Boolean
Dim limited As Boolean
Dim hideBr As Boolean                     ' tower_hide_braces.flag: the braces are left out (a diagnostic view)


Sub main()
    Dim why As String

    buildLog = ""
    phase = "starting up"
    On Error GoTo Failed

    Set swApp = Application.SldWorks
    If swApp Is Nothing Then Fail "SolidWorks is not running."

    phase = "reading the members"
    ReadMembers
    phase = "building the bodies"
    Build
    phase = "naming and verifying the bodies"
    NameAndVerify
    phase = "exporting"
    ExportFiles

    Restore
    WriteLog PART_NAME & " built, verified and exported"
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PART_NAME & " built, verified and exported." & vbLf & vbLf & buildLog, vbInformation, "Steel tower"
    End If
    Exit Sub

Failed:
    why = Err.Description
    Restore
    WriteLog PART_NAME & " ABORTED while " & phase & ": " & why
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PART_NAME & " ABORTED -- nothing was exported." & vbLf & vbLf & _
               "while " & phase & ":" & vbLf & why & vbLf & vbLf & buildLog, vbCritical, "Steel tower"
    End If
End Sub


Private Sub ReadMembers()
    Dim fn As Integer, ln As String, f As Variant, n As Long, k As Long, lim As Long

    lim = 0
    limited = False       ' module state outlives a run in the macro project
    hideBr = (Dir(OUT_ROOT & "tower_hide_braces.flag") <> "")
    rowReading = 0
    If Dir(OUT_ROOT & "tower_limit.txt") <> "" Then
        fn = FreeFile
        Open OUT_ROOT & "tower_limit.txt" For Input As #fn
        Line Input #fn, ln
        Close #fn
        lim = CLng(Val(ln))
        limited = (lim > 0)
    End If
    nB = CLng(N_MEMBERS)
    If limited Then nB = lim
    ReDim bName(nB - 1): ReDim bP(nB - 1, 14): ReDim bV(nB - 1): ReDim bBox(nB - 1, 5): ReDim bRGB(nB - 1, 2)

    fn = FreeFile
    Open IN_FILE For Input As #fn
    n = 0
    Do While Not EOF(fn)
        Line Input #fn, ln
        If Len(ln) > 0 Then
            If n >= nB Then
                If Not limited Then Fail "more member lines than N_MEMBERS (" & nB & ")."
                Exit Do
            End If
            f = Split(ln, "|")
            If UBound(f) <> 25 Then Fail "member line " & (n + 1) & " has " & (UBound(f) + 1) & " fields, not 26."
            bName(n) = f(0)
            For k = 0 To 14: bP(n, k) = Val(f(1 + k)): Next k
            bV(n) = Val(f(16))
            For k = 0 To 5: bBox(n, k) = Val(f(17 + k)): Next k
            For k = 0 To 2: bRGB(n, k) = Val(f(23 + k)): Next k
            ' (a brace is the orange of ROLE_RGB in tools/steel_tower.py)
            If Not (hideBr And Abs(bRGB(n, 0) - 0.85) < 0.01 And Abs(bRGB(n, 1) - 0.5) < 0.01 And Abs(bRGB(n, 2) - 0.15) < 0.01) Then n = n + 1
        End If
    Loop
    Close #fn
    If hideBr Then
        nB = n: limited = True
    ElseIf n <> nB Then
        Fail n & " member lines, expected " & nB & "."
    End If
    Note n & " members read" & IIf(hideBr, " (braces hidden)", IIf(limited, " (limited run)", ""))
End Sub


Private Sub Build()
    Dim i As Long, b As SldWorks.Body2, f As SldWorks.Feature

    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create a new part. Check the default part template."
    Set swPart = swModel
    Set md = swApp.GetModeler
    Set mu = swApp.GetMathUtility

    ProbeBox
    On Error Resume Next
    swModel.FeatureManager.EnableFeatureTree = False
    On Error GoTo 0
    For i = 0 To nB - 1
        Set b = MakeBody(i)
        If b Is Nothing Then Fail "could not make " & bName(i) & "."
        Set f = swPart.CreateFeatureFromBody3(b, False, 0)
        If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on " & bName(i) & "."
    Next i
    On Error Resume Next
    swModel.FeatureManager.EnableFeatureTree = True
    On Error GoTo 0
    Note "built " & nB & " bodies"
End Sub


' The envelope: a box w (x) by h (y) by L (z), its base at the origin's
' z = 0 and centred in x, y; then turned (rows of R = the member's local
' axes in the world) and moved to the start point.
Private Function MakeBody(ByVal i As Long) As SldWorks.Body2
    Dim b As SldWorks.Body2, t As SldWorks.Body2, k As Long, o As Long
    Set b = BoxBody(-0.5 * bP(i, 12), 0.5 * bP(i, 12), -0.5 * bP(i, 13), 0.5 * bP(i, 13), 0#, bP(i, 14))
    For k = 0 To 1
        o = (rowReading + k) Mod 2
        Set t = b.Copy
        t.ApplyTransform PlaceT(i, o = 1)
        If BoxIs(t, i) Then
            rowReading = o
            Set MakeBody = t
            Exit Function
        End If
    Next k
    Fail bName(i) & ": neither reading of the transform put it at " & WantText(i) & " (last " & BoxText(t) & ")."
End Function


' rotation (3 x 3, the local axes as rows) and the start point as one transform
Private Function PlaceT(ByVal i As Long, ByVal transposed As Boolean) As SldWorks.MathTransform
    Dim t(15) As Double, r As Long, c As Long
    For r = 0 To 2
        For c = 0 To 2
            If transposed Then
                t(3 * r + c) = bP(i, 3 + 3 * r + c)
            Else
                t(3 * r + c) = bP(i, 3 + 3 * c + r)
            End If
        Next c
    Next r
    t(9) = bP(i, 0): t(10) = bP(i, 1): t(11) = bP(i, 2)
    t(12) = 1#
    Set PlaceT = mu.CreateTransform(t)
End Function


Private Function BoxBody(ByVal x0 As Double, ByVal x1 As Double, ByVal y0 As Double, ByVal y1 As Double, _
                         ByVal z0 As Double, ByVal z1 As Double) As SldWorks.Body2
    Dim d(8) As Double
    d(0) = 0.5 * (x0 + x1): d(1) = 0.5 * (y0 + y1)
    d(2) = IIf(boxBase, z0, 0.5 * (z0 + z1))
    d(3) = 0#: d(4) = 0#: d(5) = 1#
    If boxSwap Then
        d(6) = y1 - y0: d(7) = x1 - x0
    Else
        d(6) = x1 - x0: d(7) = y1 - y0
    End If
    d(8) = z1 - z0
    Set BoxBody = md.CreateBodyFromBox3(d)
    If BoxBody Is Nothing Then Fail "CreateBodyFromBox3 failed."
End Function


Private Sub ProbeBox()
    Dim d(8) As Double, b As SldWorks.Body2, x As Variant
    Dim dx As Double, dy As Double, dz As Double
    d(0) = 10#: d(1) = 20#: d(2) = 30#: d(3) = 0#: d(4) = 0#: d(5) = 1#
    d(6) = 1#: d(7) = 2#: d(8) = 3#
    Set b = md.CreateBodyFromBox3(d)
    If b Is Nothing Then Fail "CreateBodyFromBox3 failed on the probe box."
    x = ExactBox(b)
    dx = x(3) - x(0): dy = x(4) - x(1): dz = x(5) - x(2)
    If Near(dx, 1#) And Near(dy, 2#) Then
        boxSwap = False
    ElseIf Near(dx, 2#) And Near(dy, 1#) Then
        boxSwap = True
    Else
        Fail "the probe box is " & Fmt(dx) & " x " & Fmt(dy) & " x " & Fmt(dz) & ", not 1 x 2 x 3 in any order."
    End If
    If Not Near(dz, 3#) Then Fail "the probe box's height came out " & Fmt(dz) & ", not 3."
    If Near(x(2), 30#) Then
        boxBase = True
    ElseIf Near(x(2), 28.5) Then
        boxBase = False
    Else
        Fail "the probe box runs z " & Fmt(x(2)) & " .. " & Fmt(x(5)) & " from a point at z 30."
    End If
    If Not Near(0.5 * (x(0) + x(3)), 10#) Or Not Near(0.5 * (x(1) + x(4)), 20#) Then _
        Fail "the probe box is not centred on its point in x, y: " & BoxText(b) & "."
    Note "CreateBodyFromBox3: width along " & IIf(boxSwap, "y", "x") & ", point at the " & IIf(boxBase, "base", "middle")
End Sub


' Bodies are in creation order; name each, check volume and extent.
Private Sub NameAndVerify()
    Dim bodies As Variant, body As SldWorks.Body2, mp As Variant
    Dim i As Long, vSum As Double
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "the part has no solid body."
    If UBound(bodies) + 1 <> nB Then Fail "the part has " & (UBound(bodies) + 1) & " bodies, not " & nB & " (a body merged?)."
    For i = 0 To nB - 1
        Set body = bodies(i)
        If Not BoxIs(body, i) Then Fail "body " & (i + 1) & " (" & bName(i) & ") sits at " & BoxText(body) & ", expected " & WantText(i) & " (creation order?)."
        mp = body.GetMassProperties(1#)
        If Abs(mp(3) - bV(i)) > VOL_TOL * bV(i) Then _
            Fail bName(i) & " is " & Fmt(mp(3)) & " m3, expected " & Fmt(bV(i)) & " m3."
        body.Name = bName(i)
        If body.Name <> bName(i) Then Fail "a body did not take the name " & bName(i) & "."
        PaintBody body, bRGB(i, 0), bRGB(i, 1), bRGB(i, 2)
        vSum = vSum + mp(3)
    Next i
    If Not limited Then
        If Abs(vSum - V_TOTAL) > 0.001 * V_TOTAL Then Fail "envelope volume " & Fmt(vSum) & " m3, the member list's is " & Fmt(V_TOTAL) & " m3."
    End If
    Note nB & " bodies, each its volume and extent; " & Fmt(vSum) & " m3 of envelopes"
End Sub


Private Function BoxIs(b As SldWorks.Body2, ByVal i As Long) As Boolean
    Dim x As Variant, k As Long
    x = ExactBox(b)
    For k = 0 To 5
        If Abs(x(k) - bBox(i, k)) > BOX_TOL Then Exit Function
    Next k
    BoxIs = True
End Function


Private Function ExactBox(b As SldWorks.Body2) As Variant
    Dim out(5) As Double, d(2) As Double, a As Long, sd As Long
    Dim px As Double, py As Double, pz As Double
    For a = 0 To 2
        For sd = -1 To 1 Step 2
            d(0) = 0#: d(1) = 0#: d(2) = 0#: d(a) = sd
            If Not b.GetExtremePoint(d(0), d(1), d(2), px, py, pz) Then Fail "GetExtremePoint failed."
            If sd < 0 Then out(a) = Choose(a + 1, px, py, pz) Else out(a + 3) = Choose(a + 1, px, py, pz)
        Next sd
    Next a
    ExactBox = out
End Function


Private Function BoxText(b As SldWorks.Body2) As String
    Dim x As Variant
    x = ExactBox(b)
    BoxText = "x " & Fmt(x(0)) & " .. " & Fmt(x(3)) & ", y " & Fmt(x(1)) & " .. " & Fmt(x(4)) & _
              ", z " & Fmt(x(2)) & " .. " & Fmt(x(5))
End Function


Private Function WantText(ByVal i As Long) As String
    WantText = "x " & Fmt(bBox(i, 0)) & " .. " & Fmt(bBox(i, 3)) & ", y " & Fmt(bBox(i, 1)) & " .. " & _
               Fmt(bBox(i, 4)) & ", z " & Fmt(bBox(i, 2)) & " .. " & Fmt(bBox(i, 5))
End Function


Private Function Near(ByVal a As Double, ByVal b As Double) As Boolean
    Near = (Abs(a - b) < 0.001)
End Function


Private Sub ExportFiles()
    Dim outDir As String
    outDir = OUT_ROOT & LINE_KEY & "\"
    If Dir(OUT_ROOT, vbDirectory) = "" Then MkDir OUT_ROOT
    If Dir(outDir, vbDirectory) = "" Then MkDir outDir

    oldStepAP = swApp.GetUserPreferenceIntegerValue(swStepAP)
    oldStepAppear = swApp.GetUserPreferenceToggle(swStepExportAppearances)
    exportPrefsTouched = True
    swApp.SetUserPreferenceIntegerValue swStepAP, 214
    swApp.SetUserPreferenceToggle swStepExportAppearances, True

    swModel.ForceRebuild3 False
    swModel.ViewZoomtofit2
    SaveOne outDir & PART_NAME & ".SLDPRT"
    SaveOne outDir & PART_NAME & ".step"
End Sub


Private Sub SaveOne(ByVal path As String)
    Dim errs As Long, warns As Long
    swModel.Extension.SaveAs path, swSaveAsCurrentVersion, swSaveAsOptions_Silent, Nothing, errs, warns
    If errs <> 0 Then Fail "could not write " & path & " (error " & errs & ", warning " & warns & ")."
    If Dir(path) = "" Then Fail "SolidWorks reported no error but " & path & " is not on disk."
    Note "wrote " & path
End Sub


Private Sub PaintBody(body As SldWorks.Body2, ByVal r As Double, ByVal g As Double, ByVal b As Double)
    Dim faces As Variant, face As SldWorks.Face2
    Dim m(8) As Double, k As Long
    m(0) = r: m(1) = g: m(2) = b
    m(3) = 1#: m(4) = 1#: m(5) = 0.3: m(6) = 0.3: m(7) = 0#: m(8) = 0#
    faces = body.GetFaces
    If IsEmpty(faces) Then Fail "a body has no faces to paint."
    For k = 0 To UBound(faces)
        Set face = faces(k)
        face.MaterialPropertyValues = m
    Next k
End Sub


Private Sub Restore()
    On Error Resume Next
    If exportPrefsTouched Then
        swApp.SetUserPreferenceIntegerValue swStepAP, oldStepAP
        swApp.SetUserPreferenceToggle swStepExportAppearances, oldStepAppear
        exportPrefsTouched = False
    End If
End Sub


Private Sub Fail(ByVal msg As String)
    Err.Raise vbObjectError + 1, "steel_tower", msg
End Sub


Private Sub WriteLog(ByVal outcome As String)
    Dim fn As Integer
    On Error Resume Next
    If Dir(OUT_ROOT, vbDirectory) = "" Then MkDir OUT_ROOT
    If Dir(OUT_ROOT & LINE_KEY, vbDirectory) = "" Then MkDir OUT_ROOT & LINE_KEY
    fn = FreeFile
    Open OUT_ROOT & LINE_KEY & "\" & PART_NAME & "_build.log" For Output As #fn
    Print #fn, outcome & vbLf & buildLog;
    Close #fn
End Sub


Private Sub Note(ByVal msg As String)
    buildLog = buildLog & msg & vbLf
End Sub


Private Function Fmt(ByVal v As Double) As String
    Fmt = Format(v, "0.######")
End Function


'==================================================================
' viewnames: the named views of the saved part (localised), to the log
'==================================================================
Sub viewnames()
    Dim doc As SldWorks.ModelDoc2, errs As Long, warns As Long, names As Variant, i As Long
    On Error GoTo Failed
    buildLog = ""
    Set swApp = Application.SldWorks
    Set doc = swApp.OpenDoc6(OUT_ROOT & LINE_KEY & "\" & PART_NAME & ".SLDPRT", swDocPART, swOpenDocOptions_Silent, "", errs, warns)
    If doc Is Nothing Then Fail "could not open the part (" & errs & ")."
    names = doc.GetModelViewNames
    For i = 0 To UBound(names): Note i & ": " & names(i): Next i
    swApp.CloseDoc doc.GetTitle
    WriteLog "views"
    Exit Sub
Failed:
    WriteLog "views ABORTED: " & Err.Description
End Sub


'==================================================================
' drawings: the tower's general arrangement sheet (A1, first angle,
' ISO 5455 1:200): elevation from the front (plant -y), elevation from
' the side, plan, isometric 1:500, from the saved part
'   -> geometry\drawings\steel_tower\steel_tower.dxf / .pdf, SLDDRW.
' A general-arrangement sheet only: no member dimensions (the members are
' envelopes), the frame and title block of drawings.bas are not drawn.
' Named views by their order in the part (localised names): 1 front,
' 3 left, 5 top, 7 isometric.
'==================================================================

Sub sheet()
    Dim doc As SldWorks.ModelDoc2, drw As SldWorks.DrawingDoc, names As Variant
    Dim errs As Long, warns As Long, tpl As String, partPath As String
    Dim sh As SldWorks.Sheet, v As SldWorks.View, ok As Boolean, nt As SldWorks.Note
    Dim outDir As String, path As Variant

    buildLog = ""
    phase = "opening the part"
    On Error GoTo Failed
    WriteLog "sheet: started"
    Set swApp = Application.SldWorks
    partPath = OUT_ROOT & LINE_KEY & "\" & PART_NAME & ".SLDPRT"
    Set doc = swApp.OpenDoc6(partPath, swDocPART, swOpenDocOptions_Silent, "", errs, warns)
    If doc Is Nothing Then Fail "could not open " & partPath & " (" & errs & "): run steel_tower_solid.main first."
    names = doc.GetModelViewNames
    If UBound(names) < 7 Then Fail "the part lists " & (UBound(names) + 1) & " named views, not 8 or more."

    phase = "creating the sheet"
    tpl = swApp.GetUserPreferenceStringValue(swDefaultTemplateDrawing)
    If tpl = "" Then Fail "no default drawing template is set."
    Set drw = swApp.NewDocument(tpl, swDwgPaperA1size, SHEET_W, SHEET_H)
    If drw Is Nothing Then Fail "could not create a drawing from " & tpl & "."
    Set sh = drw.GetCurrentSheet
    ok = drw.SetupSheet5(sh.GetName, swDwgPaperA1size, swDwgTemplateNone, 1#, 200#, True, "", SHEET_W, SHEET_H, "Default", True)
    If Not ok Then sh.SetProperties2 swDwgPaperA1size, swDwgTemplateNone, 1#, 200#, True, SHEET_W, SHEET_H, True

    phase = "placing the views"
    PlaceView drw, partPath, names(1), 0.17, 0.3, 1# / 200#
    PlaceView drw, partPath, names(3), 0.47, 0.3, 1# / 200#
    PlaceView drw, partPath, names(5), 0.67, 0.43, 1# / 200#
    PlaceView drw, partPath, names(7), 0.69, 0.16, 1# / 500#
    On Error Resume Next
    Set nt = drw.InsertNote("PREHEATER STEEL TOWER, general arrangement. " & N_MEMBERS & " members (envelopes), S355. Scale 1:200, isometric 1:500. Front = plant -y side.")
    If Not nt Is Nothing Then nt.SetTextPoint 0.04, 0.03, 0#
    On Error GoTo Failed

    phase = "saving"
    outDir = DRAW_ROOT & "steel_tower\"
    If Dir(DRAW_ROOT, vbDirectory) = "" Then MkDir DRAW_ROOT
    If Dir(outDir, vbDirectory) = "" Then MkDir outDir
    drw.ForceRebuild3 False
    For Each path In Array(OUT_ROOT & LINE_KEY & "\drawings_steel_tower.SLDDRW", outDir & "steel_tower.pdf", outDir & "steel_tower.dxf")
        If Dir(CStr(path)) <> "" Then Kill CStr(path)
        drw.Extension.SaveAs CStr(path), swSaveAsCurrentVersion, swSaveAsOptions_Silent, Nothing, errs, warns
        If Dir(CStr(path)) = "" Then Fail "could not write " & path & " (error " & errs & ")."
        Note "wrote " & path
    Next path
    swApp.CloseDoc drw.GetTitle
    swApp.CloseDoc doc.GetTitle
    WriteLog "steel_tower drawing built and saved"
    Exit Sub

Failed:
    WriteLog "steel_tower drawing ABORTED while " & phase & ": " & Err.Description
End Sub


Private Sub PlaceView(drw As SldWorks.DrawingDoc, ByVal partPath As String, ByVal viewName As String, _
                      ByVal x As Double, ByVal y As Double, ByVal sc As Double)
    Dim v As SldWorks.View
    Set v = drw.CreateDrawViewFromModelView3(partPath, viewName, x, y, 0#)
    If v Is Nothing Then Fail "view " & viewName & " could not be placed."
    v.ScaleDecimal = sc
    Note "view " & viewName & " at 1:" & Format(1# / sc, "0")
End Sub
