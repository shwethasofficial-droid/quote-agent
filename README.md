# Quote Agent
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
echo 'GEMINI_API_KEY=...' > .env
.venv/bin/python gen_data.py         # regenerate the synthetic dataset (optional; already in data/)
.venv/bin/uvicorn app.main:app --port 8000
```
Open http://localhost:8000. Steps: 1 Draft RFx, 2 Vendor replies (click Extract all), 3 Comparison, 4 Ask the data.
`eval.py` scores extraction against `data/ground_truth.json` (not used by the app).
Deploy: Dockerfile / render.yaml included; set GEMINI_API_KEY as a secret.
