#!/usr/bin/env python3
"""Turn researched cards into a review sheet, then turn the reviewed cards into a batch for the lister.

  python3 batch.py sheet    CARDS.json SETTINGS.json PHOTO_DIR OUT_DIR
        writes OUT_DIR/index.html plus the photos (publish that folder), and prints a report of checks
  python3 batch.py finalize CARDS.json SETTINGS.json PHOTO_DIR OUT_DIR REVIEW.json
        writes OUT_DIR/batch.json plus the photos, with the prices and conditions the seller approved

Standard library only. The CARDS.json format is in references/cards-format.md.
"""
import html
import json
import os
import re
import shutil
import statistics
import sys
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")
CONDITIONS = ["Near Mint or Better", "Excellent", "Very Good", "Poor"]
BANNED = re.compile(r"<\s*(script|form|iframe|img|link|object|embed)\b|\son\w+\s*=|display\s*:\s*none", re.I)


def e(v):
    return html.escape(str(v), quote=True)


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def merged_settings(path):
    base = read(os.path.join(os.path.dirname(HERE), "lister", "settings.example.json"))

    def merge(a, b):
        for k, v in b.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict):
                merge(a[k], v)
            else:
                a[k] = v
        return a
    return merge(base, read(path))


def suggest(median, floor):
    """Highest .49/.99 price (only .99 from 10 up) that is at most 10% over the median, never under the floor."""
    cap, best = median * 1.10 + 1e-9, None
    whole = int(cap)
    for n in (whole - 1, whole):
        for cents in ((0.49, 0.99) if n < 10 else (0.99,)):
            p = round(n + cents, 2)
            if 0 < p <= cap:
                best = p if best is None else max(best, p)
    return round(max(best or 0, floor), 2)


def comp_prices(card):
    return [float(c["price"]) for c in card.get("comps") or [] if c.get("price") is not None]


def opening_price(card, st):
    if card.get("price") is not None:
        return max(round(float(card["price"]), 2), st["pricing"]["floor"])
    comps = comp_prices(card)
    return suggest(statistics.median(comps), st["pricing"]["floor"]) if comps else None


def uses_envelope(card, price, st):
    env = st["shipping"]["envelope"]
    return bool(env["enabled"]) and not card.get("graded") and price <= env["maxPrice"]


def sold_link(card):
    words = [card.get("year"), card.get("set"), card.get("player"), card.get("cardNumber"), card.get("parallel")]
    q = [str(w) for w in words if w and str(w).lower() != "base"]
    if card.get("graded"):
        q += [str(card.get("grader") or ""), str(card.get("grade") or "")]
    else:
        q += ["-psa", "-bgs", "-sgc", "-cgc", "-lot"]
    q += ["-" + x for x in card.get("excludeWords") or []]
    return "https://www.ebay.com/sch/i.html?" + urllib.parse.urlencode(
        {"_nkw": " ".join(q), "_sacat": "261328", "LH_Sold": "1", "LH_Complete": "1", "_sop": "13"})


def condition_text(card):
    if card.get("graded"):
        cert = " (cert %s)" % card["cert"] if card.get("cert") else ""
        return "%s %s%s" % (card.get("grader", ""), card.get("grade", ""), cert)
    return "Ungraded \u2013 " + card["condition"]


def policies_html(st, settings_dir):
    own = os.path.join(settings_dir, "store-policies.html")
    if os.path.exists(own):
        with open(own, encoding="utf-8-sig") as f:
            return f.read().strip()
    sh, rt = st["shipping"], st["returns"]
    lines = []

    def cost(v):
        return "Free" if float(v) == 0 else "$%.2f" % float(v)
    if sh["envelope"]["enabled"]:
        lines.append("Ungraded cards up to $%.2f: %s shipping by eBay Standard Envelope." % (sh["envelope"]["maxPrice"], cost(sh["envelope"]["buyerPays"]).lower() if float(sh["envelope"]["buyerPays"]) == 0 else cost(sh["envelope"]["buyerPays"])))
        lines.append("Everything else: %s USPS Ground Advantage." % cost(sh["mailer"]["buyerPays"]))
    else:
        lines.append("%s USPS Ground Advantage." % cost(sh["mailer"]["buyerPays"]))
    days = int(sh["handlingDays"])
    lines.append("Ships within %d business day%s." % (days, "" if days == 1 else "s"))
    if sh.get("combinedRuleName"):
        lines.append("Buying more than one card? Check out together for combined shipping.")
    ret = ("Returns accepted within %d days. %s pays return shipping." % (rt["days"], "Buyer" if rt["paidBy"] == "BUYER" else "Seller")
           if rt["accepted"] else "We do not accept returns. Please look closely at the photos and ask any questions before you buy.")
    c = st["store"]["accentColor"]
    h2 = '<h2 style="margin:16px 0 6px;font-size:18px;color:%s;">%%s</h2>' % e(c)
    p = '<p style="margin:0 0 6px;font-size:16px;line-height:1.6;">%s</p>'
    return ('<div style="max-width:800px;margin:0 auto;font-family:Arial,Helvetica,sans-serif;color:#1F2124;background:#FFFFFF;border:1px solid #D5D8DC;border-radius:10px;padding:18px 20px;">'
            + h2 % "Shipping" + "".join(p % e(x) for x in lines) + h2 % "Returns" + p % e(ret)
            + p % ("<strong>%s</strong> &bull; %s" % (e(st["store"]["name"]), e(st["store"]["tagline"]))) + "</div>")


