"""Bathroom category («Ванная») of RoomFit catalog v2: model list and catalogue metadata.

Plain Python (no bpy): imported by build.py (spec.json) and by gen.py inside Blender.
Dimensions here are the *design* sizes; spec.json takes the measured GLB bounding box.
"""

CATEGORY = "bathroom"
CATALOG = "Ванная"

WHITE_CERAMIC = [
    {"id": "original", "name": "Белый глянец", "color": "#f4f3ef", "roughness": 0.07},
    {"id": "matte-white", "name": "Белый матовый", "color": "#eceae5", "roughness": 0.45},
    {"id": "black-matte", "name": "Чёрный матовый", "color": "#2a2a2c", "roughness": 0.5},
    {"id": "grey-stone", "name": "Серый камень", "color": "#9c9a95", "roughness": 0.55},
    {"id": "beige", "name": "Бежевый", "color": "#d8ccb8", "roughness": 0.3},
]
VANITY_WOOD = [
    {"id": "original", "name": "Дуб натуральный", "color": None, "roughness": 0.6},   # None -> scan mean (filled by gen)
    {"id": "white", "name": "Белый матовый", "color": "#eeece7", "roughness": 0.5},
    {"id": "graphite", "name": "Графит", "color": "#4a4c50", "roughness": 0.5},
    {"id": "sand", "name": "Песочный", "color": "#cdbb9c", "roughness": 0.55},
    {"id": "walnut", "name": "Орех", "color": "#7a5a40", "roughness": 0.55},
    {"id": "sage", "name": "Шалфей", "color": "#9aa592", "roughness": 0.5},
]
METAL_FINISH = [
    {"id": "original", "name": "Хром", "color": "#f0f0f0", "roughness": 0.06},
    {"id": "black-matte", "name": "Чёрный матовый", "color": "#232323", "roughness": 0.45},
    {"id": "brushed-gold", "name": "Брашированное золото", "color": "#c9a56b", "roughness": 0.3},
    {"id": "brushed-steel", "name": "Сатин (сталь)", "color": "#c4c4c1", "roughness": 0.32},
    {"id": "gunmetal", "name": "Оружейная сталь", "color": "#5a5c5f", "roughness": 0.3},
]
APPLIANCE = [
    {"id": "original", "name": "Белый", "color": "#f3f2ef", "roughness": 0.3},
    {"id": "silver", "name": "Серебристый", "color": "#b9bbbd", "roughness": 0.35},
    {"id": "graphite", "name": "Графит", "color": "#3d4044", "roughness": 0.35},
    {"id": "black", "name": "Чёрный", "color": "#1d1e20", "roughness": 0.3},
]
PANEL = [
    {"id": "original", "name": "Белый глянец", "color": "#f2f1ed", "roughness": 0.15},
    {"id": "light-grey", "name": "Светло-серый", "color": "#c9c8c4", "roughness": 0.4},
    {"id": "graphite", "name": "Графит", "color": "#4a4c50", "roughness": 0.45},
    {"id": "sand", "name": "Песочный", "color": "#d3c3a7", "roughness": 0.45},
    {"id": "oak", "name": "Под дуб", "color": "#b48a5e", "roughness": 0.6},
]
TRAY = [
    {"id": "original", "name": "Белый камень", "color": "#efeee9", "roughness": 0.55},
    {"id": "graphite", "name": "Графит", "color": "#47494c", "roughness": 0.6},
    {"id": "concrete", "name": "Бетон", "color": "#9d9b96", "roughness": 0.7},
    {"id": "sand", "name": "Песочный", "color": "#cfc2aa", "roughness": 0.6},
]
FABRIC = [
    {"id": "original", "name": "Натуральный джут", "color": "#a88f6c", "roughness": 0.95},
    {"id": "light-grey", "name": "Светло-серый", "color": "#bdbab3", "roughness": 0.95},
    {"id": "graphite", "name": "Графит", "color": "#4d4f52", "roughness": 0.95},
    {"id": "cream", "name": "Молочный", "color": "#e6dfd1", "roughness": 0.95},
    {"id": "olive", "name": "Оливковый", "color": "#7b7a5a", "roughness": 0.95},
]

