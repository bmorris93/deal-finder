"""Optional: living area of recently sold Arlington homes (the county publishes none). Needs RENTCAST_API_KEY."""
import json, os, urllib.parse, urllib.request

key = os.environ.get("RENTCAST_API_KEY")
if not key:
    print("No RENTCAST_API_KEY: skipping Arlington sale records")
    raise SystemExit
rows, used = [], 0
for page in range(8):  # hard stop so a bug cannot run up a bill
    q = urllib.parse.urlencode(dict(city="Arlington", state="VA", propertyType="Single Family|Townhouse|Multi-Family",
                                    saleDateRange=365, limit=500, offset=len(rows)))
    req = urllib.request.Request("https://api.rentcast.io/v1/properties?" + q,
                                 headers={"X-Api-Key": key, "Accept": "application/json"})
    batch = json.load(urllib.request.urlopen(req, timeout=60))
    used += 1
    rows += batch
    if len(batch) < 500:
        break
with open("arl_sold.json", "w") as f:
    json.dump([{k: r.get(k) for k in ("addressLine1", "addressLine2", "squareFootage")} for r in rows], f)
print("Arlington sale records:", len(rows), "requests used:", used)
