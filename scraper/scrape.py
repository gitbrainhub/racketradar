#!/usr/bin/env python3
"""Racket Radar scraper.

Reads stores.json, pulls each store's public Shopify catalog (/products.json),
keeps the badminton rackets, groups the same racket across stores, and writes
site/data.json (which the website reads). Price history carries over between runs.

Usage:  python3 scraper/scrape.py            (from the project folder)
"""
import argparse, datetime, json, pathlib, random, re, subprocess, sys, time, unicodedata, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from gear import gear_kind, gear_key, gear_name, gear_offer, facet
from tidy import tidy
from duty import duty

ROOT = pathlib.Path(__file__).resolve().parent.parent
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json",
}

def get_json(url, tries=6):
    last = None
    for n in range(1, tries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 403 and n >= 2:    # "forbidden": the store is blocking us, so more tries won't help
                break
            if e.code == 429:            # "too many requests": back off, honoring the store's wait time
                try:
                    wait = int(e.headers.get("Retry-After", ""))
                except ValueError:
                    wait = 0
                time.sleep(max(wait, 30 * n))
            else:
                time.sleep(5 * n)
        except Exception as e:           # transient 500s etc.
            last = e
            time.sleep(5 * n)
    raise last

def fetch_products(home, max_pages=60):
    out = []
    for page in range(1, max_pages + 1):
        data = get_json(f"{home}/products.json?limit=250&page={page}")
        batch = data.get("products", [])
        if not batch:
            break
        out += batch
        time.sleep(3 + random.random() * 2)   # be polite: 3 to 5 seconds between pages
    return out

# ---------- deciding what is a racket, and which listings are the same racket ----------
NOT_RACKET = re.compile(
    r"\b(bags?|kitbags?|sackpacks?|backpacks?|strings?|stringing|restringing|service|grips?|overgrips?|grommets?|"
    r"shuttles?|shuttlecocks?|shoes?|shoelaces?|sandals?|socks?|shirts?|tshirts?|tees?|tops?|tanks?|sleeveless|"
    r"shorts|skorts?|skirts?|pants|tracksuits?|track|suits?|jackets?|hoodies?|dress|visors?|caps?|hats?|beanies?|"
    r"headbands?|wristbands?|sweatbands?|towels?|masks?|covers?|cases?|sleeves?|straps?|supports?|braces?|wraps?|"
    r"rollers?|bottles?|stickers?|keychains?|keyrings?|charms?|envelopes?|mats?|holders?|nets?|posts?|stands?|racks?|"
    r"storage|displays?|dampeners?|damps?|tapes?|bundles?|stencils?|replacement|kits?|machines?|gift|cards?|"
    r"balls?|pins?|poles?|ropes?|giftbox|anniversary\s+box|watch|wrist|elbow|knee|ankle|enhancer|jersey|polo|parts?|outdoor|sets?)\b", re.I)
OTHER_SPORT = re.compile(
    r"\b(pickleball|tennis|squash|padel|cricket|hockey|paddles?|table[\s-]*tennis|ping[\s-]*pong|blades?|rubbers?|sponges?|"
    r"penhold|shakehand|boomstik|ezone|vcore|astrel|percept|discontinued\s+(?:collection|legendary))\b", re.I)   # Yonex tennis lines; a mystery-box listing
RACKET_WORD = re.compile(r"\b(racket|racquet)s?\b", re.I)
RACKET_TAG = re.compile(r"^(badminton[\s-]*)?(rackets?|racquets?)$", re.I)

# vendors that sell other sports / non-rackets
DENY_VENDORS = {"dhs", "butterfly", "selkirk", "franklin", "onix", "crbn (carbon)", "joola", "pro-tec", "yasaka",
                "stiga", "babolat", "head", "wilson", "prince", "amazfit", "ali", "yumo creative", "yumomo",
                "sport cap", "staxx", "atc", "asics", "yumo pro shop - racquet sports online store"}
# store names that appear as the "vendor" and say nothing about the real brand
STORE_VENDORS = {"joybadminton", "joy", "badminton warehouse", "badminton avenue", "badminton corner", "yumo",
                 "badmintondirect.com", "badminton direct", "badmintondirect", "nydhi", "topcricketstore"}
BRAND_ALIASES = {"1yonex": "Yonex", "li ning": "Li-Ning", "lining": "Li-Ning", "li-ning": "Li-Ning",
                 "fz forza": "Forza", "hndrd": "Hundred", "hundred usa": "Hundred", "yonex usa": "Yonex", "protech": "Protech",
                 "ling-mei": "LingMei", "lingmei": "LingMei", "ling mei": "LingMei", "chao pai": "Chaopai", "chaopai": "Chaopai"}
KNOWN_BRANDS = ["yonex", "victor", "li-ning", "li ning", "lining", "kawasaki", "carlton", "apacs", "gosen",
                "mizuno", "forza", "fz forza", "hundred", "kumpoo", "technist", "protech", "lingmei", "qiangli",
                "jnice", "dunlop", "black knight", "talbot torro", "rsl", "sotx", "felet", "oliver"]
MODEL_LINES = {"astrox": "Yonex", "arcsaber": "Yonex", "nanoflare": "Yonex", "duora": "Yonex", "voltric": "Yonex",
               "nanoray": "Yonex", "muscle power": "Yonex", "isometric": "Yonex", "auraspeed": "Victor",
               "thruster": "Victor", "brave sword": "Victor", "jetspeed": "Victor", "meteor": "Victor",
               "drive x": "Victor", "hypernano": "Victor", "ryuga": "Victor", "axforce": "Li-Ning",
               "bladex": "Li-Ning", "windstorm": "Li-Ning", "tectonic": "Li-Ning", "halbertec": "Li-Ning", "exbolt": "Yonex", "aerobite": "Yonex", "aerosensa": "Yonex"}

def resolve_brand(p):
    vendor = (p.get("vendor") or "").strip()
    v = vendor.lower()
    if v in BRAND_ALIASES:
        return BRAND_ALIASES[v]
    if v and v not in STORE_VENDORS and not v.startswith("yumo"):
        return vendor.title()
    t = (p.get("title") or "").lower()
    for b in KNOWN_BRANDS:
        if re.search(r"\b" + re.escape(b) + r"\b", t):
            return BRAND_ALIASES.get(b, b.title())
    for line, b in MODEL_LINES.items():
        if line in t:
            return b
    return "Other"

BRAND_WORDS = {"yonex", "victor", "li", "ning", "lining", "kawasaki", "carlton", "apacs", "gosen",
               "mizuno", "fz", "forza", "hundred", "kumpoo", "technist", "protech", "lingmei", "qiangli", "jnice"}
FILLER = {"pre", "strung", "prestrung", "pre-strung", "racket", "racquet", "rackets", "badminton", "new",
          "unstrung", "frame", "series", "edition", "the", "and", "with", "free", "string", "stringing", "set"}
COLORS = {"black", "white", "red", "blue", "navy", "green", "gold", "silver", "purple", "pink", "orange",
          "yellow", "grey", "gray", "beige", "pastel", "light", "dark", "lime", "teal", "cyan", "coral",
          "maroon", "brown", "turquoise", "mint", "peach", "violet", "lavender", "neon", "matte", "glossy",
          "nightshade", "royal", "sky", "ice", "cream", "bronze", "rose", "wine", "emerald", "aqua"}
SKU_CODE = re.compile(r"^([A-Za-z]{2,6}-[A-Za-z0-9-]*\d[A-Za-z0-9-]*|[A-Z]{2,6}(-[A-Z0-9]+){2,})$")
SIZE_TOKEN = re.compile(r"^([2-6]u(g\d)?|g\d|[2-6]u/g\d|\d{2,3}g)$", re.I)

def tokens(title):
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", title)          # drop (SKU-CODE) style bits
    t = re.sub(r"[/|,]", " ", t)
    t = re.sub(r"(?<=\d)(?=[A-Za-z]{4,})", " ", t)           # "10Metallic" -> "10 Metallic"
    return [w for w in t.split() if w.strip("-–")]

def pretty(w):
    return w.capitalize() if w.isalpha() and w.isupper() and len(w) > 3 else w

def parse_title(title):
    """-> (model_name, key, color). The key ignores brand, colour, grip/weight and filler words."""
    keep, colors = [], []
    for w in tokens(title):
        lw = re.sub(r"[^a-z0-9+]", "", w.lower())
        if not lw:
            continue
        if lw in BRAND_WORDS or lw in FILLER or SIZE_TOKEN.match(w):
            continue
        if lw in COLORS:
            colors.append(w)
            continue
        keep.append(w)
    # drop SKU-style codes (ARS-100X-B) and one-letter colour suffixes (Auraspeed 100X B) so the same racket merges
    for _ in range(3):
        if len(keep) > 1 and (SKU_CODE.match(keep[-1]) or (len(keep[-1]) == 1 and keep[-1].isalpha())):
            keep.pop()
    keep2 = [w for w in keep if not SKU_CODE.match(w)] if len(keep) > 1 else keep
    keep = keep2 or keep
    name = " ".join(keep).strip()
    key = match_key(title, re.sub(r"[^a-z0-9+]+", "-", name.lower()).strip("-"))
    return " ".join(pretty(w) for w in keep).strip(), key, " ".join(colors).title()


# Words that differ between stores but do not change which racket it is. Used ONLY to decide
# "is this the same racket at another store?" (the name shown on the page is not changed by this).
NOISE = {"tk", "ars", "thruster", "x", "store", "collection", "capsule", "untrung", "unstrung", "strung", "head", "heavy",
         "headheavy", "viktor", "axelsen", "lightning", "kurenai", "grayish", "pearl", "racket", "racquet", "badminton"}
# Different names, same racket. Left side becomes the right side; NAME_FORCE is the name shown on the page.
ALIASES = {"1000-nanoflare": "1000z-nanoflare"}
NAME_FORCE = {"1000z-nanoflare": "Nanoflare 1000 Z", "100zz-astrox-va": "VA Astrox 100ZZ"}
# Item id -> the exact name on the brand's official site (checked by hand). Wins over everything else.
_OFF = json.loads((pathlib.Path(__file__).parent / "official_names.json").read_text(encoding="utf-8"))
OFFICIAL = {k: v for k, v in _OFF.items() if not k.startswith("_")}
# Old id -> id it was folded into (two store listings that turned out to be the same item).
MERGE = _OFF.get("_merge", {})
# Item id -> brand to show, where a store files it under a wrong vendor name ("Rsl", "Sh").
BRAND = _OFF.get("_brand", {})

def better(a, b):
    """The better of two offers from one store: in stock first, then cheaper."""
    if a is None: return b
    if b is None: return a
    return b if (b["stock"], -b["now"]) > (a["stock"], -a["now"]) else a

def fold(into, it):
    """Put item `it` into item `into`: best offer per store, longest history per store, fill empty fields."""
    for k, o in it.get("prices", {}).items():
        into["prices"][k] = better(into["prices"].get(k), o)
    for k, h in it.get("history", {}).items():
        if len(h) > len(into["history"].get(k, [])):
            into["history"][k] = h
    for f, v in it.items():
        if f in ("id", "prices", "history", "name"):
            continue
        if f == "weights":
            into["weights"] = sorted(set(into.get("weights") or []) | set(v or []))
        elif v and not into.get(f):
            into[f] = v
# Some stores use a marketing slide (red circles, text) as photo #1. Use photo number N (0 = first) for these.
IMAGE_PICK = {"apacs-blizzard-pro-zz": 1}
def match_key(title, fallback_key):
    t = unicodedata.normalize("NFKD", title.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))          # Fantôme == Fantome
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)
    t = re.sub(r"(?<=\d)(?=[a-z]{4,})", " ", t)                          # "10Metallic" -> "10 Metallic"
    t = re.sub(r"\b100\s*(?:va\s*zz|zz\s*va)(?:\s+limited)?\b", "100zz va", t)       # Astrox 100VA ZZ == 100ZZ VA (== ... Limited)
    if re.search(r"\b100\s*va\b|\b100zz va\b", t):
        t = re.sub(r"\blimited(?:\s+edition)?\b", " ", t)                        # the Limited Axelsen editions are the same rackets
    t = re.sub(r"(?<=\d)\s+(zz?)\b", r"\1", t)                              # "1000 Z" == "1000Z", "100 ZZ" == "100ZZ"
    t = re.sub(r"\bdrive\s*x\b", "drivex", t)
    t = re.sub(r"^\s*x\s+", "", t)                                      # "x Collab" prefix
    if "drivex" in t:
        t = re.sub(r"\b(\d{1,3})x\b", r"\1", t)                              # "DriveX 10X" is sold as "DriveX 10" elsewhere
    toks = [w for w in re.split(r"[^a-z0-9+]+", t) if w]
    is_victor = "victor" in toks
    toks = [{"professional": "pro", "tk-ryuga": "ryuga"}.get(w, w) for w in toks]
    toks = [w for w in toks if w not in NOISE and w not in BRAND_WORDS and w not in FILLER and w not in COLORS
            and not SIZE_TOKEN.match(w) and not re.fullmatch(r"20[12]\d", w)]
    if "ryuga" in toks:
        toks = [w for w in toks if w != "k"]
    if set(toks) & {"victor", "thruster", "auraspeed", "ryuga", "jetspeed", "drivex", "brave"} or is_victor:
        for _ in range(2):                                                # Victor tacks a colour-code letter on the end (C, F, J, B, I...)
            if len(toks) > 1 and len(toks[-1]) == 1 and toks[-1].isalpha():
                toks.pop()                              # "Thruster K Ryuga" == "TK-Ryuga" == "Ryuga"
    key = "-".join(sorted(set(toks)))
    key = ALIASES.get(key, key)
    return key if len(key) >= 3 else fallback_key

