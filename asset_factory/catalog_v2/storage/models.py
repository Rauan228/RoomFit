"""Catalog metadata for the storage category (pure data, imported by build.py and gen.py).

Every entry becomes assets/catalog-v2/storage/<id>/spec.json after the build (dimensions,
tris, bytes and nodes are measured from the optimised GLB). `variants` = 4–6 realistic
finishes; the first one ("original") takes its colour from the generated primary material.
"""

CATEGORY = "Шкафы"

# finishes (hex = baseColorFactor of the `primary` material; textures are neutral detail maps)
V = {
    "white": ("white", "Белый матовый", "#ebe8e1", .6),
    "cashmere": ("cashmere", "Кашемир", "#d3c5b3", .6),
    "sand": ("sand", "Песочный", "#c9b696", .6),
    "sonoma": ("sonoma", "Дуб сонома", "#c7a073", .55),
    "oak": ("oak", "Светлый дуб", "#d2b48c", .55),
    "walnut": ("walnut", "Тёплый орех", "#7b5639", .5),
    "graphite": ("graphite", "Графит", "#4b4d50", .55),
    "sage": ("sage", "Шалфей", "#9aa38c", .6),
    "black": ("black", "Чёрный", "#2b2a29", .5),
    "clay": ("clay", "Терракота", "#b9785a", .6),
}


def variants(orig_rough, *keys):
    out = [{"id": "original", "name": "Оригинальный", "color": None, "roughness": orig_rough}]
    for k in keys:
        i, n, c, r = V[k]
        out.append({"id": i, "name": n, "color": c, "roughness": r})
    return out


