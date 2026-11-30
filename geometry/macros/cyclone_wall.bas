Attribute VB_Name = "cyclone_wall"
'==================================================================
' Cyclone WALL as the twin models it  ->  SLDPRT + STEP (AP214)
'
' NOT a CFD input (the gas volume is cyclone.bas). The wall stack of
' physics/shell.py (DEFAULT_WALL_STACKS preheater_C1 .. C4, its thicknesses
' plant_geometry.cyclone()["lining"], yaml cyclones.<C>.lining_*; user,
' 30 Nov 2026) around the cyclone's own flow volume: barrel, cone, flat
' roof, the volute scroll and its level inlet duct. Three layers, castable,
' calcium-silicate board and steel casing, each the region between two
' nested solids
'
'   S_0   the flow volume (revolved part + volute prism, as cyclone.bas)
'   S_k   S_0 offset outward by the cumulative thickness T_k, k = 1 .. 3
'
'   layer k = S_k - S_(k-1), less the vortex finder's tube and bore (the
'             roof's layers end square on its outer wall; the finder itself
'             is cast steel / ceramic, not lined).
'
' S_k is a revolved part (the profile offset outward, mitred, closed on the
' axis; cut level at the dust outlet's plane z = 0) united with a prism
' (the volute's footprint offset outward, from the floor offset to the roof
' offset; the inlet face at x = -L stays open: that edge is not offset).
' The two come from plant_geometry.cyclone_wall_solids() (the strings below);
' the booleans run on copies of the bodies, and only the three layers go into
' the exported part. Each layer's volume, outer box and closedness are checked
' against the generated values.
'
' Not modelled: anchors, expansion joints (the risers' and the inclined
' ducts' linings are riser_wall.bas's; the riser's zone under the level floor
' in front of the inlet face, C<k>_RCUT, is cut out: the riser owns it), buildup on the hot face, the bull-nose's
' and the cone's thicker abrasion linings, the vortex finder.
'
' SI ONLY. The SolidWorks API is always metres and radians.
'
' To run: python3 tools/sw_run.py cyclone_wall_solid.c1 (or .c4, .c5) from WSL,
' or import this .bas in SolidWorks' VBA editor and run `c1`, `c4` or `c5`.
' Outputs geometry\output\2500\cyclone_wall_<C>.SLDPRT, .step and
' cyclone_wall_<C>_build.log.
'==================================================================

Option Explicit

Const LINE_KEY As String = "2500"

