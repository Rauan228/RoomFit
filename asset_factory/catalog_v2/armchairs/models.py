"""Catalogue data for the `armchairs` category (Кресла и стулья). Standard library only.

Shared by build.py (spec.json) and gen.py (Blender: the primary colour of every model is
MODELS[id]["variants"][0]["color"], so the shipped GLB looks like the `original` swatch).
"""

CATEGORY = "armchairs"
CATALOG_NAME = "Кресла"


def v(id_, name, color, rough):
    return {"id": id_, "name": name, "color": color, "roughness": rough}


# Swatch sets (realistic per material family)
LINEN = [v("original", "Льняной натуральный", "#cdbfa8", .92), v("oat", "Овсяный", "#e2d8c6", .92), v("sage", "Шалфей", "#8f9a83", .9),
         v("terracotta", "Терракота", "#a65d3c", .9), v("graphite", "Графит", "#55585c", .9)]
BOUCLE = [v("original", "Молочный букле", "#ebe4d8", .97), v("sand", "Песочный", "#cdb99a", .97), v("taupe", "Тауп", "#9b8b7b", .96),
          v("olive", "Оливковый", "#7b7a56", .96), v("charcoal", "Угольный", "#4a4846", .96)]
VELVET = [v("original", "Изумрудный бархат", "#2f5a45", .78), v("mustard", "Горчичный", "#b98a2e", .78), v("dusty_rose", "Пыльная роза", "#b88482", .8),
          v("navy", "Тёмно-синий", "#2e3a56", .78), v("grey", "Серый", "#7d7f82", .8), v("rust", "Ржавый", "#9a4e2c", .78)]
LEATHER = [v("original", "Коньячная кожа", "#7a4a2c", .55), v("black", "Чёрная", "#2a2826", .5), v("chocolate", "Шоколад", "#4b3226", .55),
           v("cream", "Кремовая", "#d9cbb4", .6), v("grey", "Серая", "#6f6c69", .55)]
WOOD = [v("original", "Натуральный дуб", "#c59c6c", .6), v("walnut", "Орех", "#6b4a33", .55), v("black", "Чёрный", "#2b2927", .5),
        v("white", "Белый", "#ece8e0", .55), v("ash", "Светлый ясень", "#ddc7a4", .6)]
PLASTIC = [v("original", "Белый", "#ecebe6", .35), v("black", "Чёрный", "#262626", .35), v("sage", "Шалфей", "#9daa94", .4),
           v("clay", "Глина", "#c98e6c", .4), v("sky", "Голубой", "#9fb6c8", .4), v("mustard", "Горчичный", "#d0a542", .4)]
OFFICE = [v("original", "Графит", "#45484d", .85), v("light_grey", "Светло-серый", "#a9abac", .88), v("blue", "Синий", "#3b5578", .85),
          v("sage", "Шалфей", "#7f8c78", .88), v("black", "Чёрный", "#252628", .85)]
KIDS = [v("original", "Мятный", "#a7cbb7", .55), v("pink", "Розовый", "#e5b3ae", .55), v("yellow", "Жёлтый", "#e8c66a", .55),
        v("sky", "Голубой", "#a6c3dc", .55), v("natural", "Натуральная берёза", "#e0c9a2", .6)]
CORD = [v("original", "Карамельный вельвет", "#b07a45", .92), v("grey", "Серый", "#8a8b8c", .92), v("forest", "Лесной зелёный", "#4f6048", .9),
        v("cream", "Сливочный", "#e3d8c4", .92), v("brick", "Кирпичный", "#8d4a36", .9)]
KNIT = [v("original", "Песочный", "#cbb79a", .95), v("ivory", "Слоновая кость", "#ece6da", .96), v("grey", "Серый меланж", "#9a9894", .95),
        v("mustard", "Горчичный", "#c49a42", .94), v("blush", "Пудровый", "#d8aea2", .95)]
SUEDE = [v("original", "Песочная замша", "#bfa587", .9), v("camel", "Кэмел", "#a37548", .88), v("moss", "Мох", "#6e7254", .9),
         v("blue_grey", "Сине-серый", "#6b7884", .9), v("ink", "Чернильный", "#2f3138", .88)]

