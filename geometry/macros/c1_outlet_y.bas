Attribute VB_Name = "c1_outlet_y_solid"
'==================================================================
' The C1 OUTLET Y in the plant (both strings)  ->  SLDPRT + STEP
'
' NOT a CFD input (user, 30 Nov 2026: the two C1 outlets of a string join
' in a Y, one string to the petcoke VRM, the other to the raw-material
' VRM). plant_assembly.tower places it (the plant frame, z up): per
' string two arms from the C1 outlet discs' centres to the joint, one
' neck, one bend (a true torus segment, as ta_duct) and the level run
' out of the tower to the mill's mouth. Bodies from
' geometry/plant_geometry.py c1_outlet_y_bodies() (the generated C1Y_
' strings; arms and neck overlap at the joint, each body keeps its own
' volume); the dimensions: plant_geometry.yaml c1_outlet_y.
'
' SI ONLY. To run: python3 tools/sw_run.py c1_outlet_y_solid.main from WSL.
' Outputs geometry\output\2500\c1_outlet_y.SLDPRT, .step and c1_outlet_y_build.log.
'==================================================================

Option Explicit

Const PART_NAME As String = "c1_outlet_y"
Const DROP_NAME As String = "c1_outlet_y_drop"
Const LINE_KEY As String = "2500"

