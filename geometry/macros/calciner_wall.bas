Attribute VB_Name = "calciner_wall"
'==================================================================
' Calciner WALL as the twin models it  ->  SLDPRT + STEP (AP214)
'
' NOT a CFD input (the gas volume is calciner.bas). This part is the wall
' stack of physics/shell.py (DEFAULT_WALL_STACKS calciner, its thicknesses
' plant_geometry.calciner()["lining"]; user, 30 Nov 2026), one stack over
' the whole vessel (throat, cone, lower cylinder, constriction ring, upper
' cylinder, roof cone), from the throat's foot (z = 0) to the neck's base
' (CAL_Z_TOP), where the gooseneck starts (its wall not modelled):
'
'   castable     the flow profile offset 0 .. CAL_CASTABLE_T (alkali-resistant LCC)
'   board        .. + CAL_BOARD_T (calcium-silicate board; its cold face D_shell / 2)
'   steel_shell  .. + CAL_SHELL_T (steel casing)
'
' Each layer is the region between the fluid profile (calciner.bas's
' revolve) offset outward along its normal by the layer's inner and outer
' radius, mitred at the corners: its closed (r, z) section is generated
' (SEC_*, plant_geometry.calciner_wall()) and revolved about z here, NOT
' merged. The inlets' holes (tertiary air, meal boxes, fuel pipes) are then
' cut with a copy of the calciner's own fluid solid (calciner.SLDPRT, read
' only), so they sit exactly where the CFD's inlets cross the wall. Each
' layer's volume is checked before the cut against the generated V_*; the
' cut's share is logged and bounded.
'
' Not modelled: anchors, expansion joints, the inlets' and the gooseneck's
' own linings, buildup on the hot face, manholes and burner ports.
'
' SI ONLY. The SolidWorks API is always metres and radians.
'
' To run: build calciner.bas first, then python3 tools/sw_run.py
' calciner_wall_solid.main from WSL, or import this .bas in SolidWorks'
' VBA editor and run `main`. Outputs geometry\output\2500\
' calciner_wall.SLDPRT, .step and calciner_wall_build.log.
'==================================================================

Option Explicit

Const PART_NAME As String = "calciner_wall"
Const LINE_KEY As String = "2500"
Const SRC_NAME As String = "calciner"

' BEGIN GENERATED (tools/gen_geometry.py) -- do not edit by hand.
' From geometry/plant_geometry.yaml through geometry/plant_geometry.py;
' change the source and run: python3 tools/gen_geometry.py
Const CAL_D                        As Double  = 6.7404       ' the flow bore: the castable's hot face (calciner.bas D_VESSEL) [derived_from_reference, calciner/calciner.md]
Const CAL_D_SHELL                  As Double  = 7.2          ' the refractory's cold face (Svensen et al. 2024) [published, calciner/calciner.md]
Const CAL_CASTABLE_T               As Double  = 0.15         ' alkali-resistant LCC, hot face [model, calciner/calciner.md]
Const CAL_BOARD_T                  As Double  = 0.0798       ' calcium-silicate board: (D_shell - D) / 2 - castable [derived]
Const CAL_SHELL_T                  As Double  = 0.01         ' steel casing [literature, calciner/calciner.md]
Const CAL_Z_TOP                    As Double  = 37.532513    ' the wall's top: the neck's base (the gooseneck above, its wall not modelled) [m] [derived]
Const V_CASTABLE                   As Double  = 115.685862   ' castable, before the inlets' holes [m3] [derived]
Const R_CASTABLE                   As Double  = 3.5202       ' castable's outer radius, max [m] [derived]
Const SEC_CASTABLE                 As String  = "1.71503859,0,1.71503859,3.09682298,3.5202,6.968004117,3.5202,20.271404511,3.076802034,20.714802477,3.5202,21.158200443,3.5202,36.520100162,2.670684828,37.532512921,2.474873734,37.532512921,3.3702,36.465504627,3.3702,21.220332477,2.86467,20.714802477,3.3702,20.209272477,3.3702,7.001258316,1.56503859,3.13007718,1.56503859,0" ' castable's closed (r, z) section, outer up then inner down
Const V_BOARD                      As Double  = 63.755359    ' board, before the inlets' holes [m3] [derived]
Const R_BOARD                      As Double  = 3.6          ' board's outer radius, max [m] [derived]
Const SEC_BOARD                    As String  = "1.79483859,0,1.79483859,3.079131746,3.6,6.950312883,3.6,20.304458754,3.189656277,20.714802477,3.6,21.1251462,3.6,36.549144987,2.774856329,37.532512921,2.670684828,37.532512921,3.5202,36.520100162,3.5202,21.158200443,3.076802034,20.714802477,3.5202,20.271404511,3.5202,6.968004117,1.71503859,3.09682298,1.71503859,0" ' board's closed (r, z) section, outer up then inner down
Const V_STEEL_SHELL                As Double  = 8.097292     ' steel_shell, before the inlets' holes [m3] [derived]
Const R_STEEL_SHELL                As Double  = 3.61         ' steel_shell's outer radius, max [m] [derived]
Const SEC_STEEL_SHELL              As String  = "1.80483859,0,1.80483859,3.076914799,3.61,6.948095936,3.61,20.308600889,3.203798412,20.714802477,3.61,21.121004065,3.61,36.55278469,2.787910402,37.532512921,2.774856329,37.532512921,3.6,36.549144987,3.6,21.1251462,3.189656277,20.714802477,3.6,20.304458754,3.6,6.950312883,1.79483859,3.079131746,1.79483859,0" ' steel_shell's closed (r, z) section, outer up then inner down
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"

Const VOL_TOL  As Double = 0.001   ' relative, on each layer's volume before the cut
Const BOX_TOL  As Double = 0.001   ' absolute [m]
Const DIR_TOL  As Double = 0.000001
Const PLANE_TOL As Double = 0.000001
Const CUT_MAX  As Double = 0.05    ' the inlets' holes: at most this share of a layer
Const PI As Double = 3.14159265358979
Const N_BODIES As Long = 3

Dim swApp   As SldWorks.SldWorks
Dim swModel As SldWorks.ModelDoc2
Dim swPart  As SldWorks.PartDoc
Dim swFeat  As SldWorks.FeatureManager
Dim swSkMgr As SldWorks.SketchManager

Dim oldVerify As Boolean, oldInputDim As Boolean, prefsTouched As Boolean
Dim uSign As Double, vSign As Double
Dim uSignX As Double, vSignX As Double      ' the x = 0 plane, for the revolve profiles
Dim wRef As Double
Dim wRefSet As Boolean

Dim exportPrefsTouched As Boolean
Dim oldStepAP As Long, oldStepAppear As Boolean

' the layers
Dim bName(N_BODIES - 1) As String
Dim bSec(N_BODIES - 1) As Variant           ' the closed (r, z) section, r z r z ...
Dim bRmax(N_BODIES - 1) As Double
Dim bV(N_BODIES - 1) As Double
Dim bRGB(N_BODIES - 1, 2) As Double

Dim srcBody As SldWorks.Body2               ' the calciner's fluid solid (a temporary copy)

Dim buildLog As String
Dim phase As String


'==================================================================
' main
'==================================================================
Sub main()

    Dim why As String

    buildLog = ""
    phase = "starting up"
    On Error GoTo Failed

    Set swApp = Application.SldWorks
    If swApp Is Nothing Then Fail "SolidWorks is not running."

    phase = "reading the layers"
    Layers
    phase = "reading the calciner's fluid solid"
    ReadSource
    phase = "building the layers"
    Build
    phase = "checking the layers before the holes"
    CheckAll False
    phase = "cutting the inlets' holes"
    CutInlets
    phase = "verifying the bodies"
    CheckAll True
    phase = "exporting"
    ExportFiles

    Restore
    WriteLog PART_NAME & " built, verified and exported"
    ' no message box when OUT_ROOT\quiet.flag exists (tools/sw_run.py)
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PART_NAME & " built, verified and exported." & vbLf & vbLf & buildLog, vbInformation, "Calciner wall"
    End If
    Exit Sub

Failed:
    why = Err.Description
    Restore
    WriteLog PART_NAME & " ABORTED while " & phase & ": " & why
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PART_NAME & " ABORTED -- nothing was exported." & vbLf & vbLf & _
               "while " & phase & ":" & vbLf & why & vbLf & vbLf & buildLog, vbCritical, "Calciner wall"
    End If
End Sub


'==================================================================
' Layers: the generated sections
'==================================================================
Private Sub Layers()
    SetBody 0, "castable", SEC_CASTABLE, R_CASTABLE, V_CASTABLE, 0.78, 0.62, 0.45
    SetBody 1, "board", SEC_BOARD, R_BOARD, V_BOARD, 0.93, 0.9, 0.8
    SetBody 2, "steel_shell", SEC_STEEL_SHELL, R_STEEL_SHELL, V_STEEL_SHELL, 0.32, 0.34, 0.38
    If Abs(0.5 * CAL_D + CAL_CASTABLE_T + CAL_BOARD_T - 0.5 * CAL_D_SHELL) > 0.000001 Then _
        Fail "castable + board do not reach D_shell / 2."
    Note "flow bore D " & Fmt(CAL_D) & " m = castable hot face; castable " & Fmt(CAL_CASTABLE_T) & " m, board " & _
         Fmt(CAL_BOARD_T) & " m (cold face D_shell " & Fmt(CAL_D_SHELL) & " m), steel " & Fmt(CAL_SHELL_T) & _
         " m; z 0 .. " & Fmt(CAL_Z_TOP) & " m"
End Sub


Private Sub SetBody(ByVal i As Long, ByVal nm As String, ByVal sec As String, ByVal rMax As Double, _
                    ByVal vWant As Double, ByVal cr As Double, ByVal cg As Double, ByVal cb As Double)
    Dim f As Variant, p() As Double, k As Long, n As Long, vGeo As Double
    Dim ra As Double, za As Double, rb As Double, zb As Double

    f = Split(sec, ",")
    If (UBound(f) + 1) Mod 2 <> 0 Or UBound(f) < 7 Then Fail "layer " & nm & ": the section has " & (UBound(f) + 1) & " numbers."
    ReDim p(UBound(f))
    For k = 0 To UBound(f): p(k) = Val(f(k)): Next k
    n = (UBound(f) + 1) \ 2

    ' the generated volume and the one from the section (Pappus: 2 pi x
    ' the section's first moment about the axis) are the same number by two routes
    vGeo = 0#
    For k = 0 To n - 1
        ra = p(2 * k): za = p(2 * k + 1)
        rb = p(2 * ((k + 1) Mod n)): zb = p(2 * ((k + 1) Mod n) + 1)
        vGeo = vGeo - PI * (zb - za) * (ra * ra + ra * rb + rb * rb) / 3#
    Next k
    vGeo = Abs(vGeo)
    If Abs(vGeo - vWant) > VOL_TOL * vWant Then _
        Fail "layer " & nm & ": the section gives " & Fmt(vGeo) & " m3, the generated block says " & Fmt(vWant) & " m3."

    bName(i) = nm
    bSec(i) = p
    bRmax(i) = rMax
    bV(i) = vWant
    bRGB(i, 0) = cr: bRGB(i, 1) = cg: bRGB(i, 2) = cb
    Note "layer " & nm & ": " & n & "-point section, r max " & Fmt(rMax) & " m, " & Fmt(vWant) & " m3 before the holes"
