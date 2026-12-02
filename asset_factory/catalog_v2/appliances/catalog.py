"""Appliances category («Техника») of RoomFit catalog v2: model list and catalogue metadata.

Plain Python (no bpy): imported by build.py (spec.json) and by gen.py inside Blender.
Each model reproduces the proportions and design language of a concrete best-selling reference
product (see `reference`, internal metadata only: no logos, names or model numbers on the model).
`geo` holds the builder parameters in metres; spec.json dimensions are measured from the GLB.
"""

CATEGORY = "appliances"
CATALOG = "Техника"
NODE_PREFIXES = ("door", "drawer", "lid", "screen", "panel")


def V(*rows):
    return [dict(id=i, name=n, color=c, roughness=r) for i, n, c, r in rows]


MODELS = {}

MODELS["fridge-bottom-60-185"] = dict(
    name="Холодильник двухкамерный 60 см, 185 см, No Frost, серебристый", type="fridge", installation="floor", clearance=1000,
    reference=dict(brand="Samsung", model="RB33A3240SA", url="https://www.samsung.com/kz_ru/refrigerators/bottom-mount-freezer/"),
    variants=V(("original", "Серебристый (нерж.)", "#bcbfc1", .34), ("white", "Белый", "#eeeeeb", .3), ("beige", "Бежевый", "#d8cdb8", .32)),
    tags=["холодильник", "двухкамерный", "нижняя морозилка", "No Frost", "60 см", "Samsung"], style="modern",
    description="Двухкамерный холодильник 59,5×67,5×185 см с нижней морозильной камерой и системой No Frost: плоские металлические двери, утопленные ручки-ниши в торцах дверей.",
    inspiration="Samsung RB33A (RB3000A) bottom-freezer: flat refined-inox doors, side-edge recessed grips, internal display.",
    geo=dict(size=(.595, .675, 1.85), split=.66, color="#bcbfc1", channel=((.73, 1.18), (.3, .6)), door_t=.055))
MODELS["fridge-bottom-60-203"] = dict(
    name="Холодильник двухкамерный 60 см, 203 см, Total No Frost, дисплей", type="fridge", installation="floor", clearance=1000,
    reference=dict(brand="LG", model="GA-B509CQSL / GC-B509SMUM", url="https://www.lg.com/kz/refrigerators/bottom-freezer/gc-b509smum/"),
    variants=V(("original", "Платиновый серебристый", "#a7aaad", .34), ("black-steel", "Чёрная сталь", "#2d2e30", .38), ("beige", "Бежевый", "#d6cbb6", .32), ("white", "Белый", "#efefec", .3)),
    tags=["холодильник", "двухкамерный", "нижняя морозилка", "Total No Frost", "дисплей", "60 см", "LG"], style="modern",
    description="Высокий двухкамерный холодильник 59,5×68,2×203 см: нижняя морозилка, внешний LED-дисплей на двери, ручки-карманы в торцах верхней части дверей.",
    inspiration="LG GA-B509 DoorCooling+ bottom-freezer: flat platinum-silver doors, pocket grips on the door edge, external LED display.",
    geo=dict(size=(.595, .682, 2.03), split=.76, color="#a7aaad", channel=((1.45, 1.92), (.42, .72)), door_t=.06, display=(.16, 1.52)))
MODELS["fridge-side-by-side-91"] = dict(
    name="Холодильник Side-by-Side 91 см с диспенсером, чёрный матовый", type="fridge", installation="floor", clearance=1000,
    reference=dict(brand="Samsung", model="RS64R5331B4", url="https://www.samsung.com/kz_ru/refrigerators/side-by-side/"),
    variants=V(("original", "Чёрный матовый", "#26272a", .5), ("inox", "Нержавеющая сталь", "#b8bbbd", .34)),
    tags=["холодильник", "side-by-side", "диспенсер", "No Frost", "91 см", "Samsung"], style="modern",
    description="Двухдверный холодильник Side-by-Side 91,2×71,6×178 см: морозильная камера слева с диспенсером льда и воды, холодильная справа, вертикальные ручки-планки.",
    inspiration="Samsung RS64R5331B4 side-by-side: gentle-black matt doors, ice & water dispenser on the freezer door, vertical bar handles, black hinge covers.",
    geo=dict(size=(.912, .716, 1.78), color="#26272a", finish="matte", left_frac=.45, bar_z=(.78, 1.5), disp_z=(.98, 1.3), cap_h=.036))
