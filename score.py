"""Score houses for renovation potential: python3 score.py  ->  leads.csv and app.html"""
import csv, gzip, json, math, os, re, collections, datetime

TODAY = datetime.date.today()
MAX_PRICE = 1_000_000  # applied to Arlington assessed value; Alexandria has no values
OLD_TOWN = (None, None)  # filled from 719 S Fairfax St, the reference property
load = lambda n: json.load(open(f"data/{n}.json"))
clean = lambda s: " ".join((s or "").upper().split())

def street_key(s):
    s = clean(s).replace(".", "").replace(",", "")
    s = re.sub(r"\b(UNIT|APT|#)\b.*", "", s)
    words = {"STREET": "ST", "AVENUE": "AVE", "ROAD": "RD", "DRIVE": "DR", "PLACE": "PL", "COURT": "CT",
             "LANE": "LN", "BOULEVARD": "BLVD", "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W"}
    return "".join(words.get(w, w) for w in s.split())

def miles(a, b):
    lat = math.radians((a[0] + b[0]) / 2)
    return math.hypot((a[0] - b[0]) * 69.0, (a[1] - b[1]) * 69.17 * math.cos(lat))

alx = load("alx")
ref = next(r for r in alx if clean(r["ADDRESS_GIS"]) == "719 S FAIRFAX ST")
OLD_TOWN = (ref["centroid"]["y"], ref["centroid"]["x"])
leads = []

# Unpaid taxes: rows in delinquent.csv, matched by account (Arlington: RPC code) or else by address
delinquent = list(csv.DictReader(open("delinquent.csv")))

def add(city, addr, kind, lat, lon, score, why, account, estate, absentee, **extra):
    hit = next((d for d in delinquent if d["city"] == city and (
        d["account"] == account if d["account"] else street_key(d["address"]) == street_key(addr))), None)
    flags = [name for name, on in (("Estate", estate), ("Owner elsewhere", absentee),
                                   ("Vacant lot", kind == "Vacant lot"), ("Unpaid taxes", hit)) if on]
    if hit:
        score += 25
        why = f"{why}; Unpaid taxes as of {hit['as_of']}".lstrip("; ")
    extra["flags"] = flags
    leads.append(dict(city=city, address=addr, type=kind, score=score, why=why,
                      miles_from_719=round(miles((lat, lon), OLD_TOWN), 2) if lat else None, **extra))

# ---------- Arlington: assessments, sales, permits ----------
assess = collections.defaultdict(list)
with gzip.open("data/Assessment.txt.gz", "rt", errors="replace") as f:
    for r in csv.DictReader(f, delimiter="|"):
        if r["AssessmentDate"][:4] >= str(TODAY.year - 4):
            assess[r["RealEstatePropertyCode"]].append(
                (r["AssessmentDate"][:10], int(r["ImprovementValueAmt"] or 0), int(r["LandValueAmt"] or 0)))
sales = collections.defaultdict(list)
for s in load("SalesHistory"):
    if s["saleDate"]:
        sales[s["realEstatePropertyCode"]].append(s)
permits = collections.defaultdict(list)
for p in load("Permit"):
    if p["permitActivationDate"] and p["permitCode"] != "CTBO":
        permits[p["realEstatePropertyCode"]].append(p["permitActivationDate"][:10])

houses = {"511-Single Family Detached": "Detached", "512-Townhouse (fee simple own)": "Townhouse",
          "514-Side by side": "Side by side", "515-Duplex": "Duplex", "510-Res - Vacant(SF & Twnhse)": "Vacant lot"}
