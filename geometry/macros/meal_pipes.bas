Attribute VB_Name = "meal_pipes"
'==================================================================
' The tower's MEAL PIPES (each pipe's bore, D)  ->  SLDPRT + STEP
'
' NOT a CFD input (user request, 24 Nov 2026: connect the meal pipes);
' plant_assembly.tower places it (the plant frame, z up). Each
' cyclone's meal pipe from its dust outlet to the riser two stages
' down (C1 -> R2, C2 -> R3, C3 -> R4), C4's to the calciner's meal pipe,
' C5's to the kiln inlet chamber's roof; both strings.
'
'   meal_<C1_in|C1_out|C2|C3|C4|C5>_<string>_<run>   one cylinder a run
'
' Every run, its size, place, volume and extent come from
' geometry/plant_geometry.py meal_routes() / meal_pipe_bodies() (the
' generated MLP_ strings), built as temporary modeler bodies, checked
' against the generated volume and exact extent. D: meal_pipes() (the
' calciner's feed pipe scaled by mass flux); routes: plant_geometry.yaml
' meal_route.
'
' SI ONLY. The SolidWorks API is always metres and radians.
'
' To run: python3 tools/sw_run.py meal_pipes_solid.main from WSL.
' Outputs geometry\output\2500\meal_pipes.SLDPRT, .step and
' meal_pipes_build.log.
'==================================================================

Option Explicit

Const PART_NAME As String = "meal_pipes"
Const LINE_KEY As String = "2500"