MODELS["fridge-cross-door-91"] = dict(
    name="Холодильник четырёхдверный Cross Door 91 см, нерж.", type="fridge", installation="floor", clearance=1000,
    reference=dict(brand="Haier", model="HTF-610DM7RU", url="https://www.haier-europe.com/"),
    variants=V(("original", "Нержавеющая сталь", "#bfc1c3", .34), ("black", "Чёрный", "#232426", .4)),
    tags=["холодильник", "cross door", "четырёхдверный", "French Door", "No Frost", "91 см", "Haier"], style="modern",
    description="Четырёхдверный холодильник Cross Door 90,8×73,8×190 см: две распашные двери холодильной камеры сверху, две двери морозилки снизу, тонкие вертикальные ручки и сенсорный дисплей.",
    inspiration="Haier HTF-610DM7 cross-door: four hinged doors (55/45 split), slim vertical bar handles on the centre edges, external touch display.",
    geo=dict(size=(.908, .738, 1.9), color="#bfc1c3", split=.9, bar_top=.42, bar_bot=.3, display=1.45))
MODELS["fridge-compact-85"] = dict(
    name="Холодильник компактный под столешницу 85 см", type="fridge", installation="floor", clearance=800,
    reference=dict(brand="Bosch", model="KTR15NWFA", url="https://www.bosch-home.co.uk/en/product/KTR15NWFAG"),
    variants=V(("original", "Белый", "#f1f1ee", .28)),
    tags=["холодильник", "компактный", "под столешницу", "однокамерный", "56 см", "Bosch"], style="modern",
    description="Однокамерный холодильник-«тумба» 56×58×85 см с рабочей поверхностью сверху; ручка-выемка вдоль верхнего края двери.",
    inspiration="Bosch Serie 2 KTR15NWFA table-top fridge: white, worktop lid, finger groove along the top of the door.",
    geo=dict(size=(.56, .58, .85), color="#f1f1ee", finish="enamel"))

# ------------------------------------------------------------------ cooking
MODELS["cooker-electric-50"] = dict(
    name="Плита электрическая 50 см, стеклокерамика, белая", type="stove", installation="floor", clearance=900,
    reference=dict(brand="Gorenje", model="GEC5B41WG", url="https://formulatv.ru/catalog/elektricheskie-pliti/gorenje-gec5b41wg.html"),
    variants=V(("original", "Белый", "#f2f1ee", .2), ("silver", "Серебристый", "#b9bbbd", .3)),
    tags=["плита", "электрическая", "стеклокерамика", "50 см", "духовка", "Gorenje"], style="modern",
    description="Отдельностоящая электроплита 50×59,4×85 см: стеклокерамическая панель с 4 конфорками Hi-Light, ряд поворотных переключателей, духовка 71 л с двойным стеклом, ящик для посуды.",
    inspiration="Gorenje GEC5B41WG: white enamel body, black glass-ceramic top with 4 printed zones, knob row on the fascia, framed glass oven door with bar handle, storage drawer.",
    geo=dict(size=(.5, .594, .85), color="#f2f1ee", knobs=6, knob="#2a2b2d", door="window"))
MODELS["cooker-electric-60"] = dict(
    name="Плита электрическая 60 см, стеклокерамика, нерж., с таймером", type="stove", installation="floor", clearance=900,
    reference=dict(brand="Beko", model="FSE67310GX", url="https://www.beko.com/"),
    variants=V(("original", "Нержавеющая сталь", "#c4c6c8", .34), ("white", "Белый", "#f1f0ed", .25), ("black", "Чёрный", "#232426", .3)),
    tags=["плита", "электрическая", "стеклокерамика", "60 см", "таймер", "конвекция", "Beko"], style="modern",
    description="Электроплита 60×60×85 см из нержавеющей стали: стеклокерамика с 4 конфорками, стальная панель управления с цифровым таймером, полностью стеклянная дверь духовки с трубчатой ручкой, ящик.",
    inspiration="Beko FSE67310GX: stainless fascia with knobs and a central digital timer, full black-glass oven door with steel top strip and tubular handle.",
    geo=dict(size=(.6, .6, .85), color="#c4c6c8", finish="inox", knobs=8, knob="steel", timer=True, fascia="steel", door="glass"))