End Sub


'==================================================================
' The source: calciner.SLDPRT, read-only; its one body copied
'==================================================================
Private Sub ReadSource()
    Dim errs As Long, warns As Long, path As String
    Dim doc As SldWorks.ModelDoc2, pd As SldWorks.PartDoc
    Dim bodies As Variant, bx As Variant

    path = OUT_ROOT & LINE_KEY & "\" & SRC_NAME & ".SLDPRT"
    If Dir(path) = "" Then Fail path & " does not exist: build it with calciner.bas first."
    Set doc = swApp.OpenDoc6(path, swDocPART, swOpenDocOptions_Silent Or swOpenDocOptions_ReadOnly, "", errs, warns)
    If doc Is Nothing Then Fail "could not open " & path & " (error " & errs & ")."
    Set pd = doc
    bodies = pd.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail SRC_NAME & " has no solid body."
    If UBound(bodies) <> 0 Then Fail SRC_NAME & " has " & (UBound(bodies) + 1) & " bodies, not one."
    Set srcBody = bodies(0).Copy
    swApp.CloseDoc doc.GetTitle
    If srcBody Is Nothing Then Fail "could not copy " & SRC_NAME & "'s body."
    bx = ExactBox(srcBody)
    ' the same frame: the throat's foot at z = 0, the axis z
    If Abs(bx(2)) > BOX_TOL Then Fail SRC_NAME & "'s z min is " & Fmt(bx(2)) & " m, not 0 (the throat's foot)."
    Note "source: " & path & " (read-only, " & FileLen(path) & " bytes, " & Format(FileDateTime(path), "yyyy-mm-dd hh:nn:ss") & _
         "), box x " & Fmt(bx(0)) & " .. " & Fmt(bx(3)) & ", y " & Fmt(bx(1)) & " .. " & Fmt(bx(4)) & ", z " & Fmt(bx(2)) & " .. " & Fmt(bx(5))