' BEGIN GENERATED (tools/gen_geometry.py) -- do not edit by hand.
' From geometry/plant_geometry.yaml through geometry/plant_geometry.py;
' change the source and run: python3 tools/gen_geometry.py
Const N_BODIES                     As Double  = 40           ' bodies in the part [derived]
Const C5_CAP_Z                     As Double  = 14.065585    ' C5's pipe is cut flat at this z, the top face of its box [derived]
Const MLP_1                        As String  = "meal_C1_in_1_1|cyl|8.532653659|-7.97860817|94.089721624|0|0|-1|0.299990052|2.109187449|0.596319151|8.232663607|-8.278598222|91.980534174|8.832643711|-7.678618118|94.089721624|0.93|0.55|0.13;meal_C1_in_1_2|cyl|8.464717685|-7.960985883|92.173364063|0.622195812|-0.161394803|-0.766044443|0.299990052|10.293634869|2.910263672|8.229866977|-9.918382214|84.095152383|15.104224902|-7.664928724|92.366193951|0.93|0.55|0.13;meal_C1_out_1_1|cyl|17.04004002|-7.97860817|94.089721624|0|0|-1|0.299990052|2.050844242|0.579824092|16.740049968|-8.278598222|92.038877381|17.340030072|-7.678618118|94.089721624|0.93|0.55|0.13;meal_C1_out_1_2|cyl|17.053396305|-7.968494246|92.137726365|-0.262690208|-0.198919762|-0.944152945|0.299990052|8.314059854|2.350589142|14.579919724|-9.91632004|84.189133288|17.342850774|-7.674499261|92.236575348|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_2                        As String  = "meal_C1_1_1|cyl|14.869374193|-9.622325056|84.287982271|0|0|-1|0.42425|9.252306039|5.231708815|14.445124193|-10.046575056|75.035676233|15.293624193|-9.198075056|84.287982271|0.93|0.55|0.13;meal_C2_1_1|cyl|12.78634684|-14.705994531|72.772335263|0|0|-1|0.42425|2.113677445|1.195177167|12.36209684|-15.130244531|70.658657818|13.21059684|-14.281744531|72.772335263|0.93|0.55|0.13;meal_C2_1_2|cyl|12.796046052|-14.761999581|70.870782818|-0.085322225|0.492666335|-0.866025404|0.42425|5.564736375|3.146575592|11.898547429|-15.131189693|65.839454752|13.218748986|-11.651251193|71.082907818|0.93|0.55|0.13;meal_C2_1_3|cyl|12.330949576|-12.076446355|66.263704752|0|0|-1|0.42425|5.231923402|2.958386771|11.906699576|-12.500696355|61.031781351|12.755199576|-11.652196355|66.263704752|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_3                        As String  = "meal_C3_1_1|cyl|17.159133299|-9.494710558|58.672335263|0|0|-1|0.42425|2.113677445|1.195177167|16.734883299|-9.918960558|56.558657818|17.583383299|-9.070460558|58.672335263|0.93|0.55|0.13;meal_C3_1_2|cyl|17.157567473|-9.551527708|56.770782818|0.013774296|0.499810233|-0.866025404|0.42425|8.562627502|4.841730656|16.733357721|-9.918985456|49.143204878|17.699721388|-4.904381116|56.982907818|0.93|0.55|0.13;meal_C3_1_3|cyl|17.27394581|-5.328656013|49.567454878|0|0|-1|0.42425|2.535444054|1.433664748|16.84969581|-5.752906013|47.032010824|17.69819581|-4.904406013|49.567454878|0.93|0.55|0.13;meal_C4_1_1|cyl|10.459635763|-10.676012731|44.572335263|0|0|-1|0.42425|2.158555434|1.220553389|10.035385763|-11.100262731|42.413779829|10.883885763|-10.251762731|44.572335263|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_4                        As String  = "meal_C4_1_2|cyl|10.512605157|-10.765500466|42.692026591|-0.334074923|0.564393999|-0.754886322|0.42425|19.232997191|10.875282392|3.687467744|-11.115721196|27.895053313|10.912480519|0.439708465|42.970273353|0.93|0.55|0.13;meal_C4_1_3|cyl|4.1403125|0|28.451546836|0|0|-1|0.42425|2.158555434|1.220553389|3.7160625|-0.42425|26.292991403|4.5645625|0.42425|28.451546836|0.93|0.55|0.13;meal_C5_1_1|cyl|14.832422222|-5.464728758|30.040589231|0|0|-1|0.346648246|2.14237274|0.808766067|14.485773976|-5.811377004|27.898216491|15.179070469|-5.118080511|30.040589231|0.93|0.55|0.13;meal_C5_1_2|cyl|14.926320483|-5.499323817|28.141862602|-0.659524151|0.242989347|-0.711325573|0.346648246|19.92937997|7.523530318|1.521843349|-5.835582654|13.721938863|15.186890206|-0.320437947|28.385508713|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_5                        As String  = "meal_C1_in_2_1|cyl|-8.532653659|-7.97860817|94.089721624|0|0|-1|0.299990052|2.109187449|0.596319151|-8.832643711|-8.278598222|91.980534174|-8.232663607|-7.678618118|94.089721624|0.93|0.55|0.13;meal_C1_in_2_2|cyl|-8.464717685|-7.960985883|92.173364063|-0.622195812|-0.161394803|-0.766044443|0.299990052|10.293634869|2.910263672|-15.104224902|-9.918382214|84.095152383|-8.229866977|-7.664928724|92.366193951|0.93|0.55|0.13;meal_C1_out_2_1|cyl|-17.04004002|-7.97860817|94.089721624|0|0|-1|0.299990052|2.050844242|0.579824092|-17.340030072|-8.278598222|92.038877381|-16.740049968|-7.678618118|94.089721624|0.93|0.55|0.13;meal_C1_out_2_2|cyl|-17.053396305|-7.968494246|92.137726365|0.262690208|-0.198919762|-0.944152945|0.299990052|8.314059854|2.350589142|-17.342850774|-9.91632004|84.189133288|-14.579919724|-7.674499261|92.236575348|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_6                        As String  = "meal_C1_2_1|cyl|-14.869374193|-9.622325056|84.287982271|0|0|-1|0.42425|9.252306039|5.231708815|-15.293624193|-10.046575056|75.035676233|-14.445124193|-9.198075056|84.287982271|0.93|0.55|0.13;meal_C2_2_1|cyl|-12.78634684|-14.705994531|72.772335263|0|0|-1|0.42425|2.113677445|1.195177167|-13.21059684|-15.130244531|70.658657818|-12.36209684|-14.281744531|72.772335263|0.93|0.55|0.13;meal_C2_2_2|cyl|-12.796046052|-14.761999581|70.870782818|0.085322225|0.492666335|-0.866025404|0.42425|5.564736375|3.146575592|-13.218748986|-15.131189693|65.839454752|-11.898547429|-11.651251193|71.082907818|0.93|0.55|0.13;meal_C2_2_3|cyl|-12.330949576|-12.076446355|66.263704752|0|0|-1|0.42425|5.231923402|2.958386771|-12.755199576|-12.500696355|61.031781351|-11.906699576|-11.652196355|66.263704752|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_7                        As String  = "meal_C3_2_1|cyl|-17.159133299|-9.494710558|58.672335263|0|0|-1|0.42425|2.113677445|1.195177167|-17.583383299|-9.918960558|56.558657818|-16.734883299|-9.070460558|58.672335263|0.93|0.55|0.13;meal_C3_2_2|cyl|-17.157567473|-9.551527708|56.770782818|-0.013774296|0.499810233|-0.866025404|0.42425|8.562627502|4.841730656|-17.699721388|-9.918985456|49.143204878|-16.733357721|-4.904381116|56.982907818|0.93|0.55|0.13;meal_C3_2_3|cyl|-17.27394581|-5.328656013|49.567454878|0|0|-1|0.42425|2.535444054|1.433664748|-17.69819581|-5.752906013|47.032010824|-16.84969581|-4.904406013|49.567454878|0.93|0.55|0.13;meal_C4_2_1|cyl|-10.459635763|-10.676012731|44.572335263|0|0|-1|0.42425|2.158555434|1.220553389|-10.883885763|-11.100262731|42.413779829|-10.035385763|-10.251762731|44.572335263|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_8                        As String  = "meal_C4_2_2|cyl|-10.512605157|-10.765500466|42.692026591|0.334074923|0.564393999|-0.754886322|0.42425|19.232997191|10.875282392|-10.912480519|-11.115721196|27.895053313|-3.687467744|0.439708465|42.970273353|0.93|0.55|0.13;meal_C4_2_3|cyl|-4.1403125|0|28.451546836|0|0|-1|0.42425|2.158555434|1.220553389|-4.5645625|-0.42425|26.292991403|-3.7160625|0.42425|28.451546836|0.93|0.55|0.13;meal_C5_2_1|cyl|-14.832422222|-5.464728758|30.040589231|0|0|-1|0.346648246|2.14237274|0.808766067|-15.179070469|-5.811377004|27.898216491|-14.485773976|-5.118080511|30.040589231|0.93|0.55|0.13;meal_C5_2_2|cyl|-14.926320483|-5.499323817|28.141862602|0.659524151|0.242989347|-0.711325573|0.346648246|19.92937997|7.523530318|-15.186890206|-5.835582654|13.721938863|-1.521843349|-0.320437947|28.385508713|0.93|0.55|0.13;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_9                        As String  = "dbox_C1_1|owedge|15.110017981|-9.608913323|72.922994293|-0.998450541|-0.055646362|1.83276|1.542659467|2.16268194|60|0.294034467|3.640030708|14.288890178|-10.566795123|72.922994293|15.931145784|-8.651031523|75.085676233|0.55|0.55|0.6;dbox_C2_1|owedge|12.120371066|-11.918855884|58.842889175|0.800626281|-0.59916405|1.83276|1.586659467|2.238892175|60|0.294034467|3.858574631|10.93614848|-13.127868451|58.842889175|13.304593653|-10.709843316|61.081781351|0.55|0.55|0.6;dbox_C3_1|owedge|16.987872747|-5.344599642|44.742659702|0.998450541|0.055646362|1.83276|1.633659018|2.339351122|60|0.283034018|4.108881145|16.121315669|-6.30501334|44.742659702|17.854429826|-4.384185945|47.082010824|0.55|0.55|0.6;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_10                       As String  = "dbox_C5_1|owedge|1.785642457|-0.657886591|12.564554036|0.938339994|-0.345713834|1.497520425|1.057357954|1.501030938|60|0.190737338|1.40274958|1.030705066|-1.54324988|12.564554036|2.540579849|0.227476699|14.065584974|0.55|0.55|0.6;dbox_C1_2|owedge|-15.110017981|-9.608913323|72.922994293|0.998450541|-0.055646362|1.83276|1.542659467|2.16268194|60|0.294034467|3.640030708|-15.931145784|-10.566795123|72.922994293|-14.288890178|-8.651031523|75.085676233|0.55|0.55|0.6;dbox_C2_2|owedge|-12.120371066|-11.918855884|58.842889175|-0.800626281|-0.59916405|1.83276|1.586659467|2.238892175|60|0.294034467|3.858574631|-13.304593653|-13.127868451|58.842889175|-10.93614848|-10.709843316|61.081781351|0.55|0.55|0.6;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_11                       As String  = "dbox_C3_2|owedge|-16.987872747|-5.344599642|44.742659702|-0.998450541|0.055646362|1.83276|1.633659018|2.339351122|60|0.283034018|4.108881145|-17.854429826|-6.30501334|44.742659702|-16.121315669|-4.384185945|47.082010824|0.55|0.55|0.6;dbox_C5_2|owedge|-1.785642457|-0.657886591|12.564554036|-0.938339994|-0.345713834|1.497520425|1.057357954|1.501030938|60|0.190737338|1.40274958|-2.540579849|-1.54324988|12.564554036|-1.030705066|0.227476699|14.065584974|0.55|0.55|0.6;" ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_12                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_13                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_14                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_15                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_16                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_17                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_18                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_19                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
Const MLP_20                       As String  = ""           ' plant_geometry.meal_pipe_bodies() bodies
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"

