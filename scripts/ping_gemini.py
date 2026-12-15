import os, httpx, json
from dotenv import load_dotenv
load_dotenv(".env", override=True)
m = os.environ["GEMINI_MODEL"]
r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
  headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=60,
  json={"contents":[{"parts":[{"text":"Reply with JSON {\"ok\": true}"}]}],
        "generationConfig":{"responseMimeType":"application/json"}})
print(r.status_code, (r.json().get("usageMetadata") if r.is_success else r.text[:200]))
