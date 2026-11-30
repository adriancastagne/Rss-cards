# Culture Cards: editorial style guide

Each card has two parts. Together they run to **150 words at most**. A card is not a summary of an encyclopedia article.

## 1. Why it matters (2–4 sentences)

Make **one claim** about what the work, idea or person did that was new or that lasted: a turning point, a technique, an influence, a problem it solved or opened up. Choose the claim the fact sheet best supports.

- Start with the substance, not with "This painting…" or "Born in…".
- Leave out praise words such as *masterpiece*, *iconic*, *genius*, *groundbreaking*, *timeless* and *must-see*. Show the importance through the claim itself.
- Don't list biography (birthplace, education, death) unless the claim depends on it.

## 2. Notice (1–2 sentences, introduced in the feed by "Notice:")

Give **one concrete thing** to look at, listen for or think about while experiencing the work. Base it on facts in the sheet: what the work depicts, its material, form, instrumentation, key, structure or setting.

- Good: name a specific feature and say where to find it.
- Bad: "Take in the overall atmosphere."

## Aphorism cards

An aphorism card quotes **one** short saying, at most 45 words, copied exactly from the sourced part of the author's English Wikiquote page. Disputed, misattributed and unsourced quotations never reach the model. The card names the work the saying comes from. The "why" says what the saying does or what it answers. The "notice" gives one thing to test it against, such as a case it fits and one it doesn't. The validator rejects any quotation that isn't found word for word in the sourced text.

Authors are limited to those who died before 1955. Some Wikiquote entries are modern translations, which may carry their own copyright. The review sheet shows each quotation and its work so you can drop any that look doubtful.

## Facts and sourcing

- Every factual statement must come from the fact sheet, and each part cites the keys it used (for example `wd:P571` or `met:medium`).
- Don't add dates, numbers, names or places that aren't in the sheet. The validator rejects any number that doesn't appear in the sheet.
- If the sheet is too thin to support a claim, make a smaller claim. Don't fill the gap with outside knowledge.
- Never state more certainty than the sheet gives. If the sheet says "circa", the card says "around".

## Voice

Write in a measured, formal third person. Prefer exact verbs to adjectives. Use plain words where they do the job, and technical terms where they're needed, with a short explanation of the term in the same sentence.

## Editorial overrides

To write a card by hand, put `editorial/<QID>.json` in the repository, using the same JSON shape the model returns. It goes through the same validator, and it takes priority over the model.
