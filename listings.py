"""Optional: pull active Arlington sale listings from RentCast into listings.json. Needs RENTCAST_API_KEY."""
import json, os, urllib.parse, urllib.request

key = os.environ.get("RENTCAST_API_KEY")
if not key:
    print("No RENTCAST_API_KEY: skipping listings")
    raise SystemExit
rows = []
for page in range(6):  # hard stop so a bug cannot run up a bill
    q = urllib.parse.urlencode(dict(city="Arlington", state="VA", status="Active", limit=500, offset=len(rows)))
    req = urllib.request.Request("https://api.rentcast.io/v1/listings/sale?" + q,
                                 headers={"X-Api-Key": key, "Accept": "application/json"})
    batch = json.load(urllib.request.urlopen(req, timeout=60))
    rows += batch
    if len(batch) < 500:
        break
with open("listings.json", "w") as f:
    json.dump(rows, f)
print("listings:", len(rows), "requests used:", page + 1)
