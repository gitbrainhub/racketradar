"""US customs charge on a Yumo (Canada) order, as a share of the item's price.

Rackets, bags and grips: read off Yumo's own shipping calculator, Dec 28 2026 (it depends on where the item is made).
Shoes, shuttles, strings: not measured yet, so they borrow the racket rates.
"""
RATES = {
    "racket": {"china": 0.264, "japan": 0.1375, "taiwan": 0.11, "": 0.2},
    "bag": {"china": 0.606, "vietnam": 0.331, "taiwan": 0.194, "": 0.4},
    "grip": {"taiwan": 0.11, "indonesia": 0.154, "china": 0.27, "": 0.11},
}
OTHER = {"china": 0.264, "vietnam": 0.25, "indonesia": 0.154, "japan": 0.1375, "taiwan": 0.11, "": 0.2}

def duty(p, kind="racket"):
    tags = p.get("tags") or []
    if isinstance(tags, str):
        tags = tags.split(",")
    made = {t.strip().lower() for t in tags}
    rates = RATES.get(kind, OTHER)
    if "japan" in made and "taiwan" in made:
        made.discard("japan")                    # Yumo charges the Taiwan rate on these
    for place, rate in rates.items():
        if place in made:
            return rate
    return rates[""]