MODELS = {
    "wardrobe-2door-100": dict(
        name="Шкаф распашной двухдверный, 100 см", type="wardrobe", clearance_mm=600, style="scandinavian",
        variants=variants(.55, "white", "sonoma", "walnut", "graphite", "cashmere"),
        tags=["распашной", "2 двери", "100 см", "для спальни", "штанга", "полка"],
        description_ru="Компактный двухдверный шкаф для одежды глубиной 58 см: штанга и полка внутри, длинные чёрные ручки-рейлинги, утопленный цоколь.",
        inspiration="generic two-door hinged clothes wardrobe, 100 cm wide, flat overlay fronts on a recessed plinth"),
    "wardrobe-3door-mirror-150": dict(
        name="Шкаф трёхдверный с зеркалом, 150 см", type="wardrobe", clearance_mm=600, style="classic",
        variants=variants(.6, "cashmere", "oak", "walnut", "graphite", "sage"),
        tags=["распашной", "3 двери", "зеркало", "150 см", "карниз"],
        description_ru="Трёхдверный шкаф с зеркальной средней дверью, верхним карнизом и латунными ручками; внутри штанга и полки.",
        inspiration="generic three-door hinged wardrobe with a mirror door and a stepped cornice"),
    "wardrobe-sliding-180": dict(
        name="Шкаф-купе двухдверный, 180 см", type="wardrobe", clearance_mm=300, style="modern",
        variants=variants(.55, "white", "sonoma", "walnut", "graphite", "cashmere"),
        tags=["шкаф-купе", "раздвижные двери", "зеркало", "180 см", "до потолка"],
        description_ru="Шкаф-купе 180×60×240 см: две раздвижные двери на алюминиевом профиле (зеркало и древесная панель), полки и штанга внутри.",
        inspiration="generic two-door sliding wardrobe on top/bottom tracks, mirror + panel infills, matte black profile"),
    "wardrobe-sliding-240": dict(
        name="Шкаф-купе трёхдверный, 240 см", type="wardrobe", clearance_mm=300, style="modern",
        variants=variants(.6, "white", "sand", "oak", "graphite", "sage"),
        tags=["шкаф-купе", "раздвижные двери", "зеркало", "240 см", "3 двери"],
        description_ru="Трёхдверный шкаф-купе 240×60×240 см: двери с горизонтальными вставками и зеркальная центральная дверь, серебристый профиль.",
        inspiration="generic three-door sliding wardrobe with divided panel doors and a mirror centre door"),
    "wardrobe-corner-l": dict(
        name="Шкаф угловой Г-образный, 170×150 см", type="wardrobe", clearance_mm=600, style="scandinavian",
        variants=variants(.55, "white", "sonoma", "walnut", "graphite", "cashmere"),
        tags=["угловой", "Г-образный", "распашной", "диагональная дверь"],
        description_ru="Угловой шкаф из трёх секций: модуль вдоль каждой стены и угловая секция с диагональной дверью; глубина 56 см, высота 220 см.",
        inspiration="generic L-shaped corner wardrobe: two straight runs joined by a pentagonal corner unit with a diagonal door"),
    "shelving-walkin-open": dict(
        name="Открытая система хранения для гардеробной, 180 см", type="wardrobe", type_proposed="open-wardrobe",
        clearance_mm=700, style="industrial",
        variants=variants(.55, "white", "oak", "walnut", "graphite", "black"),
        tags=["гардеробная", "открытая система", "штанги", "полки", "металлический каркас"],
        description_ru="Открытая гардеробная система из трёх секций на чёрном стальном каркасе: две зоны со штангами, полки для сложенной одежды и обувная полка.",
        inspiration="generic open walk-in closet shelving: steel ladder frames, wooden shelves, hanging rails"),
    "dresser-3-drawer": dict(
        name="Комод с тремя ящиками, 80 см", type="dresser", clearance_mm=800, style="minimal",
        variants=variants(.6, "cashmere", "sage", "oak", "graphite", "clay"),
        tags=["комод", "3 ящика", "без ручек", "интегрированная ручка"],
        description_ru="Лаконичный комод 80 см с тремя глубокими ящиками и интегрированными ручками-пазами, на утопленном цоколе.",
        inspiration="generic handleless three-drawer chest with routed finger-pull grooves"),
    "dresser-6-drawer": dict(
        name="Комод с шестью ящиками, 120 см", type="dresser", clearance_mm=800, style="modern",
        variants=variants(.55, "white", "walnut", "graphite", "sand", "sage"),
        tags=["комод", "6 ящиков", "120 см", "металлическое основание"],
        description_ru="Широкий комод 120 см: шесть ящиков в две колонки, накладные торцевые ручки и стальное основание-полозья.",
        inspiration="generic wide six-drawer dresser on a steel sled base with edge pulls"),
    "nightstand-classic": dict(
        name="Тумба прикроватная на ножках, 2 ящика", type="nightstand", clearance_mm=400, style="mid-century",
        variants=variants(.5, "oak", "white", "graphite", "sage"),
        tags=["прикроватная тумба", "2 ящика", "ножки", "латунные ручки"],
        description_ru="Прикроватная тумба в стиле середины века: два ящика с латунными кнопками и наклонные точёные ножки.",
        inspiration="generic mid-century two-drawer bedside table on splayed tapered legs"),
    "nightstand-niche": dict(
        name="Тумба прикроватная с нишей", type="nightstand", clearance_mm=400, style="minimal",
        variants=variants(.6, "white", "sage", "graphite", "clay", "cashmere"),
        tags=["прикроватная тумба", "ниша", "ящик", "цоколь"],
        description_ru="Низкая тумба на цоколе: открытая ниша под лампу и телефон, вместительный ящик и дубовая столешница.",
        inspiration="generic low bedside cabinet with an open niche, one drawer and a contrasting wooden top"),
    "bookcase-tall": dict(
        name="Стеллаж высокий с дверцами, 90 см", type="shelf", clearance_mm=600, style="scandinavian",
        variants=variants(.55, "white", "walnut", "graphite", "sonoma", "sage"),
        tags=["стеллаж", "книжный шкаф", "дверцы", "200 см"],
        description_ru="Высокий книжный стеллаж 90×33×200 см: открытые полки сверху и закрытая секция с двумя дверцами снизу.",
        inspiration="generic tall bookcase with open upper shelves and a closed lower cupboard"),
    "shelving-cube-4x4": dict(
        name="Стеллаж с ячейками 4×4", type="shelf", clearance_mm=600, style="scandinavian",
        variants=variants(.55, "white", "black", "walnut", "sage", "cashmere"),
        tags=["стеллаж", "ячейки", "4×4", "короба", "перегородка"],
        description_ru="Стеллаж из 16 ячеек 33×33 см с выдвижными тканевыми коробами; можно ставить у стены или как перегородку.",
        inspiration="generic square cube storage unit, 4 by 4 compartments, with fabric bins"),
    "wall-shelf-2tier": dict(
        name="Полка настенная двухъярусная, 100 см", type="wall-shelf", clearance_mm=300, style="industrial",
        installation="wall", elevation_mm=1200,
        variants=variants(.55, "white", "walnut", "black", "sonoma"),
        tags=["полка", "настенная", "2 яруса", "металл"],
        description_ru="Двухъярусная настенная полка 100 см: дубовые полки на чёрных стальных рамах.",
        inspiration="generic two-tier wall shelf with flat-bar steel brackets"),
    "sideboard-fluted": dict(
        name="Буфет с рифлёными фасадами, 160 см", type="dresser", type_proposed="sideboard", clearance_mm=700, style="modern",
        variants=variants(.55, "walnut", "graphite", "white", "sand", "sage"),
        tags=["буфет", "комод", "рифлёные фасады", "4 двери", "металлическое основание"],
        description_ru="Буфет 160 см с четырьмя рифлёными фасадами без ручек (push-to-open) на чёрном стальном основании.",
        inspiration="generic low sideboard with vertically fluted doors on a black steel frame"),
    "tv-wall-unit": dict(
        name="Стенка под ТВ с пеналом, 240 см", type="dresser", type_proposed="tv-unit", clearance_mm=600, style="modern",
        variants=variants(.6, "white", "graphite", "sage", "cashmere", "black"),
        tags=["ТВ-стенка", "тумба под ТВ", "пенал", "навесная полка", "стеклянная дверца"],
        description_ru="Композиция для гостиной: низкая тумба под ТВ с откидными фасадами, высокий пенал со стеклянной дверцей и навесная полка.",
        inspiration="generic living-room media wall: low TV bench, tall glass-door cabinet, floating shelf"),
    "shoe-cabinet": dict(
        name="Обувница с откидными секциями", type="dresser", type_proposed="shoe-cabinet", clearance_mm=600, style="minimal",
        variants=variants(.6, "cashmere", "graphite", "sage", "oak"),
        tags=["обувница", "прихожая", "откидные секции", "узкая"],
        description_ru="Узкая обувница глубиной 24 см: две откидные секции для обуви, ящик для мелочей и дубовая столешница.",
        inspiration="generic slim hallway shoe cabinet with tip-out compartments"),
    "hallway-unit": dict(
        name="Прихожая с крючками и скамьёй, 100 см", type="wardrobe", type_proposed="hallway-unit", clearance_mm=700, style="scandinavian",
        variants=variants(.55, "white", "walnut", "graphite", "sonoma", "sage"),
        tags=["прихожая", "вешалка", "скамья", "обувные полки", "крючки"],
        description_ru="Открытая прихожая 100 см: скамья с мягкой подушкой, обувные полки, панель с крючками и полка для шапок.",
        inspiration="generic open hallway unit: bench with cushion, shoe racks, hook panel and hat shelf"),
}