def description(card, st, policies):
    rows = [("Player", card.get("player")), ("Team", card.get("team")), ("Season", card.get("season") or card.get("year")),
            ("Set", card.get("set")), ("Card #", card.get("cardNumber")), ("Subset / Insert", card.get("subset")),
            ("Parallel", card.get("parallel")), ("Serial #", card.get("serial")),
            ("Features", ", ".join(card.get("features") or [])), ("Condition", condition_text(card))]
    trs = "".join('<tr><td style="padding:6px 10px;background:#F3F5F7;font-weight:bold;width:35%%;border-bottom:1px solid #D5D8DC;">%s</td>'
                  '<td style="padding:6px 10px;border-bottom:1px solid #D5D8DC;">%s</td></tr>' % (e(k), e(v)) for k, v in rows if v)
    c = e(st["store"]["accentColor"])
    h2 = '<h2 style="margin:0 0 8px;font-size:18px;color:%s;">%%s</h2>' % c
    p = '<p style="margin:0 0 16px;font-size:16px;line-height:1.6;">%s</p>'
    return ('<div vocab="https://schema.org/" typeof="Product" style="max-width:800px;margin:0 auto 20px;font-family:Arial,Helvetica,sans-serif;color:#1F2124;background:#FFFFFF;border:1px solid #D5D8DC;border-radius:10px;overflow:hidden;">'
            '<div style="background:%s;padding:16px 20px;"><h1 style="margin:0;font-size:22px;color:#FFFFFF;line-height:1.3;">%s</h1></div><div style="padding:20px;">' % (c, e(card["title"]))
            + p % ('<span property="description">%s</span>' % e(card["summary"]))
            + h2 % "Card details" + '<table style="width:100%%;border-collapse:collapse;font-size:15px;margin:0 0 16px;">%s</table>' % trs
            + (h2 % "About this card" + p % e(card["about"]) if card.get("about") else "")
            + h2 % "Condition" + p % e(card.get("conditionNote") or "Please see the photos for condition.")
            + "</div></div>\n" + policies)


def checks(card, desc, photo_dir):
    title, first = card.get("title") or "", (card.get("title") or "")[:60].lower()
    para = (card.get("parallel") or "").lower()
    summary = card.get("summary") or ""
    body = desc.lower()
    out = [("Title is 80 characters or fewer", 0 < len(title) <= 80, "%d characters" % len(title)),
           ("Year and player show in the first 60 characters", str(card.get("year", "")).lower() in first and (card.get("player") or "?").split()[-1].lower() in first, title[:60]),
           ("Parallel shows in the first 60 characters", para in ("", "base") or para in first, card.get("parallel") or "Base"),
           ("Summary is 200 to 800 characters", 200 <= len(summary) <= 800, "%d characters" % len(summary)),
           ("Description has no blocked code", not BANNED.search(desc), ""),
           ("No keyword lists", not re.search(r"\b(keywords?|tags)\s*:", desc, re.I), ""),
           ("Player, set and card number match in the description", all(str(card.get(k) or "").lower() in html.unescape(body) for k in ("player", "set", "cardNumber")), ""),
           ("At least 10 item specifics", len([v for v in (card.get("specifics") or {}).values() if v]) >= 10, "%d filled" % len([v for v in (card.get("specifics") or {}).values() if v])),
           ("Photos found", bool(card.get("photos")) and all(os.path.exists(os.path.join(photo_dir, p)) for p in card["photos"]), ", ".join(card.get("photos") or []))]
    if not card.get("graded"):
        out.append(("Condition is one eBay accepts", card.get("condition") in CONDITIONS, str(card.get("condition"))))
    return out


def copy_photos(cards, photo_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for c in cards:
        for p in c.get("photos") or []:
            src = os.path.join(photo_dir, p)
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(out_dir, os.path.basename(p)))


