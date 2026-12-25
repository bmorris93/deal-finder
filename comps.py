"""Recent home sales near a property: same street first, then same subdivision, then a few streets away."""
import collections, datetime, json, os, re, statistics

SINCE = str(datetime.date.today() - datetime.timedelta(days=365))
# county sale codes that are ordinary open-market sales (blank, estate sale, relocation)
MARKET_CODES = {None, "", "E", "R"}
DETACHED = {"Detached", "Vacant lot"}

def street_name(addr):
    words = addr.upper().replace(".", "").split(",")[0].split()
    drop = {"N", "S", "E", "W", "ST", "STREET", "AVE", "RD", "DR", "PL", "CT", "LN", "BLVD", "TER", "CIR", "WAY"}
    return " ".join(w for w in words[1:] if w not in drop)

def sale(city, address, kind, lat, lon, area, built, date, price, sqft=None):
    return dict(city=city, address=" ".join(address.upper().split()), kind=kind, lat=lat, lon=lon, area=area,
                built=built, date=date[:10], price=price, sqft=sqft, street=street_name(address))

def arlington(properties, sales, kinds):
    homes = {p["realEstatePropertyCode"]: p for p in properties if p["propertyClassTypeDsc"] in kinds}
    out = []
    for s in sales:
        p = homes.get(s["realEstatePropertyCode"])
        if (p and s["saleDate"] and SINCE <= s["saleDate"][:10] <= str(datetime.date.today())
                and (s["saleAmt"] or 0) > 100_000 and s["salesTypeCode"] in MARKET_CODES):
            out.append(sale("Arlington", p["propertyStreetNbrNameText"], kinds[p["propertyClassTypeDsc"]],
                            float(p["latitudeCrd"] or 0), float(p["longitudeCrd"] or 0),
                            p["neighborhoodNbr"], p["propertyYearBuilt"], s["saleDate"], s["saleAmt"]))
    return out

def add_living_area(pool, key):
    """County sales have no living area: take it from the RentCast record for the same address."""
    if not os.path.exists("arl_sold.json"):
        return pool
    area = {key(r["addressLine1"]): r["squareFootage"] for r in json.load(open("arl_sold.json"))
            if r["squareFootage"] and not r["addressLine2"]}
    for s in pool:
        s["sqft"] = area.get(key(s["address"]))
    print("Arlington comp sales with living area:", sum(bool(s["sqft"]) for s in pool), "of", len(pool))
    return pool

def alexandria():
    if not os.path.exists("sold.json"):
        return []
    return [sale("Alexandria", r["addressLine1"], "Townhouse" if r["propertyType"] == "Townhouse" else "Detached",
                 r["latitude"], r["longitude"], r["subdivision"], r["yearBuilt"], r["lastSaleDate"], r["lastSalePrice"], r.get("squareFootage"))
            for r in json.load(open("sold.json"))
            if r["county"] == "Alexandria City" and r["lastSaleDate"] and r["lastSaleDate"][:10] >= SINCE
            and (r["lastSalePrice"] or 0) > 100_000 and r["latitude"]]

def find(pool, address, kind, lat, lon, area, miles, limit=6):
    """Best matches first: tier, then distance. Detached homes compare with detached, attached with attached."""
    if not lat or not lon:
        return []
    mine, street, found = " ".join(address.upper().split()), street_name(address), []
    latest = {s["address"]: s for s in sorted(pool, key=lambda s: s["date"])}  # one sale per home
    for s in latest.values():
        if s["address"] == mine or (s["kind"] in DETACHED) != (kind in DETACHED):
            continue
        if abs(s["lat"] - lat) > .012 or abs(s["lon"] - lon) > .015:  # quick reject, well over half a mile
            continue
        d = miles((lat, lon), (s["lat"], s["lon"]))
        if s["street"] == street and d <= .5: tier, label = 0, "Same street"
        elif area and s["area"] == area and d <= .75: tier, label = 1, "Same subdivision"
        elif d <= .25: tier, label = 2, "Within 1/4 mile"
        elif d <= .5: tier, label = 3, "Within 1/2 mile"
        else: continue
        found.append((tier, d, dict(address=s["address"], price=s["price"], date=s["date"], built=s["built"], sqft=s["sqft"],
                                    where=label, miles=round(d, 2))))
    return [c for _, _, c in sorted(found, key=lambda x: x[:2])[:limit]]

def apply(leads, pools, miles):
    """Attach comps to listed homes and to estate or unpaid-tax homes; flag asking prices below their median."""
    areas = {(s["city"], s["address"]): s["area"] for pool in pools.values() for s in pool}
    for x in leads:
        x["comps"], x["comp_median"] = [], None
        if not (x["sale"] or set(x["flags"]) & {"Estate", "Unpaid taxes"}):
            continue
        area = x.get("area") or areas.get((x["city"], x["address"]))
        x["comps"] = find(pools[x["city"]], x["address"], x["type"], x["lat"], x["lon"], area, miles)
        if len(x["comps"]) >= 3:
            x["comp_median"] = statistics.median(c["price"] for c in x["comps"])
            price = x["sale"] and x["sale"]["price"]
            # a house sale says little about what a bare lot should cost
            if price and x["type"] != "Vacant lot" and price < x["comp_median"]:
                x["flags"].append("Below comps")
                x["below"] = round(1 - price / x["comp_median"], 3)
