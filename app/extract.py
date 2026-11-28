"""Real LLM extraction: reads every file in a vendor's reply (xlsx/docx/pdf/photo/email text) and returns
structured quotes with a verbatim source snippet and a read-confidence per value.
All arithmetic (unit/currency conversion) is done later in normalise.py, in code, not by the model."""
import json
from pathlib import Path
from . import llm

S = {"type": "string"}
N = {"type": "number", "nullable": True}
SCHEMA = {
    "type": "object",
    "properties": {
        "vendor_name": S,
        "lines": {"type": "array", "items": {"type": "object", "properties": {
            "item_id": {"type": "string", "description": "RFx item id like CB-07, or UNMATCHED"},
            "vendor_description": S,
            "quoted_price": {**N, "description": "number exactly as written in the document, null if no number is given"},
            "price_basis": {"type": "string", "enum": ["per_piece", "per_100_pcs", "per_1000_pcs", "per_kg", "same_as_last_year", "unclear"]},
            "currency": {"type": "string", "enum": ["INR", "USD", "EUR", "other"]},
            "source_file": S,
            "source_quote": {"type": "string", "description": "verbatim text, or cell/row reference, where this price was read"},
            "match_confidence": {"type": "number", "description": "0-1: how sure you are this row is that RFx item"},
            "read_confidence": {"type": "number", "description": "0-1: how sure you are of the number and unit you read (lower for blurry photos, ambiguous units)"},
            "note": S},
            "required": ["item_id", "quoted_price", "price_basis", "currency", "source_file", "source_quote", "match_confidence", "read_confidence"]}},
        "unquoted_item_ids": {"type": "array", "items": S},
        "terms": {"type": "object", "properties": {
            "freight": {"type": "string", "enum": ["included", "extra", "cif_duty_extra", "unknown"]},
            "freight_note": S,
            "discount_pct": N, "discount_condition": S,
            "gst_note": S, "payment_terms": S, "validity_days": N, "lead_time_days": N,
            "other_conditions": {"type": "array", "items": S},
            "terms_source_quote": S}},
        "questionnaire": {"type": "array", "items": {"type": "object", "properties": {
            "q_id": S, "answer_text": S,
            "value_bool": {"type": "boolean", "nullable": True},
            "value_number": N,
            "source_file": S, "source_quote": S, "confidence": {"type": "number"}},
            "required": ["q_id", "answer_text", "source_file", "source_quote", "confidence"]}},
        "documents": {"type": "array", "items": {"type": "object", "properties": {
            "file": S, "doc_type": {"type": "string", "enum": ["quote", "iso_certificate", "cover_email", "other"]},
            "holder": S, "standard": S, "certificate_no": S,
            "valid_until": {"type": "string", "description": "YYYY-MM-DD or empty"},
            "summary": S}, "required": ["file", "doc_type"]}},
        "issues": {"type": "array", "items": S, "description": "anything ambiguous, contradictory or suspicious the buyer should know"},
    },
    "required": ["vendor_name", "lines", "terms", "questionnaire", "documents", "issues"],
}

SYSTEM = """You are a procurement data-extraction engine. A buyer sent an RFx; a vendor replied in an arbitrary format.
Read EVERY file provided and return structured data. Rules:
- Match each vendor row to an RFx item (use item code if present, otherwise size, ply and description). Emit exactly one line per RFx item the vendor priced, or explicitly addressed by a rule (e.g. a per-kg rate by ply, or 'rest same as last year').
- NEVER invent a number. If a price is not stated, set quoted_price null and put the id in unquoted_item_ids.
- Copy quoted_price exactly as written; record price_basis exactly as the document states it (per piece, per 100 pcs, per kg, ...). Do NOT convert units or currency yourself.
- If the vendor gives a per-kg rate by ply, emit a line for each RFx item that rate applies to, with price_basis per_kg and quoted_price = the rate. Lines covered by 'same as last year' get price_basis same_as_last_year and quoted_price null, and a note.
- Give honest confidence. Lower read_confidence for blurry/angled/handwritten sources, ambiguous units, or when you had to infer which items a rule covers.
- source_quote must be verbatim text or a precise cell reference (sheet!cell) so a human can verify it.
- Questionnaire: answer by the RFx question id. Note when an answer is contradicted elsewhere or unsupported by an attachment.
- For each attached certificate, extract holder, standard, certificate number and validity end date.
- issues: list anything the buyer should double check (unit ambiguity, missing lines, conflicting terms, conditional discounts, expired certificates, items quoted with extra charges like tooling).
"""


def _xlsx_text(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True)
    out = []
    for ws in wb.worksheets:
        out.append(f"--- sheet '{ws.title}' ---")
        for row in ws.iter_rows():
            cells = [f"{c.coordinate}={c.value!r}" for c in row if c.value is not None]
            if cells: out.append("  ".join(cells))
    return "\n".join(out)


def _docx_text(path):
    from docx import Document
    d = Document(path)
    out = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for r in t.rows: out.append(" | ".join(c.text for c in r.cells))
    return "\n".join(out)


def build_parts(rfx, files):
    items = [f"{i['id']}: {i['desc']} | ply {i['ply']} | unit weight {i['unit_weight_kg']} kg | last PO rate INR {i['last_po_rate_inr']}/pc"
             for i in rfx["items"]]
    qs = [f"{q['id']}: {q['text']}" for q in rfx["questionnaire"]]
    parts = [llm.text_part("RFX ITEMS:\n" + "\n".join(items) + "\n\nRFX QUESTIONNAIRE:\n" + "\n".join(qs) +
                           f"\n\nRFx due date {rfx['due_date']}. Vendor reply files follow.")]
    for f in files:
        suf = f.suffix.lower()
        parts.append(llm.text_part(f"\n===== FILE: {f.name} ====="))
        if suf in (".xlsx", ".xlsm"): parts.append(llm.text_part(_xlsx_text(f)))
        elif suf == ".docx": parts.append(llm.text_part(_docx_text(f)))
        elif suf in (".txt", ".eml"): parts.append(llm.text_part(f.read_text()))
        else: parts.append(llm.file_part(f))  # pdf, jpg, png go to the model natively
    return parts


def extract_vendor(rfx, vendor_dir: Path):
    files = sorted(p for p in vendor_dir.iterdir() if p.is_file())
    resp = llm.call([{"role": "user", "parts": build_parts(rfx, files)}], system=SYSTEM, schema=SCHEMA, max_out=32000)
    out = llm.json_of(resp)
    out["_files"] = [f.name for f in files]
    out["_model"] = llm.MODEL
    return out
