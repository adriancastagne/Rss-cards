"""Candidate pool, scoring, and stratified selection.

Pool (rebuilt monthly):  SPARQL per domain -> pageviews -> per-domain regression of
ln(pageviews) on ln(sitelinks) -> residual. A strongly negative residual means the
subject is less familiar than its canonicity predicts: the target zone.
"""

import json
import math
import random
from datetime import date, datetime, timedelta, timezone

from . import config, sources as S


# ---------------- pool construction ----------------

def _ols(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs) or 1e-9
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def _z(vals):
    n = len(vals)
    m = sum(vals) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / max(n - 1, 1)) or 1.0
    return [(v - m) / sd for v in vals]


def score_pool(cands):
    """Add canonicity/familiarity statistics within each domain."""
    by_domain = {}
    for c in cands:
        by_domain.setdefault(c["domain"], []).append(c)
    for group in by_domain.values():
        xs = [math.log(c["sitelinks"]) for c in group]
        ys = [math.log(c["pageviews"] + 1) for c in group]
        a, b = _ols(xs, ys)
        resid = [y - (a + b * x) for x, y in zip(xs, ys)]
        cz, rz = _z(xs), _z(resid)
        ranked = sorted(range(len(group)), key=lambda i: xs[i])
        for rank, i in enumerate(ranked):
            group[i]["canon_pct"] = 100 * rank / max(len(group) - 1, 1)
        for c, r, z1, z2 in zip(group, resid, cz, rz):
            c["residual"], c["canon_z"], c["obscurity_z"] = r, z1, -z2
    return cands


def _year_month_day(entity, props):
    for p in props:
        for v in S.claim_values(entity, p):
            if "time" in v:
                return S.parse_time(v)
    return None


def _country_region(country_qid, countries):
    if not country_qid:
        return "unknown"
    if country_qid in config.WEST:
        return "west"
    if country_qid in config.EAST_EUROPE:
        return "elsewhere"
    ent = countries.get(country_qid, {})
    conts = {v.get("qid") for v in S.claim_values(ent, "P30")}
    if not conts:
        return "unknown"
    if config.EUROPE in conts and len(conts) == 1:
        return "west"
    if config.NORTH_AMERICA in conts:
        return "elsewhere"  # US and Canada are already in WEST
    return "elsewhere"


def _first_qid(entity, props):
    for p in props:
        for v in S.claim_values(entity, p):
            if "qid" in v:
                return v["qid"]
    return None


