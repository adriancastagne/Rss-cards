# Culture Cards

A curated RSS feed. Each card covers one work, idea or person from art, music, literature, philosophy, science or architecture. It pairs one well-supported claim with one concrete thing to notice, plus an image you're allowed to reuse and links to primary sources.

**Feed:** `https://<owner>.github.io/<repo>/feed.xml` · **Web page:** `https://<owner>.github.io/<repo>/` · **Balance report:** `.../balance.txt`

## How a card is chosen

1. **Candidate pool** (rebuilt every 28 days, stored in `data/pool.json`)
   - A Wikidata query per field finds the candidates. Art covers paintings, sculpture, drawings and prints. Music covers works with a composer, excluding film, TV, albums and songs. Literature covers literary works with an author. Philosophy and science cover people. Architecture covers buildings with an architect or a heritage designation.
   - Each candidate gets two measures:
     - *how established it is*: the number of Wikipedia language editions with an article on it;
     - *how familiar it is to the public*: its English Wikipedia pageviews over the last 12 months.
   - Within each field, familiarity is predicted from how established a subject is. The gap between prediction and reality is the *residual*. A negative residual means the subject is less familiar than its standing would predict, and those are the subjects the feed aims for.
2. **Ranking** (every run): 0.5 × establishment score + 1.0 × under-familiarity score. Bonuses go to subjects linked to a card from the last 60 days (through *influenced by*, *part of*, *inspired by*, *based on*, *movement*, *student of*, or the same creator), and to anniversaries that fall in the publishing week (a larger bonus for multiples of 25 years). A penalty discourages the same creator appearing twice within a window.
3. **Hard rules**, applied to every window of 30 consecutive cards:
   - no field above 7 cards (25%);
   - no century above 6 cards (20%);
   - at least 9 cards (30%) from outside Western Europe and North America (the US and Canada).
   - No subject ever repeats; the ledger in `data/ledger.sqlite` is checked every time.
4. **Building the card:**
   - **Image:** a Commons image whose licence is public domain, CC0, CC BY or CC BY-SA, with title, author, source and licence taken from the file's own metadata. If there isn't one, an open-access image from The Met or the Art Institute of Chicago. Candidates with no reusable image are skipped.
   - **Facts:** a fact sheet built from Wikidata and the museum's own record.
   - **Text:** written from that sheet alone (see `STYLE.md`) and checked automatically. Each part must cite keys from the sheet, every number must appear in the sheet, and the card must stay within 150 words.
   - **Links:** the Wikipedia article, Wikidata, and whichever primary sources exist (Wikisource, IMSLP, Gutenberg, The Met, the Art Institute of Chicago, the Internet Archive, Commons). A video, when there is one, appears as a thumbnail that links out rather than an embed, because most feed readers strip embedded video.
   - **Link check:** a link that doesn't return HTTP 200 is dropped. If the Wikipedia link or the image fails, the candidate is skipped.

## Review before publishing

While `review/mode.txt` says `on`, new cards are **staged**, not published. They are reserved, so the same subject can't be picked again, and they count toward the balance rules, but they are not in the feed.
- `review/pending.md` is the review sheet. It renders on GitHub, images included, and lists each card with its numbers, sources and (for aphorisms) the exact quotation and its work.
- To decide, write `review/decisions.json`: `{"id": 1, "approve": "all", "except": ["Q123"], "reject": ["Q456"]}`. Each `id` is applied once, so raise it each time. Approved cards are published and dated now. Anything in `except` or `reject` is dropped and never chosen again.
- Batch size: the first batch is 5, to calibrate the style. After that, batches of up to 10. Set `review/mode.txt` to `off` and scheduled runs publish straight to the feed.

## Aphorisms

A seventh field. Authors are those who died before 1955 with an English Wikiquote page. The model picks one saying from the sourced part of that page (disputed and misattributed quotations are cut off before it sees them), and the validator rejects any quotation that isn't found word for word in that text. Wikiquote entries may be modern translations with their own copyright, so check each aphorism on the review sheet.

## Checks on every run

- A link check over every URL in the feed.
- The balance report: field, century and region counts against the rules, plus how established vs. how familiar the chosen subjects are compared with the whole pool.
- The W3C Feed Validation Service, run on the deployed feed.

The run fails, and you're notified, if any of these fails.

## Setup

1. Add the repository secret `ANTHROPIC_API_KEY`.
2. Settings → Pages → *Deploy from a branch* → `main` / `/docs`.
3. Actions → *Publish card* → *Run workflow* with `count = 10`. This makes the first ten cards, dated a couple of days apart.
4. After that, it runs every Monday, Wednesday and Friday at 13:41 UTC. To change the schedule, edit the `cron` line in `.github/workflows/publish.yml`.

## Editorial control

- Write `editorial/<QID>.json` to use your own text for a subject. It must pass the same validator.
- To veto a subject, add a row to the ledger by hand, or delete the card and re-run with `--feed-only`.
- Every weight and threshold is in `cards/config.py`.

## Local use

```
python -m unittest discover -s tests -v   # offline tests: 200-card stratification simulation, validator, feed XML
python run.py --feed-only                  # rebuild feed and report from the ledger
```
