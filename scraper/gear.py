"""Everything that isn't a racket: shoes, bags, grips, shuttles and strings.

scrape.py asks gear_kind(p) what a product is. For gear it then uses gear_key() to decide
"is this the same item at another store?", and gear_offer() to price it. Grips, shuttles and
strings are compared per unit (per grip, per tube of 12, per set) so packs line up fairly.
"""
import re

OTHER_SPORT = re.compile(r"\b(pickleball|squash|padel|cricket|hockey|table[\s-]*tennis|ping[\s-]*pong|golf|volleyball|running|jog|walking|training shoe|sandals?|slides?|slippers?)\b", re.I)
TENNIS = re.compile(r"\btennis\b", re.I)
JUNK = re.compile(r"\b(install|apply|remove|service|stringing|machine|type|cover|covers|case|pouch|powder|launcher|holder|humidifier|clip|keychain|"
                  r"cleaner|laces?|insoles?|socks?|cap|combo|gift|sample|free|off\)|email to order|deposit|charge|add[\s-]*on)\b", re.I)
KINDS = [
    ("shoes", re.compile(r"\b(shoes?|footwear|sneakers?)\b", re.I)),
    ("bag", re.compile(r"\b(bags?|backpacks?|kitbags?|duffel|duffle|trolley|tote)\b", re.I)),
    ("shuttle", re.compile(r"\b(shuttlecocks?|shuttles?)\b", re.I)),
    ("grip", re.compile(r"\b(over[\s-]?grips?|grips?|grap|grip\s*roll|cushion\s*wrap)\b", re.I)),
    ("string", re.compile(r"\b(strings?|bg\s?\d{2}|exbolt|aerobite|nanogy|aerosonic|vbs[\s-]?\d{2})\b", re.I)),
]
DENY_VENDORS = {"selkirk", "franklin", "onix", "crbn (carbon)", "joola", "pro-tec", "head", "wilson", "prince", "yasaka", "stiga",
                "butterfly", "amazfit", "staxx", "atc", "sport cap", "yumomo", "yumo creative", "paddletek", "gamma", "engage"}
BAD_TYPES = {"avis-add-charge", "options_hidden_product", "service", "combo"}

def gear_kind(p):
    title = p.get("title", "") or ""
    ptype = (p.get("product_type") or "").strip().lower()
    if ptype in BAD_TYPES or len(title.split()) < 2 or (p.get("vendor") or "").strip().lower() in DENY_VENDORS:
        return None
    if JUNK.search(title) or OTHER_SPORT.search(title):
        return None
    for kind, rx in KINDS:
        if rx.search(title):
            if TENNIS.search(title) and not (kind == "bag" and re.search(r"badminton", title, re.I)):
                return None                                   # tennis strings, tennis shoes... (badminton/tennis bags are fine)
            if kind == "shoes" and re.search(r"\bbags?\b", title, re.I):
                return "bag"                                  # "shoe bag" is a bag
            return kind
    return None

# ---------- units: how many grips / tubes / sets one listing is ----------
def units(kind, text):
    t = (text or "").lower()
    if kind == "grip":
        if re.search(r"\bsingle\b", t):
            return 1
        m = re.search(r"(\d{1,3})\s*(?:pcs?|pack|pk|wraps?|grips?|pieces?|in\s*1)\b", t) or re.search(r"(?:pack|box|set)\s*of\s*(\d{1,3})", t) or re.search(r"\bx\s*(\d{1,3})\b", t)
        return int(m.group(1)) if m and 0 < int(m.group(1)) <= 120 else None
    if kind == "shuttle":
        m = re.search(r"(\d{1,3})\s*(?:tubes?|dozens?|dz|doz)\b", t) or re.search(r"(?:box|carton|case)\s*(?:of\s*)?\(?(\d{1,3})\s*tubes?", t)
        if m and 0 < int(m.group(1)) <= 100:
            return float(m.group(1))
        m = re.search(r"(\d{1,3})\s*(?:pcs?|pieces?)\b", t)
        if m and 0 < int(m.group(1)) <= 1200:
            return int(m.group(1)) / 12.0
        return None
    if kind == "string":
        m = re.search(r"(\d{2,3})\s*(?:m|meters?|metres?)\b", t)
        if m:
            return max(1.0, round(int(m.group(1)) / 10.0, 1))   # about 10 m strings one racket
        if re.search(r"\breel\b", t):
            return 20.0
        return None
    return None

