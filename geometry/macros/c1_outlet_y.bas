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
Const N_BODIES                     As Double  = 46           ' bodies in the part [derived]
Const C1Y_1                        As String  = "c1y_1_P1_a|mcyl|8.532653659|-7.97860817|105.529721624|0|0|1|1.08|3.456|0|0|0|0|0|0|8.532653659|-7.97860817|107.689721624|0|-0.382683432|0.923879533|7.91500393|7.452653743|-9.058607837|105.529721624|9.612653576|-6.89860817|108.137072271|0.85|0.35|0.1;c1y_1_P2_a|mcyl|8.532653659|-7.062197782|106.773311235|0|-0.707106781|0.707106781|1.08|6.912|8.532653659|-7.97860817|107.689721624|0|-0.382683432|0.923879533|8.532653659|-11.033309465|110.744422918|0|-0.923879533|0.382683432|15.830007859|7.452653659|-11.480660078|107.242371011|9.612653326|-6.898608253|111.824422835|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_2                        As String  = "c1y_1_P3_a|mcyl|8.532653659|-9.737309465|110.744422918|0|-1|0|1.08|3.783666094|8.532653659|-11.033309465|110.744422918|0|-0.923879533|0.382683432|8.532653659|-12.224975559|110.744422918|0.117769044|-0.990579507|-0.069876265|4.366686028|7.452653659|-12.374275962|109.664423002|9.612653326|-10.585958852|111.824422835|0.85|0.35|0.1;c1y_1_P4_a|mcyl|8.230271971|-10.977581366|110.923835965|0.233319204|-0.96249552|-0.138435992|1.08|3.786403266|8.532653659|-12.224975559|110.744422918|0.117769044|-0.990579507|-0.069876265|8.811330878|-13.374583352|110.579074517|0.3444734|-0.916277167|-0.204387449|4.376715994|7.452653897|-13.811285675|109.519571155|9.83203364|-12.075675163|111.824422879|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_3                        As String  = "c1y_1_P5_a|mcyl|8.229248838|-12.269360707|110.924443023|0.449137377|-0.85279525|-0.266488045|1.08|3.786403266|8.811330878|-13.374583352|110.579074517|0.3444734|-0.916277167|-0.204387449|9.347782028|-14.393164784|110.260780326|0.545339163|-0.77324583|-0.323567743|4.376715994|7.790628063|-15.084512483|109.237182515|10.258482962|-12.937881066|111.638577649|0.85|0.35|0.1;c1y_1_P6_a|mcyl|8.529661005|-13.513015291|110.746198559|0.631266222|-0.679127695|-0.374551106|1.08|3.786403266|9.347782028|-14.393164784|110.260780326|0.545339163|-0.77324583|-0.323567743|10.101768465|-15.204317122|109.813415262|0.705299602|-0.572214126|-0.418477557|4.376715994|8.437081115|-16.098452874|108.831561728|10.870907841|-13.701817143|111.284377976|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_4                        As String  = "c1y_1_P7_a|mcyl|9.108974867|-14.615259879|110.402472505|0.766044443|-0.454519478|-0.454519478|1.08|3.971161246|10.101768465|-15.204317122|109.813415262|0.705299602|-0.572214126|-0.418477557|11.158267274|-15.831172771|109.186559612|0.691513056|-0.510788456|-0.510788456|5.053734575|9.332629143|-16.761455245|108.256277118|11.943084847|-14.310181349|110.795268736|0.85|0.35|0.1;c1y_1_P8_a|mcyl|10.369312462|-15.104135528|109.913596855|0.608761429|-0.560985527|-0.560985527|1.08|3.538233893|11.158267274|-15.831172771|109.186559612|0.691513056|-0.510788456|-0.510788456|11.734297971|-16.36199629|108.655736094|0.518773258|-0.604513981|-0.604513981|3.467335639|10.373449505|-17.223411582|107.794320735|12.663123173|-14.900890432|110.116841876|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_5                        As String  = "c1y_1_P9_a|mcyl|11.186584704|-15.531446419|109.486285965|0.422618262|-0.640856382|-0.640856382|1.08|3.538233893|11.734297971|-16.36199629|108.655736094|0.518773258|-0.604513981|-0.604513981|12.134193694|-16.968396319|108.049336064|0.321439465|-0.669580716|-0.669580716|3.467335639|10.805472801|-17.771005092|107.246727283|13.162993069|-15.500580954|109.517151412|0.85|0.35|0.1;c1y_1_P10_a|mcyl|11.853687954|-16.073708516|108.944023867|0.216439614|-0.690345527|-0.690345527|1.08|3.538233893|12.134193694|-16.968396319|108.049336064|0.321439465|-0.669580716|-0.669580716|12.338996192|-17.621624655|107.396107729|0.108866875|-0.702903978|-0.702903978|3.467335639|11.105394463|-18.389866036|106.627866238|13.418996157|-16.165787717|108.851944861|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_6                        As String  = "c1y_1_P11_a|mcyl|12.338996192|-16.705214266|108.312518117|0|-0.707106781|-0.707106781|1.08|1.769116946|12.338996192|-17.621624655|107.396107729|0.108866875|-0.702903978|-0.702903978|0|0|0|0|0|0|1.73366782|11.258996192|-18.71984412|106.297888263|13.418995859|-16.853383193|108.16434919|0.85|0.35|0.1;c1y_1_P1_b|mcyl|17.04004002|-7.97860817|105.529721624|0|0|1|1.08|3.456|0|0|0|0|0|0|17.04004002|-7.97860817|107.689721624|0|-0.382683432|0.923879533|7.91500393|15.960040103|-9.058607837|105.529721624|18.120039937|-6.89860817|108.137072271|0.85|0.35|0.1;c1y_1_P2_b|mcyl|17.04004002|-7.062197782|106.773311235|0|-0.707106781|0.707106781|1.08|6.912|17.04004002|-7.97860817|107.689721624|0|-0.382683432|0.923879533|17.04004002|-11.033309465|110.744422918|0|-0.923879533|0.382683432|15.830007859|15.96004002|-11.480660078|107.242371011|18.120039687|-6.898608253|111.824422835|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_7                        As String  = "c1y_1_P3_b|mcyl|17.04004002|-9.737309465|110.744422918|0|-1|0|1.08|3.783666094|17.04004002|-11.033309465|110.744422918|0|-0.923879533|0.382683432|17.04004002|-12.224975559|110.744422918|-0.117769044|-0.990579507|-0.069876265|4.366686028|15.96004002|-12.374275948|109.664423002|18.120039687|-10.585958852|111.824422835|0.85|0.35|0.1;c1y_1_P4_b|mcyl|17.342421708|-10.977581366|110.923835965|-0.233319204|-0.96249552|-0.138435992|1.08|3.786403266|17.04004002|-12.224975559|110.744422918|-0.117769044|-0.990579507|-0.069876265|16.761362801|-13.374583352|110.579074517|-0.3444734|-0.916277167|-0.204387449|4.376715994|15.74066004|-13.811285674|109.51957144|18.120040012|-12.075675162|111.824422775|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_8                        As String  = "c1y_1_P5_b|mcyl|17.343444841|-12.269360707|110.924443023|-0.449137377|-0.85279525|-0.266488045|1.08|3.786403266|16.761362801|-13.374583352|110.579074517|-0.3444734|-0.916277167|-0.204387449|16.224911651|-14.393164784|110.260780326|-0.545339163|-0.77324583|-0.323567743|4.376715994|15.314210976|-15.084512386|109.237182416|17.782065476|-12.937881005|111.638577872|0.85|0.35|0.1;c1y_1_P6_b|mcyl|17.043032674|-13.513015291|110.746198559|-0.631266222|-0.679127695|-0.374551106|1.08|3.786403266|16.224911651|-14.393164784|110.260780326|-0.545339163|-0.77324583|-0.323567743|15.470925214|-15.204317122|109.813415262|-0.705299602|-0.572214126|-0.418477557|4.376715994|14.70178598|-16.098452825|108.831561895|17.135612437|-13.701817106|111.284378273|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_9                        As String  = "c1y_1_P7_b|mcyl|16.463718812|-14.615259879|110.402472505|-0.766044443|-0.454519478|-0.454519478|1.08|3.971161246|15.470925214|-15.204317122|109.813415262|-0.705299602|-0.572214126|-0.418477557|14.414426405|-15.831172771|109.186559612|-0.691513056|-0.510788456|-0.510788456|5.053734575|13.629608637|-16.761455117|108.256277357|16.240064543|-14.310181456|110.795268733|0.85|0.35|0.1;c1y_1_P8_b|mcyl|15.203381217|-15.104135528|109.913596855|-0.608761429|-0.560985527|-0.560985527|1.08|3.538233893|14.414426405|-15.831172771|109.186559612|-0.691513056|-0.510788456|-0.510788456|13.838395709|-16.36199629|108.655736094|-0.518773258|-0.604513981|-0.604513981|3.467335639|12.909570266|-17.223411767|107.794320636|15.199243971|-14.900890294|110.116842106|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_10                       As String  = "c1y_1_P9_b|mcyl|14.386108976|-15.531446419|109.486285965|-0.422618262|-0.640856382|-0.640856382|1.08|3.538233893|13.838395709|-16.36199629|108.655736094|-0.518773258|-0.604513981|-0.604513981|13.438499985|-16.968396319|108.049336064|-0.321439465|-0.669580716|-0.669580716|3.467335639|12.409700915|-17.77100505|107.246727345|14.767221153|-15.500580823|109.517151565|0.85|0.35|0.1;c1y_1_P10_b|mcyl|13.719005725|-16.073708516|108.944023867|-0.216439614|-0.690345527|-0.690345527|1.08|3.538233893|13.438499985|-16.968396319|108.049336064|-0.321439465|-0.669580716|-0.669580716|13.233697487|-17.621624655|107.396107729|-0.108866875|-0.702903978|-0.702903978|3.467335639|12.153697639|-18.389866121|106.627866461|14.467299327|-16.165787504|108.851944752|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_11                       As String  = "c1y_1_P11_b|mcyl|13.233697487|-16.705214266|108.312518117|0|-0.707106781|-0.707106781|1.08|1.769116946|13.233697487|-17.621624655|107.396107729|-0.108866875|-0.702903978|-0.702903978|0|0|0|0|0|0|1.73366782|12.153697487|-18.71984412|106.297888263|14.313697154|-16.853383262|108.164349121|0.85|0.35|0.1;c1y_1_NECK|cyl|12.78634684|-17.956168856|107.061563528|0|-0.707106781|-0.707106781|1.527350647|6.109402589|44.774023614|11.258996192|-23.356168856|101.661563528|14.313697487|-16.876168856|108.141563528|0.85|0.35|0.1;c1y_2_P1_a|mcyl|-8.532653659|-7.97860817|105.529721624|0|0|1|1.08|3.456|0|0|0|0|0|0|-8.532653659|-7.97860817|107.689721624|0|-0.382683432|0.923879533|7.91500393|-9.612653576|-9.058607837|105.529721624|-7.452653743|-6.89860817|108.137072271|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_12                       As String  = "c1y_2_P2_a|mcyl|-8.532653659|-7.062197782|106.773311235|0|-0.707106781|0.707106781|1.08|6.912|-8.532653659|-7.97860817|107.689721624|0|-0.382683432|0.923879533|-8.532653659|-11.033309465|110.744422918|0|-0.923879533|0.382683432|15.830007859|-9.612653326|-11.480660078|107.242371011|-7.452653659|-6.898608253|111.824422835|0.85|0.35|0.1;c1y_2_P3_a|mcyl|-8.532653659|-9.737309465|110.744422918|0|-1|0|1.08|3.783666094|-8.532653659|-11.033309465|110.744422918|0|-0.923879533|0.382683432|-8.532653659|-12.224975559|110.744422918|-0.117769044|-0.990579507|-0.069876265|4.366686028|-9.612653326|-12.374275962|109.664423002|-7.452653659|-10.585958852|111.824422835|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_13                       As String  = "c1y_2_P4_a|mcyl|-8.230271971|-10.977581366|110.923835965|-0.233319204|-0.96249552|-0.138435992|1.08|3.786403266|-8.532653659|-12.224975559|110.744422918|-0.117769044|-0.990579507|-0.069876265|-8.811330878|-13.374583352|110.579074517|-0.3444734|-0.916277167|-0.204387449|4.376715994|-9.83203364|-13.811285675|109.519571155|-7.452653897|-12.075675163|111.824422879|0.85|0.35|0.1;c1y_2_P5_a|mcyl|-8.229248838|-12.269360707|110.924443023|-0.449137377|-0.85279525|-0.266488045|1.08|3.786403266|-8.811330878|-13.374583352|110.579074517|-0.3444734|-0.916277167|-0.204387449|-9.347782028|-14.393164784|110.260780326|-0.545339163|-0.77324583|-0.323567743|4.376715994|-10.258482962|-15.084512483|109.237182515|-7.790628063|-12.937881066|111.638577649|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_14                       As String  = "c1y_2_P6_a|mcyl|-8.529661005|-13.513015291|110.746198559|-0.631266222|-0.679127695|-0.374551106|1.08|3.786403266|-9.347782028|-14.393164784|110.260780326|-0.545339163|-0.77324583|-0.323567743|-10.101768465|-15.204317122|109.813415262|-0.705299602|-0.572214126|-0.418477557|4.376715994|-10.870907841|-16.098452874|108.831561728|-8.437081115|-13.701817143|111.284377976|0.85|0.35|0.1;c1y_2_P7_a|mcyl|-9.108974867|-14.615259879|110.402472505|-0.766044443|-0.454519478|-0.454519478|1.08|3.971161246|-10.101768465|-15.204317122|109.813415262|-0.705299602|-0.572214126|-0.418477557|-11.158267274|-15.831172771|109.186559612|-0.691513056|-0.510788456|-0.510788456|5.053734575|-11.943084847|-16.761455245|108.256277118|-9.332629143|-14.310181349|110.795268736|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_15                       As String  = "c1y_2_P8_a|mcyl|-10.369312462|-15.104135528|109.913596855|-0.608761429|-0.560985527|-0.560985527|1.08|3.538233893|-11.158267274|-15.831172771|109.186559612|-0.691513056|-0.510788456|-0.510788456|-11.734297971|-16.36199629|108.655736094|-0.518773258|-0.604513981|-0.604513981|3.467335639|-12.663123173|-17.223411582|107.794320735|-10.373449505|-14.900890432|110.116841876|0.85|0.35|0.1;c1y_2_P9_a|mcyl|-11.186584704|-15.531446419|109.486285965|-0.422618262|-0.640856382|-0.640856382|1.08|3.538233893|-11.734297971|-16.36199629|108.655736094|-0.518773258|-0.604513981|-0.604513981|-12.134193694|-16.968396319|108.049336064|-0.321439465|-0.669580716|-0.669580716|3.467335639|-13.162993069|-17.771005092|107.246727283|-10.805472801|-15.500580954|109.517151412|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_16                       As String  = "c1y_2_P10_a|mcyl|-11.853687954|-16.073708516|108.944023867|-0.216439614|-0.690345527|-0.690345527|1.08|3.538233893|-12.134193694|-16.968396319|108.049336064|-0.321439465|-0.669580716|-0.669580716|-12.338996192|-17.621624655|107.396107729|-0.108866875|-0.702903978|-0.702903978|3.467335639|-13.418996157|-18.389866036|106.627866238|-11.105394463|-16.165787717|108.851944861|0.85|0.35|0.1;c1y_2_P11_a|mcyl|-12.338996192|-16.705214266|108.312518117|0|-0.707106781|-0.707106781|1.08|1.769116946|-12.338996192|-17.621624655|107.396107729|-0.108866875|-0.702903978|-0.702903978|0|0|0|0|0|0|1.73366782|-13.418995859|-18.71984412|106.297888263|-11.258996192|-16.853383193|108.16434919|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_17                       As String  = "c1y_2_P1_b|mcyl|-17.04004002|-7.97860817|105.529721624|0|0|1|1.08|3.456|0|0|0|0|0|0|-17.04004002|-7.97860817|107.689721624|0|-0.382683432|0.923879533|7.91500393|-18.120039937|-9.058607837|105.529721624|-15.960040103|-6.89860817|108.137072271|0.85|0.35|0.1;c1y_2_P2_b|mcyl|-17.04004002|-7.062197782|106.773311235|0|-0.707106781|0.707106781|1.08|6.912|-17.04004002|-7.97860817|107.689721624|0|-0.382683432|0.923879533|-17.04004002|-11.033309465|110.744422918|0|-0.923879533|0.382683432|15.830007859|-18.120039687|-11.480660078|107.242371011|-15.96004002|-6.898608253|111.824422835|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_18                       As String  = "c1y_2_P3_b|mcyl|-17.04004002|-9.737309465|110.744422918|0|-1|0|1.08|3.783666094|-17.04004002|-11.033309465|110.744422918|0|-0.923879533|0.382683432|-17.04004002|-12.224975559|110.744422918|0.117769044|-0.990579507|-0.069876265|4.366686028|-18.120039687|-12.374275948|109.664423002|-15.96004002|-10.585958852|111.824422835|0.85|0.35|0.1;c1y_2_P4_b|mcyl|-17.342421708|-10.977581366|110.923835965|0.233319204|-0.96249552|-0.138435992|1.08|3.786403266|-17.04004002|-12.224975559|110.744422918|0.117769044|-0.990579507|-0.069876265|-16.761362801|-13.374583352|110.579074517|0.3444734|-0.916277167|-0.204387449|4.376715994|-18.120040012|-13.811285674|109.51957144|-15.74066004|-12.075675162|111.824422775|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_19                       As String  = "c1y_2_P5_b|mcyl|-17.343444841|-12.269360707|110.924443023|0.449137377|-0.85279525|-0.266488045|1.08|3.786403266|-16.761362801|-13.374583352|110.579074517|0.3444734|-0.916277167|-0.204387449|-16.224911651|-14.393164784|110.260780326|0.545339163|-0.77324583|-0.323567743|4.376715994|-17.782065476|-15.084512386|109.237182416|-15.314210976|-12.937881005|111.638577872|0.85|0.35|0.1;c1y_2_P6_b|mcyl|-17.043032674|-13.513015291|110.746198559|0.631266222|-0.679127695|-0.374551106|1.08|3.786403266|-16.224911651|-14.393164784|110.260780326|0.545339163|-0.77324583|-0.323567743|-15.470925214|-15.204317122|109.813415262|0.705299602|-0.572214126|-0.418477557|4.376715994|-17.135612437|-16.098452825|108.831561895|-14.70178598|-13.701817106|111.284378273|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_20                       As String  = "c1y_2_P7_b|mcyl|-16.463718812|-14.615259879|110.402472505|0.766044443|-0.454519478|-0.454519478|1.08|3.971161246|-15.470925214|-15.204317122|109.813415262|0.705299602|-0.572214126|-0.418477557|-14.414426405|-15.831172771|109.186559612|0.691513056|-0.510788456|-0.510788456|5.053734575|-16.240064543|-16.761455117|108.256277357|-13.629608637|-14.310181456|110.795268733|0.85|0.35|0.1;c1y_2_P8_b|mcyl|-15.203381217|-15.104135528|109.913596855|0.608761429|-0.560985527|-0.560985527|1.08|3.538233893|-14.414426405|-15.831172771|109.186559612|0.691513056|-0.510788456|-0.510788456|-13.838395709|-16.36199629|108.655736094|0.518773258|-0.604513981|-0.604513981|3.467335639|-15.199243971|-17.223411767|107.794320636|-12.909570266|-14.900890294|110.116842106|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_21                       As String  = "c1y_2_P9_b|mcyl|-14.386108976|-15.531446419|109.486285965|0.422618262|-0.640856382|-0.640856382|1.08|3.538233893|-13.838395709|-16.36199629|108.655736094|0.518773258|-0.604513981|-0.604513981|-13.438499985|-16.968396319|108.049336064|0.321439465|-0.669580716|-0.669580716|3.467335639|-14.767221153|-17.77100505|107.246727345|-12.409700915|-15.500580823|109.517151565|0.85|0.35|0.1;c1y_2_P10_b|mcyl|-13.719005725|-16.073708516|108.944023867|0.216439614|-0.690345527|-0.690345527|1.08|3.538233893|-13.438499985|-16.968396319|108.049336064|0.321439465|-0.669580716|-0.669580716|-13.233697487|-17.621624655|107.396107729|0.108866875|-0.702903978|-0.702903978|3.467335639|-14.467299327|-18.389866121|106.627866461|-12.153697639|-16.165787504|108.851944752|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_22                       As String  = "c1y_2_P11_b|mcyl|-13.233697487|-16.705214266|108.312518117|0|-0.707106781|-0.707106781|1.08|1.769116946|-13.233697487|-17.621624655|107.396107729|0.108866875|-0.702903978|-0.702903978|0|0|0|0|0|0|1.73366782|-14.313697154|-18.71984412|106.297888263|-12.153697487|-16.853383262|108.164349121|0.85|0.35|0.1;c1y_2_NECK|cyl|-12.78634684|-17.956168856|107.061563528|0|-0.707106781|-0.707106781|1.527350647|6.109402589|44.774023614|-14.313697487|-23.356168856|101.661563528|-11.258996192|-16.876168856|108.141563528|0.85|0.35|0.1;" ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_23                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
Const C1Y_24                       As String  = ""           ' plant_geometry.c1_outlet_y_bodies() bodies
' END GENERATED

Const OUT_ROOT As String = "C:\Users\engin\carbon_intelligence\geometry\output\"

Const VOL_TOL As Double = 0.001   ' relative, on each body's volume
Const BOX_TOL As Double = 0.001   ' absolute [m], on each body's extent
Const DIR_TOL As Double = 0.000001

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
    ReDim bP(nB - 1, 19): ReDim bV(nB - 1): ReDim bBox(nB - 1, 5): ReDim bRGB(nB - 1, 2)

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
                If Abs(mp(3) - bV(i)) > VOL_TOL * bV(i) Then _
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