def is_racket(p):
    title, ptype = p.get("title", ""), p.get("product_type", "") or ""
    vendor = (p.get("vendor") or "").strip().lower()
    tags = p.get("tags", [])
    tags = tags if isinstance(tags, list) else [t.strip() for t in str(tags).split(",")]
    text = re.sub(r"\bdragon\s*ball\b", " ", title + " " + ptype, flags=re.I)      # the anime, not a ball
    if RACKET_TAG.match(ptype.strip()):
        text = re.sub(r"\b(racket|racquet)\s+gift\s*box\b", r"\1", text, flags=re.I)   # a real racket sold in a gift box
    if vendor in DENY_VENDORS or NOT_RACKET.search(text) or OTHER_SPORT.search(text):
        return False
    # real evidence only: the product type, the title, or an exact "rackets" tag.
    # (Stores tag shirts and caps "racket sports", so loose tag matching is not enough.)
    return bool(RACKET_WORD.search(ptype) or RACKET_WORD.search(title) or any(RACKET_TAG.match(t.strip()) for t in tags))

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def best_variant(p, rate):
    """Cheapest in-stock variant (else cheapest overall). Ignores $0.00, which means 'not priced yet'."""
    priced = []
    for v in p.get("variants", []):
        try:
            price = float(v.get("price") or 0)
        except ValueError:
            continue
        if price <= 0:
            continue
        was = float(v.get("compare_at_price") or 0)
        priced.append((not v.get("available", False), price, was, v))
    if not priced:
        return None
    priced.sort(key=lambda x: (x[0], x[1]))
    out_of_stock, price, was, v = priced[0]
    return {
        "now": round(price * rate, 2),
        "was": round(was * rate, 2) if was > price else None,
        "stock": not out_of_stock,
        "path": "/products/" + p.get("handle", ""),
    }

