"""取得まわりの共通部品。どの取得もキャッシュに残し、再実行で同じ問い合わせを繰り返さない。"""
import hashlib, json, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
CLEAN = ROOT / "data/clean"
HITU = "I111428342"  # OpenAlex: Hitotsubashi University
UA = {"User-Agent": "sds-advent-research-map/0.1"}


class OutOfBudget(Exception):
    """OpenAlex のキーなし枠（IP ごとの1日の予算）を使い切った。"""


def cached_json(url, cache_dir, key=None, data=None, headers=None, sleep=0.2):
    cache_dir = RAW / cache_dir
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = key or hashlib.sha1((url + json.dumps(data or "")).encode()).hexdigest()
    fn = cache_dir / f"{key}.json"
    if fn.exists():
        return json.loads(fn.read_text())
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={**UA, **(headers or {}), **({"Content-Type": "application/json"} if body else {})})
    for i in range(4):
        try:
            d = json.load(urllib.request.urlopen(req, timeout=60))
            fn.write_text(json.dumps(d))
            time.sleep(sleep)
            return d
        except urllib.error.HTTPError as e:
            msg = e.read()[:400].decode("utf-8", "replace")
            if e.code == 404:
                fn.write_text("null"); return None
            if e.code == 429 and "Insufficient budget" in msg:
                raise OutOfBudget(msg)
            print(f"  retry {i} {e.code} {msg[:120]}", file=sys.stderr)
            time.sleep(3 * (i + 1) ** 2)
        except Exception as e:  # noqa: BLE001
            print(f"  retry {i} {e}", file=sys.stderr); time.sleep(3 * (i + 1))
    return None


def openalex(params, key):
    import os
    p = dict(params)
    keyfile = ROOT / ".openalex_key"  # 1行にキーだけ。git には入れない
    api_key = os.environ.get("OPENALEX_API_KEY") or (keyfile.read_text().strip() if keyfile.exists() else "")
    if api_key:
        p["api_key"] = api_key
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(p)
    return cached_json(url, "openalex_cache", key=key)


def norm(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"[^\w]+", " ", s).strip()


def title_sim(a, b):
    import difflib
    return difflib.SequenceMatcher(None, norm(a), norm(b)).ratio()


def oa_abstract(w):
    ii = (w or {}).get("abstract_inverted_index") or {}
    pos = sorted((p, t) for t, ps in ii.items() for p in ps)
    return " ".join(t for _, t in pos)


def strip_jats(s):
    s = re.sub(r"<jats:title>.*?</jats:title>", " ", s or "", flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def is_japanese(s):
    return bool(re.search(r"[぀-ヿ一-鿿]", s or ""))
