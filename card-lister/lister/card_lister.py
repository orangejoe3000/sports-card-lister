#!/usr/bin/env python3
"""Card Lister: posts reviewed sports card batches through eBay's official API, using your own eBay developer keys.

Runs on your computer. Python 3.8+, no extra packages. Nothing is listed until you type LIST
(or pass --confirm).

First time
  setup                       walks you through keys, sign-in, shipping rule and business policies

Every batch
  post BATCH                  dry-runs every card, shows you the results, and lists them when you type LIST

Separate steps, if you want them
  setup-check                 what's set up and what's missing (never prints your keys)
  keys                        type in your eBay app keys (saved only on this computer)
  login                       sign in to eBay and save the sign-in
  whoami                      confirm which eBay account you're signed in to
  policies                    create (or find) the business policies your settings describe
  verify BATCH                dry run only
  list BATCH --confirm        list every card that passed the dry run; stops if eBay charges a listing fee
                              (add --allow-fees only if you accept paying it)
  status BATCH                what's checked and listed in a batch
  retry BATCH CARD            unlock a card after a dropped connection, once you've checked it isn't live

BATCH is a folder name inside batches/, such as 2026-12-26-a.
Your keys and sign-in stay in the private folder. Never share that folder or paste it into a chat.
"""
import getpass
import hashlib
import base64
import datetime as dt
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

HERE = os.path.dirname(os.path.abspath(__file__))
PRIVATE = os.path.join(HERE, "private")
KEYS_FILE = os.path.join(PRIVATE, "ebay-keys.txt")
TOKEN_FILE = os.path.join(PRIVATE, "token.json")
PASTE_FILE = os.path.join(HERE, "paste-address-here.txt")
SETTINGS_FILE = os.path.join(HERE, "settings.json")
STATE_FILE = os.path.join(PRIVATE, "state.json")   # IDs this script looked up on eBay

API = "https://api.ebay.com"
TRADING = API + "/ws/api.dll"
AUTH = "https://auth.ebay.com/oauth2/authorize"
COMPAT = "1371"
NS = "urn:ebay:apis:eBLBaseComponents"
SCOPES = " ".join([
    "https://api.ebay.com/oauth/api_scope",
    "https://api.ebay.com/oauth/api_scope/sell.inventory",
    "https://api.ebay.com/oauth/api_scope/sell.account",
])

ENVELOPE = {"service": "US_eBayStandardEnvelope", "package": "Letter", "weightOz": 1, "length": 9, "width": 4, "depth": 1}
MAILER = {"service": "USPSParcel", "package": "PackageThickEnvelope", "weightOz": 3, "length": 7, "width": 5, "depth": 1}

CARD_CONDITION = {"near mint or better": "400010", "excellent": "400011", "very good": "400012", "poor": "400013"}
GRADERS = {"PSA": "275010", "BCCG": "275011", "BVG": "275012", "BGS": "275013", "CSG": "275014", "CGC": "275015",
           "SGC": "275016", "KSA": "275017", "GMA": "275018", "HGA": "275019", "ISA": "2750110", "GSG": "2750112",
           "PGS": "2750113", "MNT": "2750114", "TAG": "2750115", "RARE": "2750116", "RCG": "2750117",
           "CGA": "2750120", "OTHER": "2750123"}
GRADES = {"10": "275020", "9.5": "275021", "9": "275022", "8.5": "275023", "8": "275024", "7.5": "275025",
          "7": "275026", "6.5": "275027", "6": "275028", "5.5": "275029", "5": "2750210", "4.5": "2750211",
          "4": "2750212", "3.5": "2750213", "3": "2750214", "2.5": "2750215", "2": "2750216", "1.5": "2750217",
          "1": "2750218", "AUTHENTIC": "2750219"}


class Fail(Exception):
    pass


# ---------------------------------------------------------------- files

def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def settings():
    s = load_json(SETTINGS_FILE)
    if not s:
        raise Fail("settings.json is missing. Copy settings.example.json to settings.json and fill it in, or ask Claude to set up the card lister.")
    try:
        ship, ret, price = s["shipping"], s["returns"], s["pricing"]
        out = {"location": s["itemLocation"].strip(), "postalCode": str(s["postalCode"]).strip(),
               "dispatchDays": int(ship["handlingDays"]), "floor": float(price["floor"]),
               "envelopeOn": bool(ship["envelope"]["enabled"]), "envelopeMax": min(float(ship["envelope"]["maxPrice"]), 20.0),
               "envelope": dict(ENVELOPE, cost=float(ship["envelope"]["buyerPays"])),
               "mailer": dict(MAILER, cost=float(ship["mailer"]["buyerPays"])),
               "combinedRuleName": (ship.get("combinedRuleName") or "").strip(),
               "returnsAccepted": bool(ret["accepted"]), "returnDays": int(ret["days"]), "returnPaidBy": ret["paidBy"]}
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise Fail("settings.json has a missing or wrong value (%s). Compare it with settings.example.json." % err)
    if not out["location"] or not out["postalCode"]:
        raise Fail("settings.json needs your itemLocation (City, ST) and postalCode.")
    if out["returnPaidBy"] not in ("BUYER", "SELLER"):
        raise Fail("returns.paidBy in settings.json must be BUYER or SELLER.")
    return out