Const VOL_TOL As Double = 0.001   ' relative, on each body's volume
Const BOX_TOL As Double = 0.001   ' absolute [m], on each body's extent

Dim swApp   As SldWorks.SldWorks
Dim swModel As SldWorks.ModelDoc2
Dim swPart  As SldWorks.PartDoc
Dim md      As SldWorks.Modeler
Dim mu      As SldWorks.MathUtility

Dim nB As Long
Dim bName() As String, bKind() As String
Dim bP() As Double, bV() As Double, bBox() As Double, bRGB() As Double
Dim nG As Long                    ' joined bodies in the part: a pipe's cylinders (one per straight run) are one body
Dim gName() As String, gFirst() As Long, gLast() As Long

' CreateBodyFromBox3's conventions, probed: width along y (not x)?
' the given point the base's centre (not the box's)?
Dim boxSwap As Boolean, boxBase As Boolean

Dim buildLog As String
Dim phase As String
Dim logName As String             ' the build log's file name (main: meal_pipes_build.log)
Dim exportPrefsTouched As Boolean
Dim oldStepAP As Long, oldStepAppear As Boolean


'==================================================================
' main
'==================================================================
Sub main()
    Dim why As String

    buildLog = ""
    logName = PART_NAME & "_build.log"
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
    WriteLog PART_NAME & " built, verified and exported"
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PART_NAME & " built, verified and exported." & vbLf & vbLf & buildLog, vbInformation, "Meal pipes"
    End If
    Exit Sub

Failed:
    why = Err.Description
    If Len(why) = 0 Then why = "VBA error " & Err.Number & " in " & Err.Source
    Restore
    WriteLog PART_NAME & " ABORTED while " & phase & ": " & why
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PART_NAME & " ABORTED -- nothing was exported." & vbLf & vbLf & _
               "while " & phase & ":" & vbLf & why & vbLf & vbLf & buildLog, vbCritical, "Meal pipes"
    End If
End Sub


'==================================================================
' The generated records: name|kind|params|V|box(6)|rgb(3), ";" between
'==================================================================
Private Sub ReadBodies()
    Dim all As String, recs As Variant, f As Variant
    Dim i As Long, j As Long, np As Long, k As Long

    all = MLP_1 & MLP_2 & MLP_3 & MLP_4 & MLP_5 & MLP_6 & MLP_7 & MLP_8 & MLP_9 & MLP_10 & MLP_11 & MLP_12 & MLP_13 & MLP_14 & MLP_15 & MLP_16 & MLP_17 & MLP_18 & MLP_19 & MLP_20
    recs = Split(all, ";")
    nB = CLng(N_BODIES)
    ReDim bName(nB - 1): ReDim bKind(nB - 1)
    ReDim bP(nB - 1, 9): ReDim bV(nB - 1): ReDim bBox(nB - 1, 5): ReDim bRGB(nB - 1, 2)

    i = 0
    For j = 0 To UBound(recs)
        If Len(recs(j)) > 0 Then
            If i >= nB Then Fail "more body records than N_BODIES (" & nB & ")."
            f = Split(recs(j), "|")
            bName(i) = f(0): bKind(i) = f(1)
            Select Case bKind(i)
                Case "ring": np = 4
                Case "box", "rbox": np = 6
                Case "cyl": np = 8
                Case "owedge": np = 10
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
    MakeGroups
End Sub


' A pipe's runs (kind cyl, named <pipe>_<n>) follow each other: one group, joined into one body (user,
' 28 Nov 2026: no seams at the bends); every other body its own group.
Private Sub MakeGroups()
    Dim i As Long, key As String, prev As String
    ReDim gName(nB - 1): ReDim gFirst(nB - 1): ReDim gLast(nB - 1)
    nG = 0: prev = ""
    For i = 0 To nB - 1
        key = bName(i)
        If bKind(i) = "cyl" Then key = Left$(key, InStrRev(key, "_") - 1)
        If bKind(i) = "cyl" And key = prev And nG > 0 Then
            gLast(nG - 1) = i
        Else
            gName(nG) = key: gFirst(nG) = i: gLast(nG) = i: nG = nG + 1
        End If
        prev = IIf(bKind(i) = "cyl", key, "")
    Next i
    Note nG & " bodies after joining each pipe's runs"
End Sub


'==================================================================
' Build: each body a temporary modeler body, then a body of the part
'==================================================================
Private Sub Build()
    Dim i As Long, gi As Long, b As SldWorks.Body2, f As SldWorks.Feature, acc As SldWorks.Body2, res As Variant, e As Long
    Dim trial As SldWorks.Body2, mode As Long, ok As Boolean

    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create a new part. Check the default part template."
    Set swPart = swModel
    Set md = swApp.GetModeler
    Set mu = swApp.GetMathUtility

    ProbeBox
    For gi = 0 To nG - 1
        ' the bend's mitre (user, 28 Nov 2026: no seams, no corners standing out): each run, lengthened past the
        ' vertex by r tan(turn / 2), is cut flush at the plane that bisects the turn, then joined to the pipe so
        ' far. Where the kernel will not join the bodies (error 1058: the mitre's edge lies exactly on the other
        ' cylinder's surface) the pipe is built again from its lengthened runs as they are, the corners standing out
        For mode = 0 To 1
            Set acc = Nothing
            ok = True
            For i = gFirst(gi) To gLast(gi)
                Set b = MakeBody(i)
                If b Is Nothing Then Fail "could not make " & bName(i) & "."
                If Not BoxIs(b, i) Then Fail bName(i) & " came out at " & BoxText(b) & ", expected " & WantText(i) & "."
                If bKind(i) = "cyl" And mode = 0 Then
                    If i > gFirst(gi) Then Set b = MitreCut(b, i - 1, i, False, 0#)
                    If i < gLast(gi) And Not b Is Nothing Then Set b = MitreCut(b, i, i + 1, True, 0#)
                    If b Is Nothing Then
                        Note "  " & gName(gi) & ": " & bName(i) & " is shorter than its mitre asks; built from the lengthened runs"
                        ok = False: Exit For
                    End If
                End If
                If acc Is Nothing Then
                    Set acc = b
                Else
                    Set trial = acc.Copy
                    res = trial.Operations2(SWBODYADD, b, e)
                    If e = swBodyOperationNoError And Not IsEmpty(res) Then
                        If UBound(res) = 0 Then Set acc = res(0) Else ok = False
                    Else
                        ok = False
                    End If
                End If
                If Not ok Then
                    If mode = 1 Then Fail bName(i) & ": the join into " & gName(gi) & " failed (" & e & ")."
                    Note "  " & gName(gi) & ": the mitre join failed at " & bName(i) & " (" & e & "); built again from the lengthened runs"
                    Exit For
                End If
            Next i
            If ok Then Exit For
        Next mode
        If Left$(gName(gi), 8) = "meal_C5_" Then Set acc = FlatEnd(acc, C5_CAP_Z)    ' ends flat on its box's top face
        Set f = swPart.CreateFeatureFromBody3(acc, False, 0)
        If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on " & gName(gi) & "."
        Note "  feature " & gName(gi)
        NameNewBody gi
    Next gi
    Note "built " & nB & " bodies, joined into " & nG
End Sub


Private Function MakeBody(ByVal i As Long) As SldWorks.Body2
    Dim outer As SldWorks.Body2, inner As SldWorks.Body2, res As Variant, e As Long
    Dim b As SldWorks.Body2, t As SldWorks.Body2, k As Long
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
        Case "owedge"
            Set MakeBody = WedgeBody(i)
        Case "cyl"
            Set MakeBody = CylBody(bP(i, 0), bP(i, 1), bP(i, 2), bP(i, 3), bP(i, 4), bP(i, 5), bP(i, 6), bP(i, 7))
    End Select
End Function


' An oriented wedge (the dispersion box). p(i, 0..9): cx, cy (the floor's middle of the run, plan),
' z0 (its floor), ux, uy (the outward unit vector), w (width across), run (along u), H (height),
' slope (deg), flat (the level lead-in on the wall side, before the ramp starts). Built at the origin
' as the box run x w x H (x along u, z from 0), its lower outer part cut away by a plane through the
' floor at `flat` from its wall-side end rising outwards at slope, turned about z to u and moved to
' (cx, cy, z0). The cutter is a big box with its top face on that plane, tilted about its width axis.
' The transforms' row conventions are not trusted: the readings are tried and the one whose cutter
' rises outwards (its highest point on the outer side) and whose wedge lands in the expected extent
' is used.
Private Function WedgeBody(ByVal i As Long) As SldWorks.Body2
    Dim b As SldWorks.Body2, c As SldWorks.Body2, t As SldWorks.Body2, res As Variant, e As Long
    Dim ux As Double, uy As Double, ph As Double, th As Double
    Dim run As Double, wid As Double, hgt As Double, big As Double, flat As Double
    Dim px As Double, py As Double, pz As Double
    Dim k As Long, m As Long, cut As SldWorks.Body2, w2 As SldWorks.Body2

    ux = bP(i, 3): uy = bP(i, 4): wid = bP(i, 5): run = bP(i, 6): hgt = bP(i, 7)
    ph = bP(i, 8) * 3.14159265358979 / 180#: flat = bP(i, 9)
    th = Atn2(uy, ux)
    big = 4# * (run + hgt + wid)

    Set b = BoxBody(-0.5 * run, 0.5 * run, -0.5 * wid, 0.5 * wid, 0#, hgt)
    For k = 0 To 1
        Set c = BoxBody(-big, big, -big, big, -big, 0#)
        c.ApplyTransform RotY(ph, k = 1)
        c.ApplyTransform MoveBy(-0.5 * run + flat, 0#, 0#)
        ' it rises outwards if its highest point lies on the outer side of the bottom edge
        If c.GetExtremePoint(0#, 0#, 1#, px, py, pz) Then
            If px > -0.5 * run + flat Then
                Set t = b.Copy
                res = t.Operations2(SWBODYCUT, c, e)
                If e = swBodyOperationNoError And Not IsEmpty(res) Then
                    If UBound(res) = 0 Then Set cut = res(0)
                End If
                If Not cut Is Nothing Then Exit For
            End If
        End If
    Next k
    If cut Is Nothing Then Fail bName(i) & ": no transform reading gave a cutter rising outwards."
    For m = 0 To 1
        Set w2 = cut.Copy
        w2.ApplyTransform TurnZ(th, m = 1)
        w2.ApplyTransform MoveBy(bP(i, 0), bP(i, 1), bP(i, 2))
        If BoxIs(w2, i) Then Set WedgeBody = w2: Exit Function
    Next m
    Fail bName(i) & ": neither reading of the turn put it at " & WantText(i) & "."
End Function


' The vertex of two runs i and j = i + 1 (their axes' closest approach) and the plane that bisects the turn
' there (normal a_i + a_j). Cuts away of run `b`: (beyond = True) what lies past the plane along the pipe's
' direction at the vertex (the end of run i), or (beyond = False) what lies before it (the start of run j).
Private Function MitreCut(b As SldWorks.Body2, ByVal i As Long, ByVal j As Long, ByVal beyond As Boolean, ByVal back As Double) As SldWorks.Body2
    Dim ax As Double, ay As Double, az As Double, cx As Double, cy As Double, cz As Double
    Dim wx As Double, wy As Double, wz As Double, qa As Double, qb As Double, qc As Double, qd As Double, qe As Double
    Dim den As Double, tt As Double, uu As Double, vx As Double, vy As Double, vz As Double
    Dim nx As Double, ny As Double, nz As Double, nn As Double, sgv As Double
    Dim res As Variant, e1 As Long, k As Long, cut As SldWorks.Body2, hs As SldWorks.Body2
    Dim ux As Double, uy As Double, uz As Double, wvx As Double, wvy As Double, wvz As Double
    Dim px As Double, py As Double, pz As Double, big As Double, t(15) As Double

    ax = bP(i, 3): ay = bP(i, 4): az = bP(i, 5)
    cx = bP(j, 3): cy = bP(j, 4): cz = bP(j, 5)
    ' closest points of the two axes: P = b_i + t a_i, Q = b_j + u a_j
    wx = bP(i, 0) - bP(j, 0): wy = bP(i, 1) - bP(j, 1): wz = bP(i, 2) - bP(j, 2)
    qa = ax * ax + ay * ay + az * az: qb = ax * cx + ay * cy + az * cz: qc = cx * cx + cy * cy + cz * cz
    qd = ax * wx + ay * wy + az * wz: qe = cx * wx + cy * wy + cz * wz
    den = qa * qc - qb * qb
    If Abs(den) < 0.000001 Then Set MitreCut = b: Exit Function        ' straight on: no turn, no cut
    tt = (qb * qe - qc * qd) / den: uu = (qa * qe - qb * qd) / den
    vx = 0.5 * ((bP(i, 0) + tt * ax) + (bP(j, 0) + uu * cx))
    vy = 0.5 * ((bP(i, 1) + tt * ay) + (bP(j, 1) + uu * cy))
    vz = 0.5 * ((bP(i, 2) + tt * az) + (bP(j, 2) + uu * cz))
    nx = ax + cx: ny = ay + cy: nz = az + cz
    nn = Sqr(nx * nx + ny * ny + nz * nz)
    If nn < 0.000001 Then Fail bName(i) & ": the pipe turns back on itself."
    nx = nx / nn: ny = ny / nn: nz = nz / nn
    Note bName(i) & "/" & bName(j) & ": vertex (" & Fmt(vx) & ", " & Fmt(vy) & ", " & Fmt(vz) & "), mitre normal (" & Fmt(nx) & ", " & Fmt(ny) & ", " & Fmt(nz) & ")"
    ' the half-space box covers the side to remove: {(p - V) . n >= 0} past the end of run i,
    ' {(p - V) . n <= 0} before the start of run j. Its local +z is the box's outward normal w.
    ' the start cut may sit `back` m back into the run before it: the two runs overlap by a sliver, so the join
    ' never meets two coincident faces (a body join of those fails)
    If Not beyond And back > 0# Then vx = vx - back * nx: vy = vy - back * ny: vz = vz - back * nz
    sgv = IIf(beyond, -1#, 1#)
    wvx = sgv * nx: wvy = sgv * ny: wvz = sgv * nz
    If Abs(wvz) < 0.9 Then
        ux = wvy: uy = -wvx: uz = 0#                  ' w x z
    Else
        ux = 0#: uy = wvz: uz = -wvy                  ' w x x
    End If
    nn = Sqr(ux * ux + uy * uy + uz * uz): ux = ux / nn: uy = uy / nn: uz = uz / nn
    big = 30#
    For k = 0 To 1
        Set hs = BoxBody(-big, big, -big, big, -2# * big, 0#)
        ' the rotation's rows u, v, w (or its columns): the box's top face has to end up on the plane
        If k = 0 Then
            t(0) = ux: t(1) = uy: t(2) = uz
            t(3) = wvy * uz - wvz * uy: t(4) = wvz * ux - wvx * uz: t(5) = wvx * uy - wvy * ux
            t(6) = wvx: t(7) = wvy: t(8) = wvz
        Else
            t(0) = ux: t(3) = uy: t(6) = uz
            t(1) = wvy * uz - wvz * uy: t(4) = wvz * ux - wvx * uz: t(7) = wvx * uy - wvy * ux
            t(2) = wvx: t(5) = wvy: t(8) = wvz
        End If
        t(9) = vx: t(10) = vy: t(11) = vz: t(12) = 1#
        hs.ApplyTransform mu.CreateTransform(t)
        Note "  reading " & k & ": the box's extreme along w at " & BoxText(hs)
        If hs.GetExtremePoint(wvx, wvy, wvz, px, py, pz) Then
            If Abs((px - vx) * wvx + (py - vy) * wvy + (pz - vz) * wvz) < 0.001 Then
                Set cut = b.Copy
                res = cut.Operations2(SWBODYCUT, hs, e1)
                If e1 = swBodyOperationNoError And Not IsEmpty(res) Then
                    If UBound(res) = 0 Then
                        If res(0).GetMassProperties(1#)(3) < 0.5 * b.GetMassProperties(1#)(3) Then Set MitreCut = Nothing Else Set MitreCut = res(0)
                        Exit Function
                    End If
                End If
                Fail bName(i) & ": the mitre cut failed (" & e1 & ")."
            End If
        End If
    Next k
    Fail bName(i) & ": neither reading of the frame put the cutter's face on the mitre plane."
End Function


' The pipe cut flat at z = zcap: everything under that plane gone (its slanted end, run on past the box's
' top face, ends level on it).
Private Function FlatEnd(b As SldWorks.Body2, ByVal zcap As Double) As SldWorks.Body2
    Dim hs As SldWorks.Body2, t As SldWorks.Body2, res As Variant, e As Long
    Set hs = BoxBody(-100#, 100#, -100#, 100#, zcap - 5#, zcap)
    Set t = b.Copy
    res = t.Operations2(SWBODYCUT, hs, e)
    If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail "the flat end cut failed (" & e & ")."
    If UBound(res) <> 0 Then Fail "the flat end cut gave " & (UBound(res) + 1) & " bodies."
    Set FlatEnd = res(0)
End Function


Private Function Atn2(ByVal y As Double, ByVal x As Double) As Double
    If Abs(x) < 0.000001 Then
        Atn2 = IIf(y > 0#, 1.5707963267949, -1.5707963267949)
    ElseIf x > 0# Then
        Atn2 = Atn(y / x)
    ElseIf y >= 0# Then
        Atn2 = Atn(y / x) + 3.14159265358979
    Else
        Atn2 = Atn(y / x) - 3.14159265358979
    End If
End Function


' A turn about +y by th (or its transpose), and a plain move.
Private Function RotY(ByVal th As Double, ByVal transposed As Boolean) As SldWorks.MathTransform
    Dim t(15) As Double, c As Double, s As Double
    c = Cos(th): s = Sin(th)
    t(0) = c: t(4) = 1#: t(8) = c
    If transposed Then
        t(2) = -s: t(6) = s
    Else
        t(2) = s: t(6) = -s
    End If
    t(12) = 1#
    Set RotY = mu.CreateTransform(t)
End Function


Private Function MoveBy(ByVal dx As Double, ByVal dy As Double, ByVal dz As Double) As SldWorks.MathTransform
    Dim t(15) As Double
    t(0) = 1#: t(4) = 1#: t(8) = 1#
    t(9) = dx: t(10) = dy: t(11) = dz
    t(12) = 1#
    Set MoveBy = mu.CreateTransform(t)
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
Private Sub NameNewBody(ByVal gi As Long)
    Dim bodies As Variant, body As SldWorks.Body2, found As SldWorks.Body2
    Dim k As Long, n As Long
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "no body after making " & gName(gi) & "."
    If UBound(bodies) + 1 <> gi + 1 Then _
        Fail "after " & gName(gi) & " the part has " & (UBound(bodies) + 1) & " bodies, expected " & (gi + 1) & " (a body merged)."
    For k = 0 To UBound(bodies)
        Set body = bodies(k)
        If Not IsTaken(body.Name, gi) Then Set found = body: n = n + 1
    Next k
    If n <> 1 Then Fail n & " unnamed bodies after " & gName(gi) & ", expected 1."
    found.Name = gName(gi)
    If found.Name <> gName(gi) Then Fail "a body did not take the name " & gName(gi) & "."
    PaintBody found, bRGB(gFirst(gi), 0), bRGB(gFirst(gi), 1), bRGB(gFirst(gi), 2)
End Sub


Private Function IsTaken(ByVal nm As String, ByVal upTo As Long) As Boolean
    Dim j As Long
    For j = 0 To upTo - 1
        If nm = gName(j) Then IsTaken = True: Exit Function
    Next j
End Function


'==================================================================
' Verify: each body once, its volume and its exact extent
'==================================================================
Private Sub Verify()
    Dim bodies As Variant, body As SldWorks.Body2, mp As Variant
    Dim gi As Long, i As Long, k As Long, hit As Long, vSum As Double, vG As Double, vMax As Double
    Dim lo(2) As Double, hi(2) As Double, x As Variant, ok As Boolean
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "the part has no solid body."
    If UBound(bodies) + 1 <> nG Then Fail "the part has " & (UBound(bodies) + 1) & " bodies, not " & nG & "."
    For gi = 0 To nG - 1
        vG = 0#: vMax = 0#
        For k = 0 To 2: lo(k) = 1E+30: hi(k) = -1E+30: Next k
        For i = gFirst(gi) To gLast(gi)
            vG = vG + bV(i)
            If bV(i) > vMax Then vMax = bV(i)
            For k = 0 To 2
                If bBox(i, k) < lo(k) Then lo(k) = bBox(i, k)
                If bBox(i, 3 + k) > hi(k) Then hi(k) = bBox(i, 3 + k)
            Next k
        Next i
        hit = 0
        For k = 0 To UBound(bodies)
            Set body = bodies(k)
            If body.Name = gName(gi) Then
                hit = hit + 1
                mp = body.GetMassProperties(1#)
                If gFirst(gi) = gLast(gi) Then
                    If Abs(mp(3) - vG) > VOL_TOL * vG Then Fail gName(gi) & " is " & Fmt(mp(3)) & " m3, expected " & Fmt(vG) & " m3."
                Else
                    ' the joined runs overlap at the bends (a run is lengthened by r tan(turn / 2)): the union is
                    ' under the sum of the runs, over the largest, and within a few percent of the sum
                    If mp(3) > vG * (1# + VOL_TOL) Or mp(3) < 0.9 * vG Or mp(3) < vMax Then _
                        Fail gName(gi) & " is " & Fmt(mp(3)) & " m3 joined, its runs add to " & Fmt(vG) & " m3."
                End If
                x = ExactBox(body)
                ok = True
                For i = 0 To 2
                    If gFirst(gi) = gLast(gi) Then
                        If Abs(x(i) - lo(i)) > BOX_TOL Or Abs(x(3 + i) - hi(i)) > BOX_TOL Then ok = False
                    Else
                        ' joined at the mitres: inside the runs' joint box (their lengthened caps are cut flush),
                        ' and as long as it in every direction but the bends' own
                        If x(i) < lo(i) - BOX_TOL Or x(3 + i) > hi(i) + BOX_TOL Then ok = False
                        If (x(3 + i) - x(i)) < 0.9 * (hi(i) - lo(i)) Then ok = False
                    End If
                Next i
                If Not ok Then Fail gName(gi) & " sits at " & BoxText(body) & ", expected x " & Fmt(lo(0)) & " .. " & Fmt(hi(0)) & _
                    ", y " & Fmt(lo(1)) & " .. " & Fmt(hi(1)) & ", z " & Fmt(lo(2)) & " .. " & Fmt(hi(2)) & "."
                vSum = vSum + mp(3)
                Note "body " & gName(gi) & " (" & bKind(gFirst(gi)) & ", " & (gLast(gi) - gFirst(gi) + 1) & " run(s)): " & Fmt(mp(3)) & " m3 (runs " & Fmt(vG) & ")"
            End If
        Next k
        If hit <> 1 Then Fail hit & " bodies named " & gName(gi) & ", expected 1."
    Next gi
    Note nG & " bodies, each its volume and extent; " & Fmt(vSum) & " m3 in all"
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
    Err.Raise vbObjectError + 1, "meal_pipes", msg
End Sub


Private Function LogPath() As String
    If logName = "" Then logName = PART_NAME & "_build.log"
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
