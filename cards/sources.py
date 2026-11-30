"""Network access to Wikidata, Wikimedia, Commons and museum open-access APIs.

Everything returns plain dicts; nothing here makes editorial decisions.
"""

import html
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import config

_last_call = {}


def _get(url, params=None, accept="application/json", host_delay=0.15, retries=6):
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    host = urllib.parse.urlparse(url).netloc
    wait = host_delay - (time.time() - _last_call.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    for attempt in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": accept})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                _last_call[host] = time.time()
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            _last_call[host] = time.time()
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                retry_after = e.headers.get("Retry-After", "")
                time.sleep(min(int(retry_after) if retry_after.isdigit() else 15 * 2 ** attempt, 60))
                continue
            raise
        except (http.client.IncompleteRead, json.JSONDecodeError, TimeoutError, ConnectionError):
            if attempt < retries - 1:
                time.sleep(20 * (attempt + 1))
                continue
            raise
        except urllib.error.URLError:
            if attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise


# ---------- Wikidata ----------

def sparql(query):
    data = _get("https://query.wikidata.org/sparql", {"query": query, "format": "json"},
                accept="application/sparql-results+json", host_delay=2.0, retries=3)
    return [{k: v["value"] for k, v in row.items()} for row in data["results"]["bindings"]]


def qid(uri):
    return uri.rsplit("/", 1)[-1]


def entities(qids, props="labels|descriptions|claims|sitelinks"):
    """Fetch entities in batches of 50 via wbgetentities."""
    out = {}
    qids = [q for q in dict.fromkeys(qids) if q]
    for i in range(0, len(qids), 50):
        data = _get("https://www.wikidata.org/w/api.php", {
            "action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": props,
            "languages": "en", "format": "json", "formatversion": 2,
        })
        out.update((data or {}).get("entities", {}))
    return out


def label(entity):
    return (entity.get("labels", {}).get("en") or {}).get("value")


def claim_values(entity, prop):
    """Return simplified main-snak values for a property, best rank first."""
    claims = entity.get("claims", {}).get(prop, [])
    preferred = [c for c in claims if c.get("rank") == "preferred"]
    vals = []
    for c in (preferred or [c for c in claims if c.get("rank") != "deprecated"]):
        snak = c.get("mainsnak", {})
        if snak.get("snaktype") != "value":
            continue
        dv = snak["datavalue"]
        t, v = dv["type"], dv["value"]
        if t == "wikibase-entityid":
            vals.append({"qid": v["id"]})
        elif t == "time":
            vals.append({"time": v["time"], "precision": v["precision"]})
        elif t == "quantity":
            unit = v.get("unit", "1").rsplit("/", 1)[-1]
            vals.append({"amount": v["amount"].lstrip("+"), "unit": None if unit == "1" else unit})
        elif t == "monolingualtext":
            vals.append({"text": v["text"]})
        else:
            vals.append({"string": v})
    return vals


def parse_time(v):
    """Wikidata time -> (year, month, day, precision). Month/day are None below day precision."""
    m = re.match(r"([+-])(\d+)-(\d\d)-(\d\d)", v["time"])
    sign, y, mo, d = m.groups()
    year = int(y) * (-1 if sign == "-" else 1)
    p = v["precision"]
    return year, (int(mo) if p >= 10 else None), (int(d) if p >= 11 else None), p


def format_time(v):
    year, mo, d, p = parse_time(v)
    era = " BCE" if year < 0 else ""
    y = abs(year)
    if p >= 11:
        return f"{date(2000, mo, d).strftime('%-d %B')} {y}{era}"
    if p == 10:
        return f"{date(2000, mo, 1).strftime('%B')} {y}{era}"
    if p == 9:
        return f"{y}{era}"
    if p == 8:
        return f"{y}s{era}"
    if p == 7:
        c = (y - 1) // 100 + 1
        return f"{c}th century{era}"
    return f"{y}{era}"


# ---------- Wikimedia pageviews ----------

def pageviews_12m(title, today=None):
    today = today or date.today()
    end = date(today.year, today.month, 1)
    start = date(end.year - 1, end.month, 1)
    t = urllib.parse.quote(title.replace(" ", "_"), safe="")
    data = _get(
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
        f"{t}/monthly/{start:%Y%m%d}00/{end:%Y%m%d}00", host_delay=0.25, retries=3)
    return sum(i["views"] for i in (data or {}).get("items", []))


# ---------- Commons ----------

def _strip(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return html.unescape(re.sub(r"\s+", " ", s)).strip()


def license_ok(short_name):
    s = (short_name or "").lower()
    if not s or any(re.search(rf"\b{b}\b", s) for b in config.LICENSE_BLOCK):
        return False
    return s.startswith(config.LICENSE_OK_PREFIXES) or "public domain" in s


def commons_file(filename, width=1200):
    """Return media info with TASL attribution, or None if the licence does not allow reuse."""
    data = _get("https://commons.wikimedia.org/w/api.php", {
        "action": "query", "titles": f"File:{filename}", "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": width,
        "format": "json", "formatversion": 2,
    })
    pages = (data or {}).get("query", {}).get("pages", [])
    if not pages or "imageinfo" not in pages[0]:
        return None
    ii = pages[0]["imageinfo"][0]
    md = {k: v.get("value") for k, v in ii.get("extmetadata", {}).items()}
    lic = _strip(md.get("LicenseShortName"))
    if md.get("NonFree") in ("true", True) or not license_ok(lic):
        return None
    return {
        "url": ii.get("thumburl") or ii["url"],
        "width": ii.get("thumbwidth") or ii.get("width"),
        "height": ii.get("thumbheight") or ii.get("height"),
        "mime": ii.get("mime"),
        "page": ii["descriptionurl"],
        "title": _strip(md.get("ObjectName")) or filename.rsplit(".", 1)[0],
        "author": _strip(md.get("Artist")) or "Unknown author",
        "source": ii["descriptionurl"],
        "license": lic,
        "license_url": md.get("LicenseUrl") or "https://commons.wikimedia.org/wiki/Commons:Licensing",
    }


# ---------- Museum open access ----------

def met_object(object_id):
    d = _get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}")
    if not d:
        return None, {}
    facts = {f"met:{k}": d[k] for k in ("title", "artistDisplayName", "objectDate", "medium",
                                         "dimensions", "culture", "period", "creditLine", "department")
             if d.get(k)}
    media = None
    if d.get("isPublicDomain") and d.get("primaryImage"):
        media = {"url": d.get("primaryImageSmall") or d["primaryImage"], "width": None, "height": None,
                 "mime": "image/jpeg", "page": d["objectURL"], "title": d.get("title") or "Untitled",
                 "author": d.get("artistDisplayName") or "Unknown artist",
                 "source": d["objectURL"], "license": "CC0 (The Met Open Access)",
                 "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"}
    return media, facts


def artic_object(object_id):
    d = _get(f"https://api.artic.edu/api/v1/artworks/{object_id}", {
        "fields": "id,title,artist_display,date_display,medium_display,dimensions,place_of_origin,"
                  "credit_line,is_public_domain,image_id"})
    d = (d or {}).get("data")
    if not d:
        return None, {}
    facts = {f"artic:{k}": d[k] for k in ("title", "artist_display", "date_display", "medium_display",
                                           "dimensions", "place_of_origin", "credit_line") if d.get(k)}
    media = None
    if d.get("is_public_domain") and d.get("image_id"):
        page = f"https://www.artic.edu/artworks/{d['id']}"
        media = {"url": f"https://www.artic.edu/iiif/2/{d['image_id']}/full/843,/0/default.jpg",
                 "width": 843, "height": None, "mime": "image/jpeg", "page": page,
                 "title": d.get("title") or "Untitled", "author": d.get("artist_display") or "Unknown artist",
                 "source": page, "license": "CC0 (Art Institute of Chicago)",
                 "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"}
    return media, facts


# ---------- Link check ----------

def url_ok(url):
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": config.USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 200:
                    return True
        except Exception:
            continue
    return False


# ---------- Wikiquote ----------

def wikiquote_page(title, limit=14000):
    """Plain text of an English Wikiquote page, cut before Disputed/Misattributed/'Quotes about'."""
    d = _get("https://en.wikiquote.org/w/api.php", {
        "action": "query", "prop": "extracts", "explaintext": 1, "exlimit": 1, "redirects": 1,
        "titles": title, "format": "json", "formatversion": 2})
    pages = (d or {}).get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing") or not pages[0].get("extract"):
        return None
    text = pages[0]["extract"]
    cut = min([i for i in (text.find(m) for m in config.WIKIQUOTE_CUT) if i != -1] or [len(text)])
    return {"text": text[:cut][:limit], "url": "https://en.wikiquote.org/wiki/" + urllib.parse.quote(pages[0]["title"].replace(" ", "_"))}