' BEGIN GENERATED (tools/gen_geometry.py) -- do not edit by hand.
' From geometry/plant_geometry.yaml through geometry/plant_geometry.py;
' change the source and run: python3 tools/gen_geometry.py
Const C1_R                         As Double  = 2.16         ' the flow bore's radius: the castable's hot face [m] [derived]
Const C1_T1                        As Double  = 0.114        ' castable [m] [derived]
Const C1_T2                        As Double  = 0.164        ' castable + board [m] [derived]
Const C1_T3                        As Double  = 0.174        ' castable + board + steel casing [m] [derived]
Const C1_Z_ROOF                    As Double  = 11.44        ' the flat roof (the volute's top) [m] [derived]
Const C1_H_INLET                   As Double  = 3#           ' the volute's and the inlet duct's height [m] [derived]
Const C1_R_VF                      As Double  = 1.16         ' the vortex finder's outer wall: the roof layers end square on it [m] [derived]
Const C1_L_INLET                   As Double  = 3#           ' the inlet face's distance back from the tangent plane [m] [derived]
Const C1_REV0                      As String  = "0,0,0.2,0,2.16,4.65,2.16,11.44,0,11.44" ' S_0: the revolved part's closed (r, z) section
Const C1_LEAD0                     As String  = "0,2.21,-3,2.21,-3,3.07" ' S_0: the prism's H, A, B (lines)
Const C1_SPL0                      As String  = "0,3.07,0.380462,3.011663,0.746368,2.906912,1.092152,2.758461,1.412694,2.569682,1.703402,2.344531,1.960269,2.087475,2.179936,1.8034,2.359728,1.497529,2.497685,1.175321,2.59258,0.84238,2.643924,0.504356,2.651957,0.166847,2.617625,-0.164687,2.542552,-0.485018,2.428998,-0.789229,2.279802,-1.072794,2.098324,-1.331637,1.888374,-1.562199,1.65414,-1.76148,1.400104,-1.927078,1.130965,-2.057218,0.851546,-2.150759,0.566715,-2.207207,0.281298,-2.226702,0,-2.21,-0.100345,-2.19599,-0.199554,-2.179007,-0.297637,-2.159113,-0.394606,-2.136362,-0.490475,-2.110796,-0.585258,-2.082446,-0.678969,-2.051335,-0.771619,-2.017475" ' S_0: the prism's spiral spline points
Const C1_TAIL0                     As String  = "-0.735896,-1.924073,0.447906,-2.010716,1.483001,-1.429793,2.025733,-0.374172,1.895913,0.805676,1.136642,1.718036,0,2.06" ' S_0: the prism's overlap arc chord points
Const C1_BOX0                      As String  = "-3,-2.226708,0,2.654056,3.07,11.44" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const C1_REV1                      As String  = "0,0,0.323713,0,2.274,4.626956,2.274,11.554,0,11.554" ' S_1: the revolved part's closed (r, z) section
Const C1_LEAD1                     As String  = "-0.114,2.096,-3,2.096,-3,3.184" ' S_1: the prism's H, A, B (lines)
Const C1_SPL1                      As String  = "0.005299,3.184,0.40485,3.123025,0.784632,3.014299,1.14368,2.860152,1.476663,2.664044,1.778786,2.43005,2.045862,2.162774,2.274365,1.86727,2.461478,1.54894,2.605122,1.213444,2.703979,0.866599,2.757493,0.514277,2.765867,0.162308,2.730043,-0.183617,2.651666,-0.518038,2.533048,-0.835812,2.377107,-1.13219,2.187311,-1.402893,1.967604,-1.644167,1.722328,-1.852839,1.456145,-2.026354,1.173945,-2.162806,0.880765,-2.260952,0.581693,-2.32022,0.281788,-2.340702,-0.013964,-2.323142,-0.117853,-2.308638,-0.22051,-2.291064,-0.321995,-2.270481,-0.422321,-2.246942,-0.521503,-2.220493,-0.619557,-2.191165,-0.716499,-2.158981,-0.918943,-2.083546" ' S_1: the prism's spiral spline points
Const C1_TAIL1                     As String  = "-0.802822,-1.779938,0.423109,-1.899396,1.400897,-1.350635,1.913582,-0.353456,1.790949,0.761071,1.073713,1.622919,-0.114,1.949284" ' S_1: the prism's overlap arc chord points
Const C1_BOX1                      As String  = "-3,-2.340708,0,2.768057,3.184,11.554" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const C1_REV2                      As String  = "0,0,0.377973,0,2.324,4.616849,2.324,11.604,0,11.604" ' S_2: the revolved part's closed (r, z) section
Const C1_LEAD2                     As String  = "-0.164,2.046,-3,2.046,-3,3.234" ' S_2: the prism's H, A, B (lines)
Const C1_SPL2                      As String  = "0.007623,3.234,0.415547,3.171868,0.801414,3.061399,1.16628,2.904753,1.504719,2.705431,1.811849,2.467558,2.083403,2.1958,2.315782,1.895282,2.506105,1.571488,2.652244,1.230165,2.752838,0.877221,2.807303,0.518629,2.815828,0.160317,2.779349,-0.19192,2.699523,-0.532521,2.578684,-0.856243,2.419785,-1.158241,2.226341,-1.434146,2.002354,-1.680118,1.752235,-1.892909,1.480724,-2.069897,1.192796,-2.209117,0.89358,-2.309282,0.588263,-2.369787,0.282002,-2.390702,-0.020089,-2.372766,-0.125532,-2.358045,-0.229701,-2.340212,-0.332678,-2.319326,-0.434476,-2.295443,-0.535111,-2.268605,-0.634601,-2.238848,-0.73296,-2.206194,-0.983558,-2.112525" ' S_2: the prism's spiral spline points
Const C1_TAIL2                     As String  = "-0.832176,-1.716721,0.412232,-1.850571,1.364887,-1.315916,1.864392,-0.344371,1.744912,0.741507,1.046113,1.581201,-0.164,1.900724" ' S_2: the prism's overlap arc chord points
Const C1_BOX2                      As String  = "-3,-2.390708,0,2.818057,3.234,11.604" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const C1_REV3                      As String  = "0,0,0.388825,0,2.334,4.614827,2.334,11.614,0,11.614" ' S_3: the revolved part's closed (r, z) section
Const C1_LEAD3                     As String  = "-0.174,2.036,-3,2.036,-3,3.244" ' S_3: the prism's H, A, B (lines)
Const C1_SPL3                      As String  = "0.008087,3.244,0.417686,3.181636,0.80477,3.070819,1.1708,2.913674,1.51033,2.713709,1.818462,2.475059,2.090911,2.202406,2.324065,1.900885,2.515031,1.575998,2.661668,1.233509,2.76261,0.879346,2.817266,0.519499,2.82582,0.159919,2.78921,-0.193581,2.709095,-0.535417,2.587811,-0.860329,2.42832,-1.163452,2.234147,-1.440396,2.009304,-1.687309,1.758217,-1.900923,1.485639,-2.078605,1.196566,-2.218379,0.896143,-2.318948,0.589577,-2.3797,0.282045,-2.400702,-0.021314,-2.382691,-0.127068,-2.367926,-0.23154,-2.350042,-0.334815,-2.329096,-0.436907,-2.305143,-0.537833,-2.278228,-0.637609,-2.248385,-0.736252,-2.215637,-0.996481,-2.118321" ' S_3: the prism's spiral spline points
Const C1_TAIL3                     As String  = "-0.838047,-1.704078,0.410057,-1.840807,1.357684,-1.308972,1.854555,-0.342554,1.735704,0.737594,1.040593,1.572858,-0.174,1.891012" ' S_3: the prism's overlap arc chord points
Const C1_BOX3                      As String  = "-3,-2.400708,0,2.828057,3.244,11.614" ' S_3: outer box x0, y0, z0, x1, y1, z1
Const C1_V_CASTABLE                As Double  = 20.52046     ' castable: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C1_V_BOARD                   As Double  = 9.359699     ' board: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C1_V_STEEL                   As Double  = 1.901797     ' steel_shell: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C1_RCUT                      As String  = ""           ' the riser's zone under the level floor in front of the face, cut out (x0, y0, z0, x1, y1, z1; '' none)
Const C4_R                         As Double  = 3.15         ' the flow bore's radius: the castable's hot face [m] [derived]
Const C4_T1                        As Double  = 0.18         ' castable [m] [derived]
Const C4_T2                        As Double  = 0.28         ' castable + board [m] [derived]
Const C4_T3                        As Double  = 0.29         ' castable + board + steel casing [m] [derived]
Const C4_Z_ROOF                    As Double  = 13.6         ' the flat roof (the volute's top) [m] [derived]
Const C4_H_INLET                   As Double  = 3.4          ' the volute's and the inlet duct's height [m] [derived]
Const C4_R_VF                      As Double  = 1.655        ' the vortex finder's outer wall: the roof layers end square on it [m] [derived]
Const C4_L_INLET                   As Double  = 2#           ' the inlet face's distance back from the tangent plane [m] [derived]
Const C4_REV0                      As String  = "0,0,0.405,0,3.15,7.3,3.15,13.6,0,13.6" ' S_0: the revolved part's closed (r, z) section
Const C4_LEAD0                     As String  = "0,3.2,-2,3.2,-2,6.112" ' S_0: the prism's H, A, B (lines)
Const C4_SPL0                      As String  = "0,6.112,0.751438,5.948244,1.462058,5.694339,2.12134,5.357893,2.72002,4.947698,3.250217,4.47354,3.705536,3.945995,4.081131,3.376205,4.373754,2.775669,4.581755,2.15601,4.705067,1.528769,4.745155,0.905187,4.704938,0.29601,4.588687,-0.288696,4.401904,-0.839708,4.151171,-1.348797,3.843995,-1.808847,3.488628,-2.213951,3.093888,-2.559487,2.668967,-2.842161,2.223239,-3.060026,1.76607,-3.21247,1.306636,-3.300186,0.853742,-3.325107,0.415665,-3.290329,0,-3.2,-0.042994,-3.187991,-0.085707,-3.176969,-0.128194,-3.166938,-0.170509,-3.1579,-0.21271,-3.149857,-0.254851,-3.142809,-0.296988,-3.136753,-0.339177,-3.131686" ' S_0: the prism's spiral spline points
Const C4_TAIL0                     As String  = "-0.328409,-3.032268,1.281691,-2.767628,2.524961,-1.710869,3.045564,-0.164444,2.694499,1.429047,1.572245,2.613531,0,3.05" ' S_0: the prism's overlap arc chord points
Const C4_BOX0                      As String  = "-3.15,-3.325336,0,4.745155,6.112,13.6" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const C4_REV1                      As String  = "0,0,0.597305,0,3.33,7.267276,3.33,13.78,0,13.78" ' S_1: the revolved part's closed (r, z) section
Const C4_LEAD1                     As String  = "-0.18,3.02,-2,3.02,-2,6.292" ' S_1: the prism's H, A, B (lines)
Const C4_SPL1                      As String  = "0.013935,6.292,0.801018,6.121282,1.533429,5.859587,2.21334,5.512607,2.831144,5.089302,3.378638,4.599669,3.849134,4.054531,4.237527,3.465317,4.540346,2.843841,4.755763,2.202072,4.883574,1.551915,4.925156,0.904992,4.883389,0.272441,4.762557,-0.335278,4.56822,-0.908552,4.307074,-1.438769,3.986784,-1.918445,3.61581,-2.341329,3.20322,-2.70248,2.758496,-2.998318,2.291339,-3.226648,1.811475,-3.386651,1.328462,-3.478859,0.851513,-3.505095,0.389323,-3.468392,-0.049551,-3.373046,-0.089718,-3.361822,-0.128899,-3.351711,-0.167692,-3.342551,-0.206173,-3.334332,-0.244419,-3.327043,-0.28251,-3.320672,-0.320529,-3.315208,-0.537467,-3.290842" ' S_1: the prism's spiral spline points
Const C4_TAIL1                     As String  = "-0.488499,-2.838714,1.206023,-2.604233,2.375892,-1.609863,2.86576,-0.154735,2.535421,1.344679,1.479423,2.459234,-0.18,2.874809" ' S_1: the prism's overlap arc chord points
Const C4_BOX1                      As String  = "-3.33,-3.505336,0,4.925156,6.292,13.78" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const C4_REV2                      As String  = "0,0,0.704141,0,3.43,7.249096,3.43,13.88,0,13.88" ' S_2: the revolved part's closed (r, z) section
Const C4_LEAD2                     As String  = "-0.28,2.92,-2,2.92,-2,6.392" ' S_2: the prism's H, A, B (lines)
Const C4_SPL2                      As String  = "0.021676,6.392,0.828563,6.217415,1.573079,5.951391,2.264452,5.598559,2.89288,5.167972,3.449983,4.669741,3.92891,4.114829,4.324414,3.514823,4.632898,2.881714,4.852434,2.227662,4.982745,1.564774,5.025157,0.904884,4.982529,0.259348,4.859151,-0.361157,4.660618,-0.946799,4.393687,-1.488753,4.066112,-1.979333,3.686467,-2.412094,3.26396,-2.781921,2.808235,-3.085072,2.329173,-3.319216,1.836699,-3.483418,1.340587,-3.578122,0.850274,-3.605088,0.374689,-3.567317,-0.077079,-3.469182,-0.115676,-3.458394,-0.152894,-3.448789,-0.189636,-3.440114,-0.225986,-3.43235,-0.262035,-3.425479,-0.297876,-3.419484,-0.333607,-3.414349,-0.647628,-3.379262" ' S_2: the prism's spiral spline points
Const C4_TAIL2                     As String  = "-0.577438,-2.731184,1.163985,-2.513458,2.293076,-1.553748,2.765868,-0.149342,2.447045,1.297807,1.427855,2.373513,-0.28,2.777481" ' S_2: the prism's overlap arc chord points
Const C4_BOX2                      As String  = "-3.43,-3.605337,0,5.025157,6.392,13.88" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const C4_REV3                      As String  = "0,0,0.714825,0,3.44,7.247278,3.44,13.89,0,13.89" ' S_3: the revolved part's closed (r, z) section
Const C4_LEAD3                     As String  = "-0.29,2.91,-2,2.91,-2,6.402" ' S_3: the prism's H, A, B (lines)
Const C4_SPL3                      As String  = "0.022451,6.402,0.831317,6.227028,1.577045,5.960571,2.269563,5.607154,2.899053,5.175839,3.457118,4.676748,3.936888,4.120859,4.333102,3.519774,4.642153,2.885502,4.862101,2.230221,4.992662,1.56606,5.035157,0.904874,4.992443,0.258038,4.868811,-0.363745,4.669858,-0.950623,4.402348,-1.493752,4.074044,-1.985422,3.693533,-2.419171,3.270034,-2.789865,2.813209,-3.093748,2.332956,-3.328472,1.839222,-3.493095,1.3418,-3.588049,0.85015,-3.615088,0.373226,-3.577209,-0.079832,-3.478796,-0.118271,-3.468052,-0.155293,-3.458497,-0.19183,-3.44987,-0.227968,-3.442152,-0.263797,-3.435323,-0.299413,-3.429366,-0.334915,-3.424263,-0.658644,-3.388104" ' S_3: the prism's spiral spline points
Const C4_TAIL3                     As String  = "-0.586332,-2.720431,1.159781,-2.50438,2.284794,-1.548137,2.755879,-0.148802,2.438207,1.29312,1.422698,2.364941,-0.29,2.767748" ' S_3: the prism's overlap arc chord points
Const C4_BOX3                      As String  = "-3.44,-3.615337,0,5.035157,6.402,13.89" ' S_3: outer box x0, y0, z0, x1, y1, z1
Const C4_V_CASTABLE                As Double  = 58.0048      ' castable: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C4_V_BOARD                   As Double  = 33.815786    ' board: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C4_V_STEEL                   As Double  = 3.449665     ' steel_shell: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C4_RCUT                      As String  = "-2,2.91,9.91,-1.175715,6.402,10.2" ' the riser's zone under the level floor in front of the face, cut out (x0, y0, z0, x1, y1, z1; '' none)
Const C5_R                         As Double  = 3.25         ' the flow bore's radius: the castable's hot face [m] [derived]
Const C5_T1                        As Double  = 0.23         ' castable [m] [derived]
Const C5_T2                        As Double  = 0.33         ' castable + board [m] [derived]
Const C5_T3                        As Double  = 0.34         ' castable + board + steel casing [m] [derived]
Const C5_Z_ROOF                    As Double  = 14.031746    ' the flat roof (the volute's top) [m] [derived]
Const C5_H_INLET                   As Double  = 3.507937     ' the volute's and the inlet duct's height [m] [derived]
Const C5_R_VF                      As Double  = 1.705        ' the vortex finder's outer wall: the roof layers end square on it [m] [derived]
Const C5_L_INLET                   As Double  = 2.063492     ' the inlet face's distance back from the tangent plane [m] [derived]
Const C5_REV0                      As String  = "0,0,0.417857,0,3.25,7.531746,3.25,14.031746,0,14.031746" ' S_0: the revolved part's closed (r, z) section
Const C5_LEAD0                     As String  = "0,3.3,-2.063492,3.3,-2.063492,6.304444" ' S_0: the prism's H, A, B (lines)
Const C5_SPL0                      As String  = "0,6.304444,0.775094,6.135502,1.508078,5.873574,2.1881,5.526509,2.805605,5.103376,3.352466,4.614273,3.822085,4.070107,4.209468,3.482375,4.511263,2.862934,4.725771,2.223779,4.852924,1.576811,4.894235,0.933625,4.852716,0.305307,4.732776,-0.297761,4.540088,-0.866068,4.281445,-1.391126,3.96459,-1.865595,3.598038,-2.283384,3.190884,-2.639729,2.75261,-2.931231,2.292885,-3.155885,1.821371,-3.313062,1.347532,-3.403478,0.880451,-3.429129,0.428662,-3.393209,0,-3.3,-0.042979,-3.288,-0.085684,-3.277005,-0.128171,-3.267018,-0.170494,-3.258042,-0.212705,-3.250078,-0.25486,-3.243126,-0.297013,-3.237184,-0.339217,-3.232249" ' S_0: the prism's spiral spline points
Const C5_TAIL0                     As String  = "-0.328779,-3.132795,1.331616,-2.854698,2.61165,-1.761188,3.145696,-0.164615,2.781209,1.478979,1.6223,2.700119,0,3.15" ' S_0: the prism's overlap arc chord points
Const C5_BOX0                      As String  = "-3.25,-3.429368,0,4.894235,6.304444,14.031746" ' S_0: outer box x0, y0, z0, x1, y1, z1
Const C5_REV1                      As String  = "0,0,0.66358,0,3.48,7.489932,3.48,14.261746,0,14.261746" ' S_1: the revolved part's closed (r, z) section
Const C5_LEAD1                     As String  = "-0.23,3.07,-2.063492,3.07,-2.063492,6.534444" ' S_1: the prism's H, A, B (lines)
Const C5_SPL1                      As String  = "0.01781,6.534444,0.838455,6.356604,1.599282,6.08472,2.305664,5.724194,2.947605,5.28431,3.516567,4.775431,4.005578,4.208784,4.409313,3.59623,4.724136,2.950032,4.948118,2.282624,5.081018,1.606373,5.124237,0.933363,5.080736,0.275178,4.954939,-0.357297,4.752597,-0.95405,4.480646,-1.506104,4.147033,-2.00565,3.760536,-2.446158,3.33057,-2.822454,2.86699,-3.130776,2.379882,-3.368799,1.879366,-3.535633,1.375396,-3.631786,0.877575,-3.659113,0.394976,-3.62073,-0.063338,-3.521107,-0.102609,-3.510137,-0.140701,-3.500329,-0.17837,-3.491474,-0.215694,-3.483558,-0.252754,-3.476565,-0.289637,-3.470483,-0.32643,-3.465296,-0.59191,-3.436445" ' S_1: the prism's spiral spline points
Const C5_TAIL1                     As String  = "-0.534158,-2.886151,1.234351,-2.646183,2.420889,-1.632546,2.915926,-0.152591,2.578062,1.370951,1.503803,2.502895,-0.23,2.926139" ' S_1: the prism's overlap arc chord points
Const C5_BOX1                      As String  = "-3.48,-3.659368,0,5.124237,6.534444,14.261746" ' S_1: outer box x0, y0, z0, x1, y1, z1
Const C5_REV2                      As String  = "0,0,0.770416,0,3.58,7.471752,3.58,14.361746,0,14.361746" ' S_2: the revolved part's closed (r, z) section
Const C5_LEAD2                     As String  = "-0.33,2.97,-2.063492,2.97,-2.063492,6.634444" ' S_2: the prism's H, A, B (lines)
Const C5_SPL2                      As String  = "0.025553,6.634444,0.866003,6.452736,1.638937,6.176523,2.356779,5.810144,3.009344,5.362976,3.587915,4.845499,4.085358,4.269078,4.496202,3.645732,4.816689,2.987901,5.04479,2.308209,5.18019,1.619227,5.224238,0.93325,5.179876,0.262078,5.051531,-0.383182,4.844992,-0.992303,4.567255,-1.556094,4.226355,-2.066544,3.831187,-2.516929,3.391304,-2.901899,2.916721,-3.217534,2.417707,-3.461371,1.904581,-3.632402,1.387511,-3.73105,0.876325,-3.759106,0.380329,-3.719653,-0.090877,-3.617241,-0.128535,-3.606718,-0.164621,-3.597426,-0.200195,-3.589063,-0.235346,-3.581608,-0.270167,-3.575038,-0.304757,-3.569333,-0.33922,-3.564475,-0.701776,-3.525225" ' S_2: the prism's spiral spline points
Const C5_TAIL2                     As String  = "-0.623453,-2.778914,1.192062,-2.555525,2.337949,-1.576615,2.816026,-0.147363,2.489737,1.323982,1.452283,2.417146,-0.33,2.828808" ' S_2: the prism's overlap arc chord points
Const C5_BOX2                      As String  = "-3.58,-3.759368,0,5.224238,6.634444,14.361746" ' S_2: outer box x0, y0, z0, x1, y1, z1
Const C5_REV3                      As String  = "0,0,0.7811,0,3.59,7.469934,3.59,14.371746,0,14.371746" ' S_3: the revolved part's closed (r, z) section
Const C5_LEAD3                     As String  = "-0.34,2.96,-2.063492,2.96,-2.063492,6.644444" ' S_3: the prism's H, A, B (lines)
Const C5_SPL3                      As String  = "0.026328,6.644444,0.868758,6.462349,1.642902,6.185703,2.361891,5.818739,3.015518,5.370843,3.59505,4.852506,4.093336,4.275107,4.504891,3.650682,4.825944,2.991688,5.054458,2.310767,5.190107,1.620512,5.234238,0.933238,5.189789,0.260768,5.061191,-0.385771,4.854232,-0.996128,4.575916,-1.561093,4.234288,-2.072634,3.838252,-2.524007,3.397377,-2.909844,2.921694,-3.22621,2.42149,-3.470628,1.907103,-3.642079,1.388723,-3.740976,0.8762,-3.769105,0.378865,-3.729545,-0.09363,-3.626854,-0.131127,-3.616376,-0.167013,-3.607136,-0.202378,-3.598822,-0.237311,-3.591413,-0.271908,-3.584885,-0.306269,-3.579218,-0.340499,-3.574393,-0.712763,-3.534104" ' S_3: the prism's spiral spline points
Const C5_TAIL3                     As String  = "-0.632382,-2.76819,1.187833,-2.546459,2.329655,-1.571022,2.806036,-0.14684,2.480905,1.319285,1.447131,2.408571,-0.34,2.819075" ' S_3: the prism's overlap arc chord points
Const C5_BOX3                      As String  = "-3.59,-3.769368,0,5.234238,6.644444,14.371746" ' S_3: outer box x0, y0, z0, x1, y1, z1
Const C5_V_CASTABLE                As Double  = 80.140025    ' castable: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C5_V_BOARD                   As Double  = 36.885398    ' board: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C5_V_STEEL                   As Double  = 3.761314     ' steel_shell: S_k - S_(k-1) less the vortex finder's tube and bore [m3] [derived]
Const C5_RCUT                      As String  = ""           ' the riser's zone under the level floor in front of the face, cut out (x0, y0, z0, x1, y1, z1; '' none)
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"