MODELS["cooker-gas-50"] = dict(
    name="Плита газовая 50 см, чугунные решётки, стеклянная крышка", type="stove", installation="floor", clearance=900,
    reference=dict(brand="Gefest", model="ПГ 5100-02 0010", url="https://expertcen.ru/"),
    variants=V(("original", "Белый", "#f3f2ef", .2), ("brown", "Коричневый", "#5a4334", .25), ("silver", "Серебристый", "#b6b8ba", .3)),
    tags=["плита", "газовая", "чугунные решётки", "50 см", "электроподжиг", "Gefest"], style="classic",
    description="Газовая плита 50×58,5×85 см: 4 конфорки, чугунные решётки, электроподжиг, газовая духовка 52 л с газовым грилем, тонированная стеклянная крышка, ящик.",
    inspiration="Gefest 5100-02: white enamel, four burners under two cast-iron grates, knob row with ignition button above the windowed oven door, glass lid.",
    geo=dict(size=(.5, .585, .85), color="#f3f2ef"))
MODELS["hob-induction-60"] = dict(
    name="Варочная панель индукционная 60 см, чёрное стекло", type="stove", type_proposed="hob", installation="floor", elevation=854, render_elevation=0, clearance=0,
    mounting="built-in", cutout=dict(width_mm=560, depth_mm=490),
    reference=dict(brand="Bosch", model="PUE611BB5E", url="https://media3.bosch-home.com/Documents/specsheet/en-AU/PUE611BB5E.pdf"),
    variants=V(("original", "Чёрное стекло", "#0b0b0c", .04)),
    tags=["варочная панель", "индукция", "встраиваемая", "60 см", "Bosch"], style="minimal",
    description="Встраиваемая индукционная панель 59,2×52,2 см без рамки: 4 зоны, сенсорное управление по центру переднего края. Вырез 56×49 см.",
    inspiration="Bosch Serie 4 PUE611BB5E: frameless black glass with bevelled front edge, four zones marked by corner ticks, TouchSelect strip at the front centre.",
    geo=dict(size=(.592, .522, .051), color="#0b0b0c"))
MODELS["hob-gas-60"] = dict(
    name="Варочная панель газовая 60 см, газ на стекле", type="stove", type_proposed="hob", installation="floor", elevation=874, render_elevation=0, clearance=0,
    mounting="built-in", cutout=dict(width_mm=560, depth_mm=490),
    reference=dict(brand="Bosch", model="PPP6A6B20", url="https://www.bosch-home.com/"),
    variants=V(("original", "Чёрное стекло", "#0b0b0c", .04), ("white-glass", "Белое стекло", "#eeeeec", .05)),
    tags=["варочная панель", "газовая", "газ на стекле", "чугунные решётки", "встраиваемая", "60 см", "Bosch"], style="modern",
    description="Встраиваемая газовая панель 59×52 см на закалённом стекле: 4 конфорки, две секции чугунных решёток, ручки вдоль правого края.",
    inspiration="Bosch Serie 6 PPP6A6B20 gas-on-glass: black tempered glass, two cast-iron grate sections, four knobs on the right front edge.",
    geo=dict(size=(.59, .52, .058), color="#0b0b0c"))
MODELS["oven-builtin-60"] = dict(
    name="Духовой шкаф встраиваемый 60 см, чёрное стекло", type="stove", type_proposed="oven", installation="floor", elevation=260, render_elevation=0, clearance=900,
    mounting="built-in", cutout=dict(width_mm=560, height_mm=585, depth_mm=550),
    reference=dict(brand="Bosch", model="HBF534EB0R", url="https://www.bosch-home.com/"),
    variants=V(("original", "Чёрное стекло", "#0c0c0d", .04)),
    tags=["духовой шкаф", "встраиваемый", "60 см", "электрический", "Bosch"], style="modern",
    description="Встраиваемый электрический духовой шкаф 59,5×54,8×59,4 см: панель из чёрного стекла с двумя поворотными переключателями и LED-дисплеем, стеклянная дверь с длинной стальной ручкой.",
    inspiration="Bosch Serie 4 HBF534EB0R: black glass front, steel trim strip, two knobs with central display, full-width bar handle.",
    geo=dict(size=(.595, .505, .594), color="#0c0c0d"))
MODELS["microwave-countertop"] = dict(
    name="Микроволновая печь соло 23 л, белая", type="stove", type_proposed="microwave", installation="floor", elevation=900, render_elevation=0, clearance=400,
    mounting="countertop",
    reference=dict(brand="Samsung", model="MS23K3513AW", url="https://www.samsung.com/kz_ru/microwave-ovens/"),
    variants=V(("original", "Белый", "#f2f2ef", .3), ("black", "Чёрный", "#1d1e20", .3), ("silver", "Серебристый", "#b8babc", .32)),
    tags=["микроволновка", "23 л", "настольная", "Samsung"], style="modern",
    description="Настольная микроволновая печь 48,9×37,4×27,5 см: белый корпус, зеркальная чёрная дверца без ручки, панель управления справа с дисплеем и кнопкой открывания.",
    inspiration="Samsung MS23K3513AW: white cabinet, handle-less mirror-black door, right-hand black control panel with display, buttons and dial.",
    geo=dict(size=(.489, .374, .275), color="#f2f2ef", fit=(.489, .374, .275)))
