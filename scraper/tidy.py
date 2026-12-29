"""Cleans up product titles from stores that write them their own way, so the same item lines up across stores.

Only used for stores marked "tidy": true in stores.json. The older stores are not touched.
"""
import re

# product types that are never badminton gear ("Tennis Bag" is fine: badminton players use those bags)
SKIP_TYPE = re.compile(r"^(tennis (?!bag)|cricket|pickleball|table tennis|carrom|snowboard|field hockey|volleyball|off-court|iron)", re.I)
SKIP_TITLE = re.compile(r"\b(early access|demo|rental|combo|osaka|bundle|powder\d?|net set|racket set|select grip|excel swing|shirt|shorts|skirt|tee|tank|gym bag)\b", re.I)

# (what to look for, what to put instead), top to bottom
RULES = [
    (r"\s*[（]", " ("), (r"[）]", ")"),
    (r"^20[12]\d\s+", ""),                                              # "2024 Yonex Astrox 88 D Pro"
    (r"\s+20[12]\d\s*$", ""),
    (r"[-–\s]*\bmade in (japan|taiwan|china)\b", " "),
    (r"[-–|\s]*\bused by .*$", ""),
    (r"[-–\s]*\bwang tzu wei\b", " "),
    (r"\(\d+ grams\)|\b\d+ grams\b", " "),
    (r"\b(\d)(?:st|nd|rd|th) gen\.?", r"GEN\1"),
    (r"\b([ZX])\s*(MEN|WOMEN)?\s*\(GEN(\d)\s*-?\s*(\w*)\.?\s*\)", r"\g<1>\3 \2 \4"),   # "ECLIPSION Z (3RD GEN - WIDE)" -> "ECLIPSION Z3 WIDE"
    (r"\b(88 DIAL|ACCEL)\s*\(GEN(\d)\s*-?\s*(\w*)\)", r"\1 \2 \3"),
    (r"\bGEN\d\b", " "),                                                # "Astrox 99 Pro 3rd Gen" is just the current Astrox 99 Pro
    (r"\((wide|slim|womens?|mens?)\)", r" \1 "),
    (r"\bladies'?s?\b|\bwomen'?s\b", "Women"),
    (r"\bmen'?s\b", " "),
    (r"\bunisex\b|\(va collection\)|\bva collection\b", lambda m: " VA " if "va" in m.group(0).lower() else " "),
    (r"\bv\.a\.", "VA"),
    (r"夯", ""),
    (r"^\s*(yonex\s+(?:badminton\s+)?)?shoe\s+(?=power cushion)", r"\1 "),
    (r"^\s*(?=eclipsion [xz]\d)", "Power Cushion "),
    (r"\bastrox\s+100\s+(tour|game)\s+VA\b", r"Astrox 100VA \1"),
    (r"\b(?:VA\s+)?astrox\s+100\s*(?:VA\s+)(tour|game)\b", r"Astrox 100VA \1"),
    (r"\bVA\s+astrox\s+100\s+(tour|game)\b", r"Astrox 100VA \1"),
    (r"\bastrox\s+88\s+([ds])\b", r"Astrox 88\1"),
    (r"\barcsaber(?=\d)", "Arcsaber "),
    (r"\b(high orange|midnight purple|midnight|deep green|deep|ash gray|mist purple|saxe|mazarine|pale|ebony|salmon)\b(?!\s+(?:sword|edition))", " "),
    (r"\b(doubles|singles) specialized\b", " "),
    (r"\baerosensa\b(?!\s*\d).*?\bas-?(\d\d)\b", r"Aerosensa \1 Shuttlecocks"),
    (r"\baeroclear\b(?!\s*\d).*?\bacl-?(\d\d)\b", r"Aeroclear \1 Shuttlecocks"),
    (r"\b(aerosensa \d\d)\b.*?\bshuttle\w*", r"\1 Shuttlecocks"),
    (r"\bspeed 7[5-9]\b|\bqty 12\b", " "),
    (r"\b(red|blue|green) cap\b|\b(slow|medium|fast) speed\b|\bbulk\b", " "),
    (r"\bexbolt(?=\d)", "Exbolt "), (r"\bNBG(?=9\d)", "Nanogy "), (r"\bBG65Ti\b", "BG65 Titanium"), (r"\bBG66F\b", "BG66 Force"),
    (r"\bJP (?=\d\d)", "JP"),
    (r"\bAC\s?102EX-3\b", "AC102EX"),
    (r"\b0\.\d\dmm\b|\bhigh repulsion\b|\bgauge\b", " "),
    (r"\b(\d+ ?m)\s*$", " "),
]
RULES = [(re.compile(a, re.I), b) for a, b in RULES]
SHOE_EXTRA = re.compile(r"\b(performance|all around|off court|comfort fit|court)\b", re.I)

def tidy(p, only_type=None):
    """Cleaned copy of a product, or None when it is not badminton gear."""
    kind = p.get("product_type") or ""
    title = p.get("title") or ""
    if SKIP_TYPE.search(kind) or SKIP_TITLE.search(title):
        return None
    if only_type and not re.search(only_type, kind, re.I):
        return None
    for rx, new in RULES:
        title = rx.sub(new, title)
    if re.search(r"footwear|shoes", kind, re.I):
        title = SHOE_EXTRA.sub(" ", title)
        if not re.search(r"\bshoes?\b", title, re.I):
            title += " Shoes"
    if re.search(r"shuttle", kind + " " + title, re.I) and not re.search(r"shuttle", title, re.I):
        title += " Shuttlecocks"
    if re.search(r"string", kind, re.I) and not re.search(r"\bstring", title, re.I):
        title += " String"
    if title.isupper():                                                 # US Yonex shouts its names
        title = " ".join(w.capitalize() if w.isalpha() and (len(w) > 3 or w in ("PRO", "BAG", "THE", "RAY", "SET", "TWO")) else w for w in title.split())
    q = dict(p, title=re.sub(r"\s+", " ", title).strip(" -–|"), _tidy=True)
    if re.search(r"shuttle", title, re.I):                              # options like "78 / 10" mean speed 78, 10 tubes
        q["variants"] = [dict(v, title=re.sub(r"(^|/ )10(?= /|$)", r"\g<1>10 tubes", v.get("title") or "")) for v in p.get("variants", [])]
    return q