def config():
    cfg = settings()
    cfg.update({"discountProfileId": None, "ebayUserId": None, "policies": {}})
    cfg.update(load_json(STATE_FILE, {}) or {})
    return cfg


def save_state(**changes):
    os.makedirs(PRIVATE, exist_ok=True)
    state = load_json(STATE_FILE, {}) or {}
    state.update(changes)
    save_json(STATE_FILE, state)


def keys():
    if not os.path.exists(KEYS_FILE):
        raise Fail("No eBay keys saved yet. Run: python card_lister.py setup")
    out = {}
    with open(KEYS_FILE, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip().upper()] = v.strip()
    missing = [k for k in ("APP_ID", "CERT_ID", "RUNAME") if not out.get(k) ]
    if missing:
        raise Fail("Your saved eBay keys are missing: " + ", ".join(missing) + ". Run: python card_lister.py keys")
    return out


# ---------------------------------------------------------------- http + oauth

def http(method, url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Fail("Couldn't reach eBay (%s). Check your internet connection and run it again." % getattr(e, "reason", e))


def token_request(form):
    k = keys()
    basic = base64.b64encode((k["APP_ID"] + ":" + k["CERT_ID"]).encode()).decode()
    status, body = http("POST", API + "/identity/v1/oauth2/token",
                        urllib.parse.urlencode(form).encode(),
                        {"Content-Type": "application/x-www-form-urlencoded", "Authorization": "Basic " + basic})
    try:
        data = json.loads(body)
    except ValueError:
        data = {}
    if status != 200 or "access_token" not in data:
        raise Fail("eBay refused the sign-in request (%s: %s)" % (status, data.get("error_description") or data.get("error") or "no detail"))
    return data


def access_token():
    tok = load_json(TOKEN_FILE)
    if not tok or not tok.get("refresh_token"):
        raise Fail("Not signed in to eBay yet. Run: python card_lister.py login")
    if tok.get("access_token") and tok.get("access_expires", 0) > time.time() + 120:
        return tok["access_token"]
    data = token_request({"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "scope": SCOPES})
    tok["access_token"] = data["access_token"]
    tok["access_expires"] = time.time() + int(data.get("expires_in", 7200))
    save_json(TOKEN_FILE, tok)
    return tok["access_token"]


# ---------------------------------------------------------------- account api (business policies)

ACCOUNT = API + "/sell/account/v1"


def policy_names(cfg):
    """Names carry the terms, so changing your settings makes a new policy instead of silently reusing an old one."""
    def cost(v):
        return "Free" if v == 0 else "$%.2f" % v
    tail = " %dd" % cfg["dispatchDays"] + (" combined" if cfg.get("discountProfileId") else "")
    return {"envelope": "Card Lister %s Std Envelope%s" % (cost(cfg["envelope"]["cost"]), tail),
            "mailer": "Card Lister %s Ground Adv%s" % (cost(cfg["mailer"]["cost"]), tail),
            "return": "Card Lister %d day returns (%s pays)" % (cfg["returnDays"], cfg["returnPaidBy"].lower()) if cfg["returnsAccepted"] else "Card Lister no returns",
            "payment": "Card Lister payment"}


def terms_key(cfg):
    """Changes whenever a setting that lives in a business policy changes."""
    return hashlib.sha256(json.dumps(policy_names(cfg), sort_keys=True).encode()).hexdigest()[:12]


def rest(method, url, payload=None):
    headers = {"Authorization": "Bearer " + access_token(), "Accept": "application/json",
               "Content-Type": "application/json", "Content-Language": "en-US"}
    data = json.dumps(payload).encode() if payload is not None else None
    status, raw = http(method, url, data, headers)
    try:
        return status, (json.loads(raw) if raw else {})
    except ValueError:
        return status, {"raw": raw[:300].decode("utf-8", "replace")}


def policy_payloads(cfg):
    names = policy_names(cfg)
    base = {"marketplaceId": "EBAY_US", "categoryTypes": [{"name": "ALL_EXCLUDING_MOTORS_VEHICLES"}]}
    disc = cfg.get("discountProfileId")

    def ship(name, service, cost, free):
        svc = {"sortOrder": 1, "shippingCarrierCode": "USPS", "shippingServiceCode": service,
               "freeShipping": free, "shippingCost": {"value": "%.2f" % cost, "currency": "USD"}}
        if not free:
            svc["additionalShippingCost"] = {"value": "0.00", "currency": "USD"}
        opt = {"optionType": "DOMESTIC", "costType": "FLAT_RATE", "shippingServices": [svc]}
        if disc:
            opt["shippingDiscountProfileId"] = str(disc)
        return dict(base, name=name, handlingTime={"value": int(cfg["dispatchDays"]), "unit": "DAY"},
                    shippingOptions=[opt])
    returns = {"returnsAccepted": False}
    if cfg["returnsAccepted"]:
        returns = {"returnsAccepted": True, "returnPeriod": {"value": cfg["returnDays"], "unit": "DAY"},
                   "refundMethod": "MONEY_BACK", "returnShippingCostPayer": cfg["returnPaidBy"]}
    out = {
        "mailer": ("fulfillment_policy", ship(names["mailer"], cfg["mailer"]["service"], cfg["mailer"]["cost"], cfg["mailer"]["cost"] == 0)),
        "return": ("return_policy", dict(base, name=names["return"], **returns)),
        "payment": ("payment_policy", dict(base, name=names["payment"], immediatePay=False)),
    }
    if cfg["envelopeOn"]:
        out["envelope"] = ("fulfillment_policy", ship(names["envelope"], cfg["envelope"]["service"], cfg["envelope"]["cost"], cfg["envelope"]["cost"] == 0))
    return out


def ensure_opted_in():
    st, res = rest("GET", ACCOUNT + "/program/get_opted_in_programs")
    if st == 200 and any(p.get("programType") == "SELLING_POLICY_MANAGEMENT" for p in res.get("programs", [])):
        return
    if input("Your eBay account needs business policies turned on. Turn them on now? (y/n) ").strip().lower() != "y":
        raise Fail("Business policies are needed for shipping and returns. Run policies again when you're ready.")
    st, res = rest("POST", ACCOUNT + "/program/opt_in", {"programType": "SELLING_POLICY_MANAGEMENT"})
    if st not in (200, 201, 204):
        raise Fail("eBay didn't turn on business policies (HTTP %s). Turn them on in your eBay account settings, then run policies again." % st)
    print("Business policies requested. eBay can take up to a day; if the next step fails, try it again tomorrow.")


def cmd_policies(_args):
    ensure_opted_in()
    cfg = config()
    pol, failed = {}, False
    for key, (kind, payload) in policy_payloads(cfg).items():
        idkey = {"fulfillment_policy": "fulfillmentPolicyId", "return_policy": "returnPolicyId",
                 "payment_policy": "paymentPolicyId"}[kind]
        st, listing = rest("GET", "%s/%s?marketplace_id=EBAY_US" % (ACCOUNT, kind))
        existing = [p for p in listing.get(kind.split("_")[0] + "Policies", []) if p.get("name") == payload["name"]]
        if existing:
            pol[key] = existing[0][idkey]
            print("exists :", payload["name"], "->", pol[key]); continue
        st, res = rest("POST", "%s/%s" % (ACCOUNT, kind), payload)
        if st in (200, 201) and res.get(idkey):
            pol[key] = res[idkey]
            print("created:", payload["name"], "->", pol[key])
        else:
            msgs = "; ".join("%s %s" % (e.get("errorId"), e.get("longMessage") or e.get("message")) for e in res.get("errors", [])) or str(res)[:300]
            failed = True
            print("FAILED :", payload["name"], "(HTTP %s)" % st, msgs)
    save_state(policies=pol, policyTerms=None if failed else terms_key(cfg))
    if failed:
        raise Fail("Some business policies weren't created. Nothing can be listed until they are.")


# ---------------------------------------------------------------- trading api

def trading(call, inner_xml, extra_headers=None, body=None, content_type="text/xml"):
    headers = {"X-EBAY-API-IAF-TOKEN": access_token(), "X-EBAY-API-CALL-NAME": call, "X-EBAY-API-SITEID": "0",
               "X-EBAY-API-COMPATIBILITY-LEVEL": COMPAT, "Content-Type": content_type}
    headers.update(extra_headers or {})
    if body is None:
        body = ('<?xml version="1.0" encoding="utf-8"?><%sRequest xmlns="%s">%s</%sRequest>'
                % (call, NS, inner_xml, call)).encode("utf-8")
    status, raw = http("POST", TRADING, body, headers, timeout=120)
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise Fail("%s: eBay sent an unreadable reply (HTTP %s)" % (call, status))
    return root


def _q(path):
    return "/".join("{%s}%s" % (NS, p) for p in path.split("/"))


def t(el, path):
    found = el.find(".//" + _q(path))
    return found.text if found is not None else None


def findall(el, path):
    return el.findall(".//" + _q(path))


def errors_of(root):
    out = []
    for e in findall(root, "Errors"):
        out.append({"severity": t(e, "SeverityCode"), "code": t(e, "ErrorCode"),
                    "message": t(e, "LongMessage") or t(e, "ShortMessage")})
    return out


def ack(root):
    return t(root, "Ack") or "Failure"


def fees_of(root):
    total, listed = 0.0, []
    for f in findall(root, "Fees/Fee"):
        name, amt = t(f, "Name"), float(t(f, "Fee") or 0)
        if amt:
            listed.append({"name": name, "amount": amt})
            if name != "ListingFee":
                total += amt
    listing_fee = next((f["amount"] for f in listed if f["name"] == "ListingFee"), None)
    return {"fees": listed, "upfront": round(listing_fee if listing_fee is not None else total, 2)}


# ---------------------------------------------------------------- listing xml

def x(v):
    return escape(str(v), {'"': "&quot;"})


def money(v):
    return "%.2f" % float(v)


def shipping_for(card, cfg):
    if cfg["envelopeOn"] and not card.get("graded") and float(card["price"]) <= cfg["envelopeMax"]:
        return "envelope", cfg["envelope"]
    return "mailer", cfg["mailer"]


def check_card(card, cfg):
    problems = []
    price = float(card.get("price") or 0)
    if price < cfg["floor"]:
        problems.append("price $%s is under your $%.2f floor" % (money(price), cfg["floor"]))
    title = card.get("title") or ""
    if not title or len(title) > 80:
        problems.append("title must be 1-80 characters (has %d)" % len(title))
    if not card.get("photos"):
        problems.append("no photos")
    if card.get("graded"):
        if (card.get("grader") or "").upper() not in GRADERS:
            problems.append("unknown grader %r" % card.get("grader"))
        if str(card.get("grade") or "").upper() not in GRADES:
            problems.append("unknown grade %r" % card.get("grade"))
    elif (card.get("cardCondition") or "").lower() not in CARD_CONDITION:
        problems.append("card condition must be Near Mint or Better, Excellent, Very Good or Poor")
    return problems


def ready_policies(cfg):
    pol = cfg.get("policies") or {}
    need = ["mailer", "return", "payment"] + (["envelope"] if cfg["envelopeOn"] else [])
    if not all(pol.get(k) for k in need) or cfg.get("policyTerms") != terms_key(cfg):
        raise Fail("Your shipping or return settings changed, or the business policies aren't set up. Run: python card_lister.py policies")
    return pol


def fingerprint(card, cfg):
    """What was dry-run must be exactly what gets listed: text, price, photos and policies."""
    return hashlib.sha256(json.dumps([card, cfg["policies"], cfg["location"], cfg["postalCode"]], sort_keys=True).encode()).hexdigest()


def item_xml(card, picture_urls, cfg):
    tier, ship = shipping_for(card, cfg)
    price = float(card["price"])
    parts = ["<Item>",
             "<Title>%s</Title>" % x(card["title"]),
             "<Description>%s</Description>" % x(card.get("descriptionHtml") or card["title"]),
             "<PrimaryCategory><CategoryID>%s</CategoryID></PrimaryCategory>" % x(card.get("categoryId", "261328")),
             '<StartPrice currencyID="USD">%s</StartPrice>' % money(price),
             "<Quantity>1</Quantity><ListingType>FixedPriceItem</ListingType><ListingDuration>GTC</ListingDuration>",
             "<Country>US</Country><Currency>USD</Currency>",
             "<Location>%s</Location><PostalCode>%s</PostalCode>" % (x(cfg["location"]), x(cfg["postalCode"]))]
    pol = ready_policies(cfg)
    if card.get("sku"):
        parts.append("<SKU>%s</SKU>" % x(card["sku"]))
    # condition
    if card.get("graded"):
        parts.append("<ConditionID>2750</ConditionID><ConditionDescriptors>")
        parts.append("<ConditionDescriptor><Name>27501</Name><Value>%s</Value></ConditionDescriptor>" % GRADERS[card["grader"].upper()])
        parts.append("<ConditionDescriptor><Name>27502</Name><Value>%s</Value></ConditionDescriptor>" % GRADES[str(card["grade"]).upper()])
        if card.get("cert"):
            parts.append("<ConditionDescriptor><Name>27503</Name><AdditionalInfo>%s</AdditionalInfo></ConditionDescriptor>" % x(card["cert"]))
        parts.append("</ConditionDescriptors>")
    else:
        parts.append("<ConditionID>4000</ConditionID><ConditionDescriptors><ConditionDescriptor><Name>40001</Name>"
                     "<Value>%s</Value></ConditionDescriptor></ConditionDescriptors>" % CARD_CONDITION[card["cardCondition"].lower()])
    if card.get("conditionNote"):
        parts.append("<ConditionDescription>%s</ConditionDescription>" % x(card["conditionNote"]))
    # photos
    parts.append("<PictureDetails>%s</PictureDetails>" % "".join("<PictureURL>%s</PictureURL>" % x(u) for u in picture_urls))
    # item specifics
    specs = card.get("specifics") or {}
    if specs:
        parts.append("<ItemSpecifics>")
        for name, vals in specs.items():
            vals = vals if isinstance(vals, list) else [vals]
            vals = [v for v in vals if str(v).strip()]
            if vals:
                parts.append("<NameValueList><Name>%s</Name>%s</NameValueList>"
                             % (x(name), "".join("<Value>%s</Value>" % x(v) for v in vals)))
        parts.append("</ItemSpecifics>")
    # best offer
    bo = card.get("bestOffer") or {}
    if bo.get("enabled") and price > cfg["floor"]:
        parts.append("<BestOfferDetails><BestOfferEnabled>true</BestOfferEnabled></BestOfferDetails>")
        ld = []
        if bo.get("autoAccept"):
            ld.append('<BestOfferAutoAcceptPrice currencyID="USD">%s</BestOfferAutoAcceptPrice>' % money(bo["autoAccept"]))
        if bo.get("minimum"):
            ld.append('<MinimumBestOfferPrice currencyID="USD">%s</MinimumBestOfferPrice>' % money(max(float(bo["minimum"]), cfg["floor"])))
        if ld:
            parts.append("<ListingDetails>%s</ListingDetails>" % "".join(ld))
    parts.append("<SellerProfiles><SellerShippingProfile><ShippingProfileID>%s</ShippingProfileID></SellerShippingProfile>"
                 "<SellerReturnProfile><ReturnProfileID>%s</ReturnProfileID></SellerReturnProfile>"
                 "<SellerPaymentProfile><PaymentProfileID>%s</PaymentProfileID></SellerPaymentProfile></SellerProfiles>"
                 % (x(pol[tier]), x(pol["return"]), x(pol["payment"])))
    oz = float(ship["weightOz"])
    parts.append("<ShippingPackageDetails><MeasurementUnit>English</MeasurementUnit>"
                 "<PackageDepth>%s</PackageDepth><PackageLength>%s</PackageLength><PackageWidth>%s</PackageWidth>"
                 "<ShippingPackage>%s</ShippingPackage><WeightMajor>%d</WeightMajor><WeightMinor>%d</WeightMinor>"
                 "</ShippingPackageDetails>" % (ship["depth"], ship["length"], ship["width"], x(ship["package"]),
                                                int(oz // 16), int(round(oz % 16))))
    parts.append("</Item>")
    return "".join(parts), tier


# ---------------------------------------------------------------- photos

MEDIA = "https://apim.ebay.com/commerce/media/v1_beta"


def upload_picture(path):
    """Upload one photo to eBay Picture Services through the Media API; returns its EPS URL."""
    boundary = "cards_" + uuid.uuid4().hex
    name = os.path.basename(path)
    with open(path, "rb") as f:
        img = f.read()
    ctype = mimetypes.guess_type(name)[0] or "image/jpeg"
    body = b"".join([
        ("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
         % (boundary, name, ctype)).encode(), img, ("\r\n--%s--\r\n" % boundary).encode()])
    req = urllib.request.Request(MEDIA + "/image/create_image_from_file", data=body, method="POST", headers={
        "Authorization": "Bearer " + access_token(), "Content-Type": "multipart/form-data; boundary=" + boundary,
        "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            status, raw, location = r.status, r.read(), r.headers.get("Location")
    except urllib.error.HTTPError as e:
        status, raw, location = e.code, e.read(), None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Fail("photo upload couldn't reach eBay (%s)" % getattr(e, "reason", e))
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    if status not in (200, 201):
        msgs = "; ".join(err.get("message", "") for err in data.get("errors", [])) or raw[:200].decode("utf-8", "replace")
        raise Fail("photo upload failed for %s (HTTP %s): %s" % (name, status, msgs))
    url = data.get("imageUrl")
    if not url and location:
        st, raw2 = http("GET", location, None, {"Authorization": "Bearer " + access_token(), "Accept": "application/json"})
        try:
            url = json.loads(raw2).get("imageUrl")
        except ValueError:
            url = None
    if not url:
        raise Fail("photo upload for %s returned no image URL" % name)
    return url


# ---------------------------------------------------------------- batch helpers

def batch_paths(batch_dir):
    inside = os.path.join(HERE, "batches", batch_dir)
    batch_dir = inside if os.path.isdir(inside) else os.path.abspath(batch_dir)
    bfile = os.path.join(batch_dir, "batch.json")
    if not os.path.exists(bfile):
        raise Fail("no batch.json in %s" % batch_dir)
    return batch_dir, bfile, os.path.join(batch_dir, "results.json")


def card_photos(card, batch_dir, results, slot):
    paths = [os.path.join(batch_dir, os.path.basename(p)) for p in card["photos"]]
    for p in paths:
        if not os.path.exists(p):
            raise Fail("photo not found: %s" % os.path.basename(p))
    mark = photo_mark(paths)
    if slot.get("photoMark") == mark and len(slot.get("pictureUrls") or []) == len(paths):
        return slot["pictureUrls"]
    slot["pictureUrls"] = [upload_picture(p) for p in paths]
    slot["photoMark"] = mark
    return slot["pictureUrls"]


def photo_mark(paths):
    h = hashlib.sha256()
    for p in paths:
        with open(p, "rb") as f:
            h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()


# ---------------------------------------------------------------- commands

def cmd_setup_check(_args):
    def attempt(fn):
        try:
            return fn()
        except Fail as err:
            return str(err)
    print("%-22s %s" % ("Settings", attempt(lambda: settings() and "ok")))
    print("%-22s %s" % ("eBay keys", attempt(lambda: keys() and "ok")))
    tok = load_json(TOKEN_FILE) or {}
    good = tok.get("refresh_token") and tok.get("refresh_expires", 0) > time.time()
    print("%-22s %s" % ("eBay sign-in", "good until " + dt.datetime.fromtimestamp(tok["refresh_expires"]).strftime("%b %d, %Y") if good else "needed. Run: python card_lister.py login"))
    print("%-22s %s" % ("eBay account", (load_json(STATE_FILE, {}) or {}).get("ebayUserId") or "not checked yet"))
    print("%-22s %s" % ("Business policies", attempt(lambda: ready_policies(config()) and "ok")))


def cmd_keys(_args):
    print("Paste each value from developer.ebay.com > Application Keysets > Production. Hidden values don't show as you paste.")
    vals = {"APP_ID": input("App ID (Client ID): ").strip(), "CERT_ID": getpass.getpass("Cert ID (Client Secret), hidden: ").strip(),
            "RUNAME": input("RuName (eBay Redirect URL name): ").strip()}
    if not all(vals.values()):
        raise Fail("All three values are needed. Nothing was saved.")
    if "-SBX-" in vals["APP_ID"]:
        raise Fail("That's a Sandbox key. Use the Production keyset. Nothing was saved.")
    os.makedirs(PRIVATE, exist_ok=True)
    with open(KEYS_FILE, "w", encoding="utf-8") as f:
        f.write("".join("%s=%s\n" % kv for kv in vals.items()))
    try:
        os.chmod(PRIVATE, 0o700); os.chmod(KEYS_FILE, 0o600)
    except OSError:
        pass
    print("Saved on this computer only.")


def cmd_login(_args):
    k = keys()
    url = AUTH + "?" + urllib.parse.urlencode({"client_id": k["APP_ID"], "response_type": "code", "redirect_uri": k["RUNAME"], "scope": SCOPES})
    print("Opening eBay in your browser. Sign in with your SELLING account and click Agree.")
    print("If it doesn't open, copy this address into your browser:\n\n" + url + "\n")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    print("eBay then shows a thank-you page. Copy its whole address from the address bar. It only works for about 5 minutes.")
    print("Paste it here and press Enter. (If your terminal cuts it off, paste it into paste-address-here.txt instead, save, and press Enter.)")
    pasted = input("> ").strip()
    if not pasted and os.path.exists(PASTE_FILE):
        with open(PASTE_FILE, encoding="utf-8-sig") as f:
            pasted = f.read().strip()
    code = (urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).get("code") or [None])[0]
    if not code:
        raise Fail("There's no sign-in code in that address. Run login again and copy the whole address bar.")
    data = token_request({"grant_type": "authorization_code", "code": code, "redirect_uri": k["RUNAME"]})
    now = time.time()
    save_json(TOKEN_FILE, {"refresh_token": data["refresh_token"], "refresh_expires": now + int(data.get("refresh_token_expires_in", 47304000)),
                           "access_token": data["access_token"], "access_expires": now + int(data.get("expires_in", 7200))})
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    if os.path.exists(PASTE_FILE):
        open(PASTE_FILE, "w").close()          # the code only works once
    cmd_whoami([])


def cmd_whoami(_args):
    root = trading("GetUser", "")
    if ack(root) not in ("Success", "Warning"):
        raise Fail("GetUser failed: " + "; ".join(e["message"] or "" for e in errors_of(root)))
    uid = t(root, "User/UserID")
    save_state(ebayUserId=uid)
    print("Signed in to eBay as:", uid)


def cmd_combined(_args):
    name = settings()["combinedRuleName"]
    if not name:
        save_state(discountProfileId=None)
        print("Combined shipping: off (no combinedRuleName in settings.json).")
        return
    root = trading("GetShippingDiscountProfiles", "")
    if ack(root) not in ("Success", "Warning"):
        raise Fail("Couldn't read your shipping rules: " + "; ".join(e["message"] or "" for e in errors_of(root)))
    for p in findall(root, "FlatShippingDiscount/DiscountProfile"):
        if (t(p, "DiscountProfileName") or "").strip().lower() == name.lower():
            save_state(discountProfileId=t(p, "DiscountProfileID"))
            print("Combined shipping rule found:", name)
            return
    raise Fail("No flat combined shipping rule named %r on your eBay account. Create it, or clear combinedRuleName in settings.json." % name)


def cmd_setup(_args):
    settings()
    print("Step 1 of 4: eBay keys")
    try:
        keys(); print("Already saved.")
    except Fail:
        cmd_keys([])
    print("\nStep 2 of 4: eBay sign-in")
    cmd_login([])
    if input("Is that the account you sell from? (y/n) ").strip().lower() != "y":
        os.replace(TOKEN_FILE, TOKEN_FILE + ".wrong-account")
        raise Fail("Sign out of eBay in your browser, then run setup again.")
    print("\nStep 3 of 4: combined shipping"); cmd_combined([])
    print("\nStep 4 of 4: business policies. This adds these to your eBay account:")
    for n in [v for k, v in policy_names(config()).items() if k != "envelope" or config()["envelopeOn"]]:
        print("  -", n)
    if input("Create them? (y/n) ").strip().lower() != "y":
        raise Fail("Stopped before creating policies. Change settings.json if needed, then run: python card_lister.py policies")
    cmd_policies([])
    print("\nAll set. After you approve a batch, run: python card_lister.py post BATCH")


def cmd_verify(args, quiet=False):
    if not args:
        raise Fail("Which batch? Example: python card_lister.py verify 2026-12-26-a")
    batch_dir, bfile, rfile = batch_paths(args[0])
    batch, cfg = load_json(bfile), config()
    results = load_json(rfile, {}) or {}
    ready_policies(cfg)
    summary = []
    for card in batch["cards"]:
        slot = results.setdefault(card["id"], {})
        if slot.get("itemId"):
            summary.append((card["id"], "already listed", slot["itemId"])); continue
        problems = check_card(card, cfg)
        if problems:
            slot.update({"verified": False, "errors": problems}); save_json(rfile, results)
            summary.append((card["id"], "BLOCKED", "; ".join(problems))); continue
        try:
            urls = card_photos(card, batch_dir, results, slot)
            save_json(rfile, results)
            xml, tier = item_xml(card, urls, cfg)
            root = trading("VerifyAddFixedPriceItem", xml)
        except Fail as e:
            slot.update({"verified": False, "errors": [str(e)]}); save_json(rfile, results)
            summary.append((card["id"], "ERROR", str(e))); continue
        errs = errors_of(root)
        ok = ack(root) in ("Success", "Warning")
        slot.update({"verified": ok, "tier": tier, "price": float(card["price"]), "title": card["title"], "mark": fingerprint(card, cfg),
                     "errors": [e["message"] for e in errs if e["severity"] == "Error"],
                     "warnings": [e["message"] for e in errs if e["severity"] == "Warning"],
                     "verifiedAt": dt.datetime.now().isoformat(timespec="seconds"), **fees_of(root)})
        save_json(rfile, results)
        summary.append((card["id"], "OK" if ok else "FAILED", "$%s %s%s" % (money(card["price"]), tier,
                        "" if ok else " | " + "; ".join(slot["errors"]))))
    for c, s, d in summary:
        print("%-5s %-15s %s" % (c, s, d))
        slot = results[c]
        if s == "OK":
            print("      %s%s" % (slot["title"], "  (dry run quotes a $%.2f listing fee)" % slot["upfront"] if slot.get("upfront") else ""))
    return sum(1 for _, s, _d in summary if s == "OK")


def cmd_list(args):
    if "--confirm" not in args:
        raise Fail("Add --confirm to list for real, or use: python card_lister.py post BATCH")
    args = [a for a in args if a != "--confirm"]
    if not [a for a in args if not a.startswith("--")]:
        raise Fail("Which batch? Example: python card_lister.py post 2026-12-26-a")
    batch_dir, bfile, rfile = batch_paths([a for a in args if not a.startswith("--")][0])
    batch, cfg = load_json(bfile), config()
    results = load_json(rfile, {}) or {}
    out = []
    for card in batch["cards"]:
        slot = results.get(card["id"]) or {}
        if slot.get("itemId"):
            out.append({"card": card["id"], "status": "already listed", "itemId": slot["itemId"]}); continue
        paths = [os.path.join(batch_dir, os.path.basename(p)) for p in card.get("photos") or []]
        if not slot.get("verified") or slot.get("mark") != fingerprint(card, cfg) or not all(map(os.path.exists, paths)) or slot.get("photoMark") != photo_mark(paths):
            out.append({"card": card["id"], "status": "SKIPPED", "errors": ["it changed or failed since the last dry run; run verify again"]}); continue
        if slot.get("sending"):
            out.append({"card": card["id"], "status": "SKIPPED", "errors": ["the last try lost its connection, so this card may already be live. Check your eBay active listings. If it isn't there, run: python card_lister.py retry %s %s" % (os.path.basename(batch_dir), card["id"])]}); continue
        slot["sending"] = True; results[card["id"]] = slot; save_json(rfile, results)   # guards against listing twice
        xml, tier = item_xml(card, slot["pictureUrls"], cfg)
        root = trading("AddFixedPriceItem", xml)
        slot.pop("sending", None)
        item_id = t(root, "ItemID")
        if ack(root) in ("Success", "Warning") and item_id:
            fees = fees_of(root)
            slot.update({"itemId": item_id, "url": "https://www.ebay.com/itm/" + item_id,
                         "listedAt": dt.datetime.now().isoformat(timespec="seconds"), **fees})
            out.append({"card": card["id"], "status": "LISTED", "itemId": item_id, "title": card["title"],
                        "price": float(card["price"]), "listingFeeCharged": fees["upfront"]})
            if fees["upfront"] > 0.001 and "--allow-fees" not in args:
                results[card["id"]] = slot
                save_json(rfile, results)
                out.append({"status": "STOPPED", "reason": "eBay charged $%.2f in listing fees for this card, so the rest of the batch was not listed. Run it again with --allow-fees only if you accept paying listing fees." % fees["upfront"]})
                break
        else:
            slot["listErrors"] = [e["message"] for e in errors_of(root)]
            out.append({"card": card["id"], "status": "FAILED", "errors": slot["listErrors"]})
        results[card["id"]] = slot
        save_json(rfile, results)
    for o in out:
        if o["status"] == "STOPPED":
            print("STOPPED:", o["reason"])
        else:
            print("%-5s %-15s %s" % (o["card"], o["status"], "https://www.ebay.com/itm/%s  %s" % (o["itemId"], o.get("title", "")) if o.get("itemId") else "; ".join(o.get("errors") or [])))


def cmd_post(args):
    """Dry run, show the results, then list only after the seller types LIST."""
    names = [a for a in args if not a.startswith("--")]
    if not names:
        raise Fail("Which batch? Example: python card_lister.py post 2026-12-26-a")
    print("Checking with eBay. Nothing is listed yet.\n")
    ok = cmd_verify(names[:1])
    if not ok:
        raise Fail("No cards are ready to list.")
    if input("\nType LIST to put %d card%s live on eBay, or press Enter to stop: " % (ok, "" if ok == 1 else "s")).strip() != "LIST":
        print("Stopped. Nothing was listed.")
        return
    cmd_list(names[:1] + ["--confirm"] + [a for a in args if a == "--allow-fees"])


def cmd_status(args):
    if not args:
        raise Fail("Which batch? Example: python card_lister.py status 2026-12-26-a")
    _, bfile, rfile = batch_paths(args[0])
    batch, results = load_json(bfile), load_json(rfile, {}) or {}
    for card in batch["cards"]:
        s = results.get(card["id"], {})
        state = "listed " + s["itemId"] if s.get("itemId") else ("verified" if s.get("verified") else ("failed" if s else "not verified"))
        print("%-6s %-8s %-28s %s" % (card["id"], money(card["price"]), state, card["title"][:60]))


def cmd_retry(args):
    if len(args) != 2:
        raise Fail("Example: python card_lister.py retry 2026-12-26-a c1")
    _, _, rfile = batch_paths(args[0])
    results = load_json(rfile, {}) or {}
    if not results.get(args[1], {}).get("sending"):
        raise Fail("That card isn't locked.")
    if input("Did you check your active eBay listings, and this card is NOT there? (y/n) ").strip().lower() != "y":
        raise Fail("Check first, so the card isn't listed twice.")
    results[args[1]].pop("sending"); save_json(rfile, results)
    print("Unlocked. Run: python card_lister.py post", args[0])


COMMANDS = {"retry": cmd_retry, "setup": cmd_setup, "setup-check": cmd_setup_check, "keys": cmd_keys, "login": cmd_login, "whoami": cmd_whoami,
            "combined": cmd_combined, "policies": cmd_policies, "verify": cmd_verify, "list": cmd_list, "post": cmd_post, "status": cmd_status}


def main(argv):
    if len(argv) < 2 or argv[1] not in COMMANDS:
        print(__doc__); return 2
    try:
        COMMANDS[argv[1]](argv[2:])
        return 0
    except Fail as e:
        print("STOPPED:", e); return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped."); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
