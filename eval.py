"""Scores the extractor against the hidden ground truth (never used by the app)."""
import json, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from app import extract, normalise
D = Path("data"); rfx = json.load(open(D/"rfx.json")); truth = json.load(open(D/"ground_truth.json"))["vendors"]
def run(v):
    t=time.time(); e = extract.extract_vendor(rfx, D/"replies"/v); json.dump(e, open(D/"cache"/f"{v}.json","w"), indent=1)
    return v, e, time.time()-t
if "--cached" in sys.argv:
    ex = {v: json.load(open(D/"cache"/f"{v}.json")) for v in "ABCDE"}
else:
    with ThreadPoolExecutor(5) as pool:
        ex = {}
        for v, e, dt in pool.map(run, "ABCDE"): ex[v]=e; print(f"{v} extracted in {dt:.0f}s, {len(e['lines'])} lines")
n = normalise.normalise(rfx, ex)
for v in "ABCDE":
    tr = truth[v]["prices"]; rows = {r["item_id"]: r for r in n["rows"] if r["vendor_id"]==v}
    ok=wrong=miss=0; bad=[]
    for iid, p in tr.items():
        r = rows[iid]
        if r["price_inr"] is None: miss+=1; bad.append((iid,"MISSING",p)); continue
        if abs(r["price_inr"]-p)/p < 0.02: ok+=1
        else: wrong+=1; bad.append((iid, r["price_inr"], p))
    extra=[i for i,r in rows.items() if r["price_inr"] is not None and i not in tr]
    print(f"{v}: correct {ok}/{len(tr)}  wrong {wrong}  missed {miss}  quoted-but-should-be-missing {extra}  bad={bad[:6]}")
for x in n["vendors"]: print(x["vendor_id"], x["name"], x["lines_quoted"], "review", x["review_lines"], x["gate"], "|", x["gate_reasons"], "| disc", x["discount_pct"], x["discount_condition"], "| fr", x["freight"])