MODELS["microwave-builtin"] = dict(
    name="Микроволновая печь встраиваемая 60 см, чёрное стекло", type="stove", type_proposed="microwave", installation="floor", elevation=1400, render_elevation=0, clearance=400,
    mounting="built-in", cutout=dict(width_mm=560, height_mm=362, depth_mm=300),
    reference=dict(brand="Bosch", model="BFL524MB0", url="https://www.bosch-home.com/"),
    variants=V(("original", "Чёрное стекло", "#0c0c0d", .04)),
    tags=["микроволновка", "встраиваемая", "60 см", "Bosch"], style="modern",
    description="Встраиваемая микроволновая печь 59,4×31,7×38,2 см для навесного шкафа 60 см: стеклянный фасад, дверца без ручки на левых петлях, дисплей и поворотный переключатель справа.",
    inspiration="Bosch Serie 6 BFL524MB0: black glass, left-hinged handle-less door, right-hand panel with display, rotary knob and open button.",
    geo=dict(size=(.594, .317, .382), color="#0c0c0d", fit=(.594, .317, .382)))
MODELS["hood-inclined-60"] = dict(
    name="Вытяжка наклонная 60 см, чёрное стекло", type="stove", type_proposed="hood", installation="wall", elevation=1550, clearance=0,
    reference=dict(brand="Bosch", model="DWK065G60R", url="https://www.bosch-home.com/"),
    variants=V(("original", "Чёрное стекло", "#0b0b0c", .04), ("white-glass", "Белое стекло", "#efefed", .05)),
    tags=["вытяжка", "наклонная", "60 см", "стекло", "Bosch"], style="modern",
    description="Наклонная настенная вытяжка 59,6×38,6 см с фронтальной панелью из чёрного стекла, сенсорным управлением на нижней кромке и стальным коробом (высота 75–108 см, в модели 90 см).",
    inspiration="Bosch DWK065G60R: angled black glass front, touch controls with display on the lower edge, LED lights, stainless chimney.",
    geo=dict(size=(.596, .386, .9), body_h=.354, chimney=(.24, .19), color="#0b0b0c"))
MODELS["hood-chimney-60"] = dict(
    name="Вытяжка купольная Т-образная 60 см, нерж.", type="stove", type_proposed="hood", installation="wall", elevation=1550, clearance=0,
    reference=dict(brand="Bosch", model="DWB66DM50", url="https://www.bosch-home.com/"),
    variants=V(("original", "Нержавеющая сталь", "#c9cbcd", .3), ("black", "Чёрный", "#222325", .35)),
    tags=["вытяжка", "Т-образная", "каминная", "60 см", "нержавеющая сталь", "Bosch"], style="modern",
    description="Настенная Т-образная вытяжка 60×50 см: плоский козырёк 5,3 см с кнопками на передней кромке, прямоугольный стальной короб (высота 63,5–96,5 см, в модели 80 см).",
    inspiration="Bosch Serie 4 DWB66DM50 box hood: slim flat stainless canopy, push buttons on the front edge, rectangular telescopic chimney.",
    geo=dict(size=(.6, .5, .8), canopy_t=.053, chimney=(.25, .21), color="#c9cbcd"))
MODELS["hood-chimney-90"] = dict(
    name="Вытяжка купольная Т-образная 90 см, нерж.", type="stove", type_proposed="hood", installation="wall", elevation=1550, clearance=0,
    reference=dict(brand="Bosch", model="DWB96DM50", url="https://www.bosch-home.com/"),
    variants=V(("original", "Нержавеющая сталь", "#c9cbcd", .3), ("black", "Чёрный", "#222325", .35)),
    tags=["вытяжка", "Т-образная", "каминная", "90 см", "нержавеющая сталь", "Bosch"], style="modern",
    description="Настенная Т-образная вытяжка 90×50 см для широких плит: плоский стальной козырёк с кнопками, три жировых фильтра, прямоугольный короб (в модели высота 80 см).",
    inspiration="Bosch Serie 4 DWB96DM50: 90 cm version of the slim box hood.",
    geo=dict(size=(.9, .5, .8), canopy_t=.053, chimney=(.25, .21), color="#c9cbcd"))