def default_units(kind, title):
    """When a listing doesn't say the count: Yonex Super Grap (AC102) is sold 3 to a pack, most other things singly."""
    if kind == "grip" and re.search(r"ac\s?102|super\s*grap", title, re.I):
        return 3
    return 1

UNIT_OF = {"grip": "grip", "shuttle": "tube", "string": "set"}

# ---------- shoe sizes, shown as US men's ----------
def us_size(label):
    s = (label or "").lower()
    m = re.search(r"\b(?:us\s*)?(?:men'?s?|m)\s*[:.]?\s*(\d{1,2}(?:\.5|\.0)?)\b", s) or re.search(r"\bus\s*(\d{1,2}(?:\.5|\.0)?)\b", s)
    if m:
        v = float(m.group(1))
    else:
        m = re.search(r"(\d{2}(?:\.5|\.0)?)\s*cm", s) or re.search(r"\bjp\s*(\d{2}(?:\.5)?)\b", s)
        if m:
            v = float(m.group(1)) - 17.5
        else:
            m = re.search(r"\b(?:eu\s*)?(\d{2}(?:\.5)?)\b", s)
            if m and 34 <= float(m.group(1)) <= 50:
                v = float(m.group(1)) - 33.5
            else:
                m = re.fullmatch(r"\s*(\d{1,2}(?:\.5)?)\s*", s)
                if not m:
                    return None
                v = float(m.group(1))
    v = round(v * 2) / 2
    if not 3 <= v <= 16:
        return None
    return ("%g" % v)

def size_option(p):
    for i, o in enumerate(p.get("options") or []):
        if re.search(r"size|us|eu|cm", str(o.get("name", "")), re.I):
            return i + 1
    return 1

# ---------- facets for the filter chips ----------
def facet(kind, title, offer_units=None):
    t = title.lower()
    if kind == "bag":
        if re.search(r"backpack", t):
            return "backpack"
        m = re.search(r"(\d{1,2})\s*(?:pcs?|pk|pieces?|rackets?|racquets?|in\s*1)\b", t)
        if m:
            n = int(m.group(1))
            return "3" if n <= 4 else ("6" if n <= 7 else "9")
        return ""
    if kind == "grip":
        if "towel" in t:
            return "towel"
        if re.search(r"replacement|cushion|base grip|synthetic grip|leather", t):
            return "replace"
        return "over"
    if kind == "shuttle":
        return "nylon" if re.search(r"nylon|plastic|mavis|synthetic|as-air|air\b", t) else "feather"
    if kind == "string":
        return "reel" if (offer_units or 1) >= 5 else "set"
    return ""

# ---------- "is this the same item at another store?" ----------
DROP = {"badminton", "court", "shoe", "shoes", "footwear", "sneaker", "sneakers", "bag", "bags", "racket", "racquet", "rackets",
        "grip", "grips", "overgrip", "overgrips", "over", "shuttlecock", "shuttlecocks", "shuttle", "shuttles", "string", "strings",
        "pack", "pk", "pcs", "pc", "pieces", "piece", "roll", "reel", "wraps", "wrap", "tube", "tubes", "dozen", "box", "of",
        "the", "and", "with", "new", "edition", "series", "unisex", "men", "mens", "man", "x", "for", "m", "meter", "meters",
        "pro", "professional", "tennis", "speed", "feather", "nylon", "synthetic", "plastic", "colors", "colours", "random",
        "color", "colour", "assorted", "single", "set", "sets", "1", "2026", "2025", "2024"}
