"""Uploads the values the daily-report job needs from your local .env to GitHub Actions secrets.
Values are encrypted on this machine with the repository's public key and never printed.
Run:  .venv/bin/python scripts/set_github_secrets.py   (needs: pip install pynacl)
It asks for a GitHub token with the 'repo' scope (hidden prompt). Nothing is stored."""
import base64, getpass, os, re, sys
import httpx
from nacl import encoding, public

REPO = "mahekgupta-afk/anchorline-capital"
NAMES = ["DATABASE_URL", "ALPACA_BASE_URL", "ALPACA_DATA_URL", "ALPACA_KEY_ID", "ALPACA_SECRET_KEY", "GMAIL_ADDRESS", "GMAIL_APP_PASSWORD"]


def clean(v: str) -> str:
    return re.sub(r"\s+#.*$", "", v).strip().strip('"').strip("'").replace(" ", "")


vals = {}
for line in open(os.path.join(os.path.dirname(__file__), "..", ".env")):
    k, _, v = line.partition("=")
    if k.strip() in NAMES:
        vals[k.strip()] = clean(v)
missing = [n for n in NAMES if not vals.get(n)]
if missing:
    sys.exit("missing in .env: " + ", ".join(missing))
if vals["ALPACA_BASE_URL"] != "https://paper-api.alpaca.markets":
    sys.exit("ALPACA_BASE_URL is not the paper URL; refusing")

token = getpass.getpass("GitHub token (hidden): ").strip()
h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
r = httpx.get(f"https://api.github.com/repos/{REPO}/actions/secrets/public-key", headers=h, timeout=30)
if r.status_code != 200:
    sys.exit(f"could not read the repository key: HTTP {r.status_code} (token needs the 'repo' scope)")
key = r.json()
box = public.SealedBox(public.PublicKey(key["key"].encode(), encoding.Base64Encoder()))
for name in NAMES:
    enc = base64.b64encode(box.encrypt(vals[name].encode())).decode()
    p = httpx.put(f"https://api.github.com/repos/{REPO}/actions/secrets/{name}", headers=h, timeout=30,
                  json={"encrypted_value": enc, "key_id": key["key_id"]})
    print(f"{name}: {'saved' if p.status_code in (201, 204) else 'FAILED HTTP ' + str(p.status_code)}")
