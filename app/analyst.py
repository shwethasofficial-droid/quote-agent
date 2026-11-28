"""Analyst agent: Gemini function-calling loop. The model writes SQL over the extracted data, builds tables/charts/exports.
Nothing is pre-computed or hardcoded to the demo questions."""
import json, csv, io
from . import llm, db

TOOLS = [
 {"name": "run_sql", "description": "Run a read-only SQLite SELECT over the comparison database to explore or compute. Returns up to 60 rows to you (not to the user).",
  "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
 {"name": "show_table", "description": "Show the user a table: runs the SQL and displays the full result. Use readable column aliases.",
  "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "sql": {"type": "string"}}, "required": ["title", "sql"]}},
 {"name": "show_chart", "description": "Show a chart. SQL must return columns: label, value, and optionally series (for grouped bars).",
  "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "chart_type": {"type": "string", "enum": ["bar", "horizontal_bar", "line"]},
                 "sql": {"type": "string"}, "y_label": {"type": "string"}}, "required": ["title", "chart_type", "sql"]}},
 {"name": "export_csv", "description": "Offer the user a downloadable CSV of a SQL result.",
  "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "sql": {"type": "string"}}, "required": ["filename", "sql"]}},
]

SYSTEM = f"""You are the sourcing analyst for a category buyer who is about to award about INR 4 crore of corrugated packaging. You answer questions over a database of vendor quotes that were extracted from emails, Excel, PDF, Word and a phone photo.
{db.SCHEMA_DOC}
Rules:
- Every number you state must come from SQL you ran. Never guess or use outside knowledge for figures.
- Default comparison basis: price_inr (INR per piece, list, ex-freight, ex-GST). Say when you use price_net_inr (discounts are conditional: state the condition) or when freight differs (vendors.freight).
- Be explicit about trust: when an answer depends on rows with status='review' (low confidence or assumed prices) or missing quotes (a vendor that quoted fewer lines), say so and how many lines / how much value. If a vendor did not quote an item it cannot win it; show the coverage gap.
- For award scenarios compute totals as sum(price_inr * annual_qty). Also compare to baseline_value_inr (last PO rates) when useful. Money in INR crore / lakh with 2 decimals, the way an Indian buyer reads them.
- 'Cleared the quality questionnaire' means vendors.gate = 'cleared'. State which vendors that is and why others are excluded (gate_reasons).
- Never state freight, currency, lead-time, payment or discount facts about a vendor unless you read them from the vendors table in this conversation. A vendor quoting CIF with customs duty extra, or in USD, is NOT landed-cost comparable: say so whenever it wins lines.
- Use show_table for tables, show_chart for charts, export_csv when asked for an export or a file. Then give a short written answer (5-10 lines max) leading with the answer, then the assumptions and risks. If the question is ambiguous, state the assumption you made.
- Be efficient: you have a small request budget. Use at most 2 run_sql calls to explore, then call show_table / show_chart / export_csv (several in the same step if needed) and write the answer. Do not re-verify what you already know.
- If asked something the data cannot answer, say what is missing instead of inventing it."""


def caveats(conn, text, artifacts):
    """Deterministic guard-rail: for every vendor the answer mentions, list the facts that change whether its price can be acted on.
    Built from the database, not from the model's prose, so a wrong sentence cannot hide a risk."""
    blob = (text + " " + json.dumps([a.get("rows", []) for a in artifacts])).lower()
    fx = conn.execute("select value from settings where key='fx_usd_inr'").fetchone()[0]
    out = []
    for v in conn.execute("select vendor_id,name,currency,lines_quoted,lines_total,freight,freight_note,discount_pct,discount_condition,lead_time_days,gate,gate_reasons,review_lines from vendors").fetchall():
        vid, name, ccy, lq, lt, fr, frn, dp, dc, lead, gate, gr, rev = v
        if name.split()[0].lower() not in blob and f"vendor {vid}".lower() not in blob: continue
        c = []
        if fr == "extra": c.append("Freight is extra at actuals: not in these prices" + (f" ({frn})" if frn else ""))
        if fr == "cif_duty_extra": c.append("CIF only: customs duty and IGST are extra, so these prices are not landed-cost comparable with domestic vendors")
        if ccy != "INR": c.append(f"Quoted in {ccy}, converted at an assumed {fx} INR per USD (editable in the Comparison tab)")
        if dp: c.append(f"{dp}% discount is conditional ({dc}) and is not in list prices")
        if lead and lead > 21: c.append(f"Lead time {int(lead)} days vs the 21 days the RFx requires")
        if lq < lt: c.append(f"Quoted only {lq} of {lt} lines: cannot win the rest")
        if rev: c.append(f"{rev} of its prices are low-confidence or assumed: check them in the grid")
        if gate != "cleared": c.append("Quality gate: " + gr)
        if c: out.append(dict(vendor=name, items=c))
    return out


def _fmt(cols, rows): return {"columns": cols, "rows": rows}


def answer(conn, history, max_steps=8):
    """history: list of {role:'user'|'model', text}. Returns dict(text, artifacts, steps)."""
    contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["text"]}]} for m in history]
    artifacts, steps = [], []
    for _ in range(max_steps):
        resp = llm.call(contents, system=SYSTEM, tools=TOOLS, thinking="low", max_out=8000)
        content, fin = llm.content_of(resp)
        contents.append(content)
        calls = [p["functionCall"] for p in content["parts"] if "functionCall" in p]
        if not calls:
            text = "".join(p.get("text", "") for p in content["parts"] if not p.get("thought"))
            text = text.strip() or "(no answer)"
            return dict(text=text, artifacts=artifacts, steps=steps, caveats=caveats(conn, text, artifacts))
        out = []
        for fc in calls:
            a = fc["args"]; name = fc["name"]
            try:
                if name == "run_sql":
                    cols, rows = db.query(conn, a["sql"]); steps.append(a["sql"])
                    res = {"columns": cols, "rows": rows[:60], "row_count": len(rows)}
                elif name == "show_table":
                    cols, rows = db.query(conn, a["sql"]); steps.append(a["sql"])
                    artifacts.append(dict(type="table", title=a["title"], sql=a["sql"], **_fmt(cols, rows)))
                    res = {"shown_to_user": True, "row_count": len(rows), "preview": rows[:8]}
                elif name == "show_chart":
                    cols, rows = db.query(conn, a["sql"]); steps.append(a["sql"])
                    artifacts.append(dict(type="chart", title=a["title"], chart_type=a["chart_type"], y_label=a.get("y_label", ""), sql=a["sql"], **_fmt(cols, rows)))
                    res = {"shown_to_user": True, "points": len(rows)}
                elif name == "export_csv":
                    cols, rows = db.query(conn, a["sql"], limit=100000); steps.append(a["sql"])
                    buf = io.StringIO(); w = csv.writer(buf); w.writerow(cols); w.writerows(rows)
                    artifacts.append(dict(type="export", filename=a["filename"] if a["filename"].endswith(".csv") else a["filename"] + ".csv", csv=buf.getvalue(), rows=len(rows)))
                    res = {"file_ready": True, "rows": len(rows)}
                else: res = {"error": "unknown tool"}
            except Exception as e:
                res = {"error": str(e)}
            out.append({"functionResponse": {"name": name, "response": res}})
        contents.append({"role": "user", "parts": out})
    return dict(text="I could not finish within the step limit; please narrow the question.", artifacts=artifacts, steps=steps)
