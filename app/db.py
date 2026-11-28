import sqlite3, re

SCHEMA_DOC = """
Tables (SQLite). All money in INR unless a column says native.
items(item_id, description, ply, size, unit_weight_kg, annual_qty, last_po_rate_inr, baseline_value_inr)
vendors(vendor_id, name, currency, lines_quoted, lines_total, freight['included'|'extra'|'cif_duty_extra'|'unknown'], freight_note,
        discount_pct, discount_condition, payment_terms, validity_days, lead_time_days,
        gate['cleared'|'not_cleared'|'unverified'], gate_reasons, review_lines, quoted_value_inr, issues, files)
quotes(vendor_id, item_id, annual_qty, unit_weight_kg, last_po_rate, price_inr [normalised INR per piece, list price, ex-freight ex-GST],
       price_net_inr [price after the vendor's stated discount, only valid if discount conditions are met], native_price, native_ccy, basis [price unit as vendor wrote it],
       confidence [0-1], status['ok'|'review'|'missing'], flags, notes, source_file, source_quote, line_value [price_inr*annual_qty])
qa(vendor_id, q_id, question, gate[1 if quality-gate question], answer, value_bool, value_number, confidence, source_file, source_quote)
docs(vendor_id, file, doc_type, holder, standard, certificate_no, valid_until, summary)
settings(key, value)  -- fx_usd_inr etc.
"quality gate cleared" = vendors.gate = 'cleared' (ISO 9001 valid certificate AND rejection <=2% AND accepts AQL 1.5).
Missing price rows have status 'missing' and price_inr NULL.
"""

def build(rfx, n):
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.executescript("""
    create table items(item_id,description,ply,size,unit_weight_kg,annual_qty,last_po_rate_inr,baseline_value_inr);
    create table vendors(vendor_id,name,currency,lines_quoted,lines_total,freight,freight_note,discount_pct,discount_condition,payment_terms,validity_days,lead_time_days,gate,gate_reasons,review_lines,quoted_value_inr,issues,files);
    create table quotes(vendor_id,item_id,annual_qty,unit_weight_kg,last_po_rate,price_inr,price_net_inr,native_price,native_ccy,basis,confidence,status,flags,notes,source_file,source_quote,line_value);
    create table qa(vendor_id,q_id,question,gate,answer,value_bool,value_number,confidence,source_file,source_quote);
    create table docs(vendor_id,file,doc_type,holder,standard,certificate_no,valid_until,summary);
    create table settings(key,value);""")
    for i in rfx["items"]:
        c.execute("insert into items values(?,?,?,?,?,?,?,?)", (i["id"], i["desc"], i["ply"], i["size"], i["unit_weight_kg"], i["annual_qty"], i["last_po_rate_inr"], round(i["annual_qty"] * i["last_po_rate_inr"], 2)))
    def ins(t, rows, cols):
        for r in rows: c.execute(f"insert into {t} values({','.join('?'*len(cols))})", [r.get(k) for k in cols])
    ins("vendors", n["vendors"], ["vendor_id","name","currency","lines_quoted","lines_total","freight","freight_note","discount_pct","discount_condition","payment_terms","validity_days","lead_time_days","gate","gate_reasons","review_lines","quoted_value_inr","issues","files"])
    ins("quotes", n["rows"], ["vendor_id","item_id","annual_qty","unit_weight_kg","last_po_rate","price_inr","price_net_inr","native_price","native_ccy","basis","confidence","status","flags","notes","source_file","source_quote","line_value"])
    ins("qa", n["qa"], ["vendor_id","q_id","question","gate","answer","value_bool","value_number","confidence","source_file","source_quote"])
    ins("docs", n["docs"], ["vendor_id","file","doc_type","holder","standard","certificate_no","valid_until","summary"])
    for k, v in n["settings"].items(): c.execute("insert into settings values(?,?)", (k, str(v)))
    c.commit()
    return c

_BAD = re.compile(r"\b(insert|update|delete|drop|alter|create|attach|pragma|replace|vacuum)\b", re.I)

def query(conn, sql, limit=500):
    s = sql.strip().rstrip(";")
    if not re.match(r"^(select|with)\b", s, re.I) or _BAD.search(s) or ";" in s:
        raise ValueError("only a single read-only SELECT/WITH statement is allowed")
    cur = conn.execute(s)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchmany(limit)
    return cols, [list(r) for r in rows]
