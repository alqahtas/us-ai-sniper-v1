"""Read-only provider smoke test; never logs credentials or response bodies."""
import os
import urllib.request
import urllib.error

PROVIDERS = (
    ("OpenAI", "OPENAI_API_KEY", "https://api.openai.com/v1/models"),
    ("Unusual Whales", "UNUSUAL_WHALES_API_KEY", "https://api.unusualwhales.com/api/stock/SPX/flow-per-strike"),
)

def check(key, url, opener=urllib.request.urlopen):
    token = os.environ.get(key)
    if not token:
        return "MISSING"
    try:
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
        with opener(req, timeout=15) as response:
            return str(response.status)
    except urllib.error.HTTPError as exc:
        return str(exc.code)
    except Exception as exc:
        return type(exc).__name__

def main():
    results = [(name, check(key, url)) for name, key, url in PROVIDERS]
    for name, status in results:
        print(f"{name}: {status}", flush=True)
    return int(any(status != "200" for _, status in results))

if __name__ == "__main__":
    raise SystemExit(main())