Const VOL_TOL  As Double = 0.005   ' relative: the spiral is a spline through 34 points of the polygon
Const BOX_TOL  As Double = 0.003   ' absolute [m]
Const DIR_TOL  As Double = 0.000001
Const PLANE_TOL As Double = 0.000001
Const PI As Double = 3.14159265358979
Const N_LAYERS As Long = 3

Dim swApp   As SldWorks.SldWorks
Dim swModel As SldWorks.ModelDoc2
Dim swPart  As SldWorks.PartDoc
Dim swFeat  As SldWorks.FeatureManager
Dim swSkMgr As SldWorks.SketchManager
Dim md      As SldWorks.Modeler

Dim oldVerify As Boolean, oldInputDim As Boolean, prefsTouched As Boolean
Dim uSign As Double, vSign As Double
Dim uSignX As Double, vSignX As Double      ' the x = 0 plane, for the revolve profiles
Dim uSignZ(3) As Double, vSignZ(3) As Double ' the roof-offset planes z = Z_ROOF + T_k, for the prisms
Dim wRef As Double
Dim wRefSet As Boolean

Dim exportPrefsTouched As Boolean
Dim oldStepAP As Long, oldStepAppear As Boolean

' the case (C1, C4 or C5)
Dim cName As String
Dim cR As Double, cT(3) As Double, cZRoof As Double, cH As Double, cRvf As Double, cL As Double
Dim cRev(3) As String, cLead(3) As String, cSpl(3) As String, cTail(3) As String, cBox(3) As String
Dim cV(2) As Double
Dim cRcut As String                         ' the riser's zone in front of the inlet face (riser_wall owns it); "" none

