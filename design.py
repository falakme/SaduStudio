import json
import os
import unicodedata
from copy import deepcopy


DEFAULT_PRODUCT = "bookmark"
PRODUCTS = {
    "bookmark": {"name": "Bookmark", "ar": "علامة كتاب", "width": 35, "length": 165,
                 "ends": 48, "body_picks": 144, "edge_picks": 4, "version": 1,
                 "item": 3500, "payout": 2500, "hours": 1, "days": [7, 14], "text_units": 22},
    "scarf": {"name": "Scarf", "ar": "وشاح", "width": 180, "length": 1500,
              "ends": 120, "body_picks": 560, "edge_picks": 12, "version": 1,
              "item": 16500, "payout": 11000, "hours": 3, "days": [10, 18], "text_units": 28},
    "dress": {"name": "Dress", "ar": "فستان", "width": 540, "length": 1280,
              "ends": 192, "body_picks": 480, "edge_picks": 12, "version": 1,
              "item": 39500, "payout": 26000, "hours": 6, "days": [14, 24], "text_units": 25},
    "pillow": {"name": "Pillow", "ar": "وسادة", "width": 450, "length": 450,
               "ends": 160, "body_picks": 288, "edge_picks": 8, "version": 1,
               "item": 9500, "payout": 6500, "hours": 2, "days": [8, 16], "text_units": 27},
}
COLORS = {
    "madder": ("Madder red", "أحمر الفوة", "#963b42"),
    "sand": ("Dune sand", "رملي", "#e4bd82"),
    "ink": ("Date black", "أسود التمر", "#352a2b"),
    "ivory": ("Natural ivory", "عاجي", "#f5e6c7"),
    "olive": ("Desert olive", "زيتوني", "#697451"),
    "indigo": ("Deep indigo", "نيلي", "#405a6c"),
}
MOTIFS = {
    "diamond": {"name": "Diamond", "ar": "معيّن", "mirror": False, "version": 1},
    "chevron": {"name": "Chevron", "ar": "متعرّج", "mirror": True, "version": 1},
    "stripe": {"name": "Stripe", "ar": "خطوط", "mirror": False, "version": 1},
    "step": {"name": "Stepped", "ar": "متدرّج", "mirror": True, "version": 1},
}
BASE_RULES = {"version": 1, "max_bands": 6, "max_repeat": 5, "max_colors": 4,
              "motifs": list(MOTIFS), "allow_text": True}
STARTER = {
    "product_version": 1, "rules_version": 1, "locale": "en",
    "palette": ["madder", "sand", "ink", "ivory"], "inscription": "",
    "bands": [
        {"motif": "chevron", "repeat": 2, "color": 1, "mirror": False},
        {"motif": "diamond", "repeat": 3, "color": 3, "mirror": False},
        {"motif": "stripe", "repeat": 1, "color": 1, "mirror": False},
        {"motif": "diamond", "repeat": 3, "color": 3, "mirror": False},
        {"motif": "chevron", "repeat": 2, "color": 1, "mirror": True},
    ],
}
ROUTES = {
    "pickup": ("Liwa pickup", "استلام من ليوا", 0),
    "uae": ("UAE delivery", "توصيل داخل الإمارات", 2500),
    "international": ("International delivery", "شحن دولي", None),
}
SHIPPING_BASE = {key: int(os.getenv("SADU_SHIPPING_" + key.upper() + "_FILS", default))
                 for key, default in (("gulf", 2500), ("world", 4500))}
if not all(0 <= rate <= 10000000 for rate in SHIPPING_BASE.values()):
    raise ValueError("Invalid shipping rate in fils")