# ------------------------------------------------------------------ laundry & dishwashing
MODELS["washer-front-60"] = dict(
    name="Стиральная машина фронтальная 60×60, 9 кг", type="washer", installation="floor", clearance=900,
    reference=dict(brand="Samsung", model="WW90T4041CE", url="https://www.samsung.com/kz_ru/washers-and-dryers/"),
    variants=V(("original", "Белый", "#f3f3f1", .22), ("inox", "Серебристый (Inox)", "#b9bbbd", .3)),
    tags=["стиральная машина", "фронтальная загрузка", "9 кг", "60 см", "инвертор", "Samsung"], style="modern",
    description="Полноразмерная стиральная машина 60×60×85 см на 9 кг: большой люк с тёмным ободом и тонированным стеклом, лоток для порошка слева, селектор программ и LED-дисплей.",
    inspiration="Samsung WW90T4041CE: white cabinet, large porthole with dark-tinted ring, detergent drawer top-left, dial left of centre, display and buttons on the right.",
    geo=dict(size=(.6, .6, .85), color="#f3f3f1", style="samsung", door_r=.235, door_z=.45, door_proud=.05, ring="#2b2e31",
             layout=dict(drawer=.16, knob_x=-.065, knob_r=.034, display_x=.1, display_w=.1, buttons=(.185, 3))))
MODELS["washer-slim-45"] = dict(
    name="Стиральная машина узкая 45 см, 7 кг", type="washer", installation="floor", clearance=900,
    reference=dict(brand="LG", model="F2V5HS0W", url="https://www.lg.com/kz/washing-machines/lg-F2V5HS0W"),
    variants=V(("original", "Белый", "#f4f4f2", .22)),
    tags=["стиральная машина", "узкая", "фронтальная загрузка", "7 кг", "45 см", "Direct Drive", "LG"], style="modern",
    description="Узкая стиральная машина 60×48×85 см (корпус 45,5 см) на 7 кг: чёрная тонированная дверца из закалённого стекла, хромированный селектор и сенсорный дисплей.",
    inspiration="LG F2V5HS0W slim washer: flat white front, full black tinted-glass round door with a thin chrome rim, large metal-finish knob, LED display.",
    geo=dict(size=(.6, .48, .85), color="#f4f4f2", style="lg", door_r=.235, door_z=.46, door_proud=.036, glass="#0d1013", glass_a=.85, bezel_m="#e9e9e7",
             layout=dict(drawer=.17, knob_x=-.035, knob_r=.035, display_x=.11, display_w=.11, buttons=(.2, 2))))
MODELS["dryer-heatpump-60"] = dict(
    name="Сушильная машина с тепловым насосом 9 кг", type="washer", type_proposed="dryer", installation="floor", clearance=900,
    reference=dict(brand="Samsung", model="DV90T5240AW", url="https://www.samsung.com/kz_ru/washers-and-dryers/"),
    variants=V(("original", "Белый", "#f3f3f1", .22)),
    tags=["сушильная машина", "тепловой насос", "9 кг", "60 см", "Samsung"], style="modern",
    description="Сушильная машина с тепловым насосом 60×65×85 см (с дверцей) на 9 кг: чёрная рамка люка с дымчатым стеклом, навеска справа, бак для конденсата слева сверху, решётка теплообменника внизу.",
    inspiration="Samsung DV90T5240AW heat-pump dryer: white body, black door frame hinged on the right, condensate tank drawer top-left, knob and LCD, lower heat-exchanger grille.",
    geo=dict(size=(.6, .65, .85), color="#f3f3f1", style="dryer", hinge="right", door_r=.22, door_z=.47, door_proud=.026, ring="#1f2022", glass="#5d6368", glass_a=.55,
             layout=dict(drawer=None, knob_x=.02, knob_r=.033, display_x=.15, display_w=.1, buttons=(.235, 1))))
MODELS["washer-top-40"] = dict(
    name="Стиральная машина с вертикальной загрузкой 40 см, 6 кг", type="washer", installation="floor", clearance=600,
    reference=dict(brand="Electrolux", model="EW6TN4261", url="https://expertcen.ru/"),
    variants=V(("original", "Белый", "#f3f3f1", .22)),
    tags=["стиральная машина", "вертикальная загрузка", "6 кг", "40 см", "Electrolux"], style="modern",
    description="Узкая стиральная машина с вертикальной загрузкой 40×60×89 см на 6 кг: откидная крышка сверху, наклонная панель управления с дисплеем и селектором у задней кромки.",
    inspiration="Electrolux EW6TN4261 top-loader: narrow white box, top lid over the front two-thirds, sloped rear control console with display and knob.",
    geo=dict(size=(.4, .6, .89), color="#f3f3f1"))
