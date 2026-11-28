import json, time, mimetypes
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import extract, normalise, db, analyst, copilot, llm

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"; CACHE = DATA / "cache"; CACHE.mkdir(exist_ok=True, parents=True)
STATE = DATA / "state.json"
EMAILS = {"A": "quotes@shreepackwell.example", "B": "sales@orientcorrugators.example", "C": "sales@metrocartons.example",
          "D": "weilin@pacificpack.example", "E": "ramesh@kaveripack.example"}
NAMES = {"A": "Shree Packwell Industries", "B": "Orient Corrugators", "C": "Metro Cartons", "D": "Pacific Packaging (Singapore)", "E": "Kaveri Packaging"}
app = FastAPI(title="Quote Agent")


def load_rfx():
    r = json.load(open(DATA / "rfx.json"))
    s = load_state()
    for k in ("scope", "terms", "questionnaire"):
        if s.get(k): r[k] = s[k]
    return r

def load_state():
    return json.load(open(STATE)) if STATE.exists() else {"settings": {}, "sent": None, "received": False}

def save_state(s): json.dump(s, open(STATE, "w"), indent=1)

def extractions():
    return {v: json.load(open(CACHE / f"{v}.json")) for v in "ABCDE" if (CACHE / f"{v}.json").exists()}

def reply_files(v): return sorted(p.name for p in (DATA / "replies" / v).iterdir())


@app.get("/api/state")
def state():
    s = load_state(); rfx = load_rfx(); ex = extractions()
    return dict(rfx=rfx, sent=s.get("sent"), received=s.get("received"), settings=normalise.normalise(rfx, ex, s["settings"])["settings"] if ex else {**normalise.DEFAULT_SETTINGS, **s["settings"]},
                vendors=[dict(id=v, name=NAMES[v], email=EMAILS[v], files=reply_files(v), extracted=v in ex, model=ex.get(v, {}).get("_model")) for v in "ABCDE"],
                llm_model=llm.MODEL)


class Chat(BaseModel):
    messages: list[dict]

@app.post("/api/copilot")
def copilot_chat(c: Chat):
    s = load_state(); out = copilot.chat(load_rfx(), c.messages)
    for k in ("scope", "terms", "questionnaire"):
        if out.get(k): s[k] = out[k]
    save_state(s)
    return dict(reply=out["reply"], rfx=load_rfx(), changed=[k for k in ("scope", "terms", "questionnaire") if out.get(k)])

@app.post("/api/copilot/reset")
def copilot_reset():
    s = load_state()
    for k in ("scope", "terms", "questionnaire"): s.pop(k, None)
    save_state(s); return {"ok": True}

@app.post("/api/send")
def send():
    rfx = load_rfx(); s = load_state()
    body = (f"Dear Sir/Madam,\n\nPlease find our RFx: {rfx['title']}.\n\nScope: {rfx['scope']}\n\nTerms:\n- " + "\n- ".join(rfx["terms"]) +
            f"\n\nLine items: {len(rfx['items'])} (attached as item list).\nQuestionnaire: {len(rfx['questionnaire'])} questions (attached).\n"
            f"Please reply by {rfx['due_date']} in any format you prefer; we will read it.\n\nRegards,\nProcurement, {rfx['buyer']}")
    s["sent"] = dict(at=time.strftime("%Y-%m-%d %H:%M"), emails=[dict(to=EMAILS[v], vendor=NAMES[v], subject=f"RFx: {rfx['title']}", body=body) for v in "ABCDE"])
    s["received"] = False; save_state(s); return s["sent"]

@app.post("/api/receive")
def receive():
    s = load_state(); s["received"] = True; save_state(s); return {"ok": True}

@app.post("/api/extract/{v}")
def extract_one(v: str):
    if v not in "ABCDE": raise HTTPException(404)
    t = time.time()
    try: e = extract.extract_vendor(load_rfx(), DATA / "replies" / v)
    except Exception as ex: raise HTTPException(502, str(ex))
    e["_model"] = e.get("_model", llm.MODEL); e["_seconds"] = round(time.time() - t, 1)
    json.dump(e, open(CACHE / f"{v}.json", "w"), indent=1)
    return dict(ok=True, lines=len(e["lines"]), seconds=e["_seconds"])

@app.post("/api/reset-extractions")
def reset_ex():
    for p in CACHE.glob("*.json"): p.unlink()
    return {"ok": True}

@app.get("/api/comparison")
def comparison():
    ex = extractions(); rfx = load_rfx()
    if not ex: return dict(empty=True)
    n = normalise.normalise(rfx, ex, load_state()["settings"])
    return dict(items=rfx["items"], questionnaire=rfx["questionnaire"], **n)

class Settings(BaseModel):
    fx_usd_inr: float

@app.post("/api/settings")
def settings(s: Settings):
    st = load_state(); st["settings"]["fx_usd_inr"] = s.fx_usd_inr; save_state(st); return comparison()

@app.post("/api/analyst")
def analyst_chat(c: Chat):
    ex = extractions()
    if not ex: raise HTTPException(400, "No extracted quotes yet")
    rfx = load_rfx(); conn = db.build(rfx, normalise.normalise(rfx, ex, load_state()["settings"]))
    try: return analyst.answer(conn, c.messages)
    except Exception as e: raise HTTPException(502, str(e))

@app.get("/api/file/{v}/{name}")
def get_file(v: str, name: str):
    p = DATA / "replies" / v / name
    if v not in "ABCDE" or not p.is_file() or p.parent.name != v: raise HTTPException(404)
    return FileResponse(p, media_type=mimetypes.guess_type(str(p))[0] or "application/octet-stream", content_disposition_type="inline")

@app.get("/api/file-text/{v}/{name}")
def file_text(v: str, name: str):
    p = DATA / "replies" / v / name
    if v not in "ABCDE" or not p.is_file(): raise HTTPException(404)
    if p.suffix == ".xlsx": return {"text": extract._xlsx_text(p)}
    if p.suffix == ".docx": return {"text": extract._docx_text(p)}
    if p.suffix in (".txt", ".eml"): return {"text": p.read_text()}
    return {"text": None}

app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")
