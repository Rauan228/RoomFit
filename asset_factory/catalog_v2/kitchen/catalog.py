"""Kitchen catalog definition (pure Python, shared by build.py and the Blender generator).

Module grid (metres / millimetres) — one system so every module lines up flush:
  plinth 112 + carcass 720 + worktop 38  -> work surface 870 mm
  base depth 600 (worktop), carcass 555 + front 18 (+ 24 mm bar handle) <= 600
  wall units 720 high, 318 deep (+ handle 24), hung at 1450 (bottom) -> top 2170
  tall units 2170 high = top of the wall units, depth 597
"""

PLINTH = .112
CARC = .72
WT = .038
TOP = PLINTH + CARC + WT          # 0.870
WALL_Z = 1.45
WALL_H = .72
TALL_H = WALL_Z + WALL_H           # 2.170
HOOD_Z = 1.55

CAB_VARIANTS = {
    "white": {"name": "Белый матовый", "color": "#ebe9e3", "roughness": .62},
    "graphite": {"name": "Графит", "color": "#45484c", "roughness": .58},
    "oak": {"name": "Дуб натуральный", "color": "#b48a5e", "roughness": .66},
    "sage": {"name": "Шалфей", "color": "#9aa58c", "roughness": .6},
    "navy": {"name": "Тёмно-синий", "color": "#2f3c52", "roughness": .55},
    "cashmere": {"name": "Кашемир", "color": "#cfc3b1", "roughness": .6},
}
APPL_VARIANTS = {
    "silver": {"name": "Серебристый металлик", "color": "#bfc0bd", "roughness": .32},
    "white": {"name": "Белый", "color": "#f0efeb", "roughness": .3},
    "black": {"name": "Чёрный", "color": "#1f2022", "roughness": .3},
    "graphite": {"name": "Графит", "color": "#4a4d51", "roughness": .34},
    "beige": {"name": "Бежевый", "color": "#d9cdb6", "roughness": .34},
}


def variants(table, first, order):
    out = []
    for i, k in enumerate([first] + [k for k in order if k != first]):
        v = dict(table[k])
        out.append({"id": "original" if i == 0 else k, "name": v["name"], "color": v["color"], "roughness": v["roughness"]})
    return out


def cab(first="white"):
    return variants(CAB_VARIANTS, first, ["white", "graphite", "oak", "sage", "navy", "cashmere"])


def appl(first="silver"):
    return variants(APPL_VARIANTS, first, ["silver", "white", "black", "graphite", "beige"])


# id: (builder, name_ru, type, type_proposed, installation, elevation_mm, clearance_mm, style, tags, description, inspiration, variants)
def _m(builder, name, typ, prop, inst, elev, clear, style, tags, desc, insp, var, **kw):
    d = dict(builder=builder, name=name, type=typ, type_proposed=prop, installation=inst, elevation_mm=elev, clearance_mm=clear,
             style=style, tags=tags, description_ru=desc, inspiration=insp, material_variants=var)
    d.update(kw)
    return d


BASE = "kitchen-base-cabinet"
WALLT = "kitchen-wall-cabinet"
TALL = "kitchen-tall-unit"