MODELS["dishwasher-45"] = dict(
    name="Посудомоечная машина отдельностоящая 45 см", type="washer", type_proposed="dishwasher", installation="floor", clearance=700,
    reference=dict(brand="Bosch", model="SPS2HKW1DR", url="https://formulatv.ru/"),
    variants=V(("original", "Белый", "#f3f3f1", .25), ("silver", "Серебристый", "#c0c2c4", .3)),
    tags=["посудомоечная машина", "узкая", "45 см", "отдельностоящая", "Bosch"], style="modern",
    description="Узкая отдельностоящая посудомоечная машина 45×60×84,5 см на 10 комплектов: столешница, дверца с панелью управления и дисплеем по верхнему краю, ручка-выемка, цоколь.",
    inspiration="Bosch Serie 2 SPS2HKW1DR: white, worktop lid, control strip with display along the top of the door, recessed grip, grey plinth.",
    geo=dict(size=(.45, .6, .845), color="#f3f3f1"))
MODELS["dishwasher-60"] = dict(
    name="Посудомоечная машина отдельностоящая 60 см, нерж.", type="washer", type_proposed="dishwasher", installation="floor", clearance=700,
    reference=dict(brand="Bosch", model="SMS2HVI66 (G/E)", url="https://www.bosch-home.co.uk/"),
    variants=V(("original", "Нержавеющая сталь", "#c6c8ca", .32), ("white", "Белый", "#f3f3f1", .25)),
    tags=["посудомоечная машина", "полноразмерная", "60 см", "отдельностоящая", "нержавеющая сталь", "Bosch"], style="modern",
    description="Полноразмерная посудомоечная машина 60×60×84,5 см на 13 комплектов: дверца из матовой нержавеющей стали с защитой от отпечатков, панель управления с дисплеем, ручка-выемка.",
    inspiration="Bosch Serie 2 SMS2HVI66: brushed anti-fingerprint steel door, control strip with display on top of the door, recessed grip, white worktop and sides.",
    geo=dict(size=(.6, .6, .845), color="#c6c8ca", finish="inox", strip="#c3c5c7", side="#e9e9e6"))

# ------------------------------------------------------------------ TV & audio
MODELS["tv-43-feet"] = dict(
    name="Телевизор 43\" 4K, на ножках", type="shelf", type_proposed="tv", installation="floor", clearance=0,
    reference=dict(brand="Samsung", model="UE43DU7100UXCE", url="https://www.samsung.com/kz_ru/tvs/"),
    variants=V(("original", "Чёрный", "#1d1e20", .4)),
    tags=["телевизор", "43 дюйма", "4K UHD", "Smart TV", "Samsung"], style="modern",
    description="Телевизор 43\" 4K: 96,8×61×19,1 см на подставке (экран 96,8×56,1×6 см). Тонкая рамка с трёх сторон, утолщённый низ, две тонкие наклонные ножки. Ставится на тумбу.",
    inspiration="Samsung Crystal UHD DU7100 43\": thin black three-side bezel, slightly deeper bottom edge, two slim angled feet inset from the ends.",
    geo=dict(panel=(.9675, .5614, .0597), lift=.0483, color="#1d1e20", t_front=.022, chin=.006, bump=(.7, .36, .0483 + .24),
             stand=dict(type="feet", spacing=.64, depth=.2, style="vee", width=.035)))
MODELS["tv-55-feet"] = dict(
    name="Телевизор 55\" 4K, на ножках-полумесяцах", type="shelf", type_proposed="tv", installation="floor", clearance=0,
    reference=dict(brand="LG", model="55UT80006LA", url="https://www.lg.com/uk/tvs-soundbars/4k-uhd-tvs/55ut80006la/"),
    variants=V(("original", "Тёмно-синий графит", "#24272d", .38)),
    tags=["телевизор", "55 дюймов", "4K UHD", "Smart TV", "LG"], style="modern",
    description="Телевизор 55\" 4K: 123,5×77,6×23,1 см на подставке (экран 123,5×71,5×5,8 см), узкая рамка, две ножки-полумесяца у краёв. Ставится на тумбу.",
    inspiration="LG UT80 55\": dark ashed-blue narrow bezel, rear electronics bulge, two crescent feet near the ends.",
    geo=dict(panel=(1.235, .715, .0575), lift=.061, color="#24272d", t_front=.022, chin=.0, bump=(.95, .42, .061 + .3),
             stand=dict(type="feet", spacing=.84, depth=.231, style="arc", width=.045)))
