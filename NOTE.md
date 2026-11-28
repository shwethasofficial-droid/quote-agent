# Kill the Quote Spreadsheet: what I built, decided, and left out

**Flow:** buyer drafts an RFx with a co-pilot -> RFx goes out (SMTP simulated) -> five vendors reply in five formats -> a multimodal model reads every file -> one normalised comparison (same lines, units, currency) with questionnaire answers and documents alongside -> buyer interrogates it in plain language down to an award decision.

**Demo:** corrugated packaging, 30 lines (about INR 4 crore), 5 vendors: messy Excel, PDF with the discount in a footnote and prices per 100 pcs, Word paragraph quoting 27 of 30 lines, angled phone photo of a USD rate card, and a one-line email ("Rs 42/kg for the 5-ply... rest same as last year, freight extra"). Plus a 10-question questionnaire and ISO certificates (one expired).

## Decisions and why
1. **The model reads; code does the maths.** Extraction returns the number as written, its unit as written, and a verbatim source quote. Unit and currency conversion is deterministic code. Every converted number is reproducible, and a model slip cannot silently change a price.
2. **Doubt is a feature, not an error state.** Each price carries confidence, a flag and a click-through to the exact source text and original file. Review flags are rule-based: implied INR/kg outside a plausible band (catches "per box" vs "per 100"), outliers vs other vendors, and "assumed" prices. Kaveri's "same as last year" lines are shown at 50% with the assumption spelled out, not quietly filled in.
3. **Gates are computed, not asserted.** "Quality cleared" = valid ISO certificate (read from the attachment, checked against the RFx due date) AND rejection rate within the RFx limit AND AQL accepted. A vendor who answered "ISO yes" with an expired certificate is not cleared, and the reason is shown.
4. **The analyst writes its own SQL.** No pre-computed answers and none of the demo questions are hardcoded. Every answer shows the queries it ran. After each answer, a **"Check before acting" panel is generated from the database** for every vendor mentioned (freight extra, CIF duty extra, USD at an assumed rate, conditional discounts, lead time vs RFx, coverage gaps). It exists because in testing the model once wrote "freight included" for a vendor who quoted CIF with duty extra. Prose can be wrong; the guard-rail reads the data.
5. **Nobody is forced into a template.** Files go to the model natively (PDF, image) or as text dumps (xlsx, docx, email).

## Measured
Against a hidden ground truth (eval.py, never read by the app): **147 of 147 prices correct** across all five formats, including the photo, the per-100 pricing and the 27-of-30 vendor, with the 3 unquoted lines correctly left empty. Caveat: one run, synthetic data I generated, so it shows the pipeline works, not that it generalises.

## The finding that matters
The headline result is "Pacific is cheapest on all 30 lines" (about 13% below last year). It is also the least trustworthy: CIF with customs duty and IGST extra, USD at an assumed rate, 35-day lead time vs 21 required, 30% advance. **Extraction was the solved part. Comparability (landed cost, conditional discounts, gate evidence) is where a buyer gets hurt**, and that is the part I'd invest in next.

## Deliberately left out
- Real email in/out (a mailbox connector); auth; multi-RFx; vendor-facing portal.
- **Landed cost:** duty, freight and GST are surfaced as flags, not modelled. Next step is a per-vendor landed-cost model.
- Conditional discounts are shown, not applied (they depend on the award).
- Human correction loop (buyer fixes a cell, system learns). Needed before production.
- Evaluation on real, messier vendor files and at scale; OCR-quality edge cases (handwriting, multi-page scans).
- Award optimisation under constraints (min/max split, capacity). The analyst does simple splits only.

## Operating notes
Runs on Gemini via the free tier, which allows about 20 requests/day per model; the client rotates across models on quota errors. A live demo with several people needs a paid key. Extraction results are cached so the grid loads instantly; "Re-read live" re-runs the model.