for p in load("Property"):
    kind = houses.get(p["propertyClassTypeDsc"])
    code = p["realEstatePropertyCode"]
    if not kind or p["reasPropertyStatusCode"] != "A" or p["propertyExpiredInd"] or not assess[code]:
        continue
    hist = sorted(assess[code])
    _, building, land = hist[-1]
    total = building + land
    if total <= 0 or not p["propertyStreetNbr"]:
        continue
    score, why = 0, []
    share = land / total
    if share >= .85: score += 30; why.append(f"Land is {share:.0%} of value")
    elif share >= .75: score += 18; why.append(f"Land is {share:.0%} of value")
    built = p["propertyYearBuilt"]
    if built and built < 1950: score += 10; why.append(f"Built {built}")
    drop = max((1 - b[1] / a[1] for a, b in zip(hist, hist[1:]) if a[1] > 0), default=0)
    if drop >= .15: score += 15; why.append(f"Building assessment cut {drop:.0%} recently")
    deeds = sorted(sales[code], key=lambda s: s["saleDate"])
    market = [s for s in deeds if (s["saleAmt"] or 0) > 10000]
    last = market[-1] if market else None
    held = TODAY.year - int(last["saleDate"][:4]) if last else None
    if held is None or held >= 25: score += 20; why.append("Held 25+ years" if held else "No priced sale on record")
    elif held >= 15: score += 10; why.append(f"Held {held} years")
    elif held <= 3: score -= 25; why.append("Sold in last 3 years")
    since = f"{TODAY.year - 3}"
    events = {(s["salesTypeCode"] or "") for s in deeds if s["saleDate"][:4] >= since}
    if events & {"E", "W"}: score += 20; why.append("Estate or will transfer in last 3 years")
    if events & {"1", "K", "S"}: score += 20; why.append("Foreclosure, bank or short sale in last 3 years")
    mail, masked = clean(p["ownerStreetText"]), p["maskOwnerAddressInd"]
    if not masked and mail and street_key(mail) != street_key(p["propertyStreetNbrNameText"]):
        score += 12; why.append("Owner mails elsewhere")
        if p["ownerStateCode"] not in ("VA", "DC", "MD"): score += 5; why.append("Owner out of area")
    recent = max(permits[code], default=None)
    if recent is None or recent[:4] < str(TODAY.year - 15): score += 12; why.append("No permit in 15+ years")
    elif recent[:4] >= str(TODAY.year - 3): score -= 20; why.append("Permit in last 3 years")
    add("Arlington", clean(p["propertyStreetNbrNameText"]), kind,
        float(p["latitudeCrd"] or 0), float(p["longitudeCrd"] or 0), score, "; ".join(why),
        account=code, estate=bool(events & {"E", "W"}), absentee="Owner mails elsewhere" in why,
        year_built=built, lot_sf=p["lotSizeQty"] or None, assessed_total=total, assessed_building=building,
        last_sale=f"{last['saleDate'][:10]} ${last['saleAmt']:,.0f}" if last else "",
        owner="", mailing="" if masked else f"{mail}, {clean(p['ownerCityName'])} {p['ownerStateCode'] or ''} {p['ownerZipCode'] or ''}")

# ---------- Alexandria: parcel records only (no values, year built or sales) ----------
kinds = {"DETACHED HOUSE": "Detached", "ROW (TOWNHOUSE)": "Townhouse",
         "SEMI-DETACHED HOUSE": "Semi-detached", "VACANT LAND - RESID.": "Vacant lot"}
