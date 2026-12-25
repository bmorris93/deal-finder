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

def areas(file, name_field, keep=lambda a: True):
    out = []
    for f in load(file):
        if keep(f["attributes"]):
            rings = f["geometry"]["rings"]
            size = abs(sum(a[0] * b[1] - b[0] * a[1] for r in rings for a, b in zip(r, r[1:])))
            out.append((size, f["attributes"][name_field], rings))
    return sorted(out)  # smallest first, so an area inside a bigger one wins

def area_of(shapes, lat, lon):
    if not lat or not lon:
        return ""
    for _, name, rings in shapes:
        inside = False
        for r in rings:
            for (x1, y1), (x2, y2) in zip(r, r[1:]):
                if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                    inside = not inside
        if inside:
            return name
    return ""

ARL_AREAS = areas("arl_areas", "CIVIC")
ALX_AREAS = areas("alx_areas", "Overlay_Name", lambda a: a["Plan_Type"] == "Small Area Plan")
ALX_ZIPS = {street_key(f["attributes"]["FULL_ADDS"]): str(f["attributes"]["ZIP"])
            for f in load("alx_addresses") if f["attributes"]["FULL_ADDS"] and f["attributes"]["ZIP"]}

def add(city, addr, kind, lat, lon, why, warn, account, estate, absentee, **extra):
    hit = next((d for d in delinquent if d["city"] == city and (
        d["account"] == account if d["account"] else street_key(d["address"]) == street_key(addr))), None)
    flags = [name for name, on in (("Estate", estate), ("Owner elsewhere", absentee),
                                   ("Vacant lot", kind == "Vacant lot"), ("Unpaid taxes", hit)) if on]
    if hit:
        why = why + [f"Unpaid taxes as of {hit['as_of']}"]
    # one point for every signal; warnings are shown but never change the score
    extra["zip"] = (extra.get("zip") or ALX_ZIPS.get(street_key(addr), "")).strip()[:5]
    extra["hood"] = area_of(ARL_AREAS if city == "Arlington" else ALX_AREAS, lat, lon)
    extra["lat"], extra["lon"] = lat, lon
    leads.append(dict(city=city, address=addr, type=kind, score=len(why), why=why, warn=warn, flags=flags, **extra))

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
    why, warn = [], []
    built = p["propertyYearBuilt"]
    share = land / total
    if share >= .75: why.append(f"Land is {share:.0%} of value")
    if built and built < 1950: why.append(f"Built {built}")
    drop = max((1 - b[1] / a[1] for a, b in zip(hist, hist[1:]) if a[1] > 0), default=0)
    if drop >= .15: why.append(f"Building assessment cut {drop:.0%} recently")
    deeds = sorted(sales[code], key=lambda s: s["saleDate"])
    market = [s for s in deeds if (s["saleAmt"] or 0) > 10000]
    last = market[-1] if market else None
    held = TODAY.year - int(last["saleDate"][:4]) if last else None
    if held is None: why.append("No priced sale on record")
    elif held >= 15: why.append(f"Held {held} years")
    elif held <= 3: warn.append(f"Sold in last 3 years ({last['saleDate'][:4]})")
    since = f"{TODAY.year - 3}"
    events = {(s["salesTypeCode"] or "") for s in deeds if s["saleDate"][:4] >= since}
    # "W" (will, survivorship or list of heirs) means heirs hold it. "E" (estate sale) means a buyer already bought it.
    inherited = any(s["salesTypeCode"] == "W" and s["saleDate"][:4] >= since
                    and not any(m["saleDate"] > s["saleDate"] for m in market) for s in deeds)
    if inherited: why.append("Passed by will or survivorship, not sold since")
    if events & {"1", "K", "S"}: why.append("Foreclosure, bank or short sale in last 3 years")
    mail, masked = clean(p["ownerStreetText"]), p["maskOwnerAddressInd"]
    absentee = bool(not masked and mail and street_key(mail) != street_key(p["propertyStreetNbrNameText"]))
    if absentee:
        why.append("Owner mails elsewhere")
        if p["ownerStateCode"] not in ("VA", "DC", "MD"): why.append("Owner out of area")
    recent = max(permits[code], default=None)
    if recent is None or recent[:4] < str(TODAY.year - 15): why.append("No permit in 15+ years")
    elif recent[:4] >= since: warn.append(f"Permit in last 3 years ({recent[:4]})")
    add("Arlington", clean(p["propertyStreetNbrNameText"]), kind,
        float(p["latitudeCrd"] or 0), float(p["longitudeCrd"] or 0), why, warn,
        account=code, estate=inherited, absentee=absentee, zip=p["propertyZipCode"], area=p["neighborhoodNbr"],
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
    why, warn = [], []
    owner = clean(f"{r['OWN_NAME'] or ''} {r['OWNERNAME2'] or ''}")
    mail = clean(r["OWN_ADD"])
    estate = bool(re.search(r"\bESTATE\b|\bEST OF\b|\bHEIRS\b|\bDECEASED\b|\bEXEC", owner))
    if estate: why.append("Owner name suggests an estate")
    elif re.search(r"\bTR\b|\bTRUST", owner): why.append("Held in a trust")
    absentee = bool(mail and street_key(mail) != street_key(addr))
    if absentee:
        why.append("Owner mails elsewhere")
        if clean(r["OWN_STAT"]) not in ("VA", "DC", "MD"): why.append("Owner out of area")
    if kind == "Vacant lot": why.append("Vacant residential lot")
    if re.search(r"\bLLC\b|\bHOMES\b|\bBUILDERS\b", owner): warn.append("Owned by a company")
    deed = str(r["INSTRUMENT"] or "")
    if len(deed) == 9 and "20" + deed[:2] >= str(TODAY.year - 3): warn.append("Deed in last 3 years")
    c = r["centroid"] or {}
    if c and miles((c["y"], c["x"]), OLD_TOWN) <= .6: why.append("Near Old Town waterfront")
    add("Alexandria", addr, kind, c.get("y"), c.get("x"), why, warn,
        account=r["ACCOUNTNO"], estate=estate, absentee=absentee,
        year_built=None, lot_sf=r["LAND_SF"], assessed_total=None, assessed_building=None, last_sale="",
        owner=owner, mailing=f"{mail}, {clean(r['OWN_CITY'])} {r['OWN_STAT'] or ''} {r['OWN_ZIP'] or ''}")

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
        # Some Arlington homes come labelled "District of Columbia", so Arlington goes by zip code.
        # "Alexandria" mailing addresses reach into Fairfax County, so there the county has to match.
        city = ("Arlington" if str(l.get("zipCode", "")).startswith("222")
                else "Alexandria" if l.get("county") == "Alexandria City" else None)
        if city and not l.get("addressLine2"):
            agent = l.get("listingAgent") or {}
            listed[city, house_key(l.get("addressLine1"))] = dict(
                price=l.get("price"), days=l.get("daysOnMarket"), mls=l.get("mlsNumber"), kind=l.get("listingType"),
                built=l.get("yearBuilt"), sqft=l.get("squareFootage"), zip=l.get("zipCode"),
                agent=" ".join(filter(None, [agent.get("name"), agent.get("phone")])))
for x in leads:
    x["sale"] = listed.get((x["city"], house_key(x["address"])))
    if x["sale"]:
        x["zip"] = x["zip"] or x["sale"]["zip"] or ""
        # Alexandria's county records have no year built, so the listing's is used
        if x["city"] == "Alexandria" and x["sale"]["built"]:
            x["year_built"] = x["sale"]["built"]
            if x["year_built"] < 1950:
                x["why"].append(f"Built {x['year_built']}")
                x["score"] += 1
    x["top"] = x["score"] >= 3 or bool(set(x["flags"]) - {"Owner elsewhere"})
import comps
pools = {"Arlington": comps.add_living_area(comps.arlington(load("Property"), load("SalesHistory"), houses), house_key),
         "Alexandria": comps.alexandria()}
comps.apply(leads, pools, miles)
for x in leads:
    for k in ("lat", "lon", "area"):
        x.pop(k, None)
print("comp sales:", {c: len(p) for c, p in pools.items()},
      "| listed with comps:", sum(bool(x["sale"]) and x["comp_median"] is not None for x in leads),
      "| below comps:", sum("Below comps" in x["flags"] for x in leads))
# new construction is not a renovation candidate
new_build = lambda x: (x["sale"] or {}).get("kind") == "New Construction"
dropped = sum(map(new_build, leads))
leads = [x for x in leads if not new_build(x)]
leads.sort(key=lambda x: (-x["score"], x["address"]))
# every house is kept, so that any listing can be matched and both cities browsed
keep = leads
for city in ("Arlington", "Alexandria"):
    print(city, "for sale and matched:", sum(bool(x["sale"]) for x in keep if x["city"] == city))
print("new construction dropped:", dropped)
cols = ["sale", "living_sqft", "score", "city", "address", "zip", "hood", "type", "flags", "why", "warn", "year_built", "lot_sf",
        "comp_median", "below", "comps", "assessed_total", "assessed_building", "last_sale", "owner", "mailing"]
safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v  # no spreadsheet formulas
with open("leads.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(cols)
    w.writerows([safe("; ".join(x[c]) if c in ("flags", "why", "warn") else (x[c] or {}).get("price") if c == "sale"
                    else "; ".join(f"{s['address']} ${s['price']:,.0f} {s['date']}" for s in x[c]) if c == "comps" else (x["sale"] or {}).get("sqft") if c == "living_sqft" else x.get(c)) for c in cols] for x in keep if x["sale"] or (x["top"] and (x["assessed_total"] or 0) <= MAX_PRICE))
blob = json.dumps(keep).replace("<", "\\u003c")
json.dump(keep, open("leads.json", "w"))
from page import render
open("app.html", "w").write(render(blob, str(TODAY), MAX_PRICE))
print("scored", len(leads), "kept", len(keep), collections.Counter(x["city"] for x in keep))
