"""Build the password-protected website in site/. Needs SITE_PASSWORD; SITE_URL is optional."""
import base64, datetime, gzip, json, os, sys, urllib.error, urllib.request
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITERATIONS = 600_000
password = os.environ.get("SITE_PASSWORD", "")
if len(password) < 14:
    sys.exit("Set SITE_PASSWORD to at least 14 characters. The encrypted file is public, so it must resist guessing.")

def cipher(salt, iterations):
    return AESGCM(PBKDF2HMAC(hashes.SHA256(), 32, salt, iterations).derive(password.encode()))

# first_seen is carried over from the site that is already published, so no history is stored in the repo
previous = None
url = os.environ.get("SITE_URL", "").rstrip("/")
if url:
    try:
        j = json.loads(urllib.request.urlopen(url + "/data.json", timeout=60).read())
        b = lambda k: base64.b64decode(j[k])
        rows = json.loads(gzip.decompress(cipher(b("salt"), j["iterations"]).decrypt(b("iv"), b("data"), None)))
        previous = {(r["city"], r["address"]): r.get("first_seen") for r in rows}
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    except Exception as e:  # e.g. the password was changed
        print("Could not read the published data, so nothing is marked new this time:", type(e).__name__)

leads = json.load(open("leads.json"))
today = str(datetime.date.today())
for x in leads:
    key = (x["city"], x["address"])
    x["first_seen"] = None if previous is None else previous.get(key, today)

salt, iv = os.urandom(16), os.urandom(12)
data = cipher(salt, ITERATIONS).encrypt(iv, gzip.compress(json.dumps(leads).encode()), None)
e = lambda v: base64.b64encode(v).decode()
os.makedirs("site", exist_ok=True)
with open("site/data.json", "w") as f:
    json.dump({"salt": e(salt), "iv": e(iv), "iterations": ITERATIONS, "data": e(data)}, f)
cap = "1000000"
page = open("template.html").read().replace("__DATA__", "null").replace("__DATE__", today).replace("__CAP__", cap)
with open("site/index.html", "w") as f:
    f.write(page.replace("<meta charset=\"utf-8\">", "<meta charset=\"utf-8\"><meta name=\"robots\" content=\"noindex\">"))
print("site built:", len(leads), "leads,", sum(x["first_seen"] == today for x in leads), "new today")
