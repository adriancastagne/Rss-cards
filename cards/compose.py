"""Turn a selected candidate into a finished, sourced card.

Fact sheet: every statement the card may rely on, keyed by its source
(wd:P571 = Wikidata inception; met:medium = The Met's record; ...).
The writer (an editorial override or the Claude API) must cite keys for each
sentence, and validate() rejects any card that cites a missing key, mentions a
number absent from the sheet, or exceeds 150 words.
"""

import json
import os
import re
import urllib.request
from pathlib import Path

from . import config, sources as S

STYLE = (Path(__file__).resolve().parent.parent / "STYLE.md").read_text()
MAX_WORDS = 150


# ---------------- fact sheet ----------------

def _value_text(v, labels):
    if "qid" in v:
        return labels.get(v["qid"])
    if "time" in v:
        return S.format_time(v)
    if "amount" in v:
        unit = labels.get(v["unit"], "") if v.get("unit") else ""
        return f"{v['amount']} {unit}".strip()
    return v.get("text") or v.get("string")


def fact_sheet(entity, cand, extra_facts):
    refs = set()
    for p in config.FACT_PROPS:
        for v in S.claim_values(entity, p):
            if "qid" in v:
                refs.add(v["qid"])
            if v.get("unit"):
                refs.add(v["unit"])
    labels = {q: S.label(e) for q, e in S.entities(sorted(refs), props="labels").items()}
    facts = {"wd:label": S.label(entity), "wd:description": (entity.get("descriptions", {}).get("en") or {}).get("value")}
    for p, name in config.FACT_PROPS.items():
        vals = [t for t in (_value_text(v, labels) for v in S.claim_values(entity, p)[:8]) if t]
        if vals:
            facts[f"wd:{p}"] = f"{name}: " + "; ".join(vals)
    facts["wd:sitelinks"] = f"Wikipedia language editions: {cand['sitelinks']}"
    facts.update(extra_facts)
    if cand.get("anniversary"):
        a = cand["anniversary"]
        facts["calc:anniversary"] = f"{a['years']} years on {a['date']} since {config.FACT_PROPS.get(a['prop'], a['prop'])}"
    if cand.get("linked_to"):
        facts["ledger:linked"] = f"connected to the earlier card on {cand['linked_to']['title']}"
    return {k: v for k, v in facts.items() if v}


# ---------------- media and links ----------------

def find_media(entity):
    """Commons P18 first, then museum open access. Returns (media, extra_facts)."""
    extra = {}
    media = None
    for v in S.claim_values(entity, "P18")[:2]:
        media = S.commons_file(v["string"])
        if media:
            break
    for prop, fn in (("P3634", S.met_object), ("P4610", S.artic_object)):
        for v in S.claim_values(entity, prop)[:1]:
            m, f = fn(v["string"])
            extra.update(f)
            media = media or m
    return media, extra


def find_video(entity):
    for v in S.claim_values(entity, "P10")[:1]:
        f = S.commons_file(v["string"], width=800)
        if f:
            return f
    return None


def primary_links(entity):
    links = []
    ws = entity.get("sitelinks", {}).get("enwikisource")
    if ws:
        links.append(("Wikisource text", f"https://en.wikisource.org/wiki/{ws['title'].replace(' ', '_')}"))
    for prop, (name, tmpl) in config.PRIMARY_SOURCES.items():
        for v in S.claim_values(entity, prop)[:1]:
            raw = v.get("string") or ""
            links.append((name, tmpl.format(raw.replace(" ", "_"))))
    return links


# ---------------- title ----------------

def _year(entity, props):
    for p in props:
        for v in S.claim_values(entity, p)[:1]:
            if "time" in v:
                y = S.parse_time(v)[0]
                return f"{abs(y)} BCE" if y < 0 else str(y)
    return None


def make_title(entity, cand, labels):
    name = S.label(entity) or cand["enwiki"]
    if cand["domain"] in config.PERSON_DOMAINS:
        b, d = _year(entity, ["P569"]), _year(entity, ["P570"])
        span = f"{b or '?'}–{d}" if d else (f"born {b}" if b else "")
        return f"{name} ({span})" if span else name
    creator = labels.get(cand.get("creator_qid")) if cand.get("creator_qid") else None
    year = _year(entity, config.DATE_PROPS)
    tail = ", ".join(x for x in (creator, year) if x)
    return f"{name} — {tail}" if tail else name


# ---------------- writing ----------------