SAME = {"ladies": "women", "womens": "women", "woman": "women", "w": "women", "jr": "junior", "kids": "junior",
        "grap": "supergrap", "super": "", "bg": "bg", "exbolt": "exbolt"}

def gear_key(kind, title, brand_words, colors):
    t = (title or "").lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)                      # (Black/White), (3 pack)...
    t = re.sub(r"\b\d+\s*(?:pcs?|pack|pk|wraps?|tubes?|dozens?|meters?|metres?|m|pieces?)\b", " ", t)
    t = re.sub(r"\bpack\s*of\s*\d+\b", " ", t)
    t = re.sub(r"\bbg\s+(\d{2})", r"bg\1", t)                   # "BG 80" == "BG80"
    t = re.sub(r"\bas\s*-\s*(\d)", r"as\1", t)                  # "AS-50" == "AS 50"
    t = re.sub(r"(?<=\d)(?=z\d)", " ", t)                        # "65Z4" -> "65 Z4"
    t = t.replace("'", "")
    toks = []
    for w in re.split(r"[^a-z0-9.]+", t):
        w = w.strip(".")
        if not w or w in DROP or w in brand_words or w in colors:
            continue
        w = SAME.get(w, w)
        if not w:
            continue
        w = re.sub(r"-\d+$", "", w)
        m = re.fullmatch(r"([a-z]{1,4}\d{4,6})[a-z]{1,5}", w)       # Yonex/Victor colour code glued on: BAG82426BKLG -> bag82426
        if m:
            w = m.group(1)
        toks.append(w)
    return "-".join(sorted(set(toks)))

def gear_name(title, brand_words, colors):
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", title or "")
    t = re.sub(r"\b\d+\s*(?:pcs?|PCS|pack|pk|PK)\b", " ", t, flags=re.I)
    words = []
    for w in t.split():
        lw = re.sub(r"[^a-z0-9]", "", w.lower())
        if not lw or lw in brand_words or lw in colors or lw in {"badminton", "x"}:
            continue
        if w.lower() == "-":
            continue
        words.append(w.capitalize() if w.isupper() and w.isalpha() and len(w) > 3 else w)
    return " ".join(words).strip(" -")

def gear_offer(kind, p, rate):
    """Best offer for one product at one store: cheapest per unit (or cheapest in stock for shoes and bags)."""
    title = p.get("title", "")
    so = size_option(p) if kind == "shoes" else None
    rows, sizes = [], set()
    for v in p.get("variants", []):
        try:
            price = float(v.get("price") or 0)
        except ValueError:
            continue
        if price <= 0:
            continue
        was = float(v.get("compare_at_price") or 0)
        stock = bool(v.get("available", False))
        if kind == "shoes" and stock:
            s = us_size(v.get("option%d" % so) or v.get("title"))
            if s:
                sizes.add(s)
        n = None
        if kind in UNIT_OF:
            n = units(kind, v.get("title", "")) or units(kind, title) or default_units(kind, title)
        each = price / n if n else price
        rows.append((not stock, each, price, was, n))
    if not rows:
        return None
    if kind == "shuttle" and any(r[4] and r[4] <= 12 for r in rows):
        rows = [r for r in rows if r[4] and r[4] <= 12]         # skip wholesale cartons of 50 tubes when single tubes exist
    rows.sort(key=lambda x: (x[0], x[1]))
    out_of_stock, each, price, was, n = rows[0]
    o = {"now": round(price * rate, 2), "was": round(was * rate, 2) if was > price else None,
         "stock": not out_of_stock, "path": "/products/" + p.get("handle", "")}
    if n:
        o["n"] = round(n, 2)
        o["each"] = round(each * rate, 2)
    if kind == "shoes":
        o["sizes"] = sorted(sizes, key=float)
    return o
