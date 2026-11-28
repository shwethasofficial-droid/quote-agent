"""Deterministic normalisation + trust checks. The LLM reads documents; this code does the arithmetic,
so every converted number is reproducible and every doubt is surfaced as an explicit flag."""
from statistics import median

DEFAULT_SETTINGS = {"fx_usd_inr": 84.0, "apply_discounts": False, "kg_min": 20.0, "kg_max": 90.0}


def _inr(price, basis, ccy, wt, last_po, fx):
    """returns (price_inr_per_piece, [conversion notes])"""
    notes = []
    p = price
    if basis == "same_as_last_year":
        return last_po, ["price not stated: assumed equal to last PO rate (INR %.2f)" % last_po]
    if p is None:
        return None, []
    if basis == "per_100_pcs": p = p / 100; notes.append("quoted per 100 pcs, divided by 100")
    elif basis == "per_1000_pcs": p = p / 1000; notes.append("quoted per 1000 pcs, divided by 1000")
    elif basis == "per_kg": p = p * wt; notes.append(f"quoted per kg, x {wt} kg unit weight")
    elif basis == "unclear": notes.append("price unit unclear, treated as per piece")
    if ccy == "USD": p = p * fx; notes.append(f"USD converted at assumed {fx}")
    elif ccy not in ("INR", "USD"): notes.append(f"currency {ccy} not convertible")
    return p, notes