MODELS["tv-65-oled"] = dict(
    name="Телевизор OLED 65\" на центральной подставке", type="shelf", type_proposed="tv", installation="floor", clearance=0,
    reference=dict(brand="LG", model="OLED65C4RLA", url="https://www.lg.com/sg/tvs-soundbars/oled/oled65c4psa/"),
    variants=V(("original", "Тёмный серебристый", "#3a3b3e", .35)),
    tags=["телевизор", "65 дюймов", "OLED", "4K", "центральная подставка", "LG"], style="modern",
    description="OLED-телевизор 65\": 144,1×88×23 см на подставке (экран 144,1×82,6×4,5 см). Сверхтонкая верхняя часть панели, утолщение с электроникой снизу, низкая центральная подставка 47×23 см.",
    inspiration="LG OLED evo C4 65\": razor-thin upper panel, deeper lower electronics section, low centre pedestal stand, dark silver finish.",
    geo=dict(panel=(1.441, .826, .0451), lift=.054, color="#3a3b3e", t_front=.0055, chin=.012, bump=(1.1, .42, .054 + .23),
             stand=dict(type="pedestal", base=(.47, .23, .012), neck_w=.26, rc=.05)))
MODELS["tv-75-feet"] = dict(
    name="Телевизор QLED 75\" ультратонкий, на ножках", type="shelf", type_proposed="tv", installation="floor", clearance=0,
    reference=dict(brand="Samsung", model="QE75Q60DAUXCE", url="https://www.samsung.com/kz_ru/tvs/"),
    variants=V(("original", "Титановый чёрный", "#2a2b2e", .35)),
    tags=["телевизор", "75 дюймов", "QLED", "4K", "AirSlim", "Samsung"], style="modern",
    description="QLED-телевизор 75\": 167,7×99,7×32 см на подставке (экран 167,7×96×2,7 см) — ровная тонкая панель AirSlim, одинаковая узкая рамка, две ножки.",
    inspiration="Samsung Q60D 75\" AirSlim: uniformly thin flat panel, even narrow titan-black bezel, two feet inset ~1.26 m apart.",
    geo=dict(panel=(1.6767, .9598, .0266), lift=.0375, color="#2a2b2e", t_front=.0266, chin=0, stand=dict(type="feet", spacing=1.22, depth=.32, style="blade", thick=.016)))
MODELS["tv-frame-55"] = dict(
    name="Телевизор-картина 55\" настенный, рама", type="wall-shelf", type_proposed="tv", installation="wall", elevation=900, clearance=0,
    reference=dict(brand="Samsung", model="The Frame QE55LS03D", url="https://www.samsung.com/kz_ru/tvs/the-frame/"),
    variants=V(("original", "Белая рамка", "#efede8", .55), ("black", "Чёрная рамка", "#1e1f21", .5), ("teak", "Тик", "#9a6b44", .55),
               ("beige", "Бежевая рамка", "#d9ccb4", .55), ("brown", "Коричневая рамка", "#5b4231", .55)),
    tags=["телевизор", "55 дюймов", "телевизор-картина", "настенный", "QLED", "Samsung"], style="modern",
    description="Телевизор-картина 55\" 123,8×70,9×2,5 см, вплотную к стене: сменная магнитная рамка, матовый антибликовый экран в режиме «Арт» (абстрактный пейзаж с паспарту).",
    inspiration="Samsung The Frame LS03D 55\": flush no-gap wall mount, magnetic square-profile bezel (white/teak/beige/brown/black), matte screen showing art with a digital mat.",
    geo=dict(panel=(1.2379, .7088, .0249), bezel=.0125, bezel_t=.0249, color="#efede8"))
MODELS["soundbar"] = dict(
    name="Саундбар 3.1 с металлической решёткой", type="shelf", type_proposed="soundbar", installation="floor", clearance=0,
    reference=dict(brand="Samsung", model="HW-Q600C", url="https://www.samsung.com/kz_ru/audio-video/"),
    variants=V(("original", "Чёрный", "#1e1f21", .5)),
    tags=["саундбар", "акустика", "Dolby Atmos", "Samsung"], style="modern",
    description="Саундбар 103×10,5×5,7 см: обтекаемый корпус с металлической перфорированной решёткой спереди, кнопки сверху, LED-индикатор справа. Сабвуфер не входит в модель.",
    inspiration="Samsung HW-Q600C main bar: low rounded black body, wrap-around perforated metal grille, top buttons, small front-right LED display.",
    geo=dict(size=(1.03, .105, .054), color="#1e1f21"))