def shipping_fee(route, item, region=None):
    """Estimated shipping in fils, rounded up to the next AED 5."""
    if route != "international":
        return ROUTES[route][2]
    if region not in SHIPPING_BASE:
        raise DesignError("Choose an international shipping region.")
    return ((SHIPPING_BASE[region] + (item + 19) // 20 + 499) // 500) * 500
POLICY = "commission-2"


class DesignError(ValueError):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def product_for(recipe):
    return PRODUCTS[recipe.get("product", DEFAULT_PRODUCT)]


LETTER_LIMITS = {"tag": 16, "band": 32}


def studio_products():
    return {key: {field: value for field, value in product.items() if field != "payout"}
            for key, product in PRODUCTS.items()}


def starter(rules, product_key=DEFAULT_PRODUCT):
    allowed = rules["motifs"]
    recipe = deepcopy(STARTER)
    layouts = {
        "bookmark": [("stripe", 1, 1), ("diamond", 3, 3), ("stripe", 1, 1)],
        "scarf": [("chevron", 4, 3), ("stripe", 2, 1)],
        "dress": [("step", 2, 1), ("diamond", 2, 3), ("stripe", 1, 1)],
        "pillow": [("step", 1, 1), ("diamond", 1, 3), ("step", 1, 1)],
    }
    recipe["bands"] = [{"motif": motif, "repeat": repeat, "color": color, "mirror": False}
                       for motif, repeat, color in layouts[product_key]]
    recipe["product"] = product_key
    recipe["product_version"] = PRODUCTS[product_key]["version"]
    recipe["rules_version"] = rules["version"]
    recipe["palette"] = recipe["palette"][:rules["max_colors"]]
    recipe["bands"] = recipe["bands"][:rules["max_bands"]]
    for band in recipe["bands"]:
        if band["motif"] not in allowed:
            band["motif"] = allowed[0]
            band["mirror"] = False
        band["repeat"] = min(band["repeat"], rules["max_repeat"])
        band["color"] = min(band["color"], len(recipe["palette"]) - 1)
    return recipe


def validate(recipe, rules):
    if not isinstance(recipe, dict):
        raise DesignError("Choose a textile design.")
    product_key = recipe.get("product", DEFAULT_PRODUCT)
    if not isinstance(product_key, str) or product_key not in PRODUCTS:
        raise DesignError("Choose an available textile.")
    product = PRODUCTS[product_key]
    if recipe.get("product_version") != product["version"]:
        raise DesignError("This product version is unavailable.")
    if recipe.get("rules_version") != rules["version"]:
        raise DesignError("Studio rules changed. Apply the current rules and try again.")

    palette = recipe.get("palette")
    if (not isinstance(palette, list) or not 2 <= len(palette) <= rules["max_colors"]
            or any(not isinstance(color, str) or color not in COLORS for color in palette)
            or len(set(palette)) != len(palette)):
        raise DesignError("Choose distinct yarns from the current palette.")

    raw_bands = recipe.get("bands")
    if not isinstance(raw_bands, list) or not 1 <= len(raw_bands) <= rules["max_bands"]:
        raise DesignError(f"Use 1 to {rules['max_bands']} bands.")
    bands = []
    for index, raw in enumerate(raw_bands, 1):
        if not isinstance(raw, dict):
            raise DesignError(f"Band {index} is invalid.")
        motif, repeat, color, mirror = (raw.get(k) for k in ("motif", "repeat", "color", "mirror"))
        if not isinstance(motif, str) or motif not in rules["motifs"]:
            raise DesignError(f"Band {index} uses an unavailable motif.")
        if type(repeat) is not int or not 1 <= repeat <= rules["max_repeat"]:
            raise DesignError(f"Band {index} has too many repeats.")
        if type(color) is not int or not 1 <= color < len(palette):
            raise DesignError(f"Band {index} needs a contrast yarn.")
        if type(mirror) is not bool or (mirror and not MOTIFS[motif]["mirror"]):
            raise DesignError(f"Band {index} cannot use that transformation.")
        bands.append({"motif": motif, "motif_version": MOTIFS[motif]["version"],
                      "repeat": repeat, "color": color, "mirror": mirror})

    inscription_band = recipe.get("inscription_band")
    if inscription_band is not None and (type(inscription_band) is not int or not 0 <= inscription_band < len(bands)):
        raise DesignError("Choose an existing band for the lettering.")

    inscription = recipe.get("inscription", "")
    if not isinstance(inscription, str):
        raise DesignError("Enter a short name, initials or date.")
    inscription = unicodedata.normalize("NFC", inscription).strip()
    if inscription:
        if not rules["allow_text"]:
            raise DesignError("Inscriptions are paused in the current rules.")
        for ch in inscription:
            name = unicodedata.name(ch, "")
            latin = name.startswith("LATIN ") and ch.isalpha()
            arabic = "\u0600" <= ch <= "\u06ff" and unicodedata.category(ch)[0] in "LMN"
            if not (latin or arabic or ch in "0123456789 .-–'’"):
                raise DesignError("Use Arabic or Latin letters, digits, spaces and simple date separators.")
        glyphs = [ch for ch in inscription if not unicodedata.combining(ch)]
        width = sum(2 if ch in "WMم" else 1 for ch in glyphs)
        glyph_limit, input_limit, width_limit = ((LETTER_LIMITS["tag"], 40, product["text_units"]) if inscription_band is None
                                                 else (LETTER_LIMITS["band"], 64, 48))
        if (len(glyphs) > glyph_limit or len(inscription) > input_limit or width > width_limit
                or not any(ch.isalnum() for ch in glyphs)):
            raise DesignError("Shorten the inscription to fit the woven band.")
    canonical = {"product": product_key, "product_version": product["version"], "rules_version": rules["version"],
                 "palette": palette, "bands": bands, "inscription": inscription,
                 "locale": "ar" if recipe.get("locale") == "ar" else "en"}
    if inscription and inscription_band is not None:
        canonical["inscription_band"] = inscription_band
    return canonical


def draft_recipe(raw):
    """Accept unfinished text and an empty layout while keeping the preview data renderable."""
    if not isinstance(raw, dict):
        raise DesignError("Choose a textile design.")
    bands = raw.get("bands")
    rules_version = raw.get("rules_version")
    text = raw.get("inscription", "")
    if type(rules_version) is not int or rules_version < 1 or not isinstance(text, str) or len(text) > 64:
        raise DesignError("Choose a textile design.")
    draft_rules = {**BASE_RULES, "max_bands": 8, "max_repeat": 8, "max_colors": len(COLORS)}
    check = {key: raw.get(key) for key in ("product", "product_version", "palette", "bands")}
    check.update(rules_version=BASE_RULES["version"])
    if bands == []:
        check["bands"] = [{"motif": "stripe", "repeat": 1, "color": 1, "mirror": False}]
    result = validate(check, draft_rules)
    result.update(rules_version=rules_version, inscription=text)
    if bands == []:
        result["bands"] = []
    placement = raw.get("inscription_band")
    if type(placement) is int and 0 <= placement < max(1, len(result["bands"])):
        result["inscription_band"] = placement
    return result


def worksheet(recipe):
    product = product_for(recipe)
    bands = recipe["bands"]
    total_repeats = sum(band["repeat"] for band in bands)
    current_pick = product["edge_picks"] + 1
    remaining = product["body_picks"]
    result = []
    for index, band in enumerate(bands):
        picks = round(product["body_picks"] * band["repeat"] / total_repeats)
        if index == len(bands) - 1:
            picks = remaining
        entry = {**band, "start": current_pick, "end": current_pick + picks - 1,
                 "picks": picks, "yarn": recipe["palette"][band["color"]]}
        if index == recipe.get("inscription_band") and recipe.get("inscription"):
            entry["lettering"] = recipe["inscription"]
        result.append(entry)
        current_pick += picks
        remaining -= picks
    return result
