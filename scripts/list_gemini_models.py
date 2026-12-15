import os, httpx
from dotenv import load_dotenv
load_dotenv(".env", override=True)
r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
              headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=15)
print(r.status_code)
for m in r.json().get("models", []):
    if "generateContent" in m.get("supportedGenerationMethods", []) and "flash" in m["name"]:
        print(m["name"].split("/")[1])