# ------------------------------------------------------------------ climate & small
MODELS["ac-split-wall"] = dict(
    name="Кондиционер настенный, внутренний блок 9000 BTU", type="wall-shelf", type_proposed="air-conditioner", installation="wall", elevation=2150, clearance=300,
    reference=dict(brand="Samsung", model="AR09TXHQASINUA (AR35)", url="https://www.samsung-climatesolutions.com/"),
    variants=V(("original", "Белый", "#f4f4f1", .32)),
    tags=["кондиционер", "сплит-система", "внутренний блок", "9000 BTU", "настенный", "Samsung"], style="modern",
    description="Внутренний блок настенной сплит-системы 80,5×19,4×28,5 см (9000 BTU, до 25 м²): глянцевая белая лицевая панель, широкие жалюзи снизу, LED-индикатор температуры справа. Высота монтажа ~2,15 м до низа блока, 15 см до потолка.",
    inspiration="Samsung AR35 (AR09TXHQASINUA) wall indoor unit: soft rounded white body, flat front panel, full-width bottom louvre, small temperature display front-right.",
    geo=dict(size=(.805, .194, .285), color="#f4f4f1"))
MODELS["air-purifier"] = dict(
    name="Очиститель воздуха напольный, круговой забор воздуха", type="lamp", type_proposed="air-purifier", installation="floor", clearance=300,
    reference=dict(brand="Xiaomi", model="Smart Air Purifier 4 (AC-M16-SC)", url="https://www.mi.com/global/product/xiaomi-smart-air-purifier-4/specs"),
    variants=V(("original", "Белый", "#f2f2f0", .38)),
    tags=["очиститель воздуха", "HEPA", "умный дом", "Xiaomi"], style="minimal",
    description="Напольный очиститель воздуха 25×25×55,5 см: колонна со скруглёнными углами, перфорированный корпус для забора воздуха по кругу, круглая решётка выхода сверху с OLED-дисплеем.",
    inspiration="Xiaomi Smart Air Purifier 4: white rounded-square column, 360° perforated intake, circular top outlet grille with round display.",
    geo=dict(size=(.25, .25, .551), color="#f2f2f0", rc=.05))
MODELS["robot-vacuum"] = dict(
    name="Робот-пылесос с лидаром", type="lamp", type_proposed="robot-vacuum", installation="floor", clearance=0,
    reference=dict(brand="Xiaomi", model="Robot Vacuum S10 (B106GL)", url="https://www.mi.com/my/product/xiaomi-robot-vacuum-s10/specs"),
    variants=V(("original", "Белый", "#f3f3f1", .2), ("black", "Чёрный", "#1d1e20", .22)),
    tags=["робот-пылесос", "лидар", "влажная уборка", "Xiaomi"], style="minimal",
    description="Робот-пылесос Ø35×9,45 см: глянцевая крышка, лидарная башенка, передний бампер, две кнопки, боковая щётка.",
    inspiration="Xiaomi Robot Vacuum S10: round white disc with glossy top, raised LiDAR turret set back from centre, dark front bumper, two buttons.",
    geo=dict(diameter=.35, height=.0945, turret_h=.014, color="#f3f3f1"))
MODELS["coffee-machine"] = dict(
    name="Кофемашина автоматическая с капучинатором", type="kitchen", type_proposed="coffee-machine", installation="floor", elevation=900, render_elevation=0, clearance=300,
    mounting="countertop",
    reference=dict(brand="De'Longhi", model="Magnifica S ECAM22.110.B", url="https://www.delonghi.com/"),
    variants=V(("original", "Чёрный", "#1b1c1e", .3), ("silver-black", "Серебристо-чёрный", "#8e9195", .3)),
    tags=["кофемашина", "автоматическая", "зерновая", "капучинатор", "De'Longhi"], style="modern",
    description="Автоматическая зерновая кофемашина 23,8×43×35,1 см: высокий чёрный корпус, панель с двумя регуляторами и кнопками, регулируемый по высоте носик, капучинатор справа, поддон с решёткой.",
    inspiration="De'Longhi Magnifica S ECAM22.110.B: tall black body, top-front control panel with two dials and buttons, central adjustable spout, Panarello steam wand on the right, front drip tray.",
    geo=dict(size=(.238, .43, .351), color="#1b1c1e", face="#2b2c2f", fit=(.238, .43, .351)))