MODELS = {
    "armchair-lounge-oak": dict(
        name="Кресло лаунж на дубовом каркасе", type="armchair", type_proposed=None, clearance=600, variants=LINEN,
        tags=["лаунж", "деревянный каркас", "съёмные подушки", "скандинавский"], style="scandinavian",
        description="Низкое кресло для отдыха: каркас из массива дуба с широкими подлокотниками, съёмные подушки сиденья и спинки с кантом.",
        inspiration="Mid-century / Scandinavian lounge chair: open solid-wood frame, flat armrests, loose box cushions"),
    "armchair-wingback": dict(
        name="Кресло с ушами (вингбэк)", type="armchair", type_proposed=None, clearance=600, variants=VELVET,
        tags=["с ушами", "высокая спинка", "каретная стяжка", "бархат"], style="modern-classic",
        description="Классическое кресло с «ушами» и высокой спинкой с каретной стяжкой, мягкая подушка сиденья с кантом, конические ножки из ореха.",
        inspiration="Generic wingback armchair with button-tufted high back, rolled arms and tapered wooden legs"),
    "armchair-boucle-round": dict(
        name="Кресло круглое букле", type="armchair", type_proposed=None, clearance=550, variants=BOUCLE,
        tags=["букле", "округлое", "акцентное", "мягкое"], style="contemporary",
        description="Округлое акцентное кресло-«ракушка» в ткани букле: цельная мягкая спинка-подлокотник и пухлая круглая подушка.",
        inspiration="Contemporary barrel / tub accent chair in boucle with a continuous rounded back-and-arm shell"),
    "armchair-recliner": dict(
        name="Кресло-реклайнер", type="armchair", type_proposed="recliner", clearance=1000, variants=LEATHER,
        tags=["реклайнер", "экокожа", "раскладное", "для ТВ"], style="modern",
        description="Мягкое кресло-реклайнер с секционной спинкой-подушкой, широкими подлокотниками и выдвижной подставкой для ног (сложена). При раскладывании нужно около 1 м спереди.",
        inspiration="Generic upholstered power/manual recliner with pillow-top back and padded arms"),
    "armchair-egg-swivel": dict(
        name="Кресло-кокон поворотное", type="armchair", type_proposed="swivel-chair", clearance=600, variants=SUEDE,
        tags=["кокон", "поворотное", "яйцо", "высокая спинка"], style="contemporary",
        description="Поворотное кресло-кокон: обтянутая тканью оболочка с высокой спинкой, подушки сиденья и спинки, круглое основание из стали.",
        inspiration="Generic egg / cocoon swivel lounge chair on a round steel pedestal"),
    "armchair-rocking": dict(
        name="Кресло-качалка", type="armchair", type_proposed="rocking-chair", clearance=700, variants=LINEN[:1] + [LINEN[2], LINEN[4]] + [v("cream", "Кремовый", "#e6dccb", .92), v("ochre", "Охра", "#b58a43", .9)],
        tags=["качалка", "деревянный каркас", "подушки"], style="scandinavian",
        description="Кресло-качалка из массива ореха с изогнутыми полозьями, подлокотниками и мягкими подушками на сиденье и спинке.",
        inspiration="Scandinavian rocking chair: open hardwood frame on curved runners with loose seat/back pads"),
    "pouf-beanbag": dict(
        name="Кресло-мешок", type="armchair", type_proposed="beanbag", clearance=500, variants=CORD,
        tags=["бескаркасное", "мешок", "вельвет", "детская", "лаунж"], style="casual",
        description="Бескаркасное кресло-мешок из вельвета с наполнителем: принимает форму тела, мягкая спинка.",
        inspiration="Generic frameless bean bag lounger with a raised back, corduroy cover"),
    "pouf-round-knit": dict(
        name="Пуф круглый вязаный", type="armchair", type_proposed="pouf", clearance=300, variants=KNIT,
        tags=["пуф", "вязаный", "круглый", "подставка для ног"], style="scandinavian",
        description="Круглый мягкий пуф с вязаным чехлом крупной косой: сиденье, подставка для ног или столик.",
        inspiration="Generic chunky cable-knit round pouf"),
    "pouf-ottoman-tufted": dict(
        name="Пуф-оттоманка прямоугольная", type="armchair", type_proposed="ottoman", clearance=400, variants=VELVET[:1] + VELVET[1:5],
        tags=["оттоманка", "пуф", "банкетка", "стяжка"], style="modern-classic",
        description="Прямоугольная мягкая оттоманка с каретной стяжкой и кантом на конических деревянных ножках: к креслу, в прихожую или к изножью кровати.",
        inspiration="Generic upholstered rectangular footstool / ottoman with button tufting"),
    "chair-dining-upholstered": dict(
        name="Стул обеденный мягкий", type="chair", type_proposed=None, clearance=600, variants=VELVET[3:4] + [VELVET[4], VELVET[1], VELVET[2], VELVET[0]],
        tags=["обеденный", "мягкий", "бархат", "кухня"], style="contemporary",
        description="Мягкий обеденный стул с изогнутой спинкой и кантом, сиденье 47 см, ножки из ореха.",
        inspiration="Contemporary upholstered dining chair with curved back panel and solid wood legs"),
    "chair-dining-wood": dict(
        name="Стул обеденный деревянный", type="chair", type_proposed=None, clearance=600, variants=WOOD,
        tags=["обеденный", "массив", "деревянный", "кухня"], style="scandinavian",
        description="Обеденный стул из массива дуба: слегка вогнутое сиденье, конические ножки с царгами, гнутая спинка.",
        inspiration="Scandinavian solid-wood dining chair with bent top rail and tapered legs"),
    "chair-shell": dict(
        name="Стул пластиковый на деревянных ножках", type="chair", type_proposed=None, clearance=600, variants=PLASTIC,
        tags=["пластик", "ракушка", "обеденный", "лёгкий"], style="mid-century",
        description="Стул с цельной пластиковой чашей-сиденьем на конических ножках из бука — для кухни, кафе и рабочего места.",
        inspiration="Generic moulded plastic shell chair on splayed wooden legs"),
    "stool-counter-65": dict(
        name="Полубарный стул 65 см", type="chair", type_proposed="bar-stool", clearance=500, variants=LINEN[:1] + [LINEN[4], LINEN[2], LINEN[3], LINEN[1]],
        tags=["полубарный", "65 см", "кухонный остров", "деревянный"], style="scandinavian",
        description="Полубарный стул для столешницы 90 см: сиденье на высоте 65 см с мягкой подушкой, низкая гнутая спинка, подножка.",
        inspiration="Counter-height stool with solid wood frame, footrest rails and a low curved back"),
    "stool-bar-75": dict(
        name="Барный стул поворотный 75 см", type="chair", type_proposed="bar-stool", clearance=500, variants=LEATHER,
        tags=["барный", "75 см", "поворотный", "экокожа"], style="modern",
        description="Барный стул для стойки 105–110 см: мягкая чаша сиденья на высоте 75 см, поворотная опора на круглом основании, кольцо-подножка.",
        inspiration="Generic swivel bar stool on a round pedestal base with footrest ring"),
    "chair-office-task": dict(
        name="Офисное кресло", type="chair", type_proposed="office-chair", clearance=700, variants=OFFICE,
        tags=["офисное", "компьютерное", "сетка", "на колёсиках"], style="modern",
        description="Рабочее кресло: сетчатая спинка с поясничной поддержкой, мягкое сиденье, подлокотники, газлифт и пятилучье с колёсиками.",
        inspiration="Generic ergonomic task chair: mesh back, upholstered seat, 5-star base on casters"),
    "chair-kids": dict(
        name="Стульчик детский", type="chair", type_proposed="kids-chair", clearance=400, variants=KIDS,
        tags=["детский", "3–6 лет", "фанера", "лёгкий"], style="scandinavian",
        description="Детский стульчик для 3–6 лет: сиденье 30 см, скруглённые формы, спинка с вырезом-ручкой.",
        inspiration="Generic Scandinavian kids chair with rounded seat and a handle cut-out in the back"),
}