def cmd_sheet(cards_path, settings_path, photo_dir, out_dir):
    data, st = read(cards_path), merged_settings(settings_path)
    if st["comps"]["source"] not in ("ebay", "sportscardspro"):
        sys.exit('STOPPED: comps.source in settings must be "ebay" or "sportscardspro". Ask the seller which they want (references/comps.md).')
    pol = policies_html(st, os.path.dirname(os.path.abspath(settings_path)))
    report, sections, page_cards = [], [], []
    for card in data["cards"]:
        desc = description(card, st, pol)
        ck = checks(card, desc, photo_dir)
        comps = comp_prices(card)
        page_cards.append({"id": card["id"], "title": card["title"], "player": card["player"], "sport": card.get("sport", "Other"),
                           "cardNumber": card.get("cardNumber", ""), "condition": card.get("condition", ""), "graded": bool(card.get("graded")),
                           "comps": comps, "price": opening_price(card, st), "notes": card.get("notes") or []})
        sections.append(section(card, desc, ck, sold_link(card), st["comps"]["source"]))
        report.append({"card": card["id"], "title": card["title"], "failed": [c[0] for c in ck if not c[1]]})
    look = [(c["title"], n) for c in data["cards"] for n in (c.get("verify") or []) + (c.get("photoFlags") or [])]
    batch = {"batchId": data["batchId"], "batchDate": data["batchDate"], "pricing": st["pricing"], "shipping": st["shipping"],
             "fees": st["fees"], "tracker": st["tracker"], "cards": page_cards}
    with open(os.path.join(ASSETS, "sheet.html"), encoding="utf-8") as f:
        page = f.read()
    with open(os.path.join(ASSETS, "review.js"), encoding="utf-8") as f:
        js = f.read().replace("</script", "<\\/script")
    check_list = ("<h2>Look at these first</h2><ul>%s</ul>" % "".join("<li><strong>%s</strong>: %s</li>" % (e(t), e(n)) for t, n in look)) if look else ""
    for k, v in (("{{STORE}}", e(st["store"]["name"])), ("{{DATE}}", e(data["batchDate"])), ("{{COUNT}}", str(len(page_cards))),
                 ("{{CHECKLIST}}", check_list), ("{{SECTIONS}}", "\n".join(sections)),
                 ("{{BATCH}}", json.dumps(batch).replace("<", "\\u003c")), ("{{SCRIPT}}", js)):
        page = page.replace(k, v)
    copy_photos(data["cards"], photo_dir, out_dir)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)
    print(json.dumps({"sheet": os.path.join(out_dir, "index.html"), "cards": report,
                      "needPrice": [c["id"] for c in page_cards if c["price"] is None]}, indent=1))


def section(card, desc, ck, link, source):
    label = "Sold prices found, please check" if source == "sportscardspro" and card.get("comps") else "Sold prices you see"
    pics = "".join('<img src="%s" alt="%s of %s">' % (e(urllib.parse.quote(os.path.basename(p))), "Front" if i == 0 else "Back" if i == 1 else "Extra photo", e(card["title"]))
                   for i, p in enumerate(card.get("photos") or []))
    notes = "".join('<p class="warn">Check by eye: %s</p>' % e(n) for n in (card.get("verify") or []) + (card.get("photoFlags") or []))
    comps = "".join('<tr><td>%s</td><td>$%.2f</td><td>%s</td></tr>' % (e(c.get("date") or ""), float(c["price"]), ('<a href="%s" target="_blank" rel="noopener">%s</a>' % (e(c["url"]), e(c.get("source") or "Link"))) if str(c.get("url") or "").startswith("http") else e(c.get("source") or "")) for c in card.get("comps") or [])
    opts = "".join("<option>%s</option>" % c for c in CONDITIONS)
    specs = "".join("<tr><th>%s</th><td>%s</td></tr>" % (e(k), e(", ".join(v) if isinstance(v, list) else v)) for k, v in (card.get("specifics") or {}).items() if v)
    cks = "".join('<li class="%s">%s%s</li>' % ("ok" if ok else "bad", e(n), (" (%s)" % e(d)) if d and not ok else "") for n, ok, d in ck)
    return f"""<section class="card" data-card="{e(card['id'])}">
<div class="pics">{pics}</div>
<div class="body">
<h2>{e(card['title'])}</h2>
<p class="muted">Card ID confidence: {e(card.get('idConfidence') or 'not stated')}</p>{notes}
<div class="grid">
<label class="wide">{label} <a href="{e(link)}" target="_blank" rel="noopener">Open eBay sold listings</a>
<input data-field="comps" inputmode="decimal" placeholder="4.25, 3.99, 5.00"></label>
<p class="wide muted" data-out="median"></p>
<label>Your price <input data-field="price" inputmode="decimal"></label>
<label>Condition <select data-field="condition">{opts}</select></label>
<label>What you paid <input data-field="purchase" inputmode="decimal"></label>
<label>Where from <select data-field="source"><option value=""></option><option>Pack rip</option><option>eBay</option><option>Facebook Marketplace</option><option>Card show</option><option>Trade</option><option>Other</option></select></label>
</div>
<p>Shipping: <strong data-out="ship"></strong><br>Best Offer: <strong data-out="bo"></strong><br>You keep about: <strong data-out="net"></strong> <span class="muted">after fees and shipping, before what you paid</span></p>
<p class="warn" data-out="problems"></p>
<label class="review">Decision <select data-field="review"><option value="pending">Not reviewed</option><option value="approved">Approve</option><option value="skip">Skip</option></select></label>
{'<details open><summary>Sales behind this price</summary><table>' + comps + '</table></details>' if comps else ''}
<details><summary>Title and description to copy (for listing by hand)</summary>
<label>Title <textarea readonly rows="2" data-copy="title">{e(card['title'])}</textarea></label><button type="button" data-copybtn="title">Copy title</button>
<label>Description code <textarea readonly rows="5" data-copy="desc">{e(desc)}</textarea></label><button type="button" data-copybtn="desc">Copy description</button>
<div class="preview" data-out="desc-preview"></div></details>
<details><summary>Item specifics</summary><table>{specs}</table></details>
<details><summary>Checks</summary><ul class="checks">{cks}</ul></details>
</div></section>"""


