Attribute VB_Name = "riser_wall"
'==================================================================
' Riser WALL (R2, R3, R4) as the twin models it  ->  SLDPRT + STEP (AP214)
'
' NOT a CFD input (the gas volume is cyclone.bas's riser inlet). R(k)
' carries the stack of the cyclone it feeds, C(k) (yaml risers.R<k>.
' lining_of; plant_geometry.riser_lining; physics/shell.py preheater_C<k>;
' user, 30 Nov 2026): castable, calcium-silicate board, steel casing,
' outward from the riser's flow bore. Built in C(k)'s own frame (as
' cyclone.bas and cyclone_wall.bas), so it sits on the C(k) slot of the
' plant assembly. Each layer is the region between two nested solids
'
'   S_0   the riser inlet's flow volume above C(k+1)'s roof
'   S_i   S_0 offset outward (mitred) by the cumulative thickness T_i
'
'   S_i = (cylinder_i  INTERSECT  roof cap_i)  UNION  (side_i  INTERSECT  plan_i)
'
'   cylinder_i  the riser, radius r + T_i, from z_bot up past the roof
'   roof cap_i  the half-space under the inclined roof (offset T_i), as a
'               prism of its side outline (the roof tilts about y only)
'   side_i      the inclined duct's side outline in the plane y = y_mid
'               (riser axis, roof, the roofs' mitre, the level roof, the
'               face x = -L, the inclined floor), each line moved T_i out
'   plan_i      its plan on the plane z = z_bot (the riser's width, the
'               taper, the level duct's W), each side moved T_i out
'
' Joints (plant_geometry.riser_wall_solids): cut square at the level
' duct's face x = -L, where C(k)'s cyclone_wall leaves its inlet open; at
' the foot z_bot = C(k+1)'s roof outer face. Not lined here: the inclined
' floor's mitre wedge in front of the face (cyclone_wall's floor layers
' stand in that flow; reported, overlap_front). Not modelled: anchors,
' expansion joints, build-up, the transition's abrasion lining.
'
' R1 (entry r1, plant_geometry.riser_wall_r1_solids) is built differently, in
' the twin's frame: see BuildR1 / MakeLayersR1 (pieces offset as piece + outward
' shell in its own slab, tori at the kinked joints, the feed holes cut out).
'
' SI ONLY. The SolidWorks API is always metres and radians.
'
' To run: python3 tools/sw_run.py riser_wall_solid.r4 (or .r1, .r2, .r3) from
' WSL, or import this .bas in SolidWorks' VBA editor and run r1 .. r4.
' Outputs geometry\output\2500\riser_wall_R<k>.SLDPRT, .step and
' riser_wall_R<k>_build.log.
'==================================================================

Option Explicit

Const LINE_KEY As String = "2500"

' BEGIN GENERATED (tools/gen_geometry.py) -- do not edit by hand.
' From geometry/plant_geometry.yaml through geometry/plant_geometry.py;
' change the source and run: python3 tools/gen_geometry.py
Const R2_XR                        As Double  = -4.95988     ' the riser's axis, x (C2's frame) [m] [derived]
Const R2_YM                        As Double  = 4.656        ' the riser's axis and the duct's middle, y [m] [derived]
Const R2_XFACE                     As Double  = -2#          ' the level duct's face: the joint with C2's cyclone_wall [m] [derived]
Const R2_ZBOT                      As Double  = -0.268       ' the layers' foot: C3's roof outer face [m] [derived]
Const R2_T1                        As Double  = 0.114        ' castable (C2's stack) [m] [derived]
Const R2_T2                        As Double  = 0.178        ' castable + board [m] [derived]
Const R2_T3                        As Double  = 0.188        ' castable + board + steel casing [m] [derived]
Const R2_RHO0                      As Double  = 1.575        ' S_0: the cylinder's radius [m] [derived]
Const R2_ZTOP0                     As Double  = 13.6         ' S_0: the level roof, offset [m] [derived]
Const R2_SIDE0                     As String  = "-4.95988,6.535957,-4.95988,11.344283,-2.704163,13.6,-2,13.6,-2,10.2,-1.295837,10.2" ' S_0: the side outline x, z (plane y = y_mid)
Const R2_CAP0                      As String  = "-7.53488,-1.268,-2.38488,-1.268,-2.38488,13.919283,-7.53488,8.769283" ' S_0: the roof cap x, z (the cylinder under the inclined roof)
Const R2_PLAN0                     As String  = "-4.95988,6.231,-3.38488,6.231,-2.704163,6.112,-1.217965,6.112,-1.217965,3.2,-2.704163,3.2,-3.38488,3.081,-4.95988,3.081" ' S_0: the plan outline x, y (plane z = z_bot)
Const R2_BOX0                      As String  = "-6.53488,3.081,-0.268,-1.217965,6.231,13.6" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const R2_RHO1                      As Double  = 1.689        ' S_1: the cylinder's radius [m] [derived]
Const R2_ZTOP1                     As Double  = 13.714       ' S_1: the level roof, offset [m] [derived]
Const R2_SIDE1                     As String  = "-4.95988,6.374737,-4.95988,11.505504,-2.751383,13.714,-2,13.714,-2,10.2,-1.217965,10.2,-1.217965,10.086,-1.248617,10.086" ' S_1: the side outline x, z (plane y = y_mid)
Const R2_CAP1                      As String  = "-7.64888,-1.268,-2.27088,-1.268,-2.27088,14.194504,-7.64888,8.816504" ' S_1: the roof cap x, z (the cylinder under the inclined roof)
Const R2_PLAN1                     As String  = "-4.95988,6.345,-3.37499,6.345,-2.694274,6.226,-1.217965,6.226,-1.217965,3.086,-2.694274,3.086,-3.37499,2.967,-4.95988,2.967" ' S_1: the plan outline x, y (plane z = z_bot)
Const R2_BOX1                      As String  = "-6.64888,2.967,-0.268,-1.217965,6.345,13.714" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const R2_RHO2                      As Double  = 1.753        ' S_2: the cylinder's radius [m] [derived]
Const R2_ZTOP2                     As Double  = 13.778       ' S_2: the level roof, offset [m] [derived]
Const R2_SIDE2                     As String  = "-4.95988,6.284227,-4.95988,11.596013,-2.777893,13.778,-2,13.778,-2,10.2,-1.217965,10.2,-1.217965,10.022,-1.222107,10.022" ' S_2: the side outline x, z (plane y = y_mid)
Const R2_CAP2                      As String  = "-7.71288,-1.268,-2.20688,-1.268,-2.20688,14.349013,-7.71288,8.843013" ' S_2: the roof cap x, z (the cylinder under the inclined roof)
Const R2_PLAN2                     As String  = "-4.95988,6.409,-3.369438,6.409,-2.688722,6.29,-1.217965,6.29,-1.217965,3.022,-2.688722,3.022,-3.369438,2.903,-4.95988,2.903" ' S_2: the plan outline x, y (plane z = z_bot)
Const R2_BOX2                      As String  = "-6.71288,2.903,-0.268,-1.217965,6.409,13.778" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const R2_RHO3                      As Double  = 1.763        ' S_3: the cylinder's radius [m] [derived]
Const R2_ZTOP3                     As Double  = 13.788       ' S_3: the level roof, offset [m] [derived]
Const R2_SIDE3                     As String  = "-4.95988,6.270085,-4.95988,11.610156,-2.782035,13.788,-2,13.788,-2,10.2,-1.217965,10.2,-1.217965,10.012" ' S_3: the side outline x, z (plane y = y_mid)
Const R2_CAP3                      As String  = "-7.72288,-1.268,-2.19688,-1.268,-2.19688,14.373156,-7.72288,8.847156" ' S_3: the roof cap x, z (the cylinder under the inclined roof)
Const R2_PLAN3                     As String  = "-4.95988,6.419,-3.368571,6.419,-2.687854,6.3,-1.217965,6.3,-1.217965,3.012,-2.687854,3.012,-3.368571,2.893,-4.95988,2.893" ' S_3: the plan outline x, y (plane z = z_bot)
Const R2_BOX3                      As String  = "-6.72288,2.893,-0.268,-1.217965,6.419,13.788" ' S_3: outer box x0, y0, z0, x1, y1, z1
Const R2_V_CASTABLE                As Double  = 17.444725    ' castable: S_k - S_(k-1) [m3] [derived]
Const R2_V_BOARD                   As Double  = 10.332281    ' board: S_k - S_(k-1) [m3] [derived]
Const R2_V_STEEL                   As Double  = 1.649414     ' steel_shell: S_k - S_(k-1) [m3] [derived]
Const R2_FB_SIDE                   As String  = "4.656,0.150659,3.081,0.150659,1.832375,2.313341,4.656,2.313341" ' the meal's dispersion box hole tool y, z (plane x = the riser's axis)
Const R2_FB_W                      As Double  = 1.83276      ' its width across, x [m] [derived]
Const R3_XR                        As Double  = -4.95988     ' the riser's axis, x (C3's frame) [m] [derived]
Const R3_YM                        As Double  = 4.656        ' the riser's axis and the duct's middle, y [m] [derived]
Const R3_XFACE                     As Double  = -2#          ' the level duct's face: the joint with C3's cyclone_wall [m] [derived]
Const R3_ZBOT                      As Double  = -0.21        ' the layers' foot: C4's roof outer face [m] [derived]
Const R3_T1                        As Double  = 0.146        ' castable (C3's stack) [m] [derived]
Const R3_T2                        As Double  = 0.222        ' castable + board [m] [derived]
Const R3_T3                        As Double  = 0.232        ' castable + board + steel casing [m] [derived]
Const R3_RHO0                      As Double  = 1.575        ' S_0: the cylinder's radius [m] [derived]
Const R3_ZTOP0                     As Double  = 13.6         ' S_0: the level roof, offset [m] [derived]
Const R3_SIDE0                     As String  = "-4.95988,6.535957,-4.95988,11.344283,-2.704163,13.6,-2,13.6,-2,10.2,-1.295837,10.2" ' S_0: the side outline x, z (plane y = y_mid)
Const R3_CAP0                      As String  = "-7.53488,-1.21,-2.38488,-1.21,-2.38488,13.919283,-7.53488,8.769283" ' S_0: the roof cap x, z (the cylinder under the inclined roof)
Const R3_PLAN0                     As String  = "-4.95988,6.231,-3.38488,6.231,-2.704163,6.112,-1.199739,6.112,-1.199739,3.2,-2.704163,3.2,-3.38488,3.081,-4.95988,3.081" ' S_0: the plan outline x, y (plane z = z_bot)
Const R3_BOX0                      As String  = "-6.53488,3.081,-0.21,-1.199739,6.231,13.6" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const R3_RHO1                      As Double  = 1.721        ' S_1: the cylinder's radius [m] [derived]
Const R3_ZTOP1                     As Double  = 13.746       ' S_1: the level roof, offset [m] [derived]
Const R3_SIDE1                     As String  = "-4.95988,6.329482,-4.95988,11.550759,-2.764638,13.746,-2,13.746,-2,10.2,-1.199739,10.2,-1.199739,10.054,-1.235362,10.054" ' S_1: the side outline x, z (plane y = y_mid)
Const R3_CAP1                      As String  = "-7.68088,-1.21,-2.23888,-1.21,-2.23888,14.271759,-7.68088,8.829759" ' S_1: the roof cap x, z (the cylinder under the inclined roof)
Const R3_PLAN1                     As String  = "-4.95988,6.377,-3.372214,6.377,-2.691498,6.258,-1.199739,6.258,-1.199739,3.054,-2.691498,3.054,-3.372214,2.935,-4.95988,2.935" ' S_1: the plan outline x, y (plane z = z_bot)
Const R3_BOX1                      As String  = "-6.68088,2.935,-0.21,-1.199739,6.377,13.746" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const R3_RHO2                      As Double  = 1.797        ' S_2: the cylinder's radius [m] [derived]
Const R3_ZTOP2                     As Double  = 13.822       ' S_2: the level roof, offset [m] [derived]
Const R3_SIDE2                     As String  = "-4.95988,6.222002,-4.95988,11.658239,-2.796118,13.822,-2,13.822,-2,10.2,-1.199739,10.2,-1.199739,9.978,-1.203882,9.978" ' S_2: the side outline x, z (plane y = y_mid)
Const R3_CAP2                      As String  = "-7.75688,-1.21,-2.16288,-1.21,-2.16288,14.455239,-7.75688,8.861239" ' S_2: the roof cap x, z (the cylinder under the inclined roof)
Const R3_PLAN2                     As String  = "-4.95988,6.453,-3.365621,6.453,-2.684905,6.334,-1.199739,6.334,-1.199739,2.978,-2.684905,2.978,-3.365621,2.859,-4.95988,2.859" ' S_2: the plan outline x, y (plane z = z_bot)
Const R3_BOX2                      As String  = "-6.75688,2.859,-0.21,-1.199739,6.453,13.822" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const R3_RHO3                      As Double  = 1.807        ' S_3: the cylinder's radius [m] [derived]
Const R3_ZTOP3                     As Double  = 13.832       ' S_3: the level roof, offset [m] [derived]
Const R3_SIDE3                     As String  = "-4.95988,6.20786,-4.95988,11.672381,-2.800261,13.832,-2,13.832,-2,10.2,-1.199739,10.2,-1.199739,9.968" ' S_3: the side outline x, z (plane y = y_mid)
Const R3_CAP3                      As String  = "-7.76688,-1.21,-2.15288,-1.21,-2.15288,14.479381,-7.76688,8.865381" ' S_3: the roof cap x, z (the cylinder under the inclined roof)
Const R3_PLAN3                     As String  = "-4.95988,6.463,-3.364754,6.463,-2.684037,6.344,-1.199739,6.344,-1.199739,2.968,-2.684037,2.968,-3.364754,2.849,-4.95988,2.849" ' S_3: the plan outline x, y (plane z = z_bot)
Const R3_BOX3                      As String  = "-6.76688,2.849,-0.21,-1.199739,6.463,13.832" ' S_3: outer box x0, y0, z0, x1, y1, z1
Const R3_V_CASTABLE                As Double  = 22.483282    ' castable: S_k - S_(k-1) [m3] [derived]
Const R3_V_BOARD                   As Double  = 12.49907     ' board: S_k - S_(k-1) [m3] [derived]
Const R3_V_STEEL                   As Double  = 1.685158     ' steel_shell: S_k - S_(k-1) [m3] [derived]
Const R3_FB_SIDE                   As String  = "4.656,0.170554,3.081,0.170554,1.788375,2.409446,4.656,2.409446" ' the meal's dispersion box hole tool y, z (plane x = the riser's axis)
Const R3_FB_W                      As Double  = 1.83276      ' its width across, x [m] [derived]
Const R4_XR                        As Double  = -4.95988     ' the riser's axis, x (C4's frame) [m] [derived]
Const R4_YM                        As Double  = 4.656        ' the riser's axis and the duct's middle, y [m] [derived]
Const R4_XFACE                     As Double  = -2#          ' the level duct's face: the joint with C4's cyclone_wall [m] [derived]
Const R4_ZBOT                      As Double  = -0.16        ' the layers' foot: C5's roof outer face [m] [derived]
Const R4_T1                        As Double  = 0.18         ' castable (C4's stack) [m] [derived]
Const R4_T2                        As Double  = 0.28         ' castable + board [m] [derived]
Const R4_T3                        As Double  = 0.29         ' castable + board + steel casing [m] [derived]
Const R4_RHO0                      As Double  = 1.625        ' S_0: the cylinder's radius [m] [derived]
Const R4_ZTOP0                     As Double  = 13.6         ' S_0: the level roof, offset [m] [derived]
Const R4_SIDE0                     As String  = "-4.95988,6.535957,-4.95988,11.344283,-2.704163,13.6,-2,13.6,-2,10.2,-1.295837,10.2" ' S_0: the side outline x, z (plane y = y_mid)
Const R4_CAP0                      As String  = "-7.58488,-1.16,-2.33488,-1.16,-2.33488,13.969283,-7.58488,8.719283" ' S_0: the roof cap x, z (the cylinder under the inclined roof)
Const R4_PLAN0                     As String  = "-4.95988,6.281,-3.33488,6.281,-2.704163,6.112,-1.175715,6.112,-1.175715,3.2,-2.704163,3.2,-3.33488,3.031,-4.95988,3.031" ' S_0: the plan outline x, y (plane z = z_bot)
Const R4_BOX0                      As String  = "-6.58488,3.031,-0.16,-1.175715,6.281,13.6" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const R4_RHO1                      As Double  = 1.805        ' S_1: the cylinder's radius [m] [derived]
Const R4_ZTOP1                     As Double  = 13.78        ' S_1: the level roof, offset [m] [derived]
Const R4_SIDE1                     As String  = "-4.95988,6.281399,-4.95988,11.598842,-2.778721,13.78,-2,13.78,-2,10.2,-1.175715,10.2,-1.175715,10.02,-1.221279,10.02" ' S_1: the side outline x, z (plane y = y_mid)
Const R4_CAP1                      As String  = "-7.76488,-1.16,-2.15488,-1.16,-2.15488,14.403842,-7.76488,8.793842" ' S_1: the roof cap x, z (the cylinder under the inclined roof)
Const R4_PLAN1                     As String  = "-4.95988,6.461,-3.311182,6.461,-2.680466,6.292,-1.175715,6.292,-1.175715,3.02,-2.680466,3.02,-3.311182,2.851,-4.95988,2.851" ' S_1: the plan outline x, y (plane z = z_bot)
Const R4_BOX1                      As String  = "-6.76488,2.851,-0.16,-1.175715,6.461,13.78" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const R4_RHO2                      As Double  = 1.905        ' S_2: the cylinder's radius [m] [derived]
Const R4_ZTOP2                     As Double  = 13.88        ' S_2: the level roof, offset [m] [derived]
Const R4_SIDE2                     As String  = "-4.95988,6.139978,-4.95988,11.740263,-2.820143,13.88,-2,13.88,-2,10.2,-1.175715,10.2,-1.175715,9.92,-1.179857,9.92" ' S_2: the side outline x, z (plane y = y_mid)
Const R4_CAP2                      As String  = "-7.86488,-1.16,-2.05488,-1.16,-2.05488,14.645263,-7.86488,8.835263" ' S_2: the roof cap x, z (the cylinder under the inclined roof)
Const R4_PLAN2                     As String  = "-4.95988,6.561,-3.298017,6.561,-2.6673,6.392,-1.175715,6.392,-1.175715,2.92,-2.6673,2.92,-3.298017,2.751,-4.95988,2.751" ' S_2: the plan outline x, y (plane z = z_bot)
Const R4_BOX2                      As String  = "-6.86488,2.751,-0.16,-1.175715,6.561,13.88" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const R4_RHO3                      As Double  = 1.915        ' S_3: the cylinder's radius [m] [derived]
Const R4_ZTOP3                     As Double  = 13.89        ' S_3: the level roof, offset [m] [derived]
Const R4_SIDE3                     As String  = "-4.95988,6.125835,-4.95988,11.754405,-2.824285,13.89,-2,13.89,-2,10.2,-1.175715,10.2,-1.175715,9.91" ' S_3: the side outline x, z (plane y = y_mid)
Const R4_CAP3                      As String  = "-7.87488,-1.16,-2.04488,-1.16,-2.04488,14.669405,-7.87488,8.839405" ' S_3: the roof cap x, z (the cylinder under the inclined roof)
Const R4_PLAN3                     As String  = "-4.95988,6.571,-3.2967,6.571,-2.665984,6.402,-1.175715,6.402,-1.175715,2.91,-2.665984,2.91,-3.2967,2.741,-4.95988,2.741" ' S_3: the plan outline x, y (plane z = z_bot)
Const R4_BOX3                      As String  = "-6.87488,2.741,-0.16,-1.175715,6.571,13.89" ' S_3: outer box x0, y0, z0, x1, y1, z1
Const R4_V_CASTABLE                As Double  = 28.566848    ' castable: S_k - S_(k-1) [m3] [derived]
Const R4_V_BOARD                   As Double  = 17.189277    ' board: S_k - S_(k-1) [m3] [derived]
Const R4_V_STEEL                   As Double  = 1.770733     ' steel_shell: S_k - S_(k-1) [m3] [derived]
Const R4_FB_SIDE                   As String  = "4.656,0.170324,6.281,0.170324,7.631625,2.509676,4.656,2.509676" ' the meal's dispersion box hole tool y, z (plane x = the riser's axis)
Const R4_FB_W                      As Double  = 1.83276      ' its width across, x [m] [derived]
Const R1_T1                        As Double  = 0.114        ' castable (C1's stack) [m] [derived]
Const R1_T2                        As Double  = 0.164        ' castable + board [m] [derived]
Const R1_T3                        As Double  = 0.174        ' castable + board + steel casing [m] [derived]
Const R1_RT                        As Double  = 1.575        ' the trunk's (R1's) bore radius [m] [derived]
Const R1_RB                        As Double  = 1.113693     ' a branch's bore radius [m] [derived]
Const R1_RBEND                     As Double  = 2.227386     ' the branch bend's centreline radius [m] [derived]
Const R1_B                         As Double  = 1.613693     ' each branch from the mirror plane, x [m] [derived]
Const R1_YB                        As Double  = -6.727386    ' the trunk's and the branches' axes, y [m] [derived]
Const R1_ZLO                       As Double  = -8.029386    ' the trunk's sketch, past the cut [m] [derived]
Const R1_ZCUT                      As Double  = -7.529386    ' the foot: C2's roof outer face [m] [derived]
Const R1_ZSPLIT                    As Double  = -1.862386    ' R1's top: the Y starts [m] [derived]
Const R1_ZBRANCH                   As Double  = 0.212614     ' the branches' floor: the Y ends [m] [derived]
Const R1_ZBEND                     As Double  = 7.712614     ' the bends start [m] [derived]
Const R1_YTRANS                    As Double  = -4.5         ' the bends end, the transitions start (the bend's axis), y [m] [derived]
Const R1_YFACE                     As Double  = -3#          ' C1's inlet face: the joint with its cyclone_wall, y [m] [derived]
Const R1_YHI                       As Double  = -2.5         ' the stubs past the face, y [m] [derived]
Const R1_DX0                       As Double  = 1.183693     ' C1 A's duct: x min [m] [derived]
Const R1_DX1                       As Double  = 2.043693     ' x max [m] [derived]
Const R1_DZ0                       As Double  = 8.44         ' z min [m] [derived]
Const R1_DZ1                       As Double  = 11.44        ' z max [m] [derived]
Const R1_DZC                       As Double  = 9.94         ' its centre, z [m] [derived]
Const R1_BOX_SIDE                  As String  = "-6.727386,3.912406,-7.84108,3.912406,-8.76508,5.512821,-6.727386,5.512821" ' the dispersion box's hole tool y, z (plane x = +-b), from the branch's axis out
Const R1_BOX_W                     As Double  = 1.296        ' its width across, x [m] [derived]
Const R1_BOX_ZTOP                  As Double  = 5.512821     ' its top: the meal pipe stands on it [m] [derived]
Const R1_PIPE_Y                    As Double  = -8.39008     ' the meal pipe's axis, y [m] [derived]
Const R1_PIPE_R                    As Double  = 0.3          ' its radius [m] [derived]
Const R1_PIPE_RISE                 As Double  = 1#           ' its rise over the box [m] [derived]
Const R1_V0_LO                     As Double  = 156.415159   ' S_0 (cut) at least: the transitions as their smaller end prism [m3] [derived]
Const R1_V0_HI                     As Double  = 160.364829   ' S_0 (cut) at most: the larger end prism [m3] [derived]
Const R1_EST_CASTABLE              As Double  = 32.649628    ' thin-shell estimate of the layer, before the feed holes [m3] [derived]
Const R1_EST_BOARD                 As Double  = 15.03268     ' thin-shell estimate of the layer, before the feed holes [m3] [derived]
Const R1_EST_STEEL                 As Double  = 3.058682     ' thin-shell estimate of the layer, before the feed holes [m3] [derived]
Const R1_BOX0                      As String  = "-2.727386,-8.302386,-7.529386,2.727386,-3,11.44" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const R1_BOX1                      As String  = "-2.841386,-8.416386,-7.529386,2.841386,-3,11.554" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const R1_BOX2                      As String  = "-2.891386,-8.466386,-7.529386,2.891386,-3,11.604" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const R1_BOX3                      As String  = "-2.901386,-8.476386,-7.529386,2.901386,-3,11.614" ' S_3: outer box x0, y0, z0, x1, y1, z1
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"

Const VOL_TOL  As Double = 0.002   ' relative: planes and cylinders only, exact in closed form
Const BOX_TOL  As Double = 0.003   ' absolute [m]
Const DIR_TOL  As Double = 0.000001
Const PLANE_TOL As Double = 0.000001
Const PI As Double = 3.14159265358979
Const R1_TOL As Double = 0.06    ' relative, R1's layers against the thin-shell estimate
Const R1_MITRE As Double = 0.2   ' R1: the shells' mitre past the round offset at the kinked joints, at most this x T

Dim swApp   As SldWorks.SldWorks
Dim swModel As SldWorks.ModelDoc2
Dim swPart  As SldWorks.PartDoc
Dim swFeat  As SldWorks.FeatureManager
Dim swSkMgr As SldWorks.SketchManager

Dim oldVerify As Boolean, oldInputDim As Boolean, prefsTouched As Boolean
Dim uSign As Double, vSign As Double
Dim uSignY As Double, vSignY As Double      ' the plane y = y_mid (side outlines, roof caps)
Dim uSignZ As Double, vSignZ As Double      ' the plane z = z_bot (circles, plans)
Dim wRef As Double
Dim wRefSet As Boolean

Dim exportPrefsTouched As Boolean
Dim oldStepAP As Long, oldStepAppear As Boolean

' the case (R2, R3 or R4)
Dim cName As String
Dim cXr As Double, cYm As Double, cXFace As Double, cZBot As Double, cT(3) As Double
Dim cRho(3) As Double, cZTop(3) As Double
Dim cSide(3) As String, cCap(3) As String, cPlan(3) As String, cBox(3) As String
Dim cV(2) As Double
Dim cFbSide As String, cFbW As Double            ' R2-R4: the meal's dispersion box hole
Dim volTol As Double                        ' R2-R4: VOL_TOL (exact); R1: against a thin-shell estimate

' the layers, as they end up
Dim lName(2) As String
Dim lRGB(2, 2) As Double

Dim usedName(59) As String
Dim nUsed As Long

Dim buildLog As String
Dim phase As String


'==================================================================
' main, and one entry per riser
'==================================================================
Sub r1(): Run "R1": End Sub
Sub r2(): Run "R2": End Sub
Sub r3(): Run "R3": End Sub
Sub r4(): Run "R4": End Sub
Sub main(): Run "R4": End Sub

Private Sub Run(ByVal nm As String)

    Dim why As String

    cName = nm
    buildLog = ""
    nUsed = 0
    phase = "starting up"
    On Error GoTo Failed

    Set swApp = Application.SldWorks
    If swApp Is Nothing Then Fail "SolidWorks is not running."

    phase = "reading the case"
    SelectCase
    phase = "building the pieces"
    If cName = "R1" Then BuildR1 Else Build
    phase = "making the layers"
    If cName = "R1" Then MakeLayersR1 Else MakeLayers
    phase = "checking the layers"
    CheckAll
    phase = "exporting"
    ExportFiles

    Restore
    WriteLog PartName() & " built, verified and exported"
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PartName() & " built, verified and exported." & vbLf & vbLf & buildLog, vbInformation, "Riser wall"
    End If
    Exit Sub

Failed:
    why = Err.Description
    Restore
    WriteLog PartName() & " ABORTED while " & phase & ": " & why
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PartName() & " ABORTED -- nothing was exported." & vbLf & vbLf & _
               "while " & phase & ":" & vbLf & why & vbLf & vbLf & buildLog, vbCritical, "Riser wall"
    End If
End Sub


Private Function PartName() As String
    PartName = "riser_wall_" & cName
End Function


'==================================================================
' The case: the generated values of R2, R3 or R4
'==================================================================
Private Sub SelectCase()
    volTol = VOL_TOL
    Select Case cName
    Case "R1"
        ' the offsets are round (Body2.MakeOffset): no closed form, a thin-shell estimate within R1_TOL; the
        ' feed holes come out of the layers after it, so the estimate is checked before them (CheckLayerR1)
        cT(0) = 0#: cT(1) = R1_T1: cT(2) = R1_T2: cT(3) = R1_T3
        cBox(0) = R1_BOX0: cBox(1) = R1_BOX1: cBox(2) = R1_BOX2: cBox(3) = R1_BOX3
        cV(0) = R1_EST_CASTABLE: cV(1) = R1_EST_BOARD: cV(2) = R1_EST_STEEL
        volTol = R1_TOL
    Case "R2"
        cXr = R2_XR: cYm = R2_YM: cXFace = R2_XFACE: cZBot = R2_ZBOT
        cT(0) = 0#: cT(1) = R2_T1: cT(2) = R2_T2: cT(3) = R2_T3
        cRho(0) = R2_RHO0: cRho(1) = R2_RHO1: cRho(2) = R2_RHO2: cRho(3) = R2_RHO3
        cZTop(0) = R2_ZTOP0: cZTop(1) = R2_ZTOP1: cZTop(2) = R2_ZTOP2: cZTop(3) = R2_ZTOP3
        cSide(0) = R2_SIDE0: cSide(1) = R2_SIDE1: cSide(2) = R2_SIDE2: cSide(3) = R2_SIDE3
        cCap(0) = R2_CAP0: cCap(1) = R2_CAP1: cCap(2) = R2_CAP2: cCap(3) = R2_CAP3
        cPlan(0) = R2_PLAN0: cPlan(1) = R2_PLAN1: cPlan(2) = R2_PLAN2: cPlan(3) = R2_PLAN3
        cBox(0) = R2_BOX0: cBox(1) = R2_BOX1: cBox(2) = R2_BOX2: cBox(3) = R2_BOX3
        cV(0) = R2_V_CASTABLE: cV(1) = R2_V_BOARD: cV(2) = R2_V_STEEL
        cFbSide = R2_FB_SIDE: cFbW = R2_FB_W
    Case "R3"
        cXr = R3_XR: cYm = R3_YM: cXFace = R3_XFACE: cZBot = R3_ZBOT
        cT(0) = 0#: cT(1) = R3_T1: cT(2) = R3_T2: cT(3) = R3_T3
        cRho(0) = R3_RHO0: cRho(1) = R3_RHO1: cRho(2) = R3_RHO2: cRho(3) = R3_RHO3
        cZTop(0) = R3_ZTOP0: cZTop(1) = R3_ZTOP1: cZTop(2) = R3_ZTOP2: cZTop(3) = R3_ZTOP3
        cSide(0) = R3_SIDE0: cSide(1) = R3_SIDE1: cSide(2) = R3_SIDE2: cSide(3) = R3_SIDE3
        cCap(0) = R3_CAP0: cCap(1) = R3_CAP1: cCap(2) = R3_CAP2: cCap(3) = R3_CAP3
        cPlan(0) = R3_PLAN0: cPlan(1) = R3_PLAN1: cPlan(2) = R3_PLAN2: cPlan(3) = R3_PLAN3
        cBox(0) = R3_BOX0: cBox(1) = R3_BOX1: cBox(2) = R3_BOX2: cBox(3) = R3_BOX3
        cV(0) = R3_V_CASTABLE: cV(1) = R3_V_BOARD: cV(2) = R3_V_STEEL
        cFbSide = R3_FB_SIDE: cFbW = R3_FB_W
    Case "R4"
        cXr = R4_XR: cYm = R4_YM: cXFace = R4_XFACE: cZBot = R4_ZBOT
        cT(0) = 0#: cT(1) = R4_T1: cT(2) = R4_T2: cT(3) = R4_T3
        cRho(0) = R4_RHO0: cRho(1) = R4_RHO1: cRho(2) = R4_RHO2: cRho(3) = R4_RHO3
        cZTop(0) = R4_ZTOP0: cZTop(1) = R4_ZTOP1: cZTop(2) = R4_ZTOP2: cZTop(3) = R4_ZTOP3
        cSide(0) = R4_SIDE0: cSide(1) = R4_SIDE1: cSide(2) = R4_SIDE2: cSide(3) = R4_SIDE3
        cCap(0) = R4_CAP0: cCap(1) = R4_CAP1: cCap(2) = R4_CAP2: cCap(3) = R4_CAP3
        cPlan(0) = R4_PLAN0: cPlan(1) = R4_PLAN1: cPlan(2) = R4_PLAN2: cPlan(3) = R4_PLAN3
        cBox(0) = R4_BOX0: cBox(1) = R4_BOX1: cBox(2) = R4_BOX2: cBox(3) = R4_BOX3
        cV(0) = R4_V_CASTABLE: cV(1) = R4_V_BOARD: cV(2) = R4_V_STEEL
        cFbSide = R4_FB_SIDE: cFbW = R4_FB_W
    Case Else
        Fail "no case " & cName & " (R1, R2, R3, R4)."
    End Select
    lName(0) = "castable": lName(1) = "board": lName(2) = "steel_shell"
    lRGB(0, 0) = 0.78: lRGB(0, 1) = 0.62: lRGB(0, 2) = 0.45
    lRGB(1, 0) = 0.93: lRGB(1, 1) = 0.9: lRGB(1, 2) = 0.8
    lRGB(2, 0) = 0.32: lRGB(2, 1) = 0.34: lRGB(2, 2) = 0.38
    If cName = "R1" Then
        Note "R1: trunk r " & Fmt(R1_RT) & ", branches r " & Fmt(R1_RB) & " at x +-" & Fmt(R1_B) & "; foot z " & Fmt(R1_ZCUT) & _
             ", face y " & Fmt(R1_YFACE) & "; castable " & Fmt(cT(1)) & ", board " & Fmt(cT(2) - cT(1)) & ", steel " & Fmt(cT(3) - cT(2)) & " m"
        Exit Sub
    End If
    Note cName & ": bore r " & Fmt(cRho(0)) & " m, axis (" & Fmt(cXr) & ", " & Fmt(cYm) & "), face x " & Fmt(cXFace) & _
         ", foot z " & Fmt(cZBot) & "; castable " & Fmt(cT(1)) & ", board " & Fmt(cT(2) - cT(1)) & ", steel " & Fmt(cT(3) - cT(2)) & " m"
End Sub


Private Function Nums(ByVal s As String) As Double()
    Dim f As Variant, p() As Double, k As Long
    f = Split(s, ",")
    ReDim p(UBound(f))
    For k = 0 To UBound(f): p(k) = Val(f(k)): Next k
    Nums = p
End Function


'==================================================================
' Build: per S_i four bodies, each named (cyl i, cap i, side i, plan i).
' The two planes are measured while the part is still empty.
'==================================================================
Private Sub Build()
    Dim planeY0 As SldWorks.Feature, planeZ0 As SldWorks.Feature
    Dim planeYm As SldWorks.Feature, planeZb As SldWorks.Feature, planeX0 As SldWorks.Feature, planeXr As SldWorks.Feature
    Dim uSignXr As Double, vSignXr As Double
    Dim i As Long, n As Long, h As Double, wd As Double, pl() As Double, j As Long

    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create a new part. Check the default part template."
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager

    oldVerify = swApp.GetUserPreferenceToggle(swPerformanceVerifyOnRebuild)
    oldInputDim = swApp.GetUserPreferenceToggle(swInputDimValOnCreate)
    swApp.SetUserPreferenceToggle swPerformanceVerifyOnRebuild, True
    swApp.SetUserPreferenceToggle swInputDimValOnCreate, False
    prefsTouched = True

    swSkMgr.AddToDB = True
    swSkMgr.DisplayWhenAdded = False

    Set planeY0 = FindPlaneWithNormal(0#, 1#, 0#)
    If planeY0 Is Nothing Then Fail "could not find the default plane whose normal is Y."
    Set planeZ0 = FindPlaneWithNormal(0#, 0#, 1#)
    If planeZ0 Is Nothing Then Fail "could not find the default plane whose normal is Z."
    Set planeYm = OffsetPlane(planeY0, 0#, cYm, 0#, uSignY, vSignY)
    Set planeZb = OffsetPlane(planeZ0, 0#, 0#, cZBot, uSignZ, vSignZ)
    Set planeX0 = FindPlaneWithNormal(1#, 0#, 0#)
    If planeX0 Is Nothing Then Fail "could not find the default plane whose normal is X."
    Set planeXr = OffsetPlane(planeX0, cXr, 0#, 0#, uSignXr, vSignXr)
    Note "build: planes measured"

    For i = 0 To 3
        h = cZTop(i) - cZBot + 0.5
        n = 4 * i
        Note "build: S_" & i & ": cylinder"
        UpExtrude planeZb, "", cRho(i), h, n + 1
        NameNewBody "cyl" & i, n + 1

        Note "build: S_" & i & ": roof cap"
        MidExtrude planeYm, cCap(i), 2# * cRho(i) + 2#, n + 2
        NameNewBody "cap" & i, n + 2

        ' the side outline as wide as the plan, and then some
        pl = Nums(cPlan(i))
        wd = 0#
        For j = 0 To UBound(pl) \ 2
            If 2# * Abs(pl(2 * j + 1) - cYm) > wd Then wd = 2# * Abs(pl(2 * j + 1) - cYm)
        Next j
        Note "build: S_" & i & ": side"
        MidExtrude planeYm, cSide(i), wd + 1#, n + 3
        NameNewBody "side" & i, n + 3

        Note "build: S_" & i & ": plan"
        UpExtrude planeZb, cPlan(i), 0#, h, n + 4
        NameNewBody "plan" & i, n + 4
    Next i
    ' the meal's dispersion box (meal_routes), cut out of the layers
    uSign = uSignXr: vSign = vSignXr
    BoxTool planeXr, cXr, cFbSide, cFbW, 17, "fbox"

    swSkMgr.AddToDB = False
    swSkMgr.DisplayWhenAdded = True
    FineDisplay
End Sub


' A closed outline (x, z pairs) on the plane y = y_mid, extruded mid-plane
' `width` along y, as one more body (no merge).
Private Sub MidExtrude(plane As SldWorks.Feature, ByVal pts As String, ByVal width As Double, ByVal nExpected As Long)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature
    Dim p() As Double, m As Long, j As Long, q As Long
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim bodies As Variant

    p = Nums(pts)
    m = (UBound(p) + 1) \ 2
    uSign = uSignY: vSign = vSignY
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open a sketch on the plane y = y_mid."
    wRefSet = False
    For j = 0 To m - 1
        q = (j + 1) Mod m
        G2S sk, p(2 * j), cYm, p(2 * j + 1), u0, v0
        G2S sk, p(2 * q), cYm, p(2 * q + 1), u1, v1
        If swSkMgr.CreateLine(u0, v0, 0#, u1, v1, 0#) Is Nothing Then Fail "CreateLine failed on a side outline."
    Next j
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")

    swModel.ClearSelection2 True
    skFeat.Select2 False, 0
    Set f = swFeat.FeatureExtrusion3( _
        True, False, False, _
        swEndCondMidPlane, swEndCondBlind, _
        width, 0.01, _
        False, False, False, False, 0#, 0#, _
        False, False, False, False, _
        False, True, True, _
        swStartSketchPlane, 0#, False)
    swModel.ClearSelection2 True
    If f Is Nothing Then Fail "a mid-plane extrusion from y = y_mid failed."
    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "no body after a mid-plane extrusion."
    If UBound(bodies) + 1 <> nExpected Then Fail "a mid-plane extrusion left " & (UBound(bodies) + 1) & " bodies, expected " & nExpected & "."
End Sub


' On the plane z = z_bot: a circle of radius rad about the riser's axis
' (pts = ""), or a closed outline (x, y pairs); extruded UP by h as one more
' body. The direction is measured, not assumed.
Private Sub UpExtrude(plane As SldWorks.Feature, ByVal pts As String, ByVal rad As Double, ByVal h As Double, ByVal nExpected As Long)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature
    Dim p() As Double, m As Long, j As Long, q As Long, flip As Long, i As Long
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim bodies As Variant, box As Variant, ok As Boolean

    uSign = uSignZ: vSign = vSignZ
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open a sketch on the plane z = z_bot."
    wRefSet = False
    If pts = "" Then
        G2S sk, cXr, cYm, cZBot, u0, v0
        If swSkMgr.CreateCircleByRadius(u0, v0, 0#, rad) Is Nothing Then Fail "CreateCircleByRadius failed on the riser's section."
    Else
        p = Nums(pts)
        m = (UBound(p) + 1) \ 2
        For j = 0 To m - 1
            q = (j + 1) Mod m
            G2S sk, p(2 * j), p(2 * j + 1), cZBot, u0, v0
            G2S sk, p(2 * q), p(2 * q + 1), cZBot, u1, v1
            If swSkMgr.CreateLine(u0, v0, 0#, u1, v1, 0#) Is Nothing Then Fail "CreateLine failed on a plan outline."
        Next j
    End If
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")

    For flip = 0 To 1
        swModel.ClearSelection2 True
        skFeat.Select2 False, 0
        Set f = swFeat.FeatureExtrusion3( _
            True, False, (flip = 1), _
            swEndCondBlind, swEndCondBlind, _
            h, 0.01, _
            False, False, False, False, 0#, 0#, _
            False, False, False, False, _
            False, True, True, _
            swStartSketchPlane, 0#, False)
        swModel.ClearSelection2 True
        If Not f Is Nothing Then
            bodies = swPart.GetBodies2(swSolidBody, True)
            ok = False
            If Not IsEmpty(bodies) Then
                If UBound(bodies) + 1 = nExpected Then
                    For i = 0 To UBound(bodies)
                        box = bodies(i).GetBodyBox
                        If Abs(box(2) - cZBot) < BOX_TOL And Abs(box(5) - (cZBot + h)) < BOX_TOL Then ok = True
                    Next i
                End If
            End If
            If ok Then Exit Sub
            Note "an extrusion from z_bot went the wrong way (or into a merge); reversing"
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swModel.EditDelete
            swModel.ClearSelection2 True
        End If
    Next flip
    Fail "an extrusion could not be made from z = " & Fmt(cZBot) & " up by " & Fmt(h) & " m as one more body, either way."
End Sub


'==================================================================
' The layers: S_i = (cyl i ^ cap i) + (side i ^ plan i), on copies;
' layer i = S_i - S_(i-1). The build part is then closed unsaved and the
' three layers go into a new part as bodies of their own, named and coloured.
'==================================================================
Private Sub MakeLayers()
    Dim S(3) As SldWorks.Body2, lay(2) As SldWorks.Body2, a As SldWorks.Body2, b As SldWorks.Body2
    Dim k As Long, e As Long, res As Variant, f As SldWorks.Feature, mp As Variant

    For k = 0 To 3
        res = BodyNamed("cyl" & k).Copy.Operations2(SWBODYINTERSECT, BodyNamed("cap" & k).Copy, e)
        Set a = OneBody(res, e, "S_" & k & ": cylinder ^ roof cap")
        res = BodyNamed("side" & k).Copy.Operations2(SWBODYINTERSECT, BodyNamed("plan" & k).Copy, e)
        Set b = OneBody(res, e, "S_" & k & ": side ^ plan")
        res = a.Operations2(SWBODYADD, b, e)
        Set S(k) = OneBody(res, e, "S_" & k & ": the union")
        mp = S(k).GetMassProperties(1#)
        Note "S_" & k & ": " & Fmt(mp(3)) & " m3"
    Next k

    For k = 1 To 3
        res = S(k).Copy.Operations2(SWBODYCUT, S(k - 1).Copy, e)
        Set lay(k - 1) = OneBody(res, e, "layer " & lName(k - 1) & ": S_k - S_(k-1)")
        CheckBody lay(k - 1), k - 1
        res = lay(k - 1).Operations2(SWBODYCUT, BodyNamed("fbox").Copy, e)
        Set lay(k - 1) = OneBody(res, e, "layer " & lName(k - 1) & ": - the meal box")
        mp = lay(k - 1).GetMassProperties(1#)
        Note "layer " & lName(k - 1) & " less the meal box: " & Fmt(mp(3)) & " m3"
    Next k

    swApp.CloseDoc swModel.GetTitle
    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create the part for the layers."
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager
    nUsed = 0
    For k = 0 To 2
        Set f = swPart.CreateFeatureFromBody3(lay(k), False, 0)
        If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on " & lName(k) & "."
        NameNewBody lName(k), k + 1
        PaintBody BodyNamed(lName(k)), lRGB(k, 0), lRGB(k, 1), lRGB(k, 2)
    Next k
    FineDisplay
End Sub


Private Function OneBody(res As Variant, ByVal e As Long, ByVal what As String) As SldWorks.Body2
    If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail what & " failed (" & e & ")."
    If UBound(res) <> 0 Then
        Dim i As Long, msg As String, mp As Variant, bb As Variant
        For i = 0 To UBound(res)
            mp = res(i).GetMassProperties(1#): bb = res(i).GetBodyBox
            msg = msg & " [" & Fmt(mp(3)) & " m3, box " & Fmt(bb(0)) & ".." & Fmt(bb(3)) & ", " & Fmt(bb(1)) & ".." & Fmt(bb(4)) & ", " & Fmt(bb(2)) & ".." & Fmt(bb(5)) & "]"
        Next i
        Fail what & " gave " & (UBound(res) + 1) & " bodies, not one:" & msg
    End If
    Set OneBody = res(0)
End Function



'==================================================================
' R1 (riser_wall_r1_solids), in the twin's frame: the pieces whose union is
' the flow S_0, each its own body; the tools: two half-spaces (below C2's
' roof outer face, past C1's inlet face) and per branch the dispersion box's
' wedge and its meal pipe. Planes measured while the part is empty.
'==================================================================
Private Sub BuildR1()
    Dim pY0 As SldWorks.Feature, pZ0 As SldWorks.Feature, pX0 As SldWorks.Feature
    Dim pZlo As SldWorks.Feature, pZbr As SldWorks.Feature, pZbe As SldWorks.Feature, pZcut As SldWorks.Feature
    Dim pZbox As SldWorks.Feature, pYf As SldWorks.Feature, pXa As SldWorks.Feature, pXb As SldWorks.Feature
    Dim usZlo As Double, vsZlo As Double, usZbr As Double, vsZbr As Double, usZbe As Double, vsZbe As Double
    Dim usZcut As Double, vsZcut As Double, usZbox As Double, vsZbox As Double, usYf As Double, vsYf As Double
    Dim usXa As Double, vsXa As Double, usXb As Double, vsXb As Double
    Dim pZsp As SldWorks.Feature, pYt As SldWorks.Feature
    Dim usZsp As Double, vsZsp As Double, usYt As Double, vsYt As Double, usX0 As Double, vsX0 As Double
    Dim sg As Long, nm As String, n As Long, k As Long, tk As Double

    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create a new part. Check the default part template."
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager

    oldVerify = swApp.GetUserPreferenceToggle(swPerformanceVerifyOnRebuild)
    oldInputDim = swApp.GetUserPreferenceToggle(swInputDimValOnCreate)
    swApp.SetUserPreferenceToggle swPerformanceVerifyOnRebuild, True
    swApp.SetUserPreferenceToggle swInputDimValOnCreate, False
    prefsTouched = True
    swSkMgr.AddToDB = True
    swSkMgr.DisplayWhenAdded = False

    Set pX0 = FindPlaneWithNormal(1#, 0#, 0#)
    Set pY0 = FindPlaneWithNormal(0#, 1#, 0#)
    Set pZ0 = FindPlaneWithNormal(0#, 0#, 1#)
    If pX0 Is Nothing Or pY0 Is Nothing Or pZ0 Is Nothing Then Fail "could not find the default planes."
    Set pZlo = OffsetPlane(pZ0, 0#, 0#, R1_ZLO, usZlo, vsZlo)
    Set pZbr = OffsetPlane(pZ0, 0#, 0#, R1_ZBRANCH, usZbr, vsZbr)
    Set pZbe = OffsetPlane(pZ0, 0#, 0#, R1_ZBEND, usZbe, vsZbe)
    Set pZcut = OffsetPlane(pZ0, 0#, 0#, R1_ZCUT, usZcut, vsZcut)
    Set pZbox = OffsetPlane(pZ0, 0#, 0#, R1_BOX_ZTOP, usZbox, vsZbox)
    Set pYf = OffsetPlane(pY0, 0#, R1_YFACE, 0#, usYf, vsYf)
    Set pXa = OffsetPlane(pX0, R1_B, 0#, 0#, usXa, vsXa)
    Set pXb = OffsetPlane(pX0, -R1_B, 0#, 0#, usXb, vsXb)
    Set pZsp = OffsetPlane(pZ0, 0#, 0#, R1_ZSPLIT, usZsp, vsZsp)
    Set pYt = OffsetPlane(pY0, 0#, R1_YTRANS, 0#, usYt, vsYt)
    CalibrateSketchAxes pX0, 0#, 0#, 0#, usX0, vsX0
    Note "build: planes measured"

    n = 0
    ' the trunk: C2's outlet pipe and R1's stub, from past the foot up to the Y
    uSign = usZlo: vSign = vsZlo
    n = n + 1: ExtrudeZ pZlo, R1_ZLO, "c", 0#, R1_YB, R1_RT, 0#, R1_ZSPLIT - R1_ZLO, n, "trunk"
    ' the branches, floor to bend
    uSign = usZbr: vSign = vsZbr
    n = n + 1: ExtrudeZ pZbr, R1_ZBRANCH, "c", R1_B, R1_YB, R1_RB, 0#, R1_ZBEND - R1_ZBRANCH, n, "branchA"
    uSign = usZbr: vSign = vsZbr
    n = n + 1: ExtrudeZ pZbr, R1_ZBRANCH, "c", -R1_B, R1_YB, R1_RB, 0#, R1_ZBEND - R1_ZBRANCH, n, "branchB"
    ' the Y's legs: R1's top to each branch's floor
    n = n + 1: LoftR1 DiscFace("trunk", 0#, R1_YB, R1_ZSPLIT, 2), DiscFace("branchA", R1_B, R1_YB, R1_ZBRANCH, 2), n, "legA"
    n = n + 1: LoftR1 DiscFace("trunk", 0#, R1_YB, R1_ZSPLIT, 2), DiscFace("branchB", -R1_B, R1_YB, R1_ZBRANCH, 2), n, "legB"
    ' the bends: the branch's top section turned 90 deg about the line y = R1_YTRANS, z = R1_ZBEND (along x)
    For sg = 1 To -1 Step -2
        nm = IIf(sg > 0, "A", "B")
        uSign = usZbe: vSign = vsZbe
        n = n + 1: RevolveBend pZbe, sg * R1_B, n, "bend" & nm
    Next sg
    ' the stubs past the inlet face (the duct's rectangle), then the transitions
    For sg = 1 To -1 Step -2
        nm = IIf(sg > 0, "A", "B")
        uSign = usYf: vSign = vsYf
        n = n + 1: ExtrudeY pYf, R1_YFACE, IIf(sg > 0, R1_DX0, -R1_DX1), IIf(sg > 0, R1_DX1, -R1_DX0), R1_DZ0, R1_DZ1, _
                            R1_YHI - R1_YFACE, n, "stub" & nm
    Next sg
    For sg = 1 To -1 Step -2
        nm = IIf(sg > 0, "A", "B")
        n = n + 1: LoftR1 PlaneFace("bend" & nm, 1, R1_YTRANS, sg * R1_B, R1_DZC), PlaneFace("stub" & nm, 1, R1_YFACE, sg * R1_B, R1_DZC), n, "trans" & nm
    Next sg
    ' the tools: below the foot, past the face
    uSign = usZcut: vSign = vsZcut
    n = n + 1: ExtrudeZ pZcut, R1_ZCUT, "r", -20#, -40#, 20#, 20#, -2#, n, "cutlo"
    uSign = usYf: vSign = vsYf
    n = n + 1: ExtrudeY pYf, R1_YFACE, -20#, 20#, R1_ZCUT - 5#, R1_DZ1 + 20#, 2#, n, "cuthi"
    ' each piece's slab: its offset is kept between its own joint planes (a shell is mitred at the joints'
    ' edges, which are not the flow's), the stubs are only the transitions' loft ends and are not offset
    uSign = usZsp: vSign = vsZsp
    n = n + 1: ExtrudeZ pZsp, R1_ZSPLIT, "r", -20#, -40#, 20#, 20#, -20#, n, "slab_trunk"
    uSign = usZsp: vSign = vsZsp
    n = n + 1: ExtrudeZ pZsp, R1_ZSPLIT, "r", -20#, -40#, 20#, 20#, R1_ZBRANCH - R1_ZSPLIT, n, "slab_leg"
    uSign = usZbr: vSign = vsZbr
    n = n + 1: ExtrudeZ pZbr, R1_ZBRANCH, "r", -20#, -40#, 20#, 20#, R1_ZBEND - R1_ZBRANCH, n, "slab_branch"
    uSign = usZbe: vSign = vsZbe
    n = n + 1: ExtrudeZ pZbe, R1_ZBEND, "r", -20#, -40#, 20#, R1_YTRANS, 20#, n, "slab_bend"
    uSign = usYt: vSign = vsYt
    n = n + 1: ExtrudeY pYt, R1_YTRANS, -20#, 20#, R1_ZCUT - 5#, R1_DZ1 + 20#, R1_YFACE - R1_YTRANS, n, "slab_trans"
    ' the joints where the flow's wall kinks (R1's top, the branches' floors, the transitions' round ends): a
    ' torus of tube radius T_k round each, the offset's round fill there (a sphere swept along the edge)
    For k = 1 To 3
        tk = 0.99 * cT(k)     ' a hair inside: at T_k the torus is tangent to the tubes' offsets and the union fails (1058)
        uSign = usX0: vSign = vsX0
        n = n + 1: Torus pX0, 0#, R1_YB + R1_RT, R1_ZSPLIT, tk, 0#, R1_YB, R1_ZSPLIT - 1#, 0#, R1_YB, R1_ZSPLIT + 1#, n, "tor" & k & "_split"
        uSign = usXa: vSign = vsXa
        n = n + 1: Torus pXa, R1_B, R1_YB + R1_RB, R1_ZBRANCH, tk, R1_B, R1_YB, R1_ZBRANCH - 1#, R1_B, R1_YB, R1_ZBRANCH + 1#, n, "tor" & k & "_brA"
        uSign = usXb: vSign = vsXb
        n = n + 1: Torus pXb, -R1_B, R1_YB + R1_RB, R1_ZBRANCH, tk, -R1_B, R1_YB, R1_ZBRANCH - 1#, -R1_B, R1_YB, R1_ZBRANCH + 1#, n, "tor" & k & "_brB"
        uSign = usXa: vSign = vsXa
        n = n + 1: Torus pXa, R1_B, R1_YTRANS, R1_DZC + R1_RB, tk, R1_B, R1_YTRANS - 1#, R1_DZC, R1_B, R1_YTRANS + 1#, R1_DZC, n, "tor" & k & "_trA"
        uSign = usXb: vSign = vsXb
        n = n + 1: Torus pXb, -R1_B, R1_YTRANS, R1_DZC + R1_RB, tk, -R1_B, R1_YTRANS - 1#, R1_DZC, -R1_B, R1_YTRANS + 1#, R1_DZC, n, "tor" & k & "_trB"
    Next k
    ' the feed holes: the box's wedge (plane x = +-b, mid-plane), the meal pipe from the box's top up
    uSign = usXa: vSign = vsXa
    n = n + 1: BoxTool pXa, R1_B, R1_BOX_SIDE, R1_BOX_W, n, "boxA"
    uSign = usXb: vSign = vsXb
    n = n + 1: BoxTool pXb, -R1_B, R1_BOX_SIDE, R1_BOX_W, n, "boxB"
    uSign = usZbox: vSign = vsZbox
    n = n + 1: ExtrudeZ pZbox, R1_BOX_ZTOP, "c", R1_B, R1_PIPE_Y, R1_PIPE_R, 0#, R1_PIPE_RISE, n, "pipeA"
    uSign = usZbox: vSign = vsZbox
    n = n + 1: ExtrudeZ pZbox, R1_BOX_ZTOP, "c", -R1_B, R1_PIPE_Y, R1_PIPE_R, 0#, R1_PIPE_RISE, n, "pipeB"

    swSkMgr.AddToDB = False
    swSkMgr.DisplayWhenAdded = True
    FineDisplay
End Sub


' On a plane z = z: a circle ("c": centre a, b, radius c; d unused) or a rectangle ("r": x a .. c, y b .. d), extruded
' by h along z (h < 0: down) as one more body named nm; the direction measured, not assumed.
Private Sub ExtrudeZ(plane As SldWorks.Feature, ByVal z As Double, ByVal kind As String, _
                     ByVal a As Double, ByVal b As Double, ByVal c As Double, ByVal d As Double, _
                     ByVal h As Double, ByVal nExpected As Long, ByVal nm As String)
    Dim sk As SldWorks.Sketch, u0 As Double, v0 As Double, u1 As Double, v1 As Double
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open a sketch for " & nm & "."
    wRefSet = False
    If kind = "c" Then
        G2S sk, a, b, z, u0, v0
        If swSkMgr.CreateCircleByRadius(u0, v0, 0#, c) Is Nothing Then Fail "CreateCircleByRadius failed on " & nm & "."
    Else
        G2S sk, a, b, z, u0, v0
        G2S sk, c, d, z, u1, v1
        If IsEmpty(swSkMgr.CreateCornerRectangle(u0, v0, 0#, u1, v1, 0#)) Then Fail "CreateCornerRectangle failed on " & nm & "."
    End If
    swSkMgr.InsertSketch True
    ExtrudeChecked LastFeature("ProfileFeature"), Abs(h), 2, z, z + h, nExpected, nm
End Sub


' On the plane y = y: a rectangle x x0 .. x1, z z0 .. z1, extruded by h along y.
Private Sub ExtrudeY(plane As SldWorks.Feature, ByVal y As Double, ByVal x0 As Double, ByVal x1 As Double, _
                     ByVal z0 As Double, ByVal z1 As Double, ByVal h As Double, ByVal nExpected As Long, ByVal nm As String)
    Dim sk As SldWorks.Sketch, u0 As Double, v0 As Double, u1 As Double, v1 As Double
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open a sketch for " & nm & "."
    wRefSet = False
    G2S sk, x0, y, z0, u0, v0
    G2S sk, x1, y, z1, u1, v1
    If IsEmpty(swSkMgr.CreateCornerRectangle(u0, v0, 0#, u1, v1, 0#)) Then Fail "CreateCornerRectangle failed on " & nm & "."
    swSkMgr.InsertSketch True
    ExtrudeChecked LastFeature("ProfileFeature"), Abs(h), 1, y, y + h, nExpected, nm
End Sub


' A blind extrusion of a sketch by depth, one more body (no merge), whose box along axis ax runs from
' lo to hi (either order); tried one way, then the other.
Private Sub ExtrudeChecked(skFeat As SldWorks.Feature, ByVal depth As Double, ByVal ax As Long, _
                           ByVal e0 As Double, ByVal e1 As Double, ByVal nExpected As Long, ByVal nm As String)
    Dim f As SldWorks.Feature, flip As Long, bodies As Variant, box As Variant, i As Long, ok As Boolean
    Dim lo As Double, hi As Double
    lo = e0: hi = e1
    If hi < lo Then lo = e1: hi = e0
    For flip = 0 To 1
        swModel.ClearSelection2 True
        skFeat.Select2 False, 0
        Set f = swFeat.FeatureExtrusion3( _
            True, False, (flip = 1), _
            swEndCondBlind, swEndCondBlind, _
            depth, 0.01, _
            False, False, False, False, 0#, 0#, _
            False, False, False, False, _
            False, True, True, _
            swStartSketchPlane, 0#, False)
        swModel.ClearSelection2 True
        If Not f Is Nothing Then
            bodies = swPart.GetBodies2(swSolidBody, True)
            ok = False
            If Not IsEmpty(bodies) Then
                If UBound(bodies) + 1 = nExpected Then
                    For i = 0 To UBound(bodies)
                        If Not IsUsed(bodies(i).Name) Then
                            box = bodies(i).GetBodyBox
                            If Abs(box(ax) - lo) < BOX_TOL And Abs(box(ax + 3) - hi) < BOX_TOL Then ok = True
                        End If
                    Next i
                End If
            End If
            If ok Then
                NameNewBody nm, nExpected
                Exit Sub
            End If
            Note nm & ": extruded the wrong way (or into a merge); reversing"
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swModel.EditDelete
            swModel.ClearSelection2 True
        End If
    Next flip
    Fail nm & " could not be extruded from " & Fmt(e0) & " to " & Fmt(e1) & " as one more body, either way."
End Sub


Private Function IsUsed(ByVal nm As String) As Boolean
    Dim j As Long
    For j = 0 To nUsed - 1
        If usedName(j) = nm Then IsUsed = True
    Next j
End Function


' The bend at x = xc: the branch's top section (a circle on the plane z = R1_ZBEND about (xc, R1_YB)) revolved
' 90 deg about the line y = R1_YTRANS, z = R1_ZBEND (along x); its far end must face +y at y = R1_YTRANS.
Private Sub RevolveBend(plane As SldWorks.Feature, ByVal xc As Double, ByVal nExpected As Long, ByVal nm As String)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature, axisSeg As SldWorks.SketchSegment
    Dim sd As SldWorks.SelectData, u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim flip As Long, bodies As Variant, box As Variant, i As Long, ok As Boolean, zTop As Double
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open the sketch for " & nm & "."
    wRefSet = False
    G2S sk, xc, R1_YB, R1_ZBEND, u0, v0
    If swSkMgr.CreateCircleByRadius(u0, v0, 0#, R1_RB) Is Nothing Then Fail "CreateCircleByRadius failed on " & nm & "."
    G2S sk, xc - 3#, R1_YTRANS, R1_ZBEND, u0, v0
    G2S sk, xc + 3#, R1_YTRANS, R1_ZBEND, u1, v1
    Set axisSeg = swSkMgr.CreateCenterLine(u0, v0, 0#, u1, v1, 0#)
    If axisSeg Is Nothing Then Fail "CreateCenterLine failed on " & nm & "."
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")
    zTop = R1_ZBEND + R1_RBEND + R1_RB
    For flip = 0 To 1
        swModel.ClearSelection2 True
        Set sd = swModel.SelectionManager.CreateSelectData
        sd.Mark = 16
        axisSeg.Select4 False, sd
        skFeat.Select2 True, 0
        Set f = swFeat.FeatureRevolve2(True, True, False, False, (flip = 1), False, _
                                       0, 0, 0.5 * PI, 0#, False, False, 0.01, 0.01, 0, 0#, 0#, False, True, True)
        swModel.ClearSelection2 True
        If Not f Is Nothing Then
            bodies = swPart.GetBodies2(swSolidBody, True)
            ok = False
            If Not IsEmpty(bodies) Then
                If UBound(bodies) + 1 = nExpected Then
                    For i = 0 To UBound(bodies)
                        If Not IsUsed(bodies(i).Name) Then
                            box = bodies(i).GetBodyBox
                            If Abs(box(5) - zTop) < BOX_TOL And Abs(box(4) - R1_YTRANS) < BOX_TOL And Abs(box(2) - R1_ZBEND) < BOX_TOL Then ok = True
                        End If
                    Next i
                End If
            End If
            If ok Then
                NameNewBody nm, nExpected
                Exit Sub
            End If
            Note nm & ": revolved the wrong way; reversing"
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swModel.EditDelete
            swModel.ClearSelection2 True
        End If
    Next flip
    Fail nm & " could not be revolved up into +y either way."
End Sub


' A torus: the circle of radius r about (cx, cy, cz) on `plane`, revolved 360 deg about the line through
' (ax0, ay0, az0) and (ax1, ay1, az1) in that plane, as one more body.
Private Sub Torus(plane As SldWorks.Feature, ByVal cx As Double, ByVal cy As Double, ByVal cz As Double, ByVal r As Double, _
                  ByVal ax0 As Double, ByVal ay0 As Double, ByVal az0 As Double, _
                  ByVal ax1 As Double, ByVal ay1 As Double, ByVal az1 As Double, ByVal nExpected As Long, ByVal nm As String)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature, axisSeg As SldWorks.SketchSegment
    Dim sd As SldWorks.SelectData, u0 As Double, v0 As Double, u1 As Double, v1 As Double
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open the sketch for " & nm & "."
    wRefSet = False
    G2S sk, cx, cy, cz, u0, v0
    If swSkMgr.CreateCircleByRadius(u0, v0, 0#, r) Is Nothing Then Fail "CreateCircleByRadius failed on " & nm & "."
    G2S sk, ax0, ay0, az0, u0, v0
    G2S sk, ax1, ay1, az1, u1, v1
    Set axisSeg = swSkMgr.CreateCenterLine(u0, v0, 0#, u1, v1, 0#)
    If axisSeg Is Nothing Then Fail "CreateCenterLine failed on " & nm & "."
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")
    swModel.ClearSelection2 True
    Set sd = swModel.SelectionManager.CreateSelectData
    sd.Mark = 16
    axisSeg.Select4 False, sd
    skFeat.Select2 True, 0
    Set f = swFeat.FeatureRevolve2(True, True, False, False, False, False, 0, 0, 2# * PI, 0#, False, False, 0.01, 0.01, 0, 0#, 0#, False, True, True)
    swModel.ClearSelection2 True
    If f Is Nothing Then Fail nm & " could not be revolved."
    NameNewBody nm, nExpected
End Sub


' A dispersion box's hole tool on the plane x = xc: sideStr (y, z pairs) extruded mid-plane `width`.
Private Sub BoxTool(plane As SldWorks.Feature, ByVal xc As Double, ByVal sideStr As String, ByVal width As Double, _
                    ByVal nExpected As Long, ByVal nm As String)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature
    Dim p() As Double, m As Long, j As Long, q As Long, u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim bodies As Variant
    p = Nums(sideStr)
    m = (UBound(p) + 1) \ 2
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open the sketch for " & nm & "."
    wRefSet = False
    For j = 0 To m - 1
        q = (j + 1) Mod m
        G2S sk, xc, p(2 * j), p(2 * j + 1), u0, v0
        G2S sk, xc, p(2 * q), p(2 * q + 1), u1, v1
        If swSkMgr.CreateLine(u0, v0, 0#, u1, v1, 0#) Is Nothing Then Fail "CreateLine failed on " & nm & "."
    Next j
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")
    swModel.ClearSelection2 True
    skFeat.Select2 False, 0
    Set f = swFeat.FeatureExtrusion3(True, False, False, swEndCondMidPlane, swEndCondBlind, width, 0.01, _
                                     False, False, False, False, 0#, 0#, False, False, False, False, _
                                     False, True, True, swStartSketchPlane, 0#, False)
    swModel.ClearSelection2 True
    If f Is Nothing Then Fail nm & " could not be extruded."
    NameNewBody nm, nExpected
End Sub


' A loft between two planar faces of the bodies already built, as its own body (c1_twin.bas LoftLeg).
Private Sub LoftR1(f0 As SldWorks.Face2, f1 As SldWorks.Face2, ByVal nExpected As Long, ByVal nm As String)
    Dim sd As SldWorks.SelectData, ent As SldWorks.Entity, f As SldWorks.Feature
    swModel.ClearSelection2 True
    Set sd = swModel.SelectionManager.CreateSelectData
    sd.Mark = 1
    Set ent = f0: ent.Select4 False, sd
    Set ent = f1: ent.Select4 True, sd
    Set f = swFeat.InsertProtrusionBlend2(False, True, False, 1#, 0, 0, 1#, 1#, True, True, _
                                          False, 0#, 0#, 0, False, True, True, 0)
    swModel.ClearSelection2 True
    If f Is Nothing Then Fail "the loft " & nm & " was refused."
    NameNewBody nm, nExpected
End Sub


' The planar face of body nm whose normal is along axis ax (0 x, 1 y, 2 z), on the plane coordinate `at`
' of that axis, whose box holds the point (p, q) in the other two coordinates (in order x, y, z).
Private Function PlaneFace(ByVal nm As String, ByVal ax As Long, ByVal at As Double, ByVal p As Double, ByVal q As Double) As SldWorks.Face2
    Dim faces As Variant, fc As SldWorks.Face2, surf As SldWorks.Surface, pp As Variant, bx As Variant
    Dim i As Long, i1 As Long, i2 As Long
    i1 = IIf(ax = 0, 1, 0): i2 = IIf(ax = 2, 1, 2)
    faces = BodyNamed(nm).GetFaces
    For i = 0 To UBound(faces)
        Set fc = faces(i)
        Set surf = fc.GetSurface
        If surf.IsPlane Then
            pp = surf.PlaneParams
            If Abs(Abs(pp(ax)) - 1#) < DIR_TOL And Abs(pp(3 + ax) - at) < 0.001 Then
                bx = fc.GetBox
                If bx(i1) - 0.001 <= p And p <= bx(i1 + 3) + 0.001 And bx(i2) - 0.001 <= q And q <= bx(i2 + 3) + 0.001 Then
                    Set PlaneFace = fc
                    Exit Function
                End If
            End If
        End If
    Next i
    Fail "found no planar face of " & nm & " at " & Choose(ax + 1, "x", "y", "z") & " = " & Fmt(at) & " over (" & Fmt(p) & ", " & Fmt(q) & ")."
End Function


Private Function DiscFace(ByVal nm As String, ByVal x As Double, ByVal y As Double, ByVal z As Double, ByVal ax As Long) As SldWorks.Face2
    Set DiscFace = PlaneFace(nm, ax, z, x, y)
End Function


'==================================================================
' R1's layers: S_k = the union of the pieces each offset by T_k (S_0 the pieces
' themselves), less the two half-spaces; layer k = S_k - S_(k-1), checked against
' the thin-shell estimate, then the feed holes cut out of it.
'==================================================================
Private Sub MakeLayersR1()
    Dim pieces As Variant, S(3) As SldWorks.Body2, lay(2) As SldWorks.Body2, b As SldWorks.Body2, o As SldWorks.Body2
    Dim k As Long, j As Long, e As Long, res As Variant, f As SldWorks.Feature, mp As Variant, tool As Variant
    Dim b0 As Variant, want() As Double, a As Long, slabOf As Variant, buildDoc As String, alpha As Double, ox As Double, beta As Double, oy As Double
    Dim src(10) As SldWorks.Body2, tools(3) As SldWorks.Body2, cuts(1) As SldWorks.Body2, tn As Variant, buildTitle As String

    pieces = Array("trunk", "legA", "legB", "branchA", "branchB", "bendA", "bendB", "transA", "transB", "stubA", "stubB")
    slabOf = Array("slab_trunk", "slab_leg", "slab_leg", "slab_branch", "slab_branch", "slab_bend", "slab_bend", "slab_trans", "slab_trans", "", "")
    For j = 0 To UBound(pieces): Set src(j) = BodyNamed(pieces(j)).Copy: Next j
    buildDoc = swModel.GetTitle
    j = 0
    For Each tn In Array("boxA", "boxB", "pipeA", "pipeB"): Set tools(j) = BodyNamed(tn).Copy: j = j + 1: Next tn
    Set cuts(0) = BodyNamed("cutlo").Copy: Set cuts(1) = BodyNamed("cuthi").Copy
    buildTitle = swModel.GetTitle

    For k = 0 To 3
        Set S(k) = Nothing
        For j = 0 To UBound(pieces)
            If k = 0 Then
                Set o = src(j).Copy
            ElseIf Left(pieces(j), 4) = "stub" Then
                Set o = Nothing
            Else
                Set o = OffsetPiece(src(j), cT(k), pieces(j))
                res = o.Operations2(SWBODYINTERSECT, BodyNamedIn(slabOf(j)).Copy, e)
                Set o = OneBody(res, e, pieces(j) & "'s offset in its slab")
            End If
            If o Is Nothing Then
            ElseIf S(k) Is Nothing Then
                Set S(k) = o
            Else
                res = S(k).Operations2(SWBODYADD, o, e)
                Set S(k) = OneBody(res, e, "S_" & k & ": + " & pieces(j))
            End If
        Next j
        If k > 0 Then
            For Each tn In Array("_split", "_brA", "_brB", "_trA", "_trB")
                res = S(k).Operations2(SWBODYADD, BodyNamedIn("tor" & k & tn).Copy, e)
                Set S(k) = OneBody(res, e, "S_" & k & ": + torus" & tn)
            Next tn
        End If
        For j = 0 To 1
            res = S(k).Operations2(SWBODYCUT, cuts(j).Copy, e)
            Set S(k) = OneBody(res, e, "S_" & k & ": - half-space " & j)
        Next j
        mp = S(k).GetMassProperties(1#)
        Note "S_" & k & ": " & Fmt(mp(3)) & " m3, surface " & Fmt(mp(4)) & " m2"
        If k = 0 Then
            If mp(3) < R1_V0_LO * (1# - 0.002) Or mp(3) > R1_V0_HI * (1# + 0.002) Then _
                Fail "S_0 is " & Fmt(mp(3)) & " m3, outside the closed form's " & Fmt(R1_V0_LO) & " .. " & Fmt(R1_V0_HI) & " m3."
            ' S_0's box: its ends where they are cut, its far sides the source's; x is measured (the transition
            ' loft bulges past the branch, as the CFD's, which is built by the same call)
            b0 = ExactBox(S(0))
            want = Nums(R1_BOX0)
            For a = 1 To 5
                If Abs(b0(a) - want(a)) > BOX_TOL Then Fail "S_0's box " & a & " is " & Fmt(b0(a)) & ", not " & Fmt(want(a)) & "."
            Next a
            Note "S_0: box ok, x +-" & Fmt(b0(3)) & " m (the branch's side " & Fmt(want(3)) & ": the loft bulges " & Fmt(b0(3) - want(3)) & " m)"
            If Abs(b0(0) + b0(3)) > BOX_TOL Then Fail "S_0 is not symmetric in x: " & Fmt(b0(0)) & " .. " & Fmt(b0(3)) & "."
        End If
    Next k
    ' the offsets' boxes: S_0's grown by T_k but on the cut ends; in x also by the leg's shell mitre kept in
    ' its slab at the branch's floor, T_k (1 / cos(alpha) - 1), alpha the legs' outer generator from the vertical
    ' (the shell is mitred, the true offset round there: a known overshoot on that ring, logged)
    alpha = Atn((R1_B + R1_RB - R1_RT) / (R1_ZBRANCH - R1_ZSPLIT))
    ' and in y by the same at R1's top, beta the legs' side (y) generator: r1 -> rb
    beta = Atn((R1_RT - R1_RB) / (R1_ZBRANCH - R1_ZSPLIT))
    Note "the legs' outer generator " & Fmt(alpha * 180# / PI) & " deg from the vertical: mitre overshoot T (1/cos - 1) = " & _
         Fmt(1# / Cos(alpha) - 1#) & " T; the y side " & Fmt(beta * 180# / PI) & " deg, " & Fmt(1# / Cos(beta) - 1#) & " T"
    For k = 1 To 3
        ' Str: always a point, as Nums' Val reads it (Fmt follows the locale)
        ox = cT(k): oy = cT(k)
        cBox(k) = Trim(Str(b0(0) - ox)) & "," & Trim(Str(b0(1) - oy)) & "," & Trim(Str(b0(2))) & "," & _
                  Trim(Str(b0(3) + ox)) & "," & Trim(Str(b0(4))) & "," & Trim(Str(b0(5) + cT(k)))
    Next k

    For k = 1 To 3
        res = S(k).Copy.Operations2(SWBODYCUT, S(k - 1).Copy, e)
        Set b = OneBody(res, e, "layer " & lName(k - 1) & ": S_k - S_(k-1)")
        CheckBody b, k - 1
        For j = 0 To 3
            res = b.Operations2(SWBODYCUT, tools(j).Copy, e)
            Set b = OneBody(res, e, "layer " & lName(k - 1) & ": - feed hole " & j)
        Next j
        mp = b.GetMassProperties(1#)
        Note "layer " & lName(k - 1) & " less the feed holes: " & Fmt(mp(3)) & " m3"
        Set lay(k - 1) = b
    Next k

    swApp.CloseDoc buildTitle
    Set swModel = swApp.NewPart
    If swModel Is Nothing Then Fail "could not create the part for the layers."
    Set swPart = swModel
    Set swFeat = swModel.FeatureManager
    Set swSkMgr = swModel.SketchManager
    nUsed = 0
    For k = 0 To 2
        Set f = swPart.CreateFeatureFromBody3(lay(k), False, 0)
        If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on " & lName(k) & "."
        NameNewBody lName(k), k + 1
        PaintBody BodyNamed(lName(k)), lRGB(k, 0), lRGB(k, 1), lRGB(k, 2)
    Next k
    FineDisplay
End Sub


' A piece offset outward by t: the piece united with its outward shell of t (no face removed: the shell is
' the piece's closed skin, t thick). Body2.MakeOffset gives Nothing on a solid and the shell of the whole
' union is refused (the Y's crotch), each piece alone is not (30 Nov 2026). Built in a scratch part.
Private Function BodyNamedIn(ByVal nm As String) As SldWorks.Body2
    Set BodyNamedIn = BodyNamed(nm)
End Function


Private Function OffsetPiece(b As SldWorks.Body2, ByVal t As Double, ByVal nm As String) As SldWorks.Body2
    Dim doc As SldWorks.ModelDoc2, pp As SldWorks.PartDoc, f As SldWorks.Feature, bodies As Variant
    Dim res As Variant, e As Long, v0 As Double, mp As Variant
    mp = b.GetMassProperties(1#): v0 = mp(3)
    Set doc = swApp.NewPart
    If doc Is Nothing Then Fail "could not create a scratch part for " & nm & "'s offset."
    Set pp = doc
    Set f = pp.CreateFeatureFromBody3(b.Copy, False, 0)
    If f Is Nothing Then Fail "CreateFeatureFromBody3 failed on " & nm & "'s copy."
    doc.ClearSelection2 True
    doc.InsertFeatureShell t, True
    Set f = doc.FeatureByPositionReverse(0)
    If f.GetTypeName2 <> "Shell" Then Fail "the outward shell of " & nm & " by " & Fmt(t) & " m was refused."
    bodies = pp.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail nm & "'s shell left no body."
    If UBound(bodies) <> 0 Then Fail nm & "'s shell left " & (UBound(bodies) + 1) & " bodies."
    res = bodies(0).Copy.Operations2(SWBODYADD, b.Copy, e)
    Set OffsetPiece = OneBody(res, e, nm & " + its shell")
    swApp.CloseDoc doc.GetTitle
    mp = OffsetPiece.GetMassProperties(1#)
    If mp(3) <= v0 Then Fail nm & "'s offset by " & Fmt(t) & " m did not grow it."
End Function


' After the holes: closed, and its box still S_k's.
Private Sub CheckClosed(body As SldWorks.Body2, ByVal i As Long)
    Dim edges As Variant, adj As Variant, e As Long, b As Variant, want() As Double, a As Long, ex As Double
    edges = body.GetEdges
    If IsEmpty(edges) Then Fail lName(i) & " has no edges."
    For e = 0 To UBound(edges)
        adj = edges(e).GetTwoAdjacentFaces2
        If IsEmpty(adj) Then Fail lName(i) & ": edge " & e & " reports no adjacent faces; the body is not closed."
        If adj(0) Is Nothing Or adj(1) Is Nothing Then Fail lName(i) & ": edge " & e & " has one adjacent face; open shell."
    Next e
    b = ExactBox(body)
    want = Nums(cBox(i + 1))
    For a = 0 To 5
        ex = IIf(a < 3, want(a) - b(a), b(a) - want(a))
        If a = 2 Or a = 4 Then
            If Abs(ex) > BOX_TOL Then Fail lName(i) & " (with its holes): box " & a & " is " & Fmt(b(a)) & ", not " & Fmt(want(a)) & "."
        ElseIf ex < -BOX_TOL Or ex > R1_MITRE * cT(i + 1) + BOX_TOL Then
            Fail lName(i) & " (with its holes): box " & a & " is " & Fmt(b(a)) & ", " & Fmt(ex) & " m past S_0's + T."
        End If
    Next a
    Note "body " & lName(i) & ": closed, " & (UBound(edges) + 1) & " edges, box ok"
End Sub

'==================================================================
' Checks: each layer closed, its generated volume, its outer box (S_k's)
'==================================================================
Private Sub CheckAll()
    ' the volumes were checked before the feed holes (MakeLayers / MakeLayersR1); here closed and the box
    Dim k As Long
    For k = 0 To 2
        CheckClosed BodyNamed(lName(k)), k
    Next k
End Sub


Private Sub CheckBody(body As SldWorks.Body2, ByVal i As Long)
    Dim edges As Variant, edge As SldWorks.Edge, adj As Variant
    Dim mp As Variant, vGot As Double, e As Long
    Dim b As Variant, want() As Double, a As Long, nm As Variant, ex As Double

    edges = body.GetEdges
    If IsEmpty(edges) Then Fail lName(i) & " has no edges."
    For e = 0 To UBound(edges)
        Set edge = edges(e)
        adj = edge.GetTwoAdjacentFaces2
        If IsEmpty(adj) Then Fail lName(i) & ": edge " & e & " reports no adjacent faces; the body is not closed."
        If adj(0) Is Nothing Or adj(1) Is Nothing Then Fail lName(i) & ": edge " & e & " has one adjacent face; open shell."
    Next e

    mp = body.GetMassProperties(1#)
    vGot = mp(3)
    If Abs(vGot - cV(i)) > volTol * cV(i) Then _
        Fail lName(i) & " is " & Fmt(vGot) & " m3, expected " & Fmt(cV(i)) & " m3."

    nm = Array("x min", "y min", "z min", "x max", "y max", "z max")
    b = ExactBox(body)
    want = Nums(cBox(i + 1))
    For a = 0 To 5
        If cName = "R1" And a <> 2 And a <> 4 Then
            ' R1: at least S_0's box grown by T, at most R1_MITRE T more (the shells' mitres kept in the slabs at
            ' the kinked joints; the cut ends z min and y max exact)
            ex = IIf(a < 3, want(a) - b(a), b(a) - want(a))
            If ex < -BOX_TOL Or ex > R1_MITRE * cT(i + 1) + BOX_TOL Then _
                Fail lName(i) & "'s " & nm(a) & " is " & Fmt(b(a)) & " m: " & Fmt(ex) & " m past S_0's + T, allowed 0 .. " & Fmt(R1_MITRE * cT(i + 1)) & "."
            If ex > BOX_TOL Then Note "   " & lName(i) & " " & nm(a) & ": the mitre " & Fmt(ex) & " m (" & Fmt(ex / cT(i + 1)) & " T) past the round offset"
        ElseIf Abs(b(a) - want(a)) > BOX_TOL Then
            Fail lName(i) & "'s " & nm(a) & " is " & Fmt(b(a)) & " m but should be " & Fmt(want(a)) & " m."
        End If
    Next a

    Note "body " & lName(i) & ": " & Fmt(vGot) & " m3 (expected " & Fmt(cV(i)) & "), closed, " & (UBound(edges) + 1) & " edges, box ok"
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
    SaveOne outDir & PartName() & ".SLDPRT"
    SaveOne outDir & PartName() & ".step"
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
    Err.Raise vbObjectError + 1, "riser_wall", msg
End Sub


Private Function LogPath() As String
    LogPath = OUT_ROOT & LINE_KEY & "\" & PartName() & "_build.log"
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
    WriteLog PartName() & " IN PROGRESS (" & phase & ")"
End Sub


Private Function Fmt(ByVal v As Double) As String
    Fmt = Format(v, "0.######")
End Function


Private Sub FineDisplay()
    Dim ext As SldWorks.ModelDocExtension
    Set ext = swModel.Extension
    ext.SetUserPreferenceInteger swImageQualityShaded, swDetailingNoOptionSpecified, swShadedImageQualityCustom
    ext.SetUserPreferenceDouble swImageQualityShadedDeviation, swDetailingNoOptionSpecified, 0.0001
    ext.SetUserPreferenceToggle swImageQualitySaveTesselationWithPartDoc, swDetailingNoOptionSpecified, True
    swModel.GraphicsRedraw2
End Sub


' The one body that does not carry a name of ours yet gets nm; the part has
' nExpected bodies (a revolve or extrusion that merged into a neighbour is a failure).
Private Sub NameNewBody(ByVal nm As String, ByVal nExpected As Long)
    Dim bodies As Variant, body As SldWorks.Body2, found As SldWorks.Body2
    Dim k As Long, j As Long, n As Long, taken As Boolean

    bodies = swPart.GetBodies2(swSolidBody, True)
    If IsEmpty(bodies) Then Fail "no body after " & nm & "."
    If UBound(bodies) + 1 <> nExpected Then _
        Fail "after " & nm & " the part has " & (UBound(bodies) + 1) & " bodies, expected " & nExpected & "."
    For k = 0 To UBound(bodies)
        Set body = bodies(k)
        taken = False
        For j = 0 To nUsed - 1
            If body.Name = usedName(j) Then taken = True
        Next j
        If Not taken Then
            Set found = body
            n = n + 1
        End If
    Next k
    If n <> 1 Then Fail "found " & n & " unnamed bodies after " & nm & ", expected 1."
    found.Name = nm
    If found.Name <> nm Then Fail "the body did not take the name " & nm & "."
    usedName(nUsed) = nm: nUsed = nUsed + 1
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


' A plane parallel to a default plane, through the given model
' point, with the sketch axes on it measured at the same time. The
' point lies on the base plane's normal axis -- (0, y, 0) for the
' y = 0 plane, (0, 0, z) for z = 0 -- so its one nonzero coordinate
' is the offset.
'
' Which side of the base plane InsertRefPlane puts the offset on is
' not ours to choose, and it cannot be read back off the sketch
' transform either. That is how the first C1.step came out with its
' inlet duct mirrored to -y while every check in this file passed:
' the plane answered "yes, the point at +1.30 is on me" while
' sitting at -1.30, the duct was then extruded away from the origin
' as asked and landed at -2.16, and nothing downstream could see
' it. The barrel is symmetric in y, so the bounding box matched;
' a mirror image has the same volume, so the volume matched; the
' inlet face has the same area either way, so the area matched.
'
' So the side is not read, it is measured. The plane is built, a
' test block of known model coordinates is dropped on it and its
' bounding box read back. The box says where the plane really is
' as well as which way its axes run. A plane on the wrong side
' fails that test and is deleted, and the other side is tried.
Private Function OffsetPlane(base As SldWorks.Feature, _
                             ByVal bx As Double, ByVal by As Double, ByVal bz As Double, _
                             ByRef us As Double, ByRef vs As Double) As SldWorks.Feature

    Dim pl As SldWorks.Feature
    Dim opt As Long
    Dim k As Long
    Dim at As String

    at = "(" & Fmt(bx) & ", " & Fmt(by) & ", " & Fmt(bz) & ")"

    For k = 0 To 1
        opt = swRefPlaneReferenceConstraint_Distance
        If k = 1 Then opt = opt Or swRefPlaneReferenceConstraint_OptionFlip

        swModel.ClearSelection2 True
        base.Select2 False, 0
        Set pl = swFeat.InsertRefPlane(opt, Abs(bx) + Abs(by) + Abs(bz), 0, 0#, 0, 0#)
        swModel.ClearSelection2 True
        If pl Is Nothing Then
            Fail "InsertRefPlane failed for the offset plane through " & at & "."
        End If

        If TryCalibrateSketchAxes(pl, bx, by, bz, us, vs) Then
            Note "offset plane measured through " & at
            Set OffsetPlane = pl
            Exit Function
        End If

        swModel.ClearSelection2 True
        pl.Select2 False, 0
        swModel.EditDelete
        swModel.ClearSelection2 True
    Next k

    Fail "the offset plane could not be placed through " & at & "; a test block " & _
         "dropped on it landed somewhere else both ways round."

End Function