' the layers, as they end up
Dim lName(2) As String
Dim lRGB(2, 2) As Double

Dim usedName(9) As String
Dim nUsed As Long

Dim buildLog As String
Dim phase As String


'==================================================================
' main, and one entry per case
'==================================================================
Sub c1(): Run "C1": End Sub
Sub c4(): Run "C4": End Sub
Sub c5(): Run "C5": End Sub
Sub main(): Run "C1": End Sub

Private Sub Run(ByVal nm As String)

    Dim why As String

    cName = nm
    buildLog = ""
    nUsed = 0
    phase = "starting up"
    On Error GoTo Failed

    Set swApp = Application.SldWorks
    If swApp Is Nothing Then Fail "SolidWorks is not running."
    Set md = swApp.GetModeler

    phase = "reading the case"
    SelectCase
    phase = "building the nested solids"
    Build
    phase = "making the layers"
    MakeLayers
    phase = "checking the layers"
    CheckAll
    phase = "exporting"
    ExportFiles

    Restore
    WriteLog PartName() & " built, verified and exported"
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PartName() & " built, verified and exported." & vbLf & vbLf & buildLog, vbInformation, "Cyclone wall"
    End If
    Exit Sub

Failed:
    why = Err.Description
    Restore
    WriteLog PartName() & " ABORTED while " & phase & ": " & why
    If Dir(OUT_ROOT & "quiet.flag") = "" Then
        MsgBox PartName() & " ABORTED -- nothing was exported." & vbLf & vbLf & _
               "while " & phase & ":" & vbLf & why & vbLf & vbLf & buildLog, vbCritical, "Cyclone wall"
    End If