' BEGIN GENERATED (tools/gen_geometry.py) -- do not edit by hand.
' From geometry/plant_geometry.yaml through geometry/plant_geometry.py;
' change the source and run: python3 tools/gen_geometry.py
Const N_BODIES                     As Double  = 14           ' bodies in the part [derived]
Const C1Y_1                        As String  = "c1y_1_ARM_a|sweep|8.532653659|-7.97860817|105.529721624|0|0|0|0|0|0.333789729|0|0|0.667579457|0|-0.005248327|1.001269157|0|-0.041196826|1.332967941|0|-0.111176608|1.659187491|0|-0.214260935|1.97650251|0|-0.349448218|2.28152724|0|-0.515306507|2.571020341|0|-0.709996072|2.841967312|0|-0.931598521|3.091383973|0|-1.167515899|3.327515899|0|-1.403540879|3.563540879|0|-1.63956586|3.79956586|0|-1.875590841|4.035590841|0|-2.111651842|4.271579579|0|-2.359990068|4.49438735|0|-2.629881974|4.690537274|0|-2.918573208|4.85779099|0|-3.222901388|4.994537228|0|-3.539684059|5.0992484|0|-3.865560685|5.170800359|0|-4.19706072|5.208535482|0|-4.53072466|5.214701295|0.000073324|-4.864514128|5.214657789|0.016069067|-5.197634758|5.205166986|0.061457219|-5.527073939|5.178236696|0.135749054|-5.849336186|5.134156896|0.238114433|-6.161022138|5.073420134|0.367557339|-6.458783072|4.996617382|0.52258" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_2                        As String  = "2665|-6.739536923|4.904635734|0.701688653|-7.000197707|4.798366233|0.902848975|-7.238114427|4.679011169|1.124010255|-7.450679669|4.547788874|1.36278931|-7.635687322|4.406113371|1.615728148|-7.793366187|4.256036402|1.871425915|-7.945080121|4.104322469|2.127123682|-8.096794054|3.952608536|2.382821449|-8.248507987|3.800894603|2.638519215|-8.40022192|3.649180669|2.894216982|-8.551935853|3.497466736|3.145469943|-8.707235345|3.342167244|3.37459028|-8.878728548|3.170674041|3.577500012|-9.066002764|2.983399825|3.753008587|-9.266672105|2.782730484|3.919903452|-9.471075735|2.578326855|4.086798316|-9.675479364|2.373923226|4.25369318|-9.879882993|2.169519597|1.08|57.486810033|7.452653659|-18.712306131|105.529721624|13.721654276|-6.89860817|111.824422918|0.85|0.35|0.1;c1y_1_ARM_b|sweep|17.04004002|-7.97860817|105.529721624|0|0|0|0|0|0.333789729|0|0|0.667579457|0|-0.005248327|1.001" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_3                        As String  = "269157|0|-0.041196826|1.332967941|0|-0.111176608|1.659187491|0|-0.214260935|1.97650251|0|-0.349448218|2.28152724|0|-0.515306507|2.571020341|0|-0.709996072|2.841967312|0|-0.931598521|3.091383973|0|-1.167515899|3.327515899|0|-1.403540879|3.563540879|0|-1.63956586|3.79956586|0|-1.875590841|4.035590841|0|-2.111651842|4.271579579|0|-2.359990068|4.49438735|0|-2.629881974|4.690537274|0|-2.918573208|4.85779099|0|-3.222901388|4.994537228|0|-3.539684059|5.0992484|0|-3.865560685|5.170800359|0|-4.19706072|5.208535482|0|-4.53072466|5.214701295|-0.000073324|-4.864514128|5.214657789|-0.016069067|-5.197634758|5.205166986|-0.061457219|-5.527073939|5.178236696|-0.135749054|-5.849336186|5.134156896|-0.238114433|-6.161022138|5.073420134|-0.367557339|-6.458783072|4.996617382|-0.522582665|-6.739536923|4.904635734|-0.701688653|-7.000197707|4.798366233|-0.902848975|-7.238114427|4.679011169|-" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_4                        As String  = "1.124010255|-7.450679669|4.547788874|-1.36278931|-7.635687322|4.406113371|-1.615728148|-7.793366187|4.256036402|-1.871425915|-7.945080121|4.104322469|-2.127123682|-8.096794054|3.952608536|-2.382821449|-8.248507987|3.800894603|-2.638519215|-8.40022192|3.649180669|-2.894216982|-8.551935853|3.497466736|-3.145469943|-8.707235345|3.342167244|-3.37459028|-8.878728548|3.170674041|-3.577500012|-9.066002764|2.983399825|-3.753008587|-9.266672105|2.782730484|-3.919903452|-9.471075735|2.578326855|-4.086798316|-9.675479364|2.373923226|-4.25369318|-9.879882993|2.169519597|1.08|57.486810033|11.851039404|-18.712306131|105.529721624|18.12004002|-6.89860817|111.824422918|0.85|0.35|0.1;c1y_1_BEND|tbend|12.78634684|-21.720285969|103.837446414|0|-0.707106781|-0.707106781|0|0.707106781|-0.707106781|4.582051942|0.785398163|1.527350647|-1.527350647|-1.527350647|0|2.422051942|1.527350647|4.32" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_5                        As String  = "|26.374076936|11.258996192|-24.589688558|100.597446414|14.313697487|-20.640285969|104.917446414|0.85|0.35|0.1;c1y_2_ARM_a|sweep|-8.532653659|-7.97860817|105.529721624|0|0|0|0|0|0.333789729|0|0|0.667579457|0|-0.005248327|1.001269157|0|-0.041196826|1.332967941|0|-0.111176608|1.659187491|0|-0.214260935|1.97650251|0|-0.349448218|2.28152724|0|-0.515306507|2.571020341|0|-0.709996072|2.841967312|0|-0.931598521|3.091383973|0|-1.167515899|3.327515899|0|-1.403540879|3.563540879|0|-1.63956586|3.79956586|0|-1.875590841|4.035590841|0|-2.111651842|4.271579579|0|-2.359990068|4.49438735|0|-2.629881974|4.690537274|0|-2.918573208|4.85779099|0|-3.222901388|4.994537228|0|-3.539684059|5.0992484|0|-3.865560685|5.170800359|0|-4.19706072|5.208535482|0|-4.53072466|5.214701295|-0.000073324|-4.864514128|5.214657789|-0.016069067|-5.197634758|5.205166986|-0.061457219|-5.527073939|5.178236696|-0.1" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_6                        As String  = "35749054|-5.849336186|5.134156896|-0.238114433|-6.161022138|5.073420134|-0.367557339|-6.458783072|4.996617382|-0.522582665|-6.739536923|4.904635734|-0.701688653|-7.000197707|4.798366233|-0.902848975|-7.238114427|4.679011169|-1.124010255|-7.450679669|4.547788874|-1.36278931|-7.635687322|4.406113371|-1.615728148|-7.793366187|4.256036402|-1.871425915|-7.945080121|4.104322469|-2.127123682|-8.096794054|3.952608536|-2.382821449|-8.248507987|3.800894603|-2.638519215|-8.40022192|3.649180669|-2.894216982|-8.551935853|3.497466736|-3.145469943|-8.707235345|3.342167244|-3.37459028|-8.878728548|3.170674041|-3.577500012|-9.066002764|2.983399825|-3.753008587|-9.266672105|2.782730484|-3.919903452|-9.471075735|2.578326855|-4.086798316|-9.675479364|2.373923226|-4.25369318|-9.879882993|2.169519597|1.08|57.486810033|-13.721654276|-18.712306131|105.529721624|-7.452653659|-6.89860817|111.8" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_7                        As String  = "24422918|0.85|0.35|0.1;c1y_2_ARM_b|sweep|-17.04004002|-7.97860817|105.529721624|0|0|0|0|0|0.333789729|0|0|0.667579457|0|-0.005248327|1.001269157|0|-0.041196826|1.332967941|0|-0.111176608|1.659187491|0|-0.214260935|1.97650251|0|-0.349448218|2.28152724|0|-0.515306507|2.571020341|0|-0.709996072|2.841967312|0|-0.931598521|3.091383973|0|-1.167515899|3.327515899|0|-1.403540879|3.563540879|0|-1.63956586|3.79956586|0|-1.875590841|4.035590841|0|-2.111651842|4.271579579|0|-2.359990068|4.49438735|0|-2.629881974|4.690537274|0|-2.918573208|4.85779099|0|-3.222901388|4.994537228|0|-3.539684059|5.0992484|0|-3.865560685|5.170800359|0|-4.19706072|5.208535482|0|-4.53072466|5.214701295|0.000073324|-4.864514128|5.214657789|0.016069067|-5.197634758|5.205166986|0.061457219|-5.527073939|5.178236696|0.135749054|-5.849336186|5.134156896|0.238114433|-6.161022138|5.073420134|0.367557339|-6.45878" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_8                        As String  = "3072|4.996617382|0.522582665|-6.739536923|4.904635734|0.701688653|-7.000197707|4.798366233|0.902848975|-7.238114427|4.679011169|1.124010255|-7.450679669|4.547788874|1.36278931|-7.635687322|4.406113371|1.615728148|-7.793366187|4.256036402|1.871425915|-7.945080121|4.104322469|2.127123682|-8.096794054|3.952608536|2.382821449|-8.248507987|3.800894603|2.638519215|-8.40022192|3.649180669|2.894216982|-8.551935853|3.497466736|3.145469943|-8.707235345|3.342167244|3.37459028|-8.878728548|3.170674041|3.577500012|-9.066002764|2.983399825|3.753008587|-9.266672105|2.782730484|3.919903452|-9.471075735|2.578326855|4.086798316|-9.675479364|2.373923226|4.25369318|-9.879882993|2.169519597|1.08|57.486810033|-18.12004002|-18.712306131|105.529721624|-11.851039404|-6.89860817|111.824422918|0.85|0.35|0.1;c1y_2_BEND|tbend|-12.78634684|-21.720285969|103.837446414|0|-0.707106781|-0.707106781|0|" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_9                        As String  = "0.707106781|-0.707106781|4.582051942|0.785398163|1.527350647|-1.527350647|-1.527350647|0|2.422051942|1.527350647|4.32|26.374076936|-14.313697487|-24.589688558|100.597446414|-11.258996192|-20.640285969|104.917446414|0.85|0.35|0.1;c1y_1_CAP|cone|12.78634684|-17.400285969|108.157446414|0|0.707106781|0.707106781|1.527350647|0.324|1.203350647|3.695551117|11.258998078|-18.480285635|107.077446748|14.313697487|-16.32028604|109.237446344|0.85|0.35|0.1;c1y_1_NECK|cyl|12.78634684|-17.400285969|108.157446414|0|-0.707106781|-0.707106781|1.527350647|6.109402589|44.774023614|11.258996192|-22.800285969|102.757446414|14.313697487|-16.320285969|109.237446414|0.85|0.35|0.1;c1y_1_TAIL|cyl|12.78634684|-23.062337911|100.597446414|0|0|-1|1.527350647|3.054701295|22.387011807|11.258996192|-24.589688558|97.54274512|14.313697487|-21.534987264|100.597446414|0.85|0.35|0.1;c1y_1_DROP|cyl|12.786346" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_10                       As String  = "84|-23.062337911|97.54274512|0|0|-1|1.527350647|97.54274512|714.862232346|11.258996192|-24.589688558|0|14.313697487|-21.534987264|97.54274512|0.85|0.35|0.1;c1y_2_CAP|cone|-12.78634684|-17.400285969|108.157446414|0|0.707106781|0.707106781|1.527350647|0.324|1.203350647|3.695551117|-14.313697487|-18.480285635|107.077446748|-11.258998078|-16.32028604|109.237446344|0.85|0.35|0.1;c1y_2_NECK|cyl|-12.78634684|-17.400285969|108.157446414|0|-0.707106781|-0.707106781|1.527350647|6.109402589|44.774023614|-14.313697487|-22.800285969|102.757446414|-11.258996192|-16.320285969|109.237446414|0.85|0.35|0.1;c1y_2_TAIL|cyl|-12.78634684|-23.062337911|100.597446414|0|0|-1|1.527350647|3.054701295|22.387011807|-14.313697487|-24.589688558|97.54274512|-11.258996192|-21.534987264|100.597446414|0.85|0.35|0.1;c1y_2_DROP|cyl|-12.78634684|-23.062337911|97.54274512|0|0|-1|1.527350647|97.54274512|714" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_11                       As String  = ".862232346|-14.313697487|-24.589688558|0|-11.258996192|-21.534987264|97.54274512|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_12                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_13                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_14                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_15                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_16                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_17                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_18                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_19                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_20                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_21                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_22                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_23                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_24                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"

