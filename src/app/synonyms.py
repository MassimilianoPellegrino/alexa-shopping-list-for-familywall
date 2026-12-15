"""Other names for FamilyWall's built-in shopping categories.

The built-in categories have fixed numbers per language (systemCategoryId:
Italian 400-412, English 300-318). Their names are short ("Dairy & Eggs",
"Latte & Formaggi"), so these lists add the words people actually say ("yogurt",
"latticini").
They are only tried when no category name matches. The family's own
categories have no synonyms: their names are whatever the family chose.

Each synonym must lead back to its own category; tests/test_categories.py
checks that against the real category names.
"""

SYNONYMS: dict[str, tuple[str, ...]] = {
    # -- Italian -------------------------------------------------------------
    "400": ("ortofrutta", "ortaggi", "insalata", "frutta fresca", "verdura fresca"),
    "401": (
        "macelleria",
        "pescheria",
        "salumi",
        "salumeria",
        "affettati",
        "pollame",
        "pollo",
        "manzo",
        "maiale",
        "pesce fresco",
    ),
    "402": ("pane", "forno", "panificio", "prodotti da forno", "pasticceria", "focacce"),
    "403": (
        "latticini",
        "formaggio",
        "yogurt",
        "uova",
        "caseificio",
        "frigo",
        "frigorifero",
        "banco frigo",
        "burro",
    ),
    "404": ("congelati", "freezer", "gastronomia", "rosticceria", "pronti", "precotti"),
    "405": ("riso", "cereali", "legumi", "farinacei"),
    "406": ("bibite", "acqua", "vino", "vini", "birra", "alcolici", "succhi", "bere"),
    "407": ("condimenti", "salse", "dispensa", "olio", "aceto", "sughi", "scatolame", "conserve", "farina"),
    "408": (
        "merendine",
        "biscotti",
        "caramelle",
        "cioccolato",
        "dolciumi",
        "stuzzichini",
        "patatine",
        "colazione",
    ),
    "409": ("igiene personale", "cosmetici", "trucchi", "cura della persona", "profumeria", "bagno"),
    "410": ("pulizie", "pulizia", "detersivi", "casalinghi", "bucato", "prodotti per la casa"),
    "411": ("bricolage", "ferramenta", "giardinaggio", "attrezzi", "utensili"),
    "412": ("animali domestici", "cibo per animali", "petshop", "cani", "gatti"),
    # -- English ---------------------------------------------------------------
    "300": ("fruit", "vegetables", "produce", "veggies", "salad"),
    "301": ("butcher", "poultry", "chicken", "beef", "pork"),
    "302": ("seafood", "fishmonger"),
    "303": ("bread", "pastries", "pastry"),
    "304": ("dairy", "eggs", "milk", "cheese", "yogurt", "fridge", "butter"),
    "305": ("freezer", "ice cream"),
    "306": ("drinks", "water", "juice", "soda", "wine", "beer", "alcohol"),
    "307": ("rice", "beans", "grains", "legumes"),
    "308": ("canned goods", "cans", "tins"),
    "309": ("ready meals", "prepared food", "takeaway"),
    "310": ("dressings",),
    "311": ("breakfast", "cereals"),
    "312": ("sweets", "candy", "chips", "crisps", "chocolate", "cookies", "biscuits"),
    "313": ("baking", "cooking", "flour", "sugar", "spices", "oil", "pantry"),
    "314": ("toiletries", "personal care", "pharmacy", "cosmetics", "hygiene"),
    "315": ("infant", "nappies", "diapers"),
    "316": ("cleaning", "cleaning supplies", "laundry", "detergent"),
    "317": ("pet food", "dogs", "cats"),
    "318": ("diy", "hardware", "tools", "gardening"),
}