def _numbers(text):
    return set(re.findall(r"\d+(?:[.,]\d+)?", text))


def validate(draft, facts):
    errs = []
    for part in ("why", "notice"):
        p = draft.get(part) or {}
        if not p.get("text"):
            errs.append(f"missing {part}")
            continue
        if not p.get("sources"):
            errs.append(f"{part}: no sources cited")
        for k in p.get("sources", []):
            if k not in facts:
                errs.append(f"{part}: cites unknown key {k}")
    text = " ".join((draft.get(p) or {}).get("text", "") for p in ("why", "notice"))
    words = len(text.split())
    if words > MAX_WORDS:
        errs.append(f"{words} words > {MAX_WORDS}")
    sheet_numbers = set()
    for v in facts.values():
        sheet_numbers |= _numbers(str(v))
    stray = {n for n in _numbers(text) if n not in sheet_numbers}
    if stray:
        errs.append(f"numbers not in fact sheet: {sorted(stray)}")
    return errs


PROMPT = """You are writing one card for a curated cultural RSS feed.

STYLE GUIDE
{style}

SUBJECT: {title}
DOMAIN: {domain}

FACT SHEET (the only facts you may state; cite the keys you use):
{facts}

Return only JSON:
{{"why": {{"text": "...", "sources": ["key", ...]}},
  "notice": {{"text": "...", "sources": ["key", ...]}}}}
"""


def claude_write(title, domain, facts, feedback=None):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY not set and no editorial override exists")
    prompt = PROMPT.format(style=STYLE, title=title, domain=domain,
                           facts=json.dumps(facts, ensure_ascii=False, indent=1))
    if feedback:
        prompt += f"\nYour previous draft was rejected: {feedback}. Fix exactly these problems."
    body = json.dumps({"model": config.ANTHROPIC_MODEL, "max_tokens": 800,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        out = json.loads(r.read())
    text = "".join(b.get("text", "") for b in out["content"])
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0))


def write(title, domain, facts, qid, editorial_dir, log=print):
    override = Path(editorial_dir) / f"{qid}.json"
    if override.exists():
        draft = json.loads(override.read_text())
        errs = validate(draft, facts)
        if errs:
            log(f"editorial override {qid} fails validation: {errs}")
            return None
        return draft
    feedback = None
    for _ in range(3):
        draft = claude_write(title, domain, facts, feedback)
        errs = validate(draft, facts)
        if not errs:
            return draft
        feedback = "; ".join(errs)
        log(f"draft rejected for {qid}: {feedback}")
    return None


# ---------------- assembly ----------------

def build_card(cand, editorial_dir, published_at, log=print, check_links=True):
    entity = S.entities([cand["qid"]])[cand["qid"]]
    media, extra = find_media(entity)
    if not media:
        log(f"skip {cand['qid']}: no reusable image")
        return None
    labels = {}
    if cand.get("creator_qid"):
        labels = {q: S.label(e) for q, e in S.entities([cand["creator_qid"]], props="labels").items()}
    title = make_title(entity, cand, labels)
    facts = fact_sheet(entity, cand, extra)
    wiki = f"https://en.wikipedia.org/wiki/{cand['enwiki'].replace(' ', '_')}"
    links = [("Wikipedia", wiki), ("Wikidata", f"https://www.wikidata.org/wiki/{cand['qid']}")]
    links += primary_links(entity)
    video = find_video(entity)
    if check_links:
        if not S.url_ok(wiki) or not S.url_ok(media["url"]):
            log(f"skip {cand['qid']}: required link failed")
            return None
        links = [(n, u) for n, u in links if S.url_ok(u)]
        if video and not S.url_ok(video["page"]):
            video = None
    draft = write(title, cand["domain"], facts, cand["qid"], editorial_dir, log)
    if not draft:
        return None
    return {
        "qid": cand["qid"], "title": title, "domain": cand["domain"], "century": cand["century"],
        "region": cand["region"], "creator_qid": cand.get("creator_qid"), "links": cand.get("links", []),
        "sitelinks": cand["sitelinks"], "pageviews": cand["pageviews"], "residual": round(cand["residual"], 3),
        "score": cand["score"], "anniversary": cand.get("anniversary"), "linked_to": cand.get("linked_to"),
        "published_at": published_at, "wikipedia": wiki, "media": media, "video": video,
        "sources": links, "why": draft["why"], "notice": draft["notice"], "facts": facts,
    }