End Sub


Private Function PartName() As String
    PartName = "cyclone_wall_" & cName
End Function


'==================================================================
' The case: the generated values of C1, C4 or C5
'==================================================================
Private Sub SelectCase()
    Select Case cName
    Case "C1"
        cR = C1_R: cT(0) = 0#: cT(1) = C1_T1: cT(2) = C1_T2: cT(3) = C1_T3
        cZRoof = C1_Z_ROOF: cH = C1_H_INLET: cRvf = C1_R_VF: cL = C1_L_INLET
        cRev(0) = C1_REV0: cRev(1) = C1_REV1: cRev(2) = C1_REV2: cRev(3) = C1_REV3
        cLead(0) = C1_LEAD0: cLead(1) = C1_LEAD1: cLead(2) = C1_LEAD2: cLead(3) = C1_LEAD3
        cSpl(0) = C1_SPL0: cSpl(1) = C1_SPL1: cSpl(2) = C1_SPL2: cSpl(3) = C1_SPL3
        cTail(0) = C1_TAIL0: cTail(1) = C1_TAIL1: cTail(2) = C1_TAIL2: cTail(3) = C1_TAIL3
        cBox(0) = C1_BOX0: cBox(1) = C1_BOX1: cBox(2) = C1_BOX2: cBox(3) = C1_BOX3
        cV(0) = C1_V_CASTABLE: cV(1) = C1_V_BOARD: cV(2) = C1_V_STEEL
        cRcut = C1_RCUT
    Case "C4"
        cR = C4_R: cT(0) = 0#: cT(1) = C4_T1: cT(2) = C4_T2: cT(3) = C4_T3
        cZRoof = C4_Z_ROOF: cH = C4_H_INLET: cRvf = C4_R_VF: cL = C4_L_INLET
        cRev(0) = C4_REV0: cRev(1) = C4_REV1: cRev(2) = C4_REV2: cRev(3) = C4_REV3
        cLead(0) = C4_LEAD0: cLead(1) = C4_LEAD1: cLead(2) = C4_LEAD2: cLead(3) = C4_LEAD3
        cSpl(0) = C4_SPL0: cSpl(1) = C4_SPL1: cSpl(2) = C4_SPL2: cSpl(3) = C4_SPL3
        cTail(0) = C4_TAIL0: cTail(1) = C4_TAIL1: cTail(2) = C4_TAIL2: cTail(3) = C4_TAIL3
        cBox(0) = C4_BOX0: cBox(1) = C4_BOX1: cBox(2) = C4_BOX2: cBox(3) = C4_BOX3
        cV(0) = C4_V_CASTABLE: cV(1) = C4_V_BOARD: cV(2) = C4_V_STEEL
        cRcut = C4_RCUT
    Case "C5"
        cR = C5_R: cT(0) = 0#: cT(1) = C5_T1: cT(2) = C5_T2: cT(3) = C5_T3
        cZRoof = C5_Z_ROOF: cH = C5_H_INLET: cRvf = C5_R_VF: cL = C5_L_INLET
        cRev(0) = C5_REV0: cRev(1) = C5_REV1: cRev(2) = C5_REV2: cRev(3) = C5_REV3
        cLead(0) = C5_LEAD0: cLead(1) = C5_LEAD1: cLead(2) = C5_LEAD2: cLead(3) = C5_LEAD3
        cSpl(0) = C5_SPL0: cSpl(1) = C5_SPL1: cSpl(2) = C5_SPL2: cSpl(3) = C5_SPL3
        cTail(0) = C5_TAIL0: cTail(1) = C5_TAIL1: cTail(2) = C5_TAIL2: cTail(3) = C5_TAIL3
        cBox(0) = C5_BOX0: cBox(1) = C5_BOX1: cBox(2) = C5_BOX2: cBox(3) = C5_BOX3
        cV(0) = C5_V_CASTABLE: cV(1) = C5_V_BOARD: cV(2) = C5_V_STEEL
        cRcut = C5_RCUT
    Case Else
        Fail "no case " & cName & " (C1, C4, C5)."
    End Select
    lName(0) = "castable": lName(1) = "board": lName(2) = "steel_shell"
    lRGB(0, 0) = 0.78: lRGB(0, 1) = 0.62: lRGB(0, 2) = 0.45
    lRGB(1, 0) = 0.93: lRGB(1, 1) = 0.9: lRGB(1, 2) = 0.8
    lRGB(2, 0) = 0.32: lRGB(2, 1) = 0.34: lRGB(2, 2) = 0.38
    Note cName & ": bore R " & Fmt(cR) & " m; castable " & Fmt(cT(1)) & ", board " & Fmt(cT(2) - cT(1)) & _
         ", steel " & Fmt(cT(3) - cT(2)) & " m; roof z " & Fmt(cZRoof) & " m, volute height " & Fmt(cH) & " m"
