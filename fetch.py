"""Refresh county data: python3 fetch.py"""
import json, time, urllib.request, urllib.parse, os

os.makedirs("data", exist_ok=True)
UA = {"User-Agent": "research-client"}

def get(url):
    for attempt in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180).read()
        except Exception:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))

def save(name, rows):
    with open(f"data/{name}", "w") as f:
        json.dump(rows, f)
    print(name, len(rows))

for name, key in [("Property", "propertyKey"), ("SalesHistory", "salesHistoryKey"), ("Permit", "permitKey")]:
    rows = []
    while True:
        page = json.loads(get(f"https://datahub-v2.arlingtonva.us/api/RealEstate/{name}?$top=10000&$skip={len(rows)}&$orderby={key}"))
        rows += page
        if len(page) < 10000:
            break
    save(f"{name}.json", rows)

with open("data/Assessment.txt.gz", "wb") as f:
    f.write(get("https://download.data.arlingtonva.us/RealEstate/Assessment.txt.gz"))

base = "https://services2.arcgis.com/ChYV69FhfjwkvRmy/arcgis/rest/services/Alexandria_Parcels/FeatureServer/0/query?"
rows = []
while True:
    q = dict(where="1=1", outFields="*", returnGeometry="false", returnCentroid="true", outSR=4326,
             resultOffset=len(rows), resultRecordCount=2000, orderByFields="OBJECTID", f="json")
    d = json.loads(get(base + urllib.parse.urlencode(q)))
    rows += [{**x["attributes"], "centroid": x.get("centroid")} for x in d["features"]]
    if not d["features"] or not d.get("exceededTransferLimit"):
        break
save("alx.json", rows)

# neighborhood boundaries (Arlington civic associations, Alexandria small area plans) and Alexandria zip codes
def layer(url, name, geometry):
    rows = []
    while True:
        q = dict(where="1=1", outFields="*", returnGeometry=str(geometry).lower(), outSR=4326,
                 resultOffset=len(rows), resultRecordCount=2000, f="json")
        d = json.loads(get(url + "/query?" + urllib.parse.urlencode(q)))
        rows += d["features"]
        if not d["features"] or not d.get("exceededTransferLimit"):
            break
    save(name, rows)

ALEX = "https://services2.arcgis.com/ChYV69FhfjwkvRmy/arcgis/rest/services/"
layer("https://services1.arcgis.com/JrtUzVcH8S2wnzVH/arcgis/rest/services/Civic_Associations/FeatureServer/0", "arl_areas.json", True)
layer(ALEX + "CityMasterPlansSmallAreaPlans/FeatureServer/0", "alx_areas.json", True)
layer(ALEX + "AddressPoints/FeatureServer/0", "alx_addresses.json", False)
