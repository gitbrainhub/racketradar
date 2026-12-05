#!/usr/bin/env python3
"""Asks the send-alerts function who needs an email, sends those emails through Gmail, then tells the function which ones went out.

Usage:  ALERT_KEY=... GMAIL_USER=... GMAIL_APP_PASSWORD=... python3 scraper/send_alerts.py path/to/fresh.json
Free members are only checked when the DAILY env var is "1" (the workflow sets it once a day).
"""
import json, os, smtplib, sys, time, urllib.request
from email.message import EmailMessage

URL = os.environ.get("ALERT_URL", "https://jirgzqmhyxwqpvsgcxwz.supabase.co/functions/v1/send-alerts")
KEY = os.environ.get("ALERT_KEY", "")
GMAIL = os.environ.get("GMAIL_USER", "")
GPASS = os.environ.get("GMAIL_APP_PASSWORD", "")
DAILY = os.environ.get("DAILY") == "1"
MAX_PER_RUN = 150                                             # Gmail allows about 500 a day, so stay well under


def call(body):
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-alert-key": KEY})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def make(m):
    msg = EmailMessage()
    msg["Subject"] = m["subject"]
    msg["From"] = "Racket Radar <" + GMAIL + ">"
    msg["To"] = m["to"]
    msg.set_content(m["text"])
    msg.add_alternative(m["html"], subtype="html")
    return msg


def main():
    if not KEY:
        print("ALERT_KEY is not set yet, so alerts are skipped. Add it under the repo's Settings > Secrets > Actions.")
        return
    data = json.load(open(sys.argv[1], encoding="utf-8"))
    stores = data["stores"]
    prices = {}
    for it in data["items"]:
        best = None                                           # cheapest listed price among stores that have it in stock
        for k, p in it["prices"].items():
            if not p.get("stock") or k not in stores:
                continue
            if best is None or p["now"] < best[0]:
                best = (p["now"], k, p.get("path", ""))
        if best:
            now, k, path = best
            prices[it["id"]] = {
                "now": now,
                "store": stores[k]["name"],
                "url": stores[k]["home"].rstrip("/") + path,
                "name": (it["brand"] + " " + it["name"]).strip(),
            }
    for old, new in data.get("moved", {}).items():           # watchlists saved before two listings were merged
        if new in prices and old not in prices:
            prices[old] = prices[new]
    plan = call({"mode": "plan", "daily": DAILY, "fx": data.get("fx", {}), "prices": prices})
    todo = plan.get("emails", [])[:MAX_PER_RUN]
    print("checked", plan.get("checked"), "| to send", len(todo))
    if not todo:
        return
    if not (GMAIL and GPASS):
        print("GMAIL_USER / GMAIL_APP_PASSWORD are not set, so nothing was sent.")
        return
    done = []
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(GMAIL, GPASS)
        for m in todo:
            try:
                smtp.send_message(make(m))
                done.append({"id": m["id"], "state": m["state"]})
                time.sleep(1)
            except Exception as e:
                print("send failed:", type(e).__name__)      # state is not saved, so the next run tries again
    print("sent", len(done), "of", len(todo))
    if done:
        print(call({"mode": "confirm", "done": done}))


if __name__ == "__main__":
    main()