def normalise(rfx, ex, settings=None):
    st = {**DEFAULT_SETTINGS, **(settings or {})}
    items = {i["id"]: i for i in rfx["items"]}
    rows, vendors, qa, docs = [], [], [], []
    # first pass: convert
    tmp = {}
    for vid, e in ex.items():
        t = e["terms"]
        lines = {}
        for ln in e["lines"]:
            if ln["item_id"] in items and ln["item_id"] not in lines:
                lines[ln["item_id"]] = ln
        tmp[vid] = lines
    # per-item median across vendors for outlier flag
    med = {}
    for iid, it in items.items():
        vals = []
        for vid in ex:
            ln = tmp[vid].get(iid)
            if ln and ln.get("quoted_price") is not None or (ln and ln["price_basis"] == "same_as_last_year"):
                p, _ = _inr(ln.get("quoted_price"), ln["price_basis"], ln["currency"], it["unit_weight_kg"], it["last_po_rate_inr"], st["fx_usd_inr"])
                if p: vals.append(p)
        med[iid] = median(vals) if vals else None

    for vid, e in ex.items():
        t = e["terms"]
        disc = t.get("discount_pct") or 0
        for iid, it in items.items():
            ln = tmp[vid].get(iid)
            r = dict(vendor_id=vid, item_id=iid, annual_qty=it["annual_qty"], unit_weight_kg=it["unit_weight_kg"], last_po_rate=it["last_po_rate_inr"])
            if not ln or (ln.get("quoted_price") is None and ln["price_basis"] != "same_as_last_year"):
                r.update(status="missing", confidence=0.0, flags="not quoted" + (f" - {ln['note']}" if ln and ln.get("note") else ""),
                         price_inr=None, price_net_inr=None, native_price=None, native_ccy=None, basis=None, line_value=None,
                         source_file="", source_quote="", notes="")
                rows.append(r); continue
            p, notes = _inr(ln.get("quoted_price"), ln["price_basis"], ln["currency"], it["unit_weight_kg"], it["last_po_rate_inr"], st["fx_usd_inr"])
            conf = min(ln["match_confidence"], ln["read_confidence"])
            flags = []
            if ln["price_basis"] == "same_as_last_year":
                conf = min(conf, 0.5); flags.append("assumed = last PO rate (vendor said 'same as last year')")
            if ln["price_basis"] == "unclear":
                conf = min(conf, 0.35); flags.append("unit unclear")
            if ln.get("note"): notes.append(ln["note"])
            if p is not None:
                kg = p / it["unit_weight_kg"]
                if not (st["kg_min"] <= kg <= st["kg_max"]):
                    conf = min(conf, 0.3); flags.append(f"implied INR {kg:.0f}/kg outside plausible {st['kg_min']:.0f}-{st['kg_max']:.0f}: check unit")
                m = med[iid]
                if m and abs(p - m) / m > 0.30:
                    conf = min(conf, 0.6); flags.append(f"{(p - m) / m * 100:+.0f}% vs median of vendors")
            status = "ok" if conf >= 0.8 and not flags else "review"
            r.update(status=status, confidence=round(conf, 2), flags="; ".join(flags), price_inr=round(p, 4) if p is not None else None,
                     price_net_inr=round(p * (1 - disc / 100), 4) if p is not None else None, native_price=ln.get("quoted_price"),
                     native_ccy=ln["currency"], basis=ln["price_basis"], line_value=round(p * it["annual_qty"], 2) if p is not None else None,
                     source_file=ln["source_file"], source_quote=ln["source_quote"], notes="; ".join(notes))
            rows.append(r)

        # questionnaire + documents + gate
        qrows = []
        for q in e["questionnaire"]:
            qq = next((x for x in rfx["questionnaire"] if x["id"] == q["q_id"]), None)
            qrows.append(dict(vendor_id=vid, q_id=q["q_id"], question=qq["text"] if qq else q["q_id"], gate=bool(qq and qq["gate"]),
                              answer=q["answer_text"], value_bool=q.get("value_bool"), value_number=q.get("value_number"),
                              confidence=q["confidence"], source_file=q["source_file"], source_quote=q["source_quote"]))
        qa += qrows
        certs = [d for d in e["documents"] if d["doc_type"] == "iso_certificate"]
        docs += [dict(vendor_id=vid, **{k: d.get(k, "") for k in ("file", "doc_type", "holder", "standard", "certificate_no", "valid_until", "summary")}) for d in e["documents"]]
        reasons, fails, unver = [], 0, 0
        g = {q["q_id"]: q for q in qrows}
        q1 = g.get("Q1")
        if q1 and q1["value_bool"]:
            valid = [c for c in certs if c.get("valid_until") and c["valid_until"] >= rfx["due_date"]]
            if valid: reasons.append("ISO 9001 certificate valid to " + valid[0]["valid_until"])
            elif certs and certs[0].get("valid_until"):
                fails += 1; reasons.append(f"claims ISO 9001 but attached certificate expired {certs[0]['valid_until']}")
            else: unver += 1; reasons.append("claims ISO 9001, no certificate attached (unverified)")
        else: fails += 1; reasons.append("no ISO 9001 certification")
        q6 = g.get("Q6")
        import re
        m6 = re.search(r"(\d+(?:\.\d+)?)\s*%\s*or less", next((q["text"] for q in rfx["questionnaire"] if q["id"] == "Q6"), ""))
        lim = float(m6.group(1)) if m6 else 2.0  # threshold is read from the RFx question itself
        if q6 and q6["value_number"] is not None:
            if q6["value_number"] <= lim: reasons.append(f"rejection rate {q6['value_number']}% (ok, limit {lim}%)")
            else: fails += 1; reasons.append(f"rejection rate {q6['value_number']}% exceeds {lim}%")
        else: unver += 1; reasons.append("rejection rate not stated")
        q7 = g.get("Q7")
        if q7 and q7["value_bool"]: reasons.append("accepts AQL 1.5")
        else: fails += 1; reasons.append("does not accept AQL 1.5")
        gate = "not_cleared" if fails else ("unverified" if unver else "cleared")

        mine = [r for r in rows if r["vendor_id"] == vid]
        quoted = [r for r in mine if r["status"] != "missing"]
        vendors.append(dict(
            vendor_id=vid, name=e["vendor_name"], currency=next((r["native_ccy"] for r in quoted if r["native_ccy"]), "INR"),
            lines_quoted=len(quoted), lines_total=len(items), freight=t.get("freight", "unknown"), freight_note=t.get("freight_note", ""),
            discount_pct=t.get("discount_pct"), discount_condition=t.get("discount_condition", ""), payment_terms=t.get("payment_terms", ""),
            validity_days=t.get("validity_days"), lead_time_days=t.get("lead_time_days"), gate=gate, gate_reasons="; ".join(reasons),
            review_lines=sum(1 for r in quoted if r["status"] == "review"),
            quoted_value_inr=round(sum(r["line_value"] or 0 for r in quoted), 2), issues=" | ".join(e["issues"]),
            files=", ".join(e.get("_files", []))))
    return dict(rows=rows, vendors=vendors, qa=qa, docs=docs, settings=st)
