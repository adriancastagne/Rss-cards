"""Editorial and technical configuration. Every tunable lives here."""

import os

USER_AGENT = os.environ.get(
    "CARDS_USER_AGENT",
    "culture-cards/1.0 (https://github.com/; RSS curation bot) python-urllib",
)
FEED_BASE_URL = os.environ.get("FEED_BASE_URL", "https://example.github.io/culture-cards").rstrip("/")
FEED_TITLE = "Culture Cards"
FEED_DESCRIPTION = (
    "One work, idea, or figure from art, music, literature, philosophy, science, "
    "or architecture: why it matters and what to notice, with sources."
)
FEED_MAX_ITEMS = 50

ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

# ---- Stratification (applies to every window of WINDOW consecutive cards) ----
WINDOW = 30
DOMAIN_CAP = 7          # floor(25% of 30)
CENTURY_CAP = 6         # 20% of 30
NONWEST_SHARE = 0.30    # at least 9 of 30
LINK_LOOKBACK_DAYS = 60
POOL_MAX_AGE_DAYS = 28  # rebuild the candidate pool monthly

# ---- Scoring weights ----
W_CANON = 1.0           # z-score of ln(sitelinks)
W_OBSCURITY = 0.8       # negative z-score of pageview residual
W_LINK = 0.75           # linked to a card from the last 60 days
W_ANNIV = 0.6           # anniversary within the publication week
W_ANNIV_ROUND = 1.2     # ... and it is a multiple of 25 years
W_SAME_CREATOR = -1.5   # same creator in the current window
MIN_CANON_PERCENTILE = 40
PAGEVIEW_CAP = 60000      # English views / year; above this a subject is too familiar
POOL_SKIP_TOP = 0.03      # fraction of the best-known subjects left out of the sample
POOL_VERSION = 3          # bump to force a pool rebuild
LINK_MIN_AGE_DAYS = 7     # a "connection" bonus only counts against cards at least this old
SAME_CREATOR_HARD_WINDOW = 6  # no repeat creator within this many cards
PAGEVIEW_SAMPLE_PER_DOMAIN = 200
QUICK_SAMPLE_PER_DOMAIN = 30   # --quick: tiny pool for a fast first card
SHORTLIST = 40

# ---- Domains: stage-1 SPARQL returns ?item ?sl ?article (English Wikipedia URL) ----
_EN = "?article schema:about ?item; schema:isPartOf <https://en.wikipedia.org/> ."
DOMAINS = {
    "art": [f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  ?item wdt:P31 wd:{cls}; wikibase:sitelinks ?sl.
  FILTER(?sl >= 15)
  MINUS {{ VALUES ?bad {{ wd:Q4989906 wd:Q5003624 }} ?item wdt:P31 ?bad. }}
  {_EN}
}} LIMIT 3000""" for cls in ("Q3305213", "Q860861", "Q93184", "Q11060274")],
    "music": f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  ?item wdt:P86 ?composer; wikibase:sitelinks ?sl.
  FILTER(?sl >= 12)
  MINUS {{ VALUES ?x {{ wd:Q11424 wd:Q5398426 wd:Q7889 wd:Q482994 wd:Q134556 wd:Q7366 wd:Q24862 wd:Q506240 }} ?item wdt:P31 ?x. }}
  {_EN}
}} LIMIT 4000""",
    "literature": [f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  ?item wdt:P31 wd:{cls}; wikibase:sitelinks ?sl.
  FILTER(?sl >= 20)
  ?item wdt:P50 ?author.
  {_EN}
}} LIMIT 3000""" for cls in ("Q7725634", "Q5185279", "Q8261", "Q25379", "Q49084")],
    "philosophy": f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  ?item wdt:P31 wd:Q5; wdt:P106 wd:Q4964182; wikibase:sitelinks ?sl.
  FILTER(?sl >= 30)
  {_EN}
}} LIMIT 4000""",
    "science": f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  VALUES ?occ {{ wd:Q169470 wd:Q593644 wd:Q170790 wd:Q864503 wd:Q11063 wd:Q18805 wd:Q39631 }}
  ?item wdt:P31 wd:Q5; wdt:P106 ?occ; wikibase:sitelinks ?sl.
  FILTER(?sl >= 30)
  MINUS {{ ?item wdt:P106 wd:Q4964182 }}
  {_EN}
}} LIMIT 4000""",
    "architecture": f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  {{ ?item wdt:P84 ?architect. }} UNION
  {{ VALUES ?cls {{ wd:Q44539 wd:Q16970 wd:Q32815 wd:Q16560 wd:Q23413 wd:Q199451 wd:Q12518 }}
     ?item wdt:P31 ?cls; wdt:P1435 ?heritage. }}
  ?item wikibase:sitelinks ?sl; wdt:P18 ?img.
  FILTER(?sl >= 25)
  {_EN}
}} LIMIT 4000""",
}
# Aphorisms: authors who died before 1955 (public domain in most countries) with an
# English Wikiquote page. The aphorism itself is chosen later from that page.
DOMAINS["aphorism"] = [f"""
SELECT DISTINCT ?item ?sl ?article WHERE {{
  ?item wdt:P31 wd:Q5; wdt:P106 wd:{occ}; wdt:P570 ?died; wikibase:sitelinks ?sl.
  FILTER(?died < "1955-01-01T00:00:00Z"^^xsd:dateTime && ?sl >= 20)
  ?wq schema:about ?item; schema:isPartOf <https://en.wikiquote.org/> .
  {_EN}
}} LIMIT 3000""" for occ in ("Q36180", "Q4964182", "Q6625963", "Q49757")]
# philosophers who are also aphorists are claimed by "aphorism" first (dedupe is first-come)
DOMAINS = {k: DOMAINS[k] for k in ("art", "music", "literature", "aphorism", "philosophy", "science", "architecture")}
PERSON_DOMAINS = {"philosophy", "science", "aphorism"}
APHORISM_MAX_WORDS = 45
WIKIQUOTE_CUT = ("== Disputed", "== Misattributed", "== Quotes about", "== Attributed", "== See also",
                 "== External links", "== Notes", "== References", "== Further reading", "== Footnotes")