MODELS = {
    "kitchen-base-40": _m("base_40", "Нижний шкаф 40 см, одна дверца", "kitchen", BASE, "floor", 0, 1000, "modern",
                          ["нижний модуль", "40 см", "с дверцей", "столешница 38 мм"],
                          "Напольный кухонный модуль 40 см: одна распашная дверца, полка, планка-ручка, столешница 38 мм на высоте 870 мм.",
                          "generic modular base cabinet, slab front, bar handle", cab()),
    "kitchen-base-60": _m("base_60", "Нижний шкаф 60 см, ящик + дверца", "kitchen", BASE, "floor", 0, 1000, "modern",
                          ["нижний модуль", "60 см", "ящик", "дверца"],
                          "Самый ходовой модуль 60 см: выдвижной ящик сверху и распашная дверца, столешница 38 мм.",
                          "generic modular base cabinet with top drawer", cab()),
    "kitchen-base-80": _m("base_80", "Нижний шкаф 80 см, две дверцы", "kitchen", BASE, "floor", 0, 1000, "modern",
                          ["нижний модуль", "80 см", "две дверцы"],
                          "Широкий напольный модуль 80 см с двумя распашными дверцами и полкой.",
                          "generic modular double-door base cabinet", cab()),
    "kitchen-base-60-shaker": _m("base_60_shaker", "Нижний шкаф 60 см, шейкер", "kitchen", BASE, "floor", 0, 1000, "classic",
                                 ["нижний модуль", "60 см", "шейкер", "рамочный фасад"],
                                 "Модуль 60 см в рамочном стиле шейкер: ящик и дверца, латунные ручки, столешница из дуба.",
                                 "generic shaker-style frame-and-panel cabinet", cab("sage")),
    "kitchen-drawers-60": _m("drawers_60", "Нижний шкаф 60 см, три ящика", "kitchen", BASE, "floor", 0, 1000, "modern",
                             ["нижний модуль", "60 см", "ящики", "три ящика"],
                             "Ящичный модуль 60 см: неглубокий ящик для приборов и два глубоких для посуды.",
                             "generic 3-drawer base unit", cab()),
    "kitchen-sink-base-60": _m("sink_60", "Шкаф под мойку 60 см с мойкой и смесителем", "sink", "kitchen-sink-base", "floor", 0, 1000, "modern",
                               ["мойка", "60 см", "смеситель", "нержавейка"],
                               "Шкаф под мойку 60 см с врезной мойкой из нержавеющей стали и смесителем с высоким изливом.",
                               "generic sink base with inset stainless bowl and gooseneck tap", cab()),
    "kitchen-sink-base-80": _m("sink_80", "Шкаф под мойку 80 см, мойка с крылом", "sink", "kitchen-sink-base", "floor", 0, 1000, "modern",
                               ["мойка", "80 см", "крыло", "смеситель"],
                               "Шкаф под мойку 80 см, две дверцы, врезная мойка с сушильным крылом и смеситель.",
                               "generic sink base with bowl + drainer", cab()),
    "kitchen-corner-base-90": _m("corner_base", "Угловой нижний шкаф 90×90 (Г-образный)", "kitchen", "kitchen-corner-base-cabinet", "floor", 0, 1000, "modern",
                                 ["угловой", "90×90", "Г-образный", "складная дверь"],
                                 "Г-образный угловой модуль 90×90 см со складной (bi-fold) дверью, ставится в левый угол: ряд продолжается вправо (+X) и вперёд вдоль левой стены (+Z).",
                                 "generic L-shaped corner base cabinet with bi-fold door", cab()),
    "kitchen-dishwasher-60": _m("dishwasher_60", "Посудомоечная машина 60 см, частично встраиваемая", "kitchen", "dishwasher", "floor", 0, 1100, "modern",
                                ["посудомойка", "60 см", "встраиваемая", "панель управления"],
                                "Частично встраиваемая посудомоечная машина 60 см: стальная панель управления сверху, дверца в цвет фасадов.",
                                "generic semi-integrated 60 cm dishwasher", cab()),
    "kitchen-cooker-base-60": _m("cooker_60", "Модуль под плиту 60 см: варочная панель + духовой шкаф", "stove", "kitchen-cooker-base", "floor", 0, 1000, "modern",
                                 ["плита", "духовка", "индукция", "60 см"],
                                 "Нижний модуль 60 см со встроенным духовым шкафом, ящиком и индукционной варочной панелью на столешнице.",
                                 "generic built-under oven with induction hob", cab()),
    "kitchen-oven-tall-60": _m("oven_tall", "Пенал 60 см под духовку и микроволновку", "kitchen", TALL, "floor", 0, 1000, "modern",
                               ["пенал", "колонна", "духовка", "микроволновка", "60 см"],
                               "Высокий пенал 60×217 см: встроенные духовой шкаф и микроволновка на уровне глаз, дверцы снизу и сверху.",
                               "generic tall oven housing with built-in oven and microwave", cab()),
    "kitchen-pantry-tall-60": _m("pantry_tall", "Пенал-кладовая 60 см", "kitchen", TALL, "floor", 0, 1000, "modern",
                                 ["пенал", "колонна", "кладовая", "60 см"],
                                 "Высокий шкаф-пенал 60×217 см для продуктов: две дверцы, верх вровень с навесными шкафами.",
                                 "generic tall larder cabinet", cab()),
    "kitchen-wall-40": _m("wall_40", "Навесной шкаф 40 см", "kitchen", WALLT, "wall", 1450, 0, "modern",
                          ["навесной", "верхний", "40 см", "72 см"],
                          "Верхний модуль 40×72 см, глубина 32 см, низ на высоте 1450 мм от пола.",
                          "generic wall cabinet", cab()),
    "kitchen-wall-60": _m("wall_60", "Навесной шкаф 60 см", "kitchen", WALLT, "wall", 1450, 0, "modern",
                          ["навесной", "верхний", "60 см", "72 см"],
                          "Верхний модуль 60×72 см, одна дверца, две полки.",
                          "generic wall cabinet", cab()),
    "kitchen-wall-80": _m("wall_80", "Навесной шкаф 80 см, две дверцы", "kitchen", WALLT, "wall", 1450, 0, "modern",
                          ["навесной", "верхний", "80 см", "две дверцы"],
                          "Верхний модуль 80×72 см с двумя дверцами.",
                          "generic double-door wall cabinet", cab()),
    "kitchen-wall-60-shaker": _m("wall_60_shaker", "Навесной шкаф 60 см, шейкер", "kitchen", WALLT, "wall", 1450, 0, "classic",
                                 ["навесной", "60 см", "шейкер"],
                                 "Верхний модуль 60 см с рамочным фасадом шейкер и латунной ручкой — пара к нижнему шейкеру.",
                                 "generic shaker wall cabinet", cab("sage")),
    "kitchen-wall-corner-60": _m("wall_corner", "Угловой навесной шкаф 60×60", "kitchen", WALLT, "wall", 1450, 0, "modern",
                                 ["навесной", "угловой", "60×60"],
                                 "Г-образный угловой верхний модуль 60×60 см, две дверцы на внутреннем углу; для левого угла.",
                                 "generic L-shaped corner wall cabinet", cab()),
    "kitchen-wall-open-30": _m("wall_open_30", "Открытая полка навесная 30 см", "wall-shelf", WALLT, "wall", 1450, 0, "scandinavian",
                               ["открытая полка", "навесной", "30 см", "дуб"],
                               "Открытый торцевой модуль 30×72 см из дуба с двумя полками — завершает ряд навесных шкафов.",
                               "generic open end shelf unit", [
                                   {"id": "original", "name": "Дуб", "color": "#c49a6c", "roughness": .7},
                                   {"id": "white", "name": "Белый", "color": "#ebe9e3", "roughness": .62},
                                   {"id": "walnut", "name": "Орех", "color": "#7a5538", "roughness": .6},
                                   {"id": "black", "name": "Чёрный", "color": "#2a2a2b", "roughness": .6}]),
    "kitchen-hood-60": _m("hood_60", "Вытяжка купольная 60 см", "kitchen", "range-hood", "wall", 1550, 0, "modern",
                          ["вытяжка", "купольная", "60 см", "нержавейка"],
                          "Каминная (Т-образная) вытяжка 60 см: низ на высоте 1550 мм (68 см над варочной панелью), короб до 2400 мм.",
                          "generic T-shaped chimney range hood", appl()),
    "kitchen-fridge-french-90": _m("fridge_french", "Холодильник French Door 90 см", "fridge", None, "floor", 0, 1100, "modern",
                                   ["холодильник", "двухдверный", "french door", "90 см"],
                                   "Отдельностоящий холодильник 91×72×178 см: две двери сверху, морозильный ящик снизу, диспенсер воды.",
                                   "generic modern French-door refrigerator", appl()),
    "kitchen-fridge-60": _m("fridge_60", "Холодильник 60 см с нижней морозилкой", "fridge", None, "floor", 0, 1000, "modern",
                            ["холодильник", "60 см", "нижняя морозилка", "No Frost"],
                            "Отдельностоящий двухкамерный холодильник 60×65×201 см с нижней морозильной камерой.",
                            "generic bottom-freezer refrigerator", appl("white")),
    "kitchen-island-180": _m("island", "Кухонный остров 180 см с барной зоной и стульями", "kitchen", "kitchen-island", "floor", 0, 1000, "modern",
                             ["остров", "барная стойка", "стулья", "камень"],
                             "Остров 188×90 см: барная зона со свесом столешницы 30 см и двумя полубарными стульями со стороны комнаты (+Z), ящики и дверцы — с обратной стороны (−Z, к рабочему ряду); торцы-водопад из кварца.",
                             "generic kitchen island with waterfall ends and counter stools", cab("navy")),
    "kitchen-set-straight-240": _m("set_straight", "Кухня прямая 240 см (гарнитур)", "kitchen", "kitchen-set", "floor", 0, 1000, "modern",
                                   ["гарнитур", "прямая", "240 см", "с навесными шкафами"],
                                   "Готовый прямой гарнитур 2,4 м: мойка, посудомойка, плита с духовкой, ящики; узел `wall_cabinets` (навесные шкафы + вытяжка) можно скрыть.",
                                   "generic straight kitchen run", cab("sage")),
    "kitchen-set-l-270x210": _m("set_l", "Кухня угловая 270×210 см (гарнитур)", "kitchen", "kitchen-set", "floor", 0, 1000, "modern",
                                ["гарнитур", "угловая", "Г-образная", "без ручек"],
                                "Г-образный гарнитур 2,7×2,1 м без ручек (профиль Gola): угловой модуль, мойка 80, посудомойка, плита, ящики; узел `wall_cabinets` можно скрыть.",
                                "generic handleless L-shaped kitchen", cab("graphite")),
}