Const VOL_TOL As Double = 0.001   ' relative, on each body's volume
Const BOX_TOL As Double = 0.001   ' absolute [m], on each body's extent
Const DIR_TOL As Double = 0.000001
Const SWEEP_BOX_TOL As Double = 0.03     ' a sweep along a spline through points: its extent vs the exact curve [m]
Const SWEEP_VOL_TOL As Double = 0.005    ' ... and its volume, relative

Dim swApp   As SldWorks.SldWorks
Dim swModel As SldWorks.ModelDoc2
Dim swPart  As SldWorks.PartDoc
Dim swFeat  As SldWorks.FeatureManager
Dim swSkMgr As SldWorks.SketchManager
Dim md      As SldWorks.Modeler
Dim mu      As SldWorks.MathUtility

Dim nB As Long
Dim bName() As String, bKind() As String
Dim bP() As Double, bV() As Double, bBox() As Double, bRGB() As Double

' CreateBodyFromBox3's conventions, probed: width along y (not x)?
' the given point the base's centre (not the box's)?
Dim boxSwap As Boolean, boxBase As Boolean

Dim buildLog As String
' drop_only: the part the plant assembly places, the down pipes only (the twin C1's CFD solid already holds the rest, as copies of this part's other bodies)
Dim dropOnly As Boolean
Dim outName As String
Dim phase As String
Dim logName As String             ' the build log's file name (main: c1_outlet_y_build.log)
Dim exportPrefsTouched As Boolean
Dim oldStepAP As Long, oldStepAppear As Boolean


' The part the plant assembly places: the two down pipes only (c1_outlet_y_drop.SLDPRT); main builds the whole
' system, the source of the C1 twin's CFD solid (c1_twin.bas copies its bodies).
Sub drop_only()
    dropOnly = True
    outName = DROP_NAME
    main
    dropOnly = False
    outName = ""
End Sub


'==================================================================
' main
'==================================================================
Sub main()
    Dim why As String

    buildLog = ""
    If outName = "" Then outName = PART_NAME
    logName = outName & "_build.log"
    phase = "starting up"
    On Error GoTo Failed

    Set swApp = Application.SldWorks
    If swApp Is Nothing Then Fail "SolidWorks is not running."

    phase = "reading the bodies"
    ReadBodies
    phase = "building the bodies"
    Build
    phase = "verifying the bodies"
    Verify
    phase = "exporting"
    ExportFiles

    Restore
    WriteLog outName & " built, verified and exported"
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox outName & " built, verified and exported." & vbLf & vbLf & buildLog, vbInformation, "C1 outlet Y"
    End If
    Exit Sub

Failed:
    why = Err.Description
    Restore
    WriteLog outName & " ABORTED while " & phase & ": " & why
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox outName & " ABORTED -- nothing was exported." & vbLf & vbLf & _
               "while " & phase & ":" & vbLf & why & vbLf & vbLf & buildLog, vbCritical, "C1 outlet Y"
    End If
End Sub


'==================================================================
' The generated records: name|kind|params|V|box(6)|rgb(3), ";" between
'==================================================================
' Which body records this run builds.
Private Function Wanted(ByVal nm As String) As Boolean
    If dropOnly Then
        Wanted = (Right(nm, 5) = "_DROP")
    Else
        Wanted = (Left(nm, 6) = "c1y_1_")
    End If
End Function


'==================================================================
' Probe: which sweep call this SolidWorks takes (a circle swept along a 3D spline). Writes c1_outlet_y_probe_build.log.
'==================================================================
Sub probe()
    Dim pd(14) As Double, sk As SldWorks.SketchSegment, pf As SldWorks.Feature, skf As SldWorks.Feature, pth As SldWorks.Feature
    Dim fm As Object, md2 As Object, f As Object, bodies As Variant, mp As Variant, v As Long, vr As Long
    Dim pl As SldWorks.Feature, sg As Object

    buildLog = ""
    logName = "c1_outlet_y_probe_build.log"
    On Error GoTo Failed
    Set swApp = Application.SldWorks
    Set swModel = swApp.NewPart
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager
    Set mu = swApp.GetMathUtility

    pd(0) = 0#: pd(1) = 0#: pd(2) = 0#
    pd(3) = 0#: pd(4) = 0#: pd(5) = 2#
    pd(6) = 0#: pd(7) = -1#: pd(8) = 3.5
    pd(9) = 0#: pd(10) = -3#: pd(11) = 4#
    pd(12) = 1#: pd(13) = -5#: pd(14) = 3#

    swModel.ClearSelection2 True
    swSkMgr.Insert3DSketch True
    Set sg = swSkMgr.CreateSpline2((pd), True)
    Note "spline: " & (Not sg Is Nothing)
    swSkMgr.Insert3DSketch True
    Set pth = swModel.FeatureByPositionReverse(0)
    Note "path feature: " & pth.GetTypeName2

    Set pl = FindPlaneWithNormal(0#, 0#, 1#)
    swModel.ClearSelection2 True
    pl.Select2 False, 0
    swSkMgr.InsertSketch True
    swSkMgr.CreateCircleByRadius 0#, 0#, 0#, 0.3
    swSkMgr.InsertSketch True
    Set skf = swModel.FeatureByPositionReverse(0)
    Note "profile feature: " & skf.GetTypeName2

    Set fm = swFeat
    Set md2 = swModel
    For vr = 1 To 3
        swModel.ClearSelection2 True
        Dim sd As SldWorks.SelectData
        Set sd = swModel.SelectionManager.CreateSelectData
        sd.Mark = 1
        skf.Select4 False, sd
        sd.Mark = 4
        pth.Select4 True, sd
        Set f = Nothing
        On Error Resume Next
        If vr = 1 Then
            Set f = fm.InsertProtrusionSwept3(False, False, 0, False, False, 0, 0, False, 0#, 0#, 0, 0, True, True, True, 0#, False)
        ElseIf vr = 2 Then
            Set f = md2.InsertProtrusionSwept4(False, False, 0, False, False, 0, 0, False, 0#, 0#, 0)
        Else
            Set f = fm.InsertProtrusionSwept4(False, False, 0, False, False, 0, 0, False, 0#, 0#, 0, 0, True, True, True, 0#, False)
        End If
        Note "vr " & vr & ": " & IIf(f Is Nothing, "failed (" & Err.Number & " " & Err.Description & ")", "feature made")
        Err.Clear
        On Error GoTo Failed
        If Not f Is Nothing Then
            bodies = swPart.GetBodies2(swSolidBody, True)
            If Not IsEmpty(bodies) Then
                mp = bodies(0).GetMassProperties(1000#)
                Note "bodies " & (UBound(bodies) + 1) & ", volume " & mp(3) & " m3 (a straight pipe of r 0.3 along the chord would be about " & Format(3.14159 * 0.09 * 7.6, "0.000") & ")"
            End If
            Exit For
        End If
    Next vr
    WriteLog "probe done"
    Exit Sub
Failed:
    Note "ABORT " & Err.Description
    WriteLog "probe aborted"
End Sub



Private Sub ReadBodies()
    Dim all As String, recs As Variant, f As Variant
    Dim i As Long, j As Long, np As Long, k As Long, keep As Boolean

    all = C1Y_1 & C1Y_2 & C1Y_3 & C1Y_4 & C1Y_5 & C1Y_6 & C1Y_7 & C1Y_8 & C1Y_9 & C1Y_10 & C1Y_11 & C1Y_12 & C1Y_13 & C1Y_14 & C1Y_15 & C1Y_16 & C1Y_17 & C1Y_18 & C1Y_19 & C1Y_20 & C1Y_21 & C1Y_22 & C1Y_23 & C1Y_24
    recs = Split(all, ";")
    ' main builds string 1's bodies (the source the C1 twin's CFD solid copies from); drop_only the down pipes of both
    nB = 0
    For j = 0 To UBound(recs)
        If Len(recs(j)) > 0 Then If Wanted(CStr(Split(recs(j), "|")(0))) Then nB = nB + 1
    Next j
    ReDim bName(nB - 1): ReDim bKind(nB - 1)
    ReDim bP(nB - 1, 159): ReDim bV(nB - 1): ReDim bBox(nB - 1, 5): ReDim bRGB(nB - 1, 2)

    i = 0
    For j = 0 To UBound(recs)
        keep = False
        If Len(recs(j)) > 0 Then keep = Wanted(CStr(Split(recs(j), "|")(0)))
        If keep Then
            If i >= nB Then Fail "more body records than N_BODIES (" & nB & ")."
            f = Split(recs(j), "|")
            bName(i) = f(0): bKind(i) = f(1)
            Select Case bKind(i)
                Case "ring": np = 4
                Case "box", "rbox": np = 6
                Case "cyl": np = 8
                Case "bend": np = 9
                Case "tbend": np = 18
                Case "cone": np = 9
                Case "sweep": np = 148
                Case "mcyl": np = 20
                Case Else: Fail "body " & bName(i) & ": unknown kind " & bKind(i) & "."
            End Select
            If UBound(f) <> 1 + np + 1 + 6 + 3 Then Fail "body " & bName(i) & ": " & (UBound(f) + 1) & " fields."
            For k = 0 To np - 1: bP(i, k) = Val(f(2 + k)): Next k
            bV(i) = Val(f(2 + np))
            For k = 0 To 5: bBox(i, k) = Val(f(3 + np + k)): Next k
            For k = 0 To 2: bRGB(i, k) = Val(f(9 + np + k)): Next k
            i = i + 1
        End If
    Next j
    If i <> nB Then Fail i & " body records, N_BODIES says " & nB & "."
    Note nB & " bodies read from the generated block"
End Sub


'==================================================================
' Build: each body a temporary modeler body, then a body of the part
'==================================================================
Private Sub Build()
    Dim i As Long, b As SldWorks.Body2, f As SldWorks.Feature

    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create a new part. Check the default part template."
    Set swPart = swModel
    Set md = swApp.GetModeler
    Set mu = swApp.GetMathUtility

    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager
    ProbeBox
    For i = 0 To nB - 1
        If bKind(i) = "bend" Then
            Set b = MakeBend(i)
        ElseIf bKind(i) = "tbend" Then
            Set b = MakeTBend(i)
        ElseIf bKind(i) = "sweep" Then
            Set b = MakeSweep(i)
        Else
            Set b = MakeBody(i)
        End If
        If b Is Nothing Then Fail "could not make " & bName(i) & "."
        If Not BoxIs(b, i) Then Fail bName(i) & " came out at " & BoxText(b) & ", expected " & WantText(i) & "."
        Set f = swPart.CreateFeatureFromBody3(b, False, 0)
        If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on " & bName(i) & "."
        NameNewBody i
    Next i
    Note "built " & nB & " bodies"
End Sub


' An arm as one swept pipe (kind "sweep": P0 = bP 0..2, then 48 points of the path relative to P0 (the first at the origin) = 3..146,
' then the bore's radius = 147): a circle of that radius on the plane z = 0 at the origin (the path starts going up), swept along a 3D
' spline through the points (the Sweep feature, probed with `probe`); the body, copied and moved by P0, is returned for the part.
Private Function MakeSweep(ByVal i As Long) As SldWorks.Body2
    Dim pd() As Double, k As Long, n As Long, sg As Object, pth As SldWorks.Feature, skf As SldWorks.Feature, pl As SldWorks.Feature
    Dim fm As Object, f As Object, sd As SldWorks.SelectData, bodies As Variant, t As SldWorks.Body2, m As Long
    Dim tr(15) As Double

    n = 48
    ReDim pd(3 * n - 1)
    For k = 0 To 3 * n - 1: pd(k) = bP(i, 3 + k): Next k
    bodies = swPart.GetBodies2(swSolidBody, True)
    If Not IsEmpty(bodies) Then
        If UBound(bodies) + 1 <> i Then Fail bName(i) & ": the part has " & (UBound(bodies) + 1) & " bodies before the sweep, expected " & i & "."
    ElseIf i <> 0 Then
        Fail bName(i) & ": the part has no body before the sweep."
    End If

    swModel.ClearSelection2 True
    swSkMgr.Insert3DSketch True
    Set sg = swSkMgr.CreateSpline2((pd), True)
    If sg Is Nothing Then Fail bName(i) & ": CreateSpline2 failed on the sweep's path."
    swSkMgr.Insert3DSketch True
    Set pth = swModel.FeatureByPositionReverse(0)

    Set pl = FindPlaneWithNormal(0#, 0#, 1#)
    If pl Is Nothing Then Fail "no default plane with the normal z for the sweep's profile."
    swModel.ClearSelection2 True
    pl.Select2 False, 0
    swSkMgr.InsertSketch True
    If swSkMgr.CreateCircleByRadius(0#, 0#, 0#, bP(i, 3 + 3 * n)) Is Nothing Then Fail bName(i) & ": CreateCircleByRadius failed on the sweep's profile."
    swSkMgr.InsertSketch True
    Set skf = swModel.FeatureByPositionReverse(0)

    swModel.ClearSelection2 True
    Set sd = swModel.SelectionManager.CreateSelectData
    sd.Mark = 1
    skf.Select4 False, sd
    sd.Mark = 4
    pth.Select4 True, sd
    Set fm = swFeat
    Set f = fm.InsertProtrusionSwept3(False, False, 0, False, False, 0, 0, False, 0#, 0#, 0, 0, False, True, True, 0#, False)
    swModel.ClearSelection2 True
    If f Is Nothing Then Fail bName(i) & ": the sweep along its spline was refused."

    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail bName(i) & ": the sweep left no body."
    If UBound(bodies) <> i Then Fail bName(i) & ": the sweep left " & (UBound(bodies) + 1) & " bodies, expected " & (i + 1) & "."
    Set t = Nothing
    For m = 0 To UBound(bodies)
        If Not IsTaken(bodies(m).Name, i) Then Set t = bodies(m)
    Next m
    If t Is Nothing Then Fail bName(i) & ": the swept body could not be told from the others."
    Set t = t.Copy
    tr(0) = 1#: tr(4) = 1#: tr(8) = 1#: tr(12) = 1#
    tr(9) = bP(i, 0): tr(10) = bP(i, 1): tr(11) = bP(i, 2)
    t.ApplyTransform mu.CreateTransform(tr)
    swModel.ClearSelection2 True
    f.Select2 False, 0
    skf.Select2 True, 0
    pth.Select2 True, 0
    swModel.EditDelete
    swModel.ClearSelection2 True
    DeleteSketches
    HidePlanes
    Set MakeSweep = t
End Function


' A swept bend (kind "tbend": P0 = bP 0..2, the start direction s = 3..5, the direction it turns towards m = 6..8, Rb = 9, the turn
' phi = 10, r = 11, then the box of the same bend in the canonical frame = 12..17): MakeBend builds it in the canonical frame (start
' at the origin going up, turning towards +x) and the body is moved into place by the rotation whose columns are m, s x m, s and
' the shift P0. The transform's row/column convention is not trusted: the extent decides (both readings are tried).
Private Function MakeTBend(ByVal i As Long) As SldWorks.Body2
    Dim sv(17) As Double, bb(5) As Double, k As Long, c As SldWorks.Body2, t As SldWorks.Body2
    Dim ax As Double, ay As Double, az As Double, tr(15) As Double, rd As Long

    For k = 0 To 17: sv(k) = bP(i, k): Next k
    For k = 0 To 5: bb(k) = bBox(i, k): Next k
    For k = 0 To 8: bP(i, k) = 0#: Next k
    bP(i, 3) = 1#: bP(i, 6) = sv(9): bP(i, 7) = sv(10): bP(i, 8) = sv(11)
    For k = 0 To 5: bBox(i, k) = sv(12 + k): Next k
    Set c = MakeBend(i)
    For k = 0 To 17: bP(i, k) = sv(k): Next k
    For k = 0 To 5: bBox(i, k) = bb(k): Next k
    If c Is Nothing Then Fail bName(i) & ": the canonical bend could not be made."

    ax = sv(4) * sv(8) - sv(5) * sv(7)
    ay = sv(5) * sv(6) - sv(3) * sv(8)
    az = sv(3) * sv(7) - sv(4) * sv(6)
    For rd = 0 To 1
        Erase tr
        If rd = 0 Then
            tr(0) = sv(6): tr(1) = ax: tr(2) = sv(3)
            tr(3) = sv(7): tr(4) = ay: tr(5) = sv(4)
            tr(6) = sv(8): tr(7) = az: tr(8) = sv(5)
        Else
            tr(0) = sv(6): tr(1) = sv(7): tr(2) = sv(8)
            tr(3) = ax: tr(4) = ay: tr(5) = az
            tr(6) = sv(3): tr(7) = sv(4): tr(8) = sv(5)
        End If
        tr(9) = sv(0): tr(10) = sv(1): tr(11) = sv(2): tr(12) = 1#
        Set t = c.Copy
        t.ApplyTransform mu.CreateTransform(tr)
        If BoxIs(t, i) Then
            Note "tbend " & bName(i) & ": transform reading " & rd
            Set MakeTBend = t
            Exit Function
        End If
    Next rd
    Fail bName(i) & ": neither reading of the transform put the bend at " & WantText(i) & " (last " & BoxText(t) & ")."
End Function


Private Function MakeBody(ByVal i As Long) As SldWorks.Body2
    Dim outer As SldWorks.Body2, inner As SldWorks.Body2, res As Variant, e As Long
    Dim b As SldWorks.Body2, t As SldWorks.Body2, k As Long, cutSide As Double, ec As Long
    Select Case bKind(i)
        Case "ring"
            Set outer = CylBody(0#, 0#, bP(i, 2), 0#, 0#, 1#, bP(i, 1), bP(i, 3) - bP(i, 2))
            Set inner = CylBody(0#, 0#, bP(i, 2) - 0.01, 0#, 0#, 1#, bP(i, 0), bP(i, 3) - bP(i, 2) + 0.02)
            res = outer.Operations2(SWBODYCUT, inner, e)
            If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail bName(i) & ": the ring's cut failed (" & e & ")."
            If UBound(res) <> 0 Then Fail bName(i) & ": the ring's cut gave " & (UBound(res) + 1) & " bodies."
            Set MakeBody = res(0)
        Case "box"
            Set MakeBody = BoxBody(bP(i, 0), bP(i, 1), bP(i, 2), bP(i, 3), bP(i, 4), bP(i, 5))
        Case "rbox"
            ' on the +y axis, then turned theta about +z; the transform's
            ' row convention is not trusted: both readings, the extent decides
            Set b = BoxBody(-0.5 * bP(i, 2), 0.5 * bP(i, 2), bP(i, 0), bP(i, 1), bP(i, 3), bP(i, 4))
            For k = 0 To 1
                Set t = b.Copy
                t.ApplyTransform TurnZ(bP(i, 5), k = 1)
                If BoxIs(t, i) Then Set MakeBody = t: Exit Function
            Next k
            Fail bName(i) & ": neither reading of the turn put it at " & WantText(i) & " (last " & BoxText(t) & ")."
        Case "cyl"
            Set MakeBody = CylBody(bP(i, 0), bP(i, 1), bP(i, 2), bP(i, 3), bP(i, 4), bP(i, 5), bP(i, 6), bP(i, 7))
        Case "cone"
            ' a frustum: base centre 0..2, axis 3..5, base radius 6, top radius 7, height 8
            Dim cp(8) As Double
            For k = 0 To 8: cp(k) = bP(i, k): Next k
            Set MakeBody = md.CreateBodyFromCone(cp)
            If MakeBody Is Nothing Then Fail bName(i) & ": CreateBodyFromCone failed."
        Case "mcyl"
            ' a cylinder (base bP 0..2, axis 3..5, r, length) cut at each end by a mitre plane (point, normal): the plane at the
            ' start keeps the side n . (p - P) >= 0, the one at the end the side <= 0 (a zero normal: no cut, a flat end). The
            ' cut-off side goes with a short fat cylinder standing on the plane.
            Set b = CylBody(bP(i, 0), bP(i, 1), bP(i, 2), bP(i, 3), bP(i, 4), bP(i, 5), bP(i, 6), bP(i, 7))
            For k = 0 To 1
                If Abs(bP(i, 11 + 6 * k)) + Abs(bP(i, 12 + 6 * k)) + Abs(bP(i, 13 + 6 * k)) > 0.5 Then
                    cutSide = IIf(k = 0, -1#, 1#)
                    Set t = CylBody(bP(i, 8 + 6 * k), bP(i, 9 + 6 * k), bP(i, 10 + 6 * k), cutSide * bP(i, 11 + 6 * k), cutSide * bP(i, 12 + 6 * k), _
                                    cutSide * bP(i, 13 + 6 * k), 4# * bP(i, 6), 4# * bP(i, 6))
                    res = b.Operations2(SWBODYCUT, t, ec)
                    If ec <> swBodyOperationNoError Or IsEmpty(res) Then Fail bName(i) & ": the mitre cut failed (" & ec & ")."
                    If UBound(res) <> 0 Then Fail bName(i) & ": the mitre cut gave " & (UBound(res) + 1) & " bodies."
                    Set b = res(0)
                End If
            Next k
            Set MakeBody = b
    End Select
End Function


' The bend (kind "bend": P0, the horizontal direction h, the bend radius Rb, the turn phi, the bore's
' radius r): a circle in the z = 0 plane at P0's x, y, revolved phi about the axis through
' P0 + Rb h normal to the bend's plane (horizontal, so in the same plane): a torus segment going up
' and turning towards h. The sketch's axes and the revolve's direction are measured, not trusted: the
' four sign combinations and both directions are tried, the body's exact extent (the record's, lowered
' to z = 0) decides. Its temporary features are deleted; the body, copied and lifted to P0's z, is
' returned for the part (like the modeler's other bodies).
Private Function MakeBend(ByVal i As Long) As SldWorks.Body2
    Dim pl As SldWorks.Feature, sk As SldWorks.Sketch, skFeat As SldWorks.Feature
    Dim f As SldWorks.Feature, axisSeg As Object, selData As SldWorks.SelectData
    Dim a As Variant, s As Double, us As Double, vs As Double, rv As Long
    Dim cx As Double, cy As Double, hx As Double, hy As Double
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double, u2 As Double, v2 As Double
    Dim bodies As Variant, t As SldWorks.Body2, mt As SldWorks.MathTransform
    Dim tr(15) As Double, k As Long, m As Long, lastBox As String

    Set pl = FindPlaneWithNormal(0#, 0#, 1#)
    If pl Is Nothing Then Fail "no default plane with the normal z for the bend's sketch."
    hx = bP(i, 3): hy = bP(i, 4)
    cx = bP(i, 0) + bP(i, 6) * hx: cy = bP(i, 1) + bP(i, 6) * hy
    tr(0) = 1#: tr(4) = 1#: tr(8) = 1#: tr(11) = bP(i, 2): tr(12) = 1#
    Set mt = mu.CreateTransform(tr)

    For k = 0 To 7
        us = IIf(k Mod 2 = 0, 1#, -1#)
        vs = IIf((k \ 2) Mod 2 = 0, 1#, -1#)
        rv = k \ 4

        swModel.ClearSelection2 True
        pl.Select2 False, 0
        swSkMgr.InsertSketch True
        Set sk = swSkMgr.ActiveSketch
        If sk Is Nothing Then Fail "could not open the bend's sketch."
        a = sk.ModelToSketchTransform.ArrayData
        s = a(12)
        u0 = (a(0) * bP(i, 0) + a(1) * bP(i, 1)) * s * us: v0 = (a(3) * bP(i, 0) + a(4) * bP(i, 1)) * s * vs
        u1 = (a(0) * cx + a(1) * cy) * s * us: v1 = (a(3) * cx + a(4) * cy) * s * vs
        u2 = (a(0) * (cx - hy) + a(1) * (cy + hx)) * s * us: v2 = (a(3) * (cx - hy) + a(4) * (cy + hx)) * s * vs
        If swSkMgr.CreateCircleByRadius(u0, v0, 0#, bP(i, 8)) Is Nothing Then Fail "CreateCircleByRadius failed on the bend's section."
        Set axisSeg = swSkMgr.CreateCenterLine(u1, v1, 0#, u2, v2, 0#)
        If axisSeg Is Nothing Then Fail "CreateCenterLine failed on the bend's axis."
        swSkMgr.InsertSketch True
        Set skFeat = swModel.FeatureByPositionReverse(0)

        swModel.ClearSelection2 True
        Set selData = swModel.SelectionManager.CreateSelectData
        selData.Mark = 16
        axisSeg.Select4 False, selData
        skFeat.Select2 True, 0
        Set f = swFeat.FeatureRevolve2(True, True, False, False, (rv = 1), False, 0, 0, bP(i, 7), 0#, _
                                       False, False, 0.01, 0.01, 0, 0#, 0#, True, True, True)
        swModel.ClearSelection2 True

        If Not f Is Nothing Then
            bodies = swPart.GetBodies2(swSolidBody, True)
            If Not IsEmpty(bodies) Then
                If UBound(bodies) = i Then
                    Set t = Nothing
                    For m = 0 To UBound(bodies)
                        If Not IsTaken(bodies(m).Name, i) Then Set t = bodies(m)
                    Next m
                    Set t = t.Copy
                    t.ApplyTransform mt
                    lastBox = BoxText(t)
                    If BoxIs(t, i) Then
                        Note "bend: sketch signs " & us & ", " & vs & ", reverse " & rv
                        swModel.ClearSelection2 True
                        f.Select2 False, 0
                        skFeat.Select2 True, 0
                        swModel.EditDelete
                        swModel.ClearSelection2 True
                        DeleteSketches
                        HidePlanes
                        Set MakeBend = t
                        Exit Function
                    End If
                End If
            End If
            swModel.ClearSelection2 True
            f.Select2 False, 0
            skFeat.Select2 True, 0
            swModel.EditDelete
        Else
            swModel.ClearSelection2 True
            skFeat.Select2 False, 0
            swModel.EditDelete
        End If
        swModel.ClearSelection2 True
    Next k
    Fail bName(i) & ": the bend could not be revolved into its box (" & WantText(i) & ") in any sketch orientation; last try " & lastBox & "."
End Function


' Deleting the revolve gives its sketch back (it was absorbed): the sketch goes too.
Private Sub DeleteSketches()
    Dim f As SldWorks.Feature, again As Boolean
    Do
        again = False
        Set f = swModel.FirstFeature
        Do While Not f Is Nothing
            If f.GetTypeName2 = "ProfileFeature" Then
                swModel.ClearSelection2 True
                f.Select2 False, 0
                swModel.EditDelete
                swModel.ClearSelection2 True
                again = True
                Exit Do
            End If
            Set f = f.GetNextFeature
        Loop
    Loop While again
End Sub


' The probing and the sketches left the default planes showing; the part's box (the assembly's check) counts visible reference planes.
Private Sub HidePlanes()
    Dim f As SldWorks.Feature
    Set f = swModel.FirstFeature
    Do While Not f Is Nothing
        If f.GetTypeName2 = "RefPlane" Then
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swModel.BlankRefGeom
        End If
        Set f = f.GetNextFeature
    Loop
    swModel.ClearSelection2 True
End Sub


' The default plane whose normal is the given direction, found by probing (plane names are localised).
Private Function FindPlaneWithNormal(ByVal vx As Double, ByVal vy As Double, ByVal vz As Double) As SldWorks.Feature
    Dim f As SldWorks.Feature, sk As SldWorks.Sketch, a As Variant
    Set f = swModel.FirstFeature
    Do While Not f Is Nothing
        If f.GetTypeName2 = "RefPlane" Then
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swSkMgr.InsertSketch True
            Set sk = swSkMgr.ActiveSketch
            If sk Is Nothing Then Fail "could not open a probe sketch on a reference plane."
            a = sk.ModelToSketchTransform.ArrayData
            swSkMgr.InsertSketch True
            swModel.ClearSelection2 True
            If Abs(Abs(a(6) * vx + a(7) * vy + a(8) * vz) - 1#) < DIR_TOL Then
                Set FindPlaneWithNormal = f
                Exit Function
            End If
        End If
        Set f = f.GetNextFeature
    Loop
End Function


Private Function CylBody(ByVal bx As Double, ByVal by As Double, ByVal bz As Double, _
                         ByVal ax As Double, ByVal ay As Double, ByVal az As Double, _
                         ByVal r As Double, ByVal h As Double) As SldWorks.Body2
    Dim p(7) As Double
    p(0) = bx: p(1) = by: p(2) = bz: p(3) = ax: p(4) = ay: p(5) = az: p(6) = r: p(7) = h
    Set CylBody = md.CreateBodyFromCyl(p)
    If CylBody Is Nothing Then Fail "CreateBodyFromCyl failed."
End Function


' An axis-aligned box x0..x1, y0..y1, z0..z1 (height along z), by the
' probed conventions.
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


' A turn of th about +z (+y towards -x), in one of the two row readings.
Private Function TurnZ(ByVal th As Double, ByVal transposed As Boolean) As SldWorks.MathTransform
    Dim t(15) As Double, c As Double, s As Double
    c = Cos(th): s = Sin(th)
    t(0) = c: t(4) = c: t(8) = 1#
    If transposed Then
        t(1) = -s: t(3) = s
    Else
        t(1) = s: t(3) = -s
    End If
    t(12) = 1#
    Set TurnZ = mu.CreateTransform(t)
End Function


' The body the last feature made: the one not yet named. Named, painted.
Private Sub NameNewBody(ByVal i As Long)
    Dim bodies As Variant, body As SldWorks.Body2, found As SldWorks.Body2
    Dim k As Long, n As Long
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "no body after making " & bName(i) & "."
    If UBound(bodies) + 1 <> i + 1 Then _
        Fail "after " & bName(i) & " the part has " & (UBound(bodies) + 1) & " bodies, expected " & (i + 1) & " (a body merged)."
    For k = 0 To UBound(bodies)
        Set body = bodies(k)
        If Not IsTaken(body.Name, i) Then Set found = body: n = n + 1
    Next k
    If n <> 1 Then Fail n & " unnamed bodies after " & bName(i) & ", expected 1."
    found.Name = bName(i)
    If found.Name <> bName(i) Then Fail "a body did not take the name " & bName(i) & "."
    PaintBody found, bRGB(i, 0), bRGB(i, 1), bRGB(i, 2)
End Sub


Private Function IsTaken(ByVal nm As String, ByVal upTo As Long) As Boolean
    Dim j As Long
    For j = 0 To upTo - 1
        If nm = bName(j) Then IsTaken = True: Exit Function
    Next j
End Function


'==================================================================
' Verify: each body once, its volume and its exact extent
'==================================================================
Private Sub Verify()
    Dim bodies As Variant, body As SldWorks.Body2, mp As Variant
    Dim i As Long, k As Long, hit As Long, vSum As Double
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "the part has no solid body."
    If UBound(bodies) + 1 <> nB Then Fail "the part has " & (UBound(bodies) + 1) & " bodies, not " & nB & "."
    For i = 0 To nB - 1
        hit = 0
        For k = 0 To UBound(bodies)
            Set body = bodies(k)
            If body.Name = bName(i) Then
                hit = hit + 1
                mp = body.GetMassProperties(1#)
                If Abs(mp(3) - bV(i)) > IIf(bKind(i) = "sweep", SWEEP_VOL_TOL, VOL_TOL) * bV(i) Then _
                    Fail bName(i) & " is " & Fmt(mp(3)) & " m3, expected " & Fmt(bV(i)) & " m3."
                If Not BoxIs(body, i) Then Fail bName(i) & " sits at " & BoxText(body) & ", expected " & WantText(i) & "."
                vSum = vSum + mp(3)
            End If
        Next k
        If hit <> 1 Then Fail hit & " bodies named " & bName(i) & ", expected 1."
        Note "body " & bName(i) & " (" & bKind(i) & "): " & Fmt(bV(i)) & " m3, " & WantText(i)
    Next i
    Note nB & " bodies, each its volume and extent; " & Fmt(vSum) & " m3 in all"
End Sub


Private Function BoxIs(b As SldWorks.Body2, ByVal i As Long) As Boolean
    Dim x As Variant, k As Long
    x = ExactBox(b)
    For k = 0 To 5
        If Abs(x(k) - bBox(i, k)) > IIf(bKind(i) = "sweep", SWEEP_BOX_TOL, BOX_TOL) Then Exit Function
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


'==================================================================
' Export: SLDPRT and STEP AP214 (the body colours)
'==================================================================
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
    SaveOne outDir & outName & ".SLDPRT"
    SaveOne outDir & outName & ".step"
End Sub


Private Sub SaveOne(ByVal path As String)
    Dim errs As Long, warns As Long
    swModel.Extension.SaveAs path, swSaveAsCurrentVersion, swSaveAsOptions_Silent, Nothing, errs, warns
    If errs <> 0 Then Fail "could not write " & path & " (error " & errs & ", warning " & warns & ")."
    If Dir(path) = "" Then Fail "SolidWorks reported no error but " & path & " is not on disk."
    Note "wrote " & path
End Sub


Private Sub PaintBody(body As SldWorks.Body2, ByVal r As Double, ByVal g As Double, ByVal b As Double, _
                      Optional ByVal see As Double = 0#)
    Dim faces As Variant, face As SldWorks.Face2
    Dim m(8) As Double, k As Long
    m(0) = r: m(1) = g: m(2) = b
    m(3) = 1#: m(4) = 1#: m(5) = 0.3: m(6) = 0.3: m(7) = see: m(8) = 0#
    faces = body.GetFaces
    If IsEmpty(faces) Then Fail "a body has no faces to paint."
    For k = 0 To UBound(faces)
        Set face = faces(k)
        face.MaterialPropertyValues = m
    Next k
End Sub


'==================================================================
' Housekeeping
'==================================================================
Private Sub Restore()
    On Error Resume Next
    If exportPrefsTouched Then
        swApp.SetUserPreferenceIntegerValue swStepAP, oldStepAP
        swApp.SetUserPreferenceToggle swStepExportAppearances, oldStepAppear
        exportPrefsTouched = False
    End If
End Sub


Private Sub Fail(ByVal msg As String)
    Err.Raise vbObjectError + 1, "c1_outlet_y", msg
End Sub


Private Function LogPath() As String
    If logName = "" Then logName = outName & "_build.log"
    LogPath = OUT_ROOT & LINE_KEY & "\" & logName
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
End Sub


Private Function Fmt(ByVal v As Double) As String
    Fmt = Format(v, "0.######")
End Function