REVIEW_BATCH_FIRST = 5
REVIEW_BATCH_NEXT = 10

# ---- Region ----
# "Outside Western Europe and North America": North America here means the US and
# Canada (the Western canon), so Mexico, Central America and the Caribbean count as
# outside. Country -> region uses this list first, then the country's continent (P30).
WEST = {
    "Q30", "Q16", "Q145", "Q27", "Q142", "Q183", "Q55", "Q31", "Q32", "Q39", "Q40",
    "Q38", "Q29", "Q45", "Q35", "Q20", "Q34", "Q33", "Q189", "Q235", "Q347", "Q238",
    "Q161885", "Q179876", "Q22", "Q21", "Q25", "Q70972", "Q12548", "Q170072",
    "Q27306", "Q43287", "Q41304", "Q7318", "Q713750", "Q28513", "Q131964",
    "Q4948", "Q148540", "Q170174", "Q172579", "Q174193",
}
EAST_EUROPE = {
    "Q159", "Q34266", "Q15180", "Q36", "Q213", "Q33946", "Q28", "Q218", "Q219",
    "Q403", "Q224", "Q215", "Q212", "Q184", "Q37", "Q211", "Q191", "Q41", "Q12560",
    "Q36704", "Q230", "Q399", "Q225", "Q214", "Q221", "Q222", "Q217", "Q43",
    "Q83286", "Q12544",
}
EUROPE, NORTH_AMERICA = "Q46", "Q49"

# ---- Licences accepted for reuse (Commons LicenseShortName, case-insensitive) ----
LICENSE_OK_PREFIXES = ("public domain", "pd", "cc0", "cc by ", "cc-by ", "cc by-sa", "cc-by-sa", "cc by 4", "cc by 3", "cc by 2")
LICENSE_BLOCK = ("nc", "nd", "fair use", "non-free", "copyrighted")

# ---- Properties ----
DATE_PROPS = ["P571", "P577", "P1191"]          # inception, publication, first performance
CREATOR_PROPS = ["P170", "P86", "P50", "P84", "P61"]
COUNTRY_PROPS = ["P495", "P17"]                  # origin, then location country
LINK_PROPS = ["P737", "P361", "P941", "P144", "P135", "P1066", "P802"]
FACT_PROPS = {
    "P31": "instance of", "P170": "creator", "P86": "composer", "P50": "author",
    "P84": "architect", "P87": "librettist", "P571": "inception", "P577": "publication date",
    "P1191": "first performance", "P569": "born", "P570": "died", "P19": "place of birth",
    "P20": "place of death", "P27": "citizenship", "P495": "country of origin",
    "P17": "country", "P131": "located in", "P276": "location", "P195": "collection",
    "P180": "depicts", "P186": "material", "P136": "genre", "P135": "movement",
    "P149": "architectural style", "P921": "main subject", "P407": "language",
    "P826": "tonality", "P870": "instrumentation", "P88": "commissioned by",
    "P144": "based on", "P941": "inspired by", "P737": "influenced by",
    "P361": "part of", "P800": "notable work", "P101": "field of work",
    "P1066": "student of", "P802": "student", "P166": "award received",
    "P106": "occupation", "P2048": "height", "P2049": "width", "P2610": "thickness",
    "P1436": "collection or exhibition size", "P793": "significant event",
    "P1343": "described by source", "P140": "religion",
}
ANNIV_PROPS = ["P569", "P570", "P571", "P577", "P1191"]

PRIMARY_SOURCES = {
    "P839": ("IMSLP score", "https://imslp.org/wiki/{}"),
    "P3634": ("The Met object record", "https://www.metmuseum.org/art/collection/search/{}"),
    "P4610": ("Art Institute of Chicago record", "https://www.artic.edu/artworks/{}"),
    "P724": ("Internet Archive", "https://archive.org/details/{}"),
    "P2034": ("Project Gutenberg text", "https://www.gutenberg.org/ebooks/{}"),
    "P1938": ("Project Gutenberg works", "https://www.gutenberg.org/ebooks/author/{}"),
    "P373": ("Wikimedia Commons category", "https://commons.wikimedia.org/wiki/Category:{}"),
}