def specs(p):
    text = " ".join([p.get("title", ""), " ".join(p.get("tags", []) if isinstance(p.get("tags"), list) else [p.get("tags") or ""])]
                    + [str(o) for v in p.get("variants", []) for o in (v.get("option1"), v.get("option2"), v.get("option3"))])
    ws = sorted({m.upper() + "U" for m in re.findall(r"(?<![a-z0-9])([2-6])u(?=$|[^a-z0-9]|g\d)", text, re.I)})   # every weight the store offers
    bal = re.search(r"head[\s-]*(heavy|light)|even[\s-]*balance", text, re.I)
    grade = re.search(r"\b(beginner|intermediate|advanced|pro)\b", " ".join(p.get("tags", []) if isinstance(p.get("tags"), list) else []), re.I)
    return {
        "weight": ws[0] if ws else "",
        "weights": ws,
        "balance": (bal.group(0).title().replace("-", " ") if bal else ""),
        "grade": grade.group(1).title() if grade else "",
    }

def image_url(p, idx=0):
    """Main product photo -> (https url without size query, pixel area). Bigger originals look sharper on the page."""
    ims = p.get("images") or [None]
    im = ims[idx] if idx < len(ims) else ims[0]
    if not isinstance(im, dict) and isinstance(p.get("image"), dict):
        im = p["image"]
    if not isinstance(im, dict):
        return "", 0
    src = (im.get("src") or "").split("?")[0]
    if src.startswith("//"):
        src = "https:" + src
    if not src.startswith("https://"):
        return "", 0
    try:
        area = int(im.get("width") or 0) * int(im.get("height") or 0)
    except (TypeError, ValueError):
        area = 0
    return src, area