def cmd_finalize(cards_path, settings_path, photo_dir, out_dir, review_path):
    data, st, review = read(cards_path), merged_settings(settings_path), read(review_path)
    rows = {r["id"]: r for r in (review["cards"] if isinstance(review, dict) else review)}
    pol = policies_html(st, os.path.dirname(os.path.abspath(settings_path)))
    pr, out, problems = st["pricing"], [], []
    for card in data["cards"]:
        r = rows.get(card["id"])
        if not r:
            continue
        card = dict(card)
        price = round(float(r["price"]), 2)
        if price < pr["floor"]:
            problems.append("%s: $%.2f is under your $%.2f floor" % (card["id"], price, pr["floor"]))
        if not card.get("graded"):
            card["condition"] = r.get("condition") or card["condition"]
            if card["condition"] not in CONDITIONS:
                problems.append("%s: condition %r is not one eBay accepts" % (card["id"], card["condition"]))
        desc = description(card, st, pol)
        problems += ["%s: %s" % (card["id"], c[0]) for c in checks(card, desc, photo_dir) if not c[1] and c[0] in (
            "Title is 80 characters or fewer", "Description has no blocked code", "Photos found")]
        item = {"id": card["id"], "sku": "%s-%s" % (data["batchId"], card["id"]), "title": card["title"], "price": price,
                "graded": bool(card.get("graded")), "descriptionHtml": desc, "photos": [os.path.basename(p) for p in card["photos"]],
                "specifics": card.get("specifics") or {}, "bestOffer": {"enabled": False}}
        if card.get("graded"):
            item.update({k: card.get(k) for k in ("grader", "grade", "cert")})
        else:
            item["cardCondition"] = card["condition"]
        if price >= pr["bestOfferFrom"] and price > pr["floor"]:
            item["bestOffer"] = {"enabled": True, "autoAccept": round(price * pr["autoAcceptPct"], 2),
                                 "minimum": max(pr["floor"], round(price * pr["autoDeclinePct"], 2))}
        out.append(item)
    unknown = sorted(set(rows) - {c["id"] for c in data["cards"]})
    if unknown:
        problems.append("review has cards that are not in this batch: " + ", ".join(unknown))
    if problems or not out:
        print("STOPPED, nothing written:\n- " + "\n- ".join(problems or ["no approved cards"]))
        return 1
    copy_photos([c for c in data["cards"] if c["id"] in rows], photo_dir, out_dir)
    with open(os.path.join(out_dir, "batch.json"), "w", encoding="utf-8") as f:
        json.dump({"batchId": data["batchId"], "batchDate": data["batchDate"], "cards": out}, f, indent=1, ensure_ascii=False)
    print("Wrote %s with %d card%s, total $%.2f" % (os.path.join(out_dir, "batch.json"), len(out), "" if len(out) == 1 else "s", sum(c["price"] for c in out)))
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 5 and a[0] == "sheet":
        cmd_sheet(*a[1:])
    elif len(a) == 6 and a[0] == "finalize":
        sys.exit(cmd_finalize(*a[1:]))
    else:
        sys.exit(__doc__)