for r in alx:
    kind = kinds.get(r["LANDDESC"])
    addr = clean(r["ADDRESS_GIS"])
    if not kind or not addr:
        continue
    score, why = 0, []
    owner = clean(f"{r['OWN_NAME'] or ''} {r['OWNERNAME2'] or ''}")
    mail = clean(r["OWN_ADD"])
    if re.search(r"\bESTATE\b|\bEST OF\b|\bHEIRS\b|\bDECEASED\b|\bEXEC", owner): score += 35; why.append("Owner name suggests an estate")
    elif re.search(r"\bTR\b|\bTRUST", owner): score += 5; why.append("Held in a trust")
    if mail and street_key(mail) != street_key(addr):
        score += 20; why.append("Owner mails elsewhere")
        if clean(r["OWN_STAT"]) not in ("VA", "DC", "MD"): score += 10; why.append("Owner out of area")
    if kind == "Vacant lot": score += 10; why.append("Vacant residential lot")
    if re.search(r"\bLLC\b|\bHOMES\b|\bBUILDERS\b", owner): score -= 10; why.append("Owned by a company")
    deed = str(r["INSTRUMENT"] or "")
    if len(deed) == 9 and "20" + deed[:2] >= str(TODAY.year - 3): score -= 25; why.append("Recent deed")
    c = r["centroid"] or {}
    if c and miles((c["y"], c["x"]), OLD_TOWN) <= .6: score += 15; why.append("Near Old Town waterfront")
    add("Alexandria", addr, kind, c.get("y"), c.get("x"), score, "; ".join(why),
        account=r["ACCOUNTNO"], estate="Owner name suggests an estate" in why, absentee="Owner mails elsewhere" in why,
        year_built=None, lot_sf=r["LAND_SF"], assessed_total=None, assessed_building=None, last_sale="",
        owner=owner, mailing=f"{mail}, {clean(r['OWN_CITY'])} {r['OWN_STAT'] or ''} {r['OWN_ZIP'] or ''}")

leads.sort(key=lambda x: (-x["score"], x["miles_from_719"] if x["miles_from_719"] is not None else 99))
# A flag keeps a property on the list whatever its score. "Owner elsewhere" alone is too common to do that.
# A flag keeps a property on the short list whatever its score. "Owner elsewhere" alone is too common to do that.
def house_key(addr):
    s = re.sub(r"[.]", "", clean(addr).split(",")[0])
    words = {"STREET": "ST", "AVENUE": "AVE", "ROAD": "RD", "DRIVE": "DR", "PLACE": "PL", "COURT": "CT", "LANE": "LN",
             "BOULEVARD": "BLVD", "TERRACE": "TER", "CIRCLE": "CIR", "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W"}
    w = [words.get(x, x) for x in s.split()]
    d = {"N", "S", "E", "W"}  # listings often write "Fairfax St S" for "S Fairfax St"
    return " ".join([x for x in w if x not in d] + sorted(x for x in w if x in d))

listed = {}
if os.path.exists("listings.json"):
    for l in json.load(open("listings.json")):
        if not l.get("addressLine2"):
            listed[house_key(l.get("addressLine1"))] = dict(price=l.get("price"), days=l.get("daysOnMarket"), mls=l.get("mlsNumber"))
for x in leads:
    x["sale"] = listed.get(house_key(x["address"])) if x["city"] == "Arlington" else None
    x["top"] = bool(x["score"] >= (55 if x["city"] == "Arlington" else 30) or set(x["flags"]) - {"Owner elsewhere"})
# every Arlington house is kept, so that any listing can be matched to it
keep = [x for x in leads if x["city"] == "Arlington" or x["top"]]
print("for sale and matched:", sum(bool(x["sale"]) for x in keep), "of", len(listed))
cols = ["sale", "score", "city", "address", "type", "flags", "why", "miles_from_719", "year_built", "lot_sf",
        "assessed_total", "assessed_building", "last_sale", "owner", "mailing"]
safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v  # no spreadsheet formulas
with open("leads.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(cols)
    w.writerows([safe(", ".join(x[c]) if c == "flags" else (x[c] or {}).get("price") if c == "sale" else x[c]) for c in cols] for x in keep if x["sale"] or (x["top"] and (x["assessed_total"] or 0) <= MAX_PRICE))
blob = json.dumps(keep).replace("<", "\\u003c")
json.dump(keep, open("leads.json", "w"))
open("app.html", "w").write(open("template.html").read().replace("__DATA__", blob).replace("__DATE__", str(TODAY)).replace("__CAP__", str(MAX_PRICE)))
print("scored", len(leads), "kept", len(keep), collections.Counter(x["city"] for x in keep))
for city in ("Arlington", "Alexandria"):
    top = [x for x in keep if x["city"] == city][:3]
    for x in top: print(city, x["score"], x["address"], "|", x["why"])
print("reference", [(x["score"], x["why"]) for x in leads if x["address"] == "719 S FAIRFAX ST"])