End Sub


'==================================================================
' Build: each layer's section revolved about z, NOT merged, named and
' coloured
'==================================================================
Private Sub Build()
    Dim planeX0 As SldWorks.Feature
    Dim f As SldWorks.Feature
    Dim i As Long

    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create a new part. Check the default part template."
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager
    Note "build: new part"

    oldVerify = swApp.GetUserPreferenceToggle(swPerformanceVerifyOnRebuild)
    oldInputDim = swApp.GetUserPreferenceToggle(swInputDimValOnCreate)
    swApp.SetUserPreferenceToggle swPerformanceVerifyOnRebuild, True
    swApp.SetUserPreferenceToggle swInputDimValOnCreate, False
    prefsTouched = True

    swSkMgr.AddToDB = True
    swSkMgr.DisplayWhenAdded = False

    Set planeX0 = FindPlaneWithNormal(1#, 0#, 0#)
    If planeX0 Is Nothing Then Fail "could not find the default plane whose normal is X."
    Note "build: plane x = 0 found"
    CalibrateSketchAxes planeX0, 0#, 0#, 0#, uSignX, vSignX
    Note "build: sketch axes " & uSignX & ", " & vSignX

    For i = 0 To N_BODIES - 1
        Note "build: revolving " & bName(i)
        Set f = RevolveProfile(planeX0, bSec(i), False, False)
        If f Is Nothing Then Fail "FeatureRevolve2 failed on " & bName(i) & "."
        NameNewBody i
    Next i

    FineDisplay
End Sub


Private Sub FineDisplay()
    Dim ext As SldWorks.ModelDocExtension
    Set ext = swModel.Extension
    ext.SetUserPreferenceInteger swImageQualityShaded, swDetailingNoOptionSpecified, swShadedImageQualityCustom
    ext.SetUserPreferenceDouble swImageQualityShadedDeviation, swDetailingNoOptionSpecified, 0.0001
    ext.SetUserPreferenceToggle swImageQualitySaveTesselationWithPartDoc, swDetailingNoOptionSpecified, True
    swModel.GraphicsRedraw2
End Sub


Private Sub NameNewBody(ByVal i As Long)
    Dim bodies As Variant, body As SldWorks.Body2
    Dim k As Long, j As Long, n As Long, taken As Boolean
    Dim found As SldWorks.Body2

    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "no body after revolving " & bName(i) & "."
    If UBound(bodies) + 1 <> i + 1 Then _
        Fail "after " & bName(i) & " the part has " & (UBound(bodies) + 1) & " bodies, expected " & (i + 1) & _
             " (a revolve merged into its neighbour)."

    n = 0
    For k = 0 To UBound(bodies)
        Set body = bodies(k)
        taken = False
        For j = 0 To i - 1
            If body.Name = bName(j) Then taken = True
        Next j
        If Not taken Then
            Set found = body
            n = n + 1
        End If
    Next k
    If n <> 1 Then Fail "found " & n & " unnamed bodies after revolving " & bName(i) & ", expected 1."

    found.Name = bName(i)
    If found.Name <> bName(i) Then Fail "the body did not take the name " & bName(i) & "."
    PaintBody found, bRGB(i, 0), bRGB(i, 1), bRGB(i, 2)
End Sub


Private Function BodyNamed(ByVal nm As String) As SldWorks.Body2
    Dim bodies As Variant, k As Long, hit As Long
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "the part has no solid body."
    For k = 0 To UBound(bodies)
        If bodies(k).Name = nm Then
            Set BodyNamed = bodies(k)
            hit = hit + 1
        End If
    Next k
    If hit <> 1 Then Fail "found " & hit & " bodies named " & nm & ", expected 1."
End Function


'==================================================================
' The inlets' holes: each layer's body copied (a temporary body) and cut
' by a copy of the fluid solid (Body2.Operations2); the layer must stay one
' body. The revolve part is then closed unsaved and the cut layers go into a
' new part as bodies of their own (CreateFeatureFromBody3), named and
' coloured (a Combine feature renames its result and the name does not hold)
'==================================================================
Private Sub CutInlets()
    Dim i As Long, e As Long, res As Variant, mp As Variant
    Dim cutBody(N_BODIES - 1) As SldWorks.Body2, b As SldWorks.Body2
    Dim vBefore As Double, vAfter As Double, f As SldWorks.Feature

    For i = 0 To N_BODIES - 1
        Set b = BodyNamed(bName(i)).Copy
        mp = b.GetMassProperties(1#)
        vBefore = mp(3)
        res = b.Operations2(SWBODYCUT, srcBody.Copy, e)
        If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail bName(i) & ": the inlets' cut failed (" & e & ")."
        If UBound(res) <> 0 Then Fail bName(i) & ": the inlets' cut gave " & (UBound(res) + 1) & " bodies, not one."
        Set cutBody(i) = res(0)
        mp = cutBody(i).GetMassProperties(1#)
        vAfter = mp(3)
        If Not (vAfter < vBefore) Then Fail bName(i) & ": the cut removed nothing (" & Fmt(vBefore) & " -> " & Fmt(vAfter) & " m3)."
        If vBefore - vAfter > CUT_MAX * vBefore Then _
            Fail bName(i) & ": the holes take " & Fmt(vBefore - vAfter) & " m3, over " & Fmt(100# * CUT_MAX) & " % of the layer."
        Note "holes in " & bName(i) & ": " & Fmt(vBefore - vAfter) & " m3 (" & Format(100# * (vBefore - vAfter) / vBefore, "0.00") & _
             " % of the layer), " & Fmt(vAfter) & " m3 left"
    Next i

    swApp.CloseDoc swModel.GetTitle
    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create the part for the cut layers."
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager
    For i = 0 To N_BODIES - 1
        Set f = swPart.CreateFeatureFromBody3(cutBody(i), False, 0)
        If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on the cut " & bName(i) & "."
        NameNewBody i
    Next i
    FineDisplay
End Sub


'==================================================================
' Checks: each layer closed, inside its box; before the holes also its
' generated volume
'==================================================================
Private Sub CheckAll(ByVal cut As Boolean)
    Dim bodies As Variant, i As Long, vSum As Double, mp As Variant
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "the part has no solid body."
    If UBound(bodies) + 1 <> N_BODIES Then Fail "the part has " & (UBound(bodies) + 1) & " bodies, not " & N_BODIES & "."
    For i = 0 To N_BODIES - 1
        CheckBody BodyNamed(bName(i)), i, cut
        mp = BodyNamed(bName(i)).GetMassProperties(1#)
        vSum = vSum + mp(3)
    Next i
    Note N_BODIES & " bodies, " & Fmt(vSum) & " m3 of wall in all" & IIf(cut, " (with the holes)", " (before the holes)")
End Sub


Private Sub CheckBody(body As SldWorks.Body2, ByVal i As Long, ByVal cut As Boolean)
    Dim edges As Variant, edge As SldWorks.Edge, adj As Variant
    Dim mp As Variant, vGot As Double, e As Long
    Dim b As Variant, want(5) As Double, a As Long, nm As Variant

    edges = body.GetEdges
    If IsEmpty(edges) Then Fail bName(i) & " has no edges."
    For e = 0 To UBound(edges)
        Set edge = edges(e)
        adj = edge.GetTwoAdjacentFaces2
        If IsEmpty(adj) Then Fail bName(i) & ": edge " & e & " reports no adjacent faces; the body is not closed."
        If adj(0) Is Nothing Or adj(1) Is Nothing Then Fail bName(i) & ": edge " & e & " has one adjacent face; open shell."
    Next e

    mp = body.GetMassProperties(1#)
    vGot = mp(3)
    If Not cut Then
        If Abs(vGot - bV(i)) > VOL_TOL * bV(i) Then _
            Fail bName(i) & " is " & Fmt(vGot) & " m3, expected " & Fmt(bV(i)) & " m3."
    End If

    ' the holes cut inward only: the box stays the revolve's
    nm = Array("x min", "y min", "z min", "x max", "y max", "z max")
    b = ExactBox(body)
    want(0) = -bRmax(i): want(1) = -bRmax(i): want(2) = 0#
    want(3) = bRmax(i): want(4) = bRmax(i): want(5) = CAL_Z_TOP
    For a = 0 To 5
        If Abs(b(a) - want(a)) > BOX_TOL Then _
            Fail bName(i) & "'s " & nm(a) & " is " & Fmt(b(a)) & " m but should be " & Fmt(want(a)) & " m."
    Next a

    Note "body " & bName(i) & ": r max " & Fmt(bRmax(i)) & " m, z 0 .. " & Fmt(CAL_Z_TOP) & " m, " & Fmt(vGot) & " m3" & _
         IIf(cut, "", " (expected " & Fmt(bV(i)) & ")") & ", closed, " & (UBound(edges) + 1) & " edges"
End Sub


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


'==================================================================
' Export: SLDPRT and STEP AP214 (the body colours); no STL, it is not
' a mesh input
'==================================================================
Private Sub ExportFiles()
    Dim outDir As String
    outDir = OUT_ROOT & LINE_KEY & "\"
    EnsureDir OUT_ROOT
    EnsureDir outDir

    oldStepAP = swApp.GetUserPreferenceIntegerValue(swStepAP)
    oldStepAppear = swApp.GetUserPreferenceToggle(swStepExportAppearances)
    exportPrefsTouched = True
    swApp.SetUserPreferenceIntegerValue swStepAP, 214
    swApp.SetUserPreferenceToggle swStepExportAppearances, True

    swModel.ForceRebuild3 False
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


Private Sub EnsureDir(ByVal path As String)
    If Dir(path, vbDirectory) = "" Then MkDir path
End Sub


' Every face of the body, through the property from a typed Double
' array, read back and checked (as kiln.bas paints its faces).
Private Sub PaintBody(body As SldWorks.Body2, ByVal r As Double, ByVal g As Double, ByVal b As Double)
    Dim faces As Variant, face As SldWorks.Face2
    Dim m(8) As Double, got As Variant, k As Long

    m(0) = r: m(1) = g: m(2) = b
    m(3) = 1#: m(4) = 1#: m(5) = 0.3: m(6) = 0.3: m(7) = 0#: m(8) = 0#
    faces = body.GetFaces
    If IsEmpty(faces) Then Fail "a body has no faces to paint."
    For k = 0 To UBound(faces)
        Set face = faces(k)
        face.MaterialPropertyValues = m
        got = face.MaterialPropertyValues
        If IsEmpty(got) Then Fail "a face reports no colour after one was set on it."
        If Abs(got(0) - r) > 0.01 Or Abs(got(1) - g) > 0.01 Or Abs(got(2) - b) > 0.01 Then _
            Fail "a face's colour did not hold."
    Next k
End Sub


'==================================================================
' Housekeeping
'==================================================================
Private Sub Restore()
    On Error Resume Next
    If Not swSkMgr Is Nothing Then
        swSkMgr.AddToDB = False
        swSkMgr.DisplayWhenAdded = True
    End If
    If prefsTouched Then
        swApp.SetUserPreferenceToggle swPerformanceVerifyOnRebuild, oldVerify
        swApp.SetUserPreferenceToggle swInputDimValOnCreate, oldInputDim
        prefsTouched = False
    End If
    If exportPrefsTouched Then
        swApp.SetUserPreferenceIntegerValue swStepAP, oldStepAP
        swApp.SetUserPreferenceToggle swStepExportAppearances, oldStepAppear
        exportPrefsTouched = False
    End If
End Sub


Private Sub Fail(ByVal msg As String)
    Err.Raise vbObjectError + 1, "calciner_wall", msg
End Sub


Private Function LogPath() As String
    LogPath = OUT_ROOT & LINE_KEY & "\calciner_wall_build.log"
End Function


Private Sub WriteLog(ByVal outcome As String)
    Dim fn As Integer
    On Error Resume Next
    If Dir(OUT_ROOT, vbDirectory) = "" Then MkDir OUT_ROOT
    If Dir(OUT_ROOT & LINE_KEY, vbDirectory) = "" Then MkDir OUT_ROOT & LINE_KEY
    fn = FreeFile
    Open LogPath() For Output As #fn
    Print #fn, outcome & vbLf & buildLog;
    Close #fn
End Sub


Private Sub Note(ByVal msg As String)
    buildLog = buildLog & msg & vbLf
    ' written as it goes: a crash that skips the handler still leaves how far the run got
    WriteLog PART_NAME & " IN PROGRESS (" & phase & ")"
End Sub


Private Function Fmt(ByVal v As Double) As String
    Fmt = Format(v, "0.######")
End Function


'==================================================================
' Sketch helpers, as in kiln.bas (calibrated at run time)
'==================================================================

' A closed profile in the x = 0 plane, given as r, z pairs, revolved
' 360 deg about the z axis. A profile clear of the axis gets one
' centreline on it. merge = False keeps the new body separate from
' the ones it touches.
Private Function RevolveProfile(planeX0 As SldWorks.Feature, pts As Variant, _
                                ByVal isCut As Boolean, ByVal merge As Boolean, _
                                Optional ByVal midAngle As Double = 0#) As SldWorks.Feature

    Dim n As Long, i As Long, j As Long
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim zLo As Double, zHi As Double
    Dim seg As SldWorks.SketchSegment
    Dim axisSeg As SldWorks.SketchSegment
    Dim sk As SldWorks.Sketch
    Dim skFeat As SldWorks.Feature
    Dim selData As SldWorks.SelectData

    uSign = uSignX: vSign = vSignX

    n = (UBound(pts) + 1) \ 2
    zLo = pts(1): zHi = pts(1)
    For i = 0 To n - 1
        If pts(2 * i + 1) < zLo Then zLo = pts(2 * i + 1)
        If pts(2 * i + 1) > zHi Then zHi = pts(2 * i + 1)
    Next i

    swModel.ClearSelection2 True
    planeX0.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open a sketch on the x = 0 plane."
    wRefSet = False

    For i = 0 To n - 1
        j = (i + 1) Mod n
        G2S sk, 0#, pts(2 * i), pts(2 * i + 1), u0, v0
        G2S sk, 0#, pts(2 * j), pts(2 * j + 1), u1, v1
        Set seg = swSkMgr.CreateLine(u0, v0, 0#, u1, v1, 0#)
        If seg Is Nothing Then Fail "CreateLine failed on the revolve profile."
        If pts(2 * i) = 0# And pts(2 * j) = 0# Then Set axisSeg = seg
    Next i

    If axisSeg Is Nothing Then
        G2S sk, 0#, 0#, zLo, u0, v0
        G2S sk, 0#, 0#, zHi, u1, v1
        Set axisSeg = swSkMgr.CreateCenterLine(u0, v0, 0#, u1, v1, 0#)
        If axisSeg Is Nothing Then Fail "CreateCenterLine failed on the revolve axis."
    End If

    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")

    swModel.ClearSelection2 True
    Set selData = swModel.SelectionManager.CreateSelectData
    selData.Mark = 16
    axisSeg.Select4 False, selData
    skFeat.Select2 True, 0

    ' midAngle > 0: a wedge of that angle, symmetric about the sketch plane
    If midAngle > 0# Then
        Set RevolveProfile = swFeat.FeatureRevolve2( _
            True, True, False, isCut, False, False, _
            swEndCondMidPlane, 0, midAngle, 0#, _
            False, False, 0.01, 0.01, _
            0, 0#, 0#, _
            merge, True, True)
    Else
        Set RevolveProfile = swFeat.FeatureRevolve2( _
            True, True, False, isCut, False, False, _
            0, 0, 2# * PI, 0#, _
            False, False, 0.01, 0.01, _
            0, 0#, 0#, _
            merge, True, True)
    End If

    swModel.ClearSelection2 True

End Function


'==================================================================
' Sketch plane mapping -- copied from kiln.bas (cyclone.bas has the
' reasons in full).
'==================================================================
Private Sub G2S(sk As SldWorks.Sketch, ByVal gx As Double, ByVal gy As Double, ByVal gz As Double, _
                ByRef u As Double, ByRef v As Double)

    Dim a As Variant, s As Double, w As Double

    a = sk.ModelToSketchTransform.ArrayData
    s = a(12)
    u = ((a(0) * gx + a(1) * gy + a(2) * gz) * s + a(9)) * uSign
    v = ((a(3) * gx + a(4) * gy + a(5) * gz) * s + a(10)) * vSign
    w = (a(6) * gx + a(7) * gy + a(8) * gz) * s + a(11)

    If Not wRefSet Then
        wRef = w
        wRefSet = True
    ElseIf Abs(w - wRef) > PLANE_TOL Then
        Fail "point (" & Fmt(gx) & ", " & Fmt(gy) & ", " & Fmt(gz) & ") lies " & _
             Fmt(w - wRef) & " m off the plane of the other points in its sketch."
    End If

End Sub


Private Sub CalibrateSketchAxes(pl As SldWorks.Feature, _
                                ByVal bx As Double, ByVal by As Double, ByVal bz As Double, _
                                ByRef us As Double, ByRef vs As Double)

    If Not TryCalibrateSketchAxes(pl, bx, by, bz, us, vs) Then
        Fail "sketch axis calibration failed on plane " & pl.Name & ": no combination of " & _
             "sketch axis signs put a test block where it was asked for."
    End If

End Sub


Private Function TryCalibrateSketchAxes(pl As SldWorks.Feature, _
                                        ByVal bx As Double, ByVal by As Double, ByVal bz As Double, _
                                        ByRef us As Double, ByRef vs As Double) As Boolean

    Dim mx As Double, my As Double, mz As Double
    Dim i1 As Long, i2 As Long
    Dim p0(2) As Double, p1(2) As Double
    Dim k As Long

    PlaneNormal pl, mx, my, mz
    If Abs(mx) > 0.9 Then
        i1 = 1: i2 = 2
    ElseIf Abs(my) > 0.9 Then
        i1 = 0: i2 = 2
    ElseIf Abs(mz) > 0.9 Then
        i1 = 0: i2 = 1
    Else
        Fail "sketch axis calibration: the plane normal (" & Fmt(mx) & ", " & Fmt(my) & _
             ", " & Fmt(mz) & ") is not a model axis."
    End If

    p0(0) = bx: p0(1) = by: p0(2) = bz
    p1(0) = bx: p1(1) = by: p1(2) = bz
    p0(i1) = p0(i1) + 1#: p1(i1) = p1(i1) + 2#
    p0(i2) = p0(i2) + 3#: p1(i2) = p1(i2) + 5#

    For k = 0 To 3
        us = 1#: If (k And 1) <> 0 Then us = -1#
        vs = 1#: If (k And 2) <> 0 Then vs = -1#
        If ProbeLandsWhereAsked(pl, p0, p1, i1, i2, us, vs) Then
            Note "sketch axes on plane " & pl.Name & ": u x " & Fmt(us) & ", v x " & Fmt(vs)
            TryCalibrateSketchAxes = True
            Exit Function
        End If
    Next k

    TryCalibrateSketchAxes = False

End Function


Private Function ProbeLandsWhereAsked(pl As SldWorks.Feature, p0() As Double, p1() As Double, _
                                      ByVal i1 As Long, ByVal i2 As Long, _
                                      ByVal us As Double, ByVal vs As Double) As Boolean

    Dim sk As SldWorks.Sketch
    Dim skFeat As SldWorks.Feature, f As SldWorks.Feature
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim bodies As Variant, box As Variant
    Dim i3 As Long
    Dim ok As Boolean

    uSign = us: vSign = vs

    bodies = swPart.GetBodies2(swSolidBody, True)
    If Not IsEmpty(bodies) Then
        Fail "sketch axis calibration was asked to run with " & (UBound(bodies) + 1) & _
             " body/bodies already in the part; it only works on an empty one."
    End If

    swModel.ClearSelection2 True
    pl.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open the sketch axis calibration sketch."
    wRefSet = False

    G2S sk, p0(0), p0(1), p0(2), u0, v0
    G2S sk, p1(0), p1(1), p1(2), u1, v1
    swSkMgr.CreateLine u0, v0, 0#, u1, v0, 0#
    swSkMgr.CreateLine u1, v0, 0#, u1, v1, 0#
    swSkMgr.CreateLine u1, v1, 0#, u0, v1, 0#
    swSkMgr.CreateLine u0, v1, 0#, u0, v0, 0#
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")

    swModel.ClearSelection2 True
    skFeat.Select2 False, 0
    Set f = swFeat.FeatureExtrusion3( _
        True, False, False, _
        swEndCondBlind, swEndCondBlind, 0.5, 0.01, _
        False, False, False, False, 0#, 0#, _
        False, False, False, False, _
        True, True, True, _
        swStartSketchPlane, 0#, False)
    swModel.ClearSelection2 True

    If f Is Nothing Then
        ok = False
    Else
        bodies = swPart.GetBodies2(swSolidBody, True)
        If IsEmpty(bodies) Then
            ok = False
        Else
            box = bodies(0).GetBodyBox
            i3 = 3 - i1 - i2
            ok = Near(box(i1), p0(i1)) And Near(box(i1 + 3), p1(i1)) And _
                 Near(box(i2), p0(i2)) And Near(box(i2 + 3), p1(i2)) And _
                 (Near(box(i3), p0(i3)) Or Near(box(i3 + 3), p0(i3)))
        End If
        swModel.ClearSelection2 True
        f.Select2 False, 0
        swModel.EditDelete
        swModel.ClearSelection2 True
    End If

    swModel.ClearSelection2 True
    skFeat.Select2 False, 0
    swModel.EditDelete
    swModel.ClearSelection2 True

    bodies = swPart.GetBodies2(swSolidBody, True)
    If Not IsEmpty(bodies) Then
        Fail "a sketch axis calibration probe could not be removed; " & _
             (UBound(bodies) + 1) & " body/bodies are still in the part."
    End If

    ProbeLandsWhereAsked = ok

End Function


Private Function Near(ByVal a As Double, ByVal b As Double) As Boolean
    Near = (Abs(a - b) < 0.001)
End Function


Private Sub PlaneNormal(pl As SldWorks.Feature, ByRef mx As Double, ByRef my As Double, ByRef mz As Double)

    Dim sk As SldWorks.Sketch
    Dim a As Variant

    swModel.ClearSelection2 True
    pl.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open a probe sketch on a reference plane."
    a = sk.ModelToSketchTransform.ArrayData
    mx = a(6): my = a(7): mz = a(8)
    swSkMgr.InsertSketch True
    swModel.ClearSelection2 True

End Sub


Private Function FindPlaneWithNormal(ByVal vx As Double, ByVal vy As Double, ByVal vz As Double) As SldWorks.Feature

    Dim f As SldWorks.Feature
    Dim mx As Double, my As Double, mz As Double

    Set f = swModel.FirstFeature
    Do While Not f Is Nothing
        If f.GetTypeName2 = "RefPlane" Then
            PlaneNormal f, mx, my, mz
            If Abs(Abs(mx * vx + my * vy + mz * vz) - 1#) < DIR_TOL Then
                Set FindPlaneWithNormal = f
                Exit Function
            End If
        End If
        Set f = f.GetNextFeature
    Loop

End Function


Private Function LastFeature(ByVal typeName As String) As SldWorks.Feature
    Dim f As SldWorks.Feature
    Set f = swModel.FeatureByPositionReverse(0)
    If f Is Nothing Then Fail "no feature was created where a " & typeName & " was expected."
    If f.GetTypeName2 <> typeName Then
        Fail "expected the last feature to be a " & typeName & ", found " & f.GetTypeName2 & "."
    End If
    Set LastFeature = f
End Function
