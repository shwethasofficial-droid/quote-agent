"""Thin Gemini REST client (no SDK): JSON-schema output, multimodal parts, function calling, retry."""
import os, time, base64, json, mimetypes
import httpx
from dotenv import load_dotenv

load_dotenv()
MODELS = [m for m in os.getenv("GEMINI_MODELS", "gemini-3.5-flash,gemini-3-flash-preview,gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.8-flash").split(",") if m]
MODEL = MODELS[0]
_dead = {}  # model -> time until which we skip it (free tier is ~20 requests/day/model, so we rotate)
URL = "https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent"


def text_part(t): return {"text": t}

def file_part(path):
    mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(open(path, "rb").read()).decode()}}


def call(contents, system=None, schema=None, tools=None, temperature=0.1, thinking="low", max_out=16000, model=None, retries=8):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    body = {"contents": contents, "generationConfig": {"temperature": temperature, "maxOutputTokens": max_out,
                                                        "thinkingConfig": {"thinkingLevel": thinking}}}
    if system: body["systemInstruction"] = {"parts": [{"text": system}]}
    if schema:
        body["generationConfig"]["responseMimeType"] = "application/json"
        body["generationConfig"]["responseSchema"] = schema
    if tools: body["tools"] = [{"functionDeclarations": tools}]
    last = None
    order = [model] if model else MODELS
    for attempt in range(retries):
        live = [m for m in order if _dead.get(m, 0) < time.time()] or order
        m = live[0]
        try:
            r = httpx.post(URL.format(m=m), json=body, headers={"x-goog-api-key": key}, timeout=120)
            if r.status_code == 429:
                _dead[m] = time.time() + 3 * 3600; last = f"429 quota on {m}"; continue
            if r.status_code in (500, 503, 504):
                _dead[m] = time.time() + 90; last = f"{r.status_code} on {m}"; continue
            if r.status_code == 400 and "thought" in r.text.lower():
                for c in body["contents"]:
                    for p in c.get("parts", []): p.pop("thoughtSignature", None)
                continue
            r.raise_for_status()
            j = r.json(); j["_model"] = m
            return j
        except httpx.TimeoutException:
            _dead[m] = time.time() + 90; last = f"timeout on {m}"
    raise RuntimeError(f"Gemini call failed: {last}. If every model reports 429 the free-tier daily quota is used up.")


def content_of(resp):
    c = resp["candidates"][0]
    return c.get("content", {"role": "model", "parts": []}), c.get("finishReason")


def json_of(resp):
    content, fin = content_of(resp)
    txt = "".join(p.get("text", "") for p in content["parts"])
    try:
        return json.loads(txt)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Model returned invalid JSON (finish={fin}): {e}")