def describe(entity, domain, people, countries):
    """Reduce a Wikidata entity to the attributes selection needs."""
    is_person = domain in config.PERSON_DOMAINS
    creator = None if is_person else _first_qid(entity, config.CREATOR_PROPS)
    cent_src = None
    if is_person:
        b = _year_month_day(entity, ["P569"])
        d = _year_month_day(entity, ["P570"])
        if b:
            fl = b[0] + 35
            cent_src = min(fl, d[0]) if d else fl
        elif d:
            cent_src = d[0]
    else:
        t = _year_month_day(entity, config.DATE_PROPS)
        cent_src = t[0] if t else None
    century = None if cent_src is None else ((cent_src - 1) // 100 + 1 if cent_src > 0 else -((-cent_src - 1) // 100 + 1))

    country = _first_qid(entity, ["P27"] if is_person else config.COUNTRY_PROPS)
    if not country and creator:
        country = _first_qid(people.get(creator, {}), ["P27"])
    links = {v["qid"] for p in config.LINK_PROPS for v in S.claim_values(entity, p) if "qid" in v}
    if creator:
        links.add(creator)
        links |= {v["qid"] for p in config.LINK_PROPS for v in S.claim_values(people.get(creator, {}), p) if "qid" in v}
    anniv = []
    for p in config.ANNIV_PROPS:
        for v in S.claim_values(entity, p)[:1]:
            if "time" in v:
                y, m, d, prec = S.parse_time(v)
                if prec >= 11:
                    anniv.append([p, y, m, d])
    return {
        "century": century, "country": country,
        "region": _country_region(country, countries),
        "creator_qid": creator, "links": sorted(links), "anniversaries": anniv,
        "part_of": sorted({v["qid"] for v in S.claim_values(entity, "P361") if "qid" in v}),
        "has_image": bool(S.claim_values(entity, "P18")) or bool(S.claim_values(entity, "P3634"))
                     or bool(S.claim_values(entity, "P4610")),
    }


def build_pool(log=print, cache_path=None, quick=False):
    sample = config.QUICK_SAMPLE_PER_DOMAIN if quick else config.PAGEVIEW_SAMPLE_PER_DOMAIN
    cands, seen = [], set()
    for domain, queries in config.DOMAINS.items():
        rows = []
        for query in (queries if isinstance(queries, list) else [queries]):
            try:
                rows += S.sparql(query)
            except Exception as e:  # a timeout in one query should not stop the run
                log(f"pool: {domain}: a query FAILED ({e!r}); continuing")
        if not rows:
            log(f"pool: {domain}: no rows; domain skipped this cycle")
            continue
        # Drop the very top (household names), then take a seeded random sample of the rest, so the pool
        # spans the full range of canonicity instead of only the most-viewed subjects.
        rows.sort(key=lambda r: -int(r["sl"]))
        rows = rows[int(len(rows) * config.POOL_SKIP_TOP):]
        random.Random(f"{config.POOL_VERSION}-{date.today():%Y-%m}-{domain}").shuffle(rows)
        n = 0
        for r in rows:
            q = S.qid(r["item"])
            if q in seen:
                continue
            seen.add(q)
            title = r["article"].split("/wiki/", 1)[1]
            from urllib.parse import unquote
            cands.append({"qid": q, "domain": domain, "sitelinks": int(r["sl"]),
                          "enwiki": unquote(title).replace("_", " ")})
            n += 1
            if n >= sample:
                break
        log(f"pool: {domain}: {n} candidates (of {len(rows)} above threshold)")
    cache = {}
    if cache_path:
        try:
            with open(cache_path) as f:
                cache = json.load(f)
            if cache.get("_month") != date.today().strftime("%Y-%m"):
                cache = {}
        except (FileNotFoundError, ValueError):
            cache = {}
    cache["_month"] = date.today().strftime("%Y-%m")
    for i, c in enumerate(cands):
        if c["enwiki"] not in cache:
            try:
                cache[c["enwiki"]] = S.pageviews_12m(c["enwiki"])
            except Exception as e:
                log(f"pool: pageviews failed for {c['enwiki']!r} ({e!r}); candidate dropped")
                cache[c["enwiki"]] = None
        c["pageviews"] = cache[c["enwiki"]]
        if i % 200 == 0:
            log(f"pool: pageviews {i}/{len(cands)}")
            if cache_path:
                with open(cache_path, "w") as f:
                    json.dump(cache, f)
    if cache_path:
        with open(cache_path, "w") as f:
            json.dump(cache, f)
    cands = [c for c in cands if c["pageviews"] is not None]
    ents = S.entities([c["qid"] for c in cands], props="claims")
    prelim = {}
    for c in cands:
        e = ents.get(c["qid"], {})
        prelim[c["qid"]] = (_first_qid(e, config.CREATOR_PROPS), e)
    people = S.entities([p for p, _ in prelim.values() if p], props="claims")
    ctry = set()
    for c in cands:
        e = ents.get(c["qid"], {})
        for p in ["P27", "P495", "P17"]:
            ctry |= {v["qid"] for v in S.claim_values(e, p) if "qid" in v}
    for e in people.values():
        ctry |= {v["qid"] for v in S.claim_values(e, "P27") if "qid" in v}
    countries = S.entities(sorted(ctry), props="claims")
    for c in cands:
        c.update(describe(ents.get(c["qid"], {}), c["domain"], people, countries))
    cands = [c for c in cands if c["has_image"]]
    score_pool(cands)
    return {"built": date.today().isoformat(), "version": config.POOL_VERSION, "quick": quick, "candidates": cands}


def load_or_build_pool(path, log=print, force=False, quick=False):
    try:
        with open(path) as f:
            pool = json.load(f)
        age = (date.today() - date.fromisoformat(pool["built"])).days
        # A quick pool is replaced by a full one as soon as a non-quick run starts.
        if not force and age <= config.POOL_MAX_AGE_DAYS and pool.get("version") == config.POOL_VERSION and (quick or not pool.get("quick")):
            return pool
    except (FileNotFoundError, KeyError, ValueError):
        pass
    pool = build_pool(log, cache_path=str(path).replace("pool.json", "pageviews_cache.json"), quick=quick)
    with open(path, "w") as f:
        json.dump(pool, f, ensure_ascii=False)
    return pool


# ---------------- scoring and constraints ----------------

def anniversary_bonus(cand, pub_date):
    best, note = 0.0, None
    week = {pub_date + timedelta(days=i) for i in range(7)}
    for prop, y, m, d in cand.get("anniversaries", []):
        for day in week:
            if (day.month, day.day) == (m, d):
                years = day.year - y
                if years <= 0:
                    continue
                bonus = config.W_ANNIV_ROUND if years % 25 == 0 else config.W_ANNIV
                if bonus > best:
                    best, note = bonus, {"prop": prop, "years": years, "date": day.isoformat()}
    return best, note


def link_bonus(cand, recent_cards):
    mine = set(cand.get("links", [])) | {cand["qid"]}
    for r in recent_cards:
        theirs = set(r.get("links", [])) | {r["qid"]}
        if cand["qid"] in theirs or r["qid"] in mine or (mine & theirs) - {None}:
            shared = sorted(((mine & theirs) | ({r["qid"]} & mine) | ({cand["qid"]} & theirs)))
            return config.W_LINK, {"qid": r["qid"], "title": r["title"], "via": shared[:3]}
    return 0.0, None


def admissible(cand, window_cards):
    """Would adding cand keep the last WINDOW cards within every stratum rule?"""
    w = window_cards[-(config.WINDOW - 1):] + [cand]
    if sum(c["domain"] == cand["domain"] for c in w) > config.DOMAIN_CAP:
        return False, "domain cap"
    if sum(c["century"] == cand["century"] for c in w) > config.CENTURY_CAP:
        return False, "century cap"
    need = math.floor(config.NONWEST_SHARE * len(w) + 1e-9)
    if sum(c["region"] == "elsewhere" for c in w) < need:
        return False, "non-West share"
    return True, None


def same_series(a, b):
    pa, pb = set(a.get("part_of", [])), set(b.get("part_of", []))
    return bool(pa & pb) or a["qid"] in pb or b["qid"] in pa


def rank(pool, published, window_cards, recent60, pub_date, relax=0):
    """relax 0 = full rules; 1 = double the pageview cap, no canon floor; 2 = also allow series/creator repeats.
    Stratum rules (domain/century/region) are never relaxed."""
    out = []
    near = window_cards[-config.SAME_CREATOR_HARD_WINDOW:]
    near_creators = {c.get("creator_qid") for c in near if c.get("creator_qid")}
    cutoff = (pub_date - timedelta(days=config.LINK_MIN_AGE_DAYS)).isoformat()
    old_recent = [r for r in recent60 if r["published_at"][:10] <= cutoff]
    for c in pool["candidates"]:
        if c["qid"] in published or (relax < 1 and c.get("canon_pct", 0) < config.MIN_CANON_PERCENTILE):
            continue
        if c["pageviews"] > config.PAGEVIEW_CAP * (2 if relax >= 1 else 1):
            continue
        if relax < 2 and (c.get("creator_qid") in near_creators or any(same_series(c, w) for w in window_cards[-config.WINDOW:])):
            continue
        ok, why = admissible(c, window_cards)
        if not ok:
            continue
        ab, anote = anniversary_bonus(c, pub_date)
        lb, lnote = link_bonus(c, old_recent)
        s = config.W_CANON * c["canon_z"] + config.W_OBSCURITY * c["obscurity_z"] + ab + lb
        out.append({**c, "score": round(s, 3), "anniversary": anote, "linked_to": lnote})
    out.sort(key=lambda c: -c["score"])
    return out


def rank_relaxing(pool, published, window_cards, recent60, pub_date, log=print):
    for relax in (0, 1, 2):
        ranked = rank(pool, published, window_cards, recent60, pub_date, relax)
        if ranked:
            if relax:
                log(f"selection: relaxed soft rules to level {relax}")
            return ranked
    return []