End Sub


Private Function Nums(ByVal s As String) As Double()
    Dim f As Variant, p() As Double, k As Long
    f = Split(s, ",")
    ReDim p(UBound(f))
    For k = 0 To UBound(f): p(k) = Val(f(k)): Next k
    Nums = p
End Function


'==================================================================
' Build: S_k's two parts as bodies of the part, k = 0 .. 3 (revolve k,
' prism k), each named. The planes are measured while the part is still empty.
'==================================================================
Private Sub Build()
    Dim planeX0 As SldWorks.Feature, planeZ0 As SldWorks.Feature
    Dim planeK(3) As SldWorks.Feature
    Dim f As SldWorks.Feature
    Dim k As Long
    Dim planeCut As SldWorks.Feature, uSignC As Double, vSignC As Double, rc() As Double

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

    Set planeX0 = FindPlaneWithNormal(1#, 0#, 0#)
    If planeX0 Is Nothing Then Fail "could not find the default plane whose normal is X."
    Set planeZ0 = FindPlaneWithNormal(0#, 0#, 1#)
    If planeZ0 Is Nothing Then Fail "could not find the default plane whose normal is Z."
    For k = 0 To 3
        Set planeK(k) = OffsetPlane(planeZ0, 0#, 0#, cZRoof + cT(k), uSignZ(k), vSignZ(k))
    Next k
    CalibrateSketchAxes planeX0, 0#, 0#, 0#, uSignX, vSignX
    If cRcut <> "" Then
        rc = Nums(cRcut)
        Set planeCut = OffsetPlane(planeZ0, 0#, 0#, rc(2), uSignC, vSignC)
    End If
    Note "build: planes measured"

    For k = 0 To 3
        Note "build: S_" & k & ": revolve"
        Set f = RevolveProfile(planeX0, Nums(cRev(k)), False, False)
        If f Is Nothing Then Fail "FeatureRevolve2 failed on S_" & k & "'s revolved part."
        NameNewBody "rev" & k, 2 * k + 1

        Note "build: S_" & k & ": prism"
        ExtrudePrism planeK(k), k
        NameNewBody "prism" & k, 2 * k + 2
    Next k
    If cRcut <> "" Then
        Note "build: the riser's zone in front of the face"
        uSign = uSignC: vSign = vSignC
        RcutTool planeCut, rc
    End If

    swSkMgr.AddToDB = False
    swSkMgr.DisplayWhenAdded = True
    FineDisplay
End Sub


' The footprint offset, drawn on the plane z = Z_ROOF + T_k and extruded
' DOWN by H + 2 T_k: lines H-A, A-B, B-C, then the spiral's spline C .. E, a
' line E-F, the arc's chords F .. G, a line G-H. The direction is measured,
' not assumed (the volute's, in cyclone.bas, was).
Private Sub ExtrudePrism(plane As SldWorks.Feature, ByVal k As Long)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature
    Dim ld() As Double, sp() As Double, tl() As Double
    Dim pd() As Double, nSp As Long, nTl As Long, i As Long, flip As Long
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double
    Dim bodies As Variant, box As Variant, ok As Boolean, depth As Double
    Dim z As Double

    ld = Nums(cLead(k)): sp = Nums(cSpl(k)): tl = Nums(cTail(k))
    nSp = (UBound(sp) + 1) \ 2: nTl = (UBound(tl) + 1) \ 2
    z = cZRoof + cT(k)
    depth = cH + 2# * cT(k)
    uSign = uSignZ(k): vSign = vSignZ(k)

    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open the prism sketch."
    wRefSet = False

    ' H -> A -> B -> C (the spline's first point)
    PLine sk, ld(0), ld(1), ld(2), ld(3), z
    PLine sk, ld(2), ld(3), ld(4), ld(5), z
    PLine sk, ld(4), ld(5), sp(0), sp(1), z
    ' the spiral
    ReDim pd(3 * nSp - 1)
    For i = 0 To nSp - 1
        G2S sk, sp(2 * i), sp(2 * i + 1), z, u0, v0
        pd(3 * i) = u0: pd(3 * i + 1) = v0: pd(3 * i + 2) = 0#
    Next i
    If swSkMgr.CreateSpline2((pd), False) Is Nothing Then Fail "CreateSpline2 failed on the prism's spiral."
    ' E -> F, the arc's chords, G -> H
    PLine sk, sp(2 * nSp - 2), sp(2 * nSp - 1), tl(0), tl(1), z
    For i = 0 To nTl - 2
        PLine sk, tl(2 * i), tl(2 * i + 1), tl(2 * i + 2), tl(2 * i + 3), z
    Next i
    PLine sk, tl(2 * nTl - 2), tl(2 * nTl - 1), ld(0), ld(1), z

    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")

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
                If UBound(bodies) + 1 = 2 * k + 2 Then
                    For i = 0 To UBound(bodies)
                        box = bodies(i).GetBodyBox
                        If Abs(box(2) - (cZRoof - cH - cT(k))) < BOX_TOL And Abs(box(5) - z) < BOX_TOL Then ok = True
                    Next i
                End If
            End If
            If ok Then Exit Sub
            Note "prism " & k & " extruded the wrong way (or into a merge); reversing"
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swModel.EditDelete
            swModel.ClearSelection2 True
        End If
    Next flip
    Fail "the prism of S_" & k & " could not be extruded down to z " & Fmt(cZRoof - cH - cT(k)) & " as one more body, either way."
End Sub


' The riser's zone in front of the inlet face (riser_wall_solids cyc_cut): a box x0..x1, y0..y1 on the plane
' z = z0, extruded up to z1, as body "rcut" (the 9th); the direction measured.
Private Sub RcutTool(plane As SldWorks.Feature, rc() As Double)
    Dim sk As SldWorks.Sketch, skFeat As SldWorks.Feature, f As SldWorks.Feature
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double, flip As Long, bodies As Variant, box As Variant, i As Long, ok As Boolean
    swModel.ClearSelection2 True
    plane.Select2 False, 0
    swSkMgr.InsertSketch True
    Set sk = swSkMgr.ActiveSketch
    If sk Is Nothing Then Fail "could not open the riser zone's sketch."
    wRefSet = False
    G2S sk, rc(0), rc(1), rc(2), u0, v0
    G2S sk, rc(3), rc(4), rc(2), u1, v1
    If IsEmpty(swSkMgr.CreateCornerRectangle(u0, v0, 0#, u1, v1, 0#)) Then Fail "CreateCornerRectangle failed on the riser zone."
    swSkMgr.InsertSketch True
    Set skFeat = LastFeature("ProfileFeature")
    For flip = 0 To 1
        swModel.ClearSelection2 True
        skFeat.Select2 False, 0
        Set f = swFeat.FeatureExtrusion3(True, False, (flip = 1), swEndCondBlind, swEndCondBlind, rc(5) - rc(2), 0.01, _
                                         False, False, False, False, 0#, 0#, False, False, False, False, _
                                         False, True, True, swStartSketchPlane, 0#, False)
        swModel.ClearSelection2 True
        If Not f Is Nothing Then
            bodies = swPart.GetBodies2(swSolidBody, True)
            ok = False
            If UBound(bodies) + 1 = 9 Then
                For i = 0 To UBound(bodies)
                    box = bodies(i).GetBodyBox
                    If Abs(box(2) - rc(2)) < BOX_TOL And Abs(box(5) - rc(5)) < BOX_TOL Then ok = True
                Next i
            End If
            If ok Then
                NameNewBody "rcut", 9
                Exit Sub
            End If
            swModel.ClearSelection2 True
            f.Select2 False, 0
            swModel.EditDelete
            swModel.ClearSelection2 True
        End If
    Next flip
    Fail "the riser zone could not be extruded up from z " & Fmt(rc(2)) & " either way."
End Sub


Private Sub PLine(sk As SldWorks.Sketch, ByVal x0 As Double, ByVal y0 As Double, _
                  ByVal x1 As Double, ByVal y1 As Double, ByVal z As Double)
    Dim u0 As Double, v0 As Double, u1 As Double, v1 As Double
    G2S sk, x0, y0, z, u0, v0
    G2S sk, x1, y1, z, u1, v1
    If swSkMgr.CreateLine(u0, v0, 0#, u1, v1, 0#) Is Nothing Then Fail "CreateLine failed on the prism outline."
End Sub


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
' The layers: S_k = revolved part + prism (copies, united), layer k = S_k
' - S_(k-1) - the finder's cylinder. The build part is then closed unsaved and
' the three layers go into a new part as bodies of their own, named and
' coloured.
'==================================================================
Private Sub MakeLayers()
    Dim S(3) As SldWorks.Body2, lay(2) As SldWorks.Body2
    Dim k As Long, e As Long, res As Variant, tool As SldWorks.Body2, f As SldWorks.Feature
    Dim p(7) As Double, mp As Variant

    For k = 0 To 3
        Set S(k) = BodyNamed("rev" & k).Copy
        res = S(k).Operations2(SWBODYADD, BodyNamed("prism" & k).Copy, e)
        If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail "S_" & k & ": the union failed (" & e & ")."
        If UBound(res) <> 0 Then Fail "S_" & k & ": the union gave " & (UBound(res) + 1) & " bodies, not one."
        Set S(k) = res(0)
        mp = S(k).GetMassProperties(1#)
        Note "S_" & k & ": " & Fmt(mp(3)) & " m3"
    Next k

    p(0) = 0#: p(1) = 0#: p(2) = cZRoof - 0.5: p(3) = 0#: p(4) = 0#: p(5) = 1#
    p(6) = cRvf: p(7) = 0.5 + cT(3) + 0.5
    Set tool = md.CreateBodyFromCyl(p)
    If tool Is Nothing Then Fail "CreateBodyFromCyl failed on the finder's tool."

    For k = 1 To 3
        res = S(k).Copy.Operations2(SWBODYCUT, S(k - 1).Copy, e)
        If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail "layer " & lName(k - 1) & ": S_k - S_(k-1) failed (" & e & ")."
        If UBound(res) <> 0 Then Fail "layer " & lName(k - 1) & ": S_k - S_(k-1) gave " & (UBound(res) + 1) & " bodies, not one."
        res = res(0).Operations2(SWBODYCUT, tool.Copy, e)
        If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail "layer " & lName(k - 1) & ": the finder's cut failed (" & e & ")."
        If UBound(res) <> 0 Then Fail "layer " & lName(k - 1) & ": the finder's cut gave " & (UBound(res) + 1) & " bodies, not one."
        If cRcut <> "" Then
            res = res(0).Operations2(SWBODYCUT, BodyNamed("rcut").Copy, e)
            If e <> swBodyOperationNoError Or IsEmpty(res) Then Fail "layer " & lName(k - 1) & ": the riser zone's cut failed (" & e & ")."
            If UBound(res) <> 0 Then Fail "layer " & lName(k - 1) & ": the riser zone's cut gave " & (UBound(res) + 1) & " bodies, not one."
        End If
        Set lay(k - 1) = res(0)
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


'==================================================================
' Checks: each layer closed, its generated volume, its outer box (S_k's)
'==================================================================
Private Sub CheckAll()
    Dim k As Long
    For k = 0 To 2
        CheckBody BodyNamed(lName(k)), k
    Next k
End Sub


Private Sub CheckBody(body As SldWorks.Body2, ByVal i As Long)
    Dim edges As Variant, edge As SldWorks.Edge, adj As Variant
    Dim mp As Variant, vGot As Double, e As Long
    Dim b As Variant, want() As Double, a As Long, nm As Variant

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
    If Abs(vGot - cV(i)) > VOL_TOL * cV(i) Then _
        Fail lName(i) & " is " & Fmt(vGot) & " m3, expected " & Fmt(cV(i)) & " m3."

    nm = Array("x min", "y min", "z min", "x max", "y max", "z max")
    b = ExactBox(body)
    want = Nums(cBox(i + 1))
    For a = 0 To 5
        If Abs(b(a) - want(a)) > BOX_TOL Then _
            Fail lName(i) & "'s " & nm(a) & " is " & Fmt(b(a)) & " m but should be " & Fmt(want(a)) & " m."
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
    Err.Raise vbObjectError + 1, "cyclone_wall", msg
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
