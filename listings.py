"""Optional: pull active Arlington and Alexandria sale listings from RentCast into listings.json. Needs RENTCAST_API_KEY."""
import json, os, urllib.parse, urllib.request

key = os.environ.get("RENTCAST_API_KEY")
if not key:
    print("No RENTCAST_API_KEY: skipping listings")
    raise SystemExit
rows, used = [], 0
for city in ("Arlington", "Alexandria"):
    offset = 0
    for page in range(6):  # hard stop so a bug cannot run up a bill
        q = urllib.parse.urlencode(dict(city=city, state="VA", status="Active", limit=500, offset=offset))
        req = urllib.request.Request("https://api.rentcast.io/v1/listings/sale?" + q,
                                     headers={"X-Api-Key": key, "Accept": "application/json"})
        batch = json.load(urllib.request.urlopen(req, timeout=60))
        used += 1
        rows += batch
        offset += len(batch)
        if len(batch) < 500:
            break
with open("listings.json", "w") as f:
    json.dump(rows, f)
print("listings:", len(rows), "requests used:", used)

# Alexandria's county data has no sales, so recent sales for comps come from RentCast (Arlington's come from the county)
sold, used = [], 0
for page in range(4):
    q = urllib.parse.urlencode(dict(city="Alexandria", state="VA", propertyType="Single Family|Townhouse",
                                    saleDateRange=365, limit=500, offset=len(sold)))
    req = urllib.request.Request("https://api.rentcast.io/v1/properties?" + q,
                                 headers={"X-Api-Key": key, "Accept": "application/json"})
    batch = json.load(urllib.request.urlopen(req, timeout=60))
    used += 1
    sold += batch
    if len(batch) < 500:
        break
with open("sold.json", "w") as f:
    json.dump([{k: r.get(k) for k in ("addressLine1", "county", "propertyType", "latitude", "longitude",
                                      "subdivision", "yearBuilt", "squareFootage", "lastSaleDate", "lastSalePrice")} for r in sold], f)
print("Alexandria sale records:", len(sold), "requests used:", used)
