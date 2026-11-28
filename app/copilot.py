"""RFx co-pilot: the buyer talks, the model edits scope / terms / questionnaire. Line items come from the ERP item master."""
from . import llm

Q = {"type": "object", "properties": {"id": {"type": "string"}, "text": {"type": "string"}, "gate": {"type": "boolean"}, "type": {"type": "string"}},
     "required": ["id", "text", "gate"]}
SCHEMA = {"type": "object", "properties": {
    "reply": {"type": "string", "description": "short, conversational answer to the buyer; say what you changed and flag anything you assumed"},
    "scope": {"type": "string", "nullable": True, "description": "full replacement scope text, or null if unchanged"},
    "terms": {"type": "array", "items": {"type": "string"}, "nullable": True, "description": "full replacement list of commercial terms, or null if unchanged"},
    "questionnaire": {"type": "array", "items": Q, "nullable": True, "description": "full replacement questionnaire, or null if unchanged"}},
    "required": ["reply"]}

SYSTEM = """You are an RFx co-pilot for a category buyer at an Indian FMCG company. You help draft the scope, commercial terms and vendor questionnaire.
The 30 line items come from the ERP item master and are fixed; do not invent items. Gate questions (gate=true) are pass/fail quality criteria used later to shortlist vendors.
Keep existing question ids (Q1..Q10) stable and keep the gate flags unless the buyer explicitly asks to change them. Be concise and practical; ask at most one clarifying question; when the buyer's intent is clear, make the change.
Never silently weaken a quality gate; if asked to, confirm the consequence in your reply."""


def chat(rfx, history):
    ctx = f"CURRENT DRAFT\nScope: {rfx['scope']}\nTerms: {rfx['terms']}\nQuestionnaire: " + "; ".join(
        f"{q['id']}{' [GATE]' if q['gate'] else ''}: {q['text']}" for q in rfx["questionnaire"]) + f"\nItems: {len(rfx['items'])} lines, category {rfx['category']}"
    contents = [{"role": "user", "parts": [{"text": ctx}]}, {"role": "model", "parts": [{"text": "Understood, I have the current draft."}]}]
    contents += [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["text"]}]} for m in history]
    return llm.json_of(llm.call(contents, system=SYSTEM, schema=SCHEMA, thinking="low", max_out=4000))