# id -> catalogue metadata (dims in mm: width x depth x height, design values)
MODELS = {
    "bath-builtin-170x75": dict(
        name="Ванна встраиваемая 170×75 с экраном", type="bath", dims=(1700, 750, 600), installation="floor", clearance=700,
        variants=PANEL, tags=["прямоугольная", "встраиваемая", "акрил", "экран", "170×75"], style="modern",
        description="Прямоугольная акриловая ванна 170×75 см для установки в нишу, с фронтальным экраном и цоколем; хромированные слив и перелив.",
        inspiration="Standard CIS rectangular acrylic/steel bath 170x75 on a frame with a removable front screen."),
    "bath-freestanding-oval": dict(
        name="Ванна отдельностоящая овальная 170×80", type="bath", dims=(1700, 800, 600), installation="floor", clearance=700,
        variants=WHITE_CERAMIC, tags=["отдельностоящая", "овальная", "двусторонняя", "170×80"], style="contemporary",
        description="Отдельностоящая овальная ванна из литьевого мрамора 170×80 см с симметричной чашей, тонким бортом и хромированным сливом. Внешняя поверхность перекрашивается.",
        inspiration="Generic double-ended oval freestanding cast-stone bathtub."),
    "bath-corner-asym-160x100": dict(
        name="Ванна угловая асимметричная 160×100 (левая)", type="bath", dims=(1600, 1000, 600), installation="floor", clearance=700,
        variants=WHITE_CERAMIC, tags=["угловая", "асимметричная", "левая", "акрил", "160×100"], style="modern",
        description="Асимметричная угловая акриловая ванна 160×100 см, левая: широкая часть у левой стены, плавный фронтальный экран.",
        inspiration="Generic asymmetric corner acrylic bath with integrated curved apron (left-hand)."),
    "shower-quadrant-90": dict(
        name="Душевой уголок 90×90, четверть круга", type="bath", type_proposed="shower", dims=(900, 900, 2000), installation="floor", clearance=600,
        variants=METAL_FINISH, tags=["душевой уголок", "полукруглый", "раздвижные двери", "поддон", "90×90"], style="modern",
        description="Полукруглый душевой уголок 90×90 см (радиус 55 см): низкий акриловый поддон, прозрачное закалённое стекло, две раздвижные дверцы, хромированный профиль. Ставится в угол (стены сзади и слева).",
        inspiration="Generic quadrant shower enclosure with curved sliding doors on a low acrylic tray."),
    "shower-walkin-120x80": dict(
        name="Душ walk-in 120×80 со стеклянной перегородкой", type="bath", type_proposed="shower", dims=(1200, 800, 2000), installation="floor", clearance=600,
        variants=TRAY, tags=["walk-in", "стеклянная перегородка", "тропический душ", "поддон 120×80"], style="minimal",
        description="Открытая душевая зона walk-in: тонкий поддон из искусственного камня 120×80 см с линейным трапом, фиксированное стекло 80 см со стабилизатором, душевая система с тропической лейкой на задней стене.",
        inspiration="Generic walk-in shower: slim stone-resin tray, fixed glass screen with wall bar, exposed thermostatic shower column."),
    "toilet-floor-compact": dict(
        name="Унитаз-компакт напольный", type="toilet", dims=(370, 660, 790), installation="floor", clearance=600,
        variants=WHITE_CERAMIC, tags=["напольный", "компакт", "бачок", "микролифт"], style="modern",
        description="Напольный унитаз-компакт с бачком и двухрежимной кнопкой смыва, сиденье с микролифтом. Глянцевая санфаянсовая керамика.",
        inspiration="Generic close-coupled floor toilet with rimless bowl and slim soft-close seat."),
    "toilet-wall-hung": dict(
        name="Унитаз подвесной с инсталляцией в коробе", type="toilet", dims=(600, 740, 1200), installation="floor", clearance=600,
        variants=PANEL, tags=["подвесной", "инсталляция", "короб", "клавиша смыва"], style="minimal",
        description="Подвесной безободковый унитаз на инсталляции, зашитой в короб 60×20×120 см с хромированной клавишей смыва. Цвет короба перекрашивается.",
        inspiration="Generic wall-hung rimless toilet on a concealed frame inside a boxed-in false wall."),
    "vanity-60-floor": dict(
        name="Тумба с раковиной 60, напольная", type="sink", dims=(610, 465, 1020), installation="floor", clearance=700,
        variants=VANITY_WOOD, tags=["тумба", "раковина", "60 см", "напольная", "две дверцы"], style="scandinavian",
        description="Напольная тумба 60 см на металлических ножках с двумя дверцами и мебельной раковиной из глянцевой керамики, однорычажный смеситель.",
        inspiration="Generic 60 cm floor-standing bathroom vanity with integrated furniture washbasin."),
    "vanity-80-wall": dict(
        name="Тумба с раковиной 80, подвесная", type="sink", dims=(810, 465, 670), installation="wall", elevation=350, clearance=700,
        variants=VANITY_WOOD, tags=["тумба", "раковина", "80 см", "подвесная", "два ящика"], style="modern",
        description="Подвесная тумба 80 см с двумя выдвижными ящиками и мебельной раковиной; верх раковины на высоте 85 см от пола.",
        inspiration="Generic 80 cm wall-hung two-drawer vanity with integrated washbasin."),
    "vanity-double-120": dict(
        name="Тумба двойная 120 с накладными раковинами", type="sink", dims=(1210, 480, 1120), installation="floor", clearance=800,
        variants=VANITY_WOOD, tags=["двойная", "две раковины", "120 см", "столешница", "накладная раковина"], style="contemporary",
        description="Напольная тумба 120 см с четырьмя ящиками, мраморной столешницей и двумя накладными овальными раковинами с высокими смесителями.",
        inspiration="Generic double vanity with stone top and two vessel basins."),
    "mirror-cabinet-60": dict(
        name="Зеркальный шкаф 60 с подсветкой", type="wall-shelf", type_proposed="mirror-cabinet", dims=(600, 150, 700), installation="wall", elevation=1100, clearance=400,
        variants=PANEL, tags=["зеркальный шкаф", "навесной", "подсветка", "две дверцы", "60 см"], style="modern",
        description="Навесной зеркальный шкаф 60×70×15 см с двумя зеркальными дверцами, открытой нишей снизу и LED-подсветкой.",
        inspiration="Generic 60 cm two-door mirror cabinet with open bottom niche and LED strip."),
    "towel-rail-ladder": dict(
        name="Полотенцесушитель-лесенка 50×80", type="wall-shelf", type_proposed="towel-rail", dims=(540, 120, 800), installation="wall", elevation=900, clearance=300,
        variants=METAL_FINISH, tags=["полотенцесушитель", "лесенка", "50×80", "настенный"], style="modern",
        description="Настенный полотенцесушитель-лесенка 50×80 см (межосевое 500 мм) с шестью перекладинами и вафельным полотенцем.",
        inspiration="Generic ladder towel warmer, round tubes, concealed wall brackets."),
    "washer-front-60": dict(
        name="Стиральная машина фронтальная 60×60", type="washer", dims=(600, 600, 850), installation="floor", clearance=900,
        variants=APPLIANCE, tags=["стиральная машина", "фронтальная загрузка", "60 см"], style="modern",
        description="Стиральная машина с фронтальной загрузкой 60×60×85 см: большой люк с тонированным стеклом, сенсорный дисплей, поворотный селектор.",
        inspiration="Generic modern front-loading washing machine."),
    "washer-dryer-stack": dict(
        name="Стиральная и сушильная машины в колонну", type="washer", type_proposed="washer-dryer-stack", dims=(600, 600, 1725), installation="floor", clearance=900,
        variants=APPLIANCE, tags=["стиральная машина", "сушильная машина", "колонна", "соединительный комплект"], style="modern",
        description="Стиральная машина и сушильная машина, установленные в колонну через соединительный комплект с выдвижной полкой. 60×60×172,5 см.",
        inspiration="Generic washer + condenser/heat-pump dryer stacked with a stacking kit."),
    "laundry-basket": dict(
        name="Корзина для белья тканевая", type="shelf", type_proposed="laundry-basket", dims=(420, 330, 600), installation="floor", clearance=300,
        variants=FABRIC, tags=["корзина для белья", "текстиль", "джут", "ручки"], style="scandinavian",
        description="Мягкая корзина для белья из джутовой ткани с отворотом и кожаными ручками, внутри — бельё.",
        inspiration="Generic soft fabric laundry hamper with folded cuff and leather handles."),
}