def usd_rate(currency, fallback):
    if currency == "USD":
        return 1.0
    try:
        d = get_json(f"https://api.frankfurter.app/latest?from={currency}&to=USD", tries=2)
        return float(d["rates"]["USD"])
    except Exception:
        return float(fallback or 1.0)

# ---------- shoes, bags, grips, shuttles, strings ----------
GEAR_COLORS = COLORS | {"multi", "multicolor", "multicolour", "assorted", "random", "rainbow", "camo", "charcoal", "ivory", "khaki",
                        "olive", "copper", "champagne", "graphite", "titanium", "fuchsia", "magenta", "tangerine", "lilac", "sand"}
def add_gear(p, k, rate, items, gcount, customs=False):
    kind = gear_kind(p)
    if not kind:
        return False
    brand = resolve_brand(p)
    if brand == "Other":
        return False
    bw = BRAND_WORDS | set(slug(brand).split("-")) | {"lining", "li", "ning"}
    title = p.get("title", "")
    key = gear_key(kind, title, bw, GEAR_COLORS)
    if len(key) < 3:
        return False
    offer = gear_offer(kind, p, rate)
    if not offer:
        return False
    if customs:
        offer["duty"] = duty(p, kind)
    pid = kind + "-" + slug(brand) + "-" + key
    name = gear_name(title, bw, GEAR_COLORS) or key
    it = items.setdefault(pid, {"id": pid, "cat": kind, "brand": brand, "name": name, "color": "", "facet": "", "prices": {}, "history": {}})
    if not it.get("facet"):
        it["facet"] = facet(kind, title, offer.get("n"))
    src, area = image_url(p)
    if p.get("_tidy") and it.get("image"):
        src = ""                                    # keep the photo we already show
    if src and area >= it.get("_imgarea", 0) and (area > it.get("_imgarea", 0) or not it.get("image")):
        it["image"], it["_imgarea"] = src, area
    if len(name) < len(it["name"]) and not p.get("_tidy"):
        it["name"] = name
    cur = it["prices"].get(k)
    if cur is None or (offer["stock"], -offer.get("each", offer["now"])) > (cur["stock"], -cur.get("each", cur["now"])):
        if cur and kind == "shoes":
            offer["sizes"] = sorted(set(offer.get("sizes", [])) | set(cur.get("sizes", [])), key=float)
        it["prices"][k] = offer
    elif kind == "shoes":
        cur["sizes"] = sorted(set(offer.get("sizes", [])) | set(cur.get("sizes", [])), key=float)
    gcount[kind] = gcount.get(kind, 0) + 1
    return True

# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stores", default=str(ROOT / "stores.json"))
    ap.add_argument("--out", default=str(ROOT / "site" / "data.json"))
    ap.add_argument("--only", help="test one store, e.g. --only joy")
    args = ap.parse_args()

    stores = [s for s in json.load(open(args.stores))["stores"] if s.get("enabled", True) and (not args.only or s["key"] == args.only)]
    out_path = pathlib.Path(args.out)
    prev = {}
    if out_path.exists():
        try:
            prev = json.load(open(out_path))
        except Exception:
            prev = {}
    prev_items = {}                                  # re-keyed with the current matching rules, so history survives rule changes
    for old in prev.get("items", []):
        if old.get("id") in MERGE:                       # folded into another item: its history goes there
            nid = MERGE[old["id"]]
            cur = prev_items.setdefault(nid, {**old, "id": nid, "prices": {}, "history": {}})
            fold(cur, old)
            continue
        if old.get("cat") or old.get("id") in OFFICIAL:  # gear, and items renamed to the official name, keep their id as is
            if old["id"] in prev_items:
                fold(prev_items[old["id"]], old)
            else:
                prev_items[old["id"]] = old
            continue
        nk = parse_title(old.get("name", ""))[1]
        nid = slug(old.get("brand", "")) + "-" + nk
        cur = prev_items.setdefault(nid, {**old, "id": nid, "prices": {}, "history": {}})
        for sk, v in old.get("prices", {}).items():
            cur["prices"].setdefault(sk, v)
        for sk, h in old.get("history", {}).items():
            if len(h) > len(cur["history"].get(sk, [])):
                cur["history"][sk] = h
    try:
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()    # dates on the chart follow US/Canada time, not UTC
    except Exception:
        today = datetime.date.today().isoformat()

    items, status = {}, {}
    for s in stores:
        k = s["key"]
        try:
            rate = usd_rate(s.get("currency", "USD"), s.get("fallback_rate"))
            products = fetch_products(s["home"])
            if s.get("tidy"):
                products = [q for q in (tidy(p, s.get("only_type")) for p in products) if q]
        except Exception as e:
            print(f"[{k}] FAILED: {e}. Keeping last known prices.", file=sys.stderr)
            status[k] = {"ok": False, "error": str(e)[:120]}
            for pid, it in prev_items.items():          # carry forward
                if k in it.get("prices", {}):
                    cur = items.setdefault(pid, {**{f: it.get(f, "") for f in ("id", "cat", "facet", "brand", "name", "color", "grade", "weight", "weights", "balance", "image") if f in it}, "prices": {}, "history": {}})
                    cur["prices"][k] = it["prices"][k]
                    cur["history"][k] = it.get("history", {}).get(k, [])
            continue
        n = 0
        ptypes = {}
        gcount = {}
        for p in products:
            if not is_racket(p):
                if add_gear(p, k, rate, items, gcount, s.get("customs")):
                    pass
                continue
            name, key, color = parse_title(p.get("title", ""))
            if not key or len(key) < 3:
                continue
            ptypes[p.get("product_type") or "(blank)"] = ptypes.get(p.get("product_type") or "(blank)", 0) + 1
            offer = best_variant(p, rate)
            if not offer:
                continue
            if s.get("customs"):
                offer["duty"] = duty(p)
            brand = resolve_brand(p)
            if brand == "Other":
                continue                                   # cannot tell what it is: skip rather than show junk
            pid = slug(brand) + "-" + key
            it = items.setdefault(pid, {"id": pid, "brand": brand, "name": name, "color": color, "prices": {}, "history": {}, **specs(p)})
            src, area = image_url(p, IMAGE_PICK.get(pid, 0))
            if p.get("_tidy") and it.get("image"):
                src = ""                                    # keep the photo we already show
            if src and area >= it.get("_imgarea", 0) and (area > it.get("_imgarea", 0) or not it.get("image")):
                it["image"], it["_imgarea"] = src, area      # keep the sharpest photo found across stores
            if len(name) < len(it["name"]) and not p.get("_tidy"):
                it["name"] = name                           # shortest spelling reads cleanest
            for f, v in specs(p).items():                  # fill gaps from other stores
                if f == "weights":
                    it["weights"] = sorted(set(it.get("weights") or []) | set(v))   # 3U at one store + 4U at another = both
                    it["weight"] = it["weights"][0] if it["weights"] else ""
                elif v and not it.get(f):
                    it[f] = v
            cur = it["prices"].get(k)
            if cur is None or (offer["stock"], -offer["now"]) > (cur["stock"], -cur["now"]):
                it["prices"][k] = offer                       # keep best offer per store
            n += 1
        status[k] = {"ok": True, "products": len(products), "rackets": n, "gear": gcount, "currency": s.get("currency", "USD"), "rate": round(rate, 4)}
        print(f"[{k}] {len(products)} products, {n} racket listings (rate {rate:.4f})")
        print("     gear:", gcount)
        print("     product types kept:", sorted(ptypes.items(), key=lambda x: -x[1])[:6])

    for it in items.values():
        it.pop("_imgarea", None)
    for pid, it in items.items():                       # keep a known photo if this run could not find one
        if not it.get("image"):
            it["image"] = prev_items.get(pid, {}).get("image", "")

    for pid, it in items.items():
        for ck, nm in NAME_FORCE.items():
            if pid.endswith("-" + ck):
                it["name"] = nm                              # e.g. 1000 and 1000Z are one racket, shown as 1000Z
    for old_id, new_id in MERGE.items():                 # same item listed twice: one card
        if old_id in items:
            it = items.pop(old_id)
            if new_id in items:
                fold(items[new_id], it)
            else:
                items[new_id] = {**it, "id": new_id}
    for pid, it in items.items():
        if pid in OFFICIAL:
            it["name"] = OFFICIAL[pid]                       # official brand spelling
        if pid in BRAND:
            it["brand"] = BRAND[pid]

    # price history: one point per run, kept even when the price is flat
    for pid, it in items.items():
        old = prev_items.get(pid, {}).get("history", {})
        for k, offer in it["prices"].items():
            h = [[min(x[0], today), x[1]] for x in (it["history"].get(k) or old.get(k, []))]       # a date ahead of today (UTC slip) becomes today
            if h and h[-1][0] == today:
                h[-1][1] = offer["now"]                      # second run on the same day: just update today's point
            else:
                h.append([today, offer["now"]])
            seen = {}
            for d, v in h:
                seen[d] = v
            it["history"][k] = [[d, seen[d]] for d in sorted(seen)][-2000:]

    # earlier versions dropped the middle of flat stretches. Put those run days back: every day any racket
    # got a point is a day we ran, so a price that was the same before and after must have been the same on those days.
    run_days = sorted({d for it in items.values() for h in it["history"].values() for d, _ in h})
    for it in items.values():
        for k, h in it["history"].items():
            out = []
            for i, (d, v) in enumerate(h):
                out.append([d, v])
                if i + 1 < len(h) and h[i + 1][1] == v:
                    out += [[r, v] for r in run_days if d < r < h[i + 1][0]]
            it["history"][k] = out[-2000:]

    data = {
        "updated": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "fx": {"CAD": round(usd_rate("CAD", 0.71), 5)},          # US dollars per Canadian dollar, for the page's currency switch
        "stores": {s["key"]: {"name": s["name"], "home": s["home"], **status.get(s["key"], {})} for s in stores},
        "items": sorted(items.values(), key=lambda i: (i["brand"], i["name"])),
        "moved": MERGE,                                  # old id -> new id, so saved watchlists follow a merged item
    }
    if not any(v.get("ok") for v in status.values()):
        print("Every store failed, so nothing was saved. Wait a while and try again.", file=sys.stderr)
        sys.exit(3)                                        # 3 = every store failed (the alerts job skips quietly on this)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, separators=(",", ":")))
    print(f"Wrote {len(data['items'])} items to {out_path}")

if __name__ == "__main__":
    main()
