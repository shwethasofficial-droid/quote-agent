"""Generates the demo dataset: RFx (30 corrugated-packaging lines + questionnaire) and five
vendor replies in five different shapes. Also writes ground_truth.json, used ONLY by
eval.py to score the extractor -- the app never reads it."""
import json, random, os, shutil
from pathlib import Path

random.seed(11)
D = Path(__file__).parent / "data"
R = D / "replies"
if R.exists():
    shutil.rmtree(R)
for v in "ABCDE":
    (R / v).mkdir(parents=True)

GSM = {3: 420, 5: 780, 7: 1150}
KG = {"RSC": {3: 38, 5: 42, 7: 49}, "DIE": 46, "PART": 36, "SHEET": 34, "SLEEVE": 44}

items = []
def rsc(ply, l, w, h, qty):
    area = (2 * l + 2 * w + 40) * (h + w + 20) / 1e6
    items.append(dict(kind="RSC", ply=ply, size=f"{l}x{w}x{h}", wt=area * GSM[ply] / 1000, qty=qty,
                      desc=f"RSC shipper carton, {ply}-ply, {l}x{w}x{h} mm"))
for l, w, h, q in [(300, 200, 150, 120000), (400, 300, 250, 90000), (450, 300, 300, 60000),
                   (500, 350, 300, 45000), (600, 400, 300, 30000), (600, 400, 400, 20000)]:
    rsc(3, l, w, h, q)
for l, w, h, q in [(400, 300, 250, 70000), (450, 350, 300, 55000), (500, 400, 350, 40000),
                   (550, 400, 400, 35000), (600, 450, 400, 30000), (650, 450, 450, 18000),
                   (700, 500, 450, 12000), (750, 500, 500, 8000)]:
    rsc(5, l, w, h, q)
for l, w, h, q in [(600, 400, 400, 9000), (800, 600, 500, 5000), (900, 600, 600, 2500)]:
    rsc(7, l, w, h, q)
for l, w, h, q in [(250, 180, 80, 60000), (320, 230, 100, 40000), (380, 280, 120, 25000), (450, 330, 150, 15000)]:
    area = (l * w * 2 + 2 * (l + w) * h) * 1.15 / 1e6
    items.append(dict(kind="DIE", ply=3, size=f"{l}x{w}x{h}", wt=area * 420 / 1000, qty=q,
                      desc=f"Die-cut mailer box, 3-ply E-flute, {l}x{w}x{h} mm"))
for l, w, h, q in [(380, 280, 100, 30000), (500, 380, 120, 22000), (600, 400, 150, 15000), (400, 300, 90, 18000)]:
    area = (l * h * 2 + w * h * 2) * 0.9 / 1e6
    items.append(dict(kind="PART", ply=3, size=f"{l}x{w}x{h}", wt=area * 420 / 1000, qty=q,
                      desc=f"Corrugated partition set (divider), 3-ply, {l}x{w}x{h} mm"))
for l, w, q in [(1000, 800, 20000), (1200, 1000, 10000), (800, 600, 30000)]:
    items.append(dict(kind="SHEET", ply=3, size=f"{l}x{w}", wt=l * w / 1e6 * 0.42, qty=q,
                      desc=f"Corrugated layer pad / sheet, 3-ply, {l}x{w} mm"))
for l, w, h, q in [(1200, 1000, 150, 6000), (1100, 1100, 150, 4000)]:
    items.append(dict(kind="SLEEVE", ply=5, size=f"{l}x{w}x{h}", wt=(2 * (l + w) * (h + 400) / 1e6) * 0.78, qty=q,
                      desc=f"Pallet sleeve / top cap, 5-ply, {l}x{w}x{h} mm"))

assert len(items) == 30, len(items)
for i, it in enumerate(items, 1):
    it["qty"] = int(round(it["qty"] * 1.75 / 500) * 500)  # scale so the award is about INR 4 crore
    it["id"] = f"CB-{i:02d}"
    it["wt"] = round(it["wt"], 3)
    kg = KG["RSC"][it["ply"]] if it["kind"] == "RSC" else KG[it["kind"]]
    it["kg_rate"] = kg
    it["last_po"] = round(it["wt"] * kg * 1.04, 2)  # Kaveri is the incumbent
    it["uom"] = "pcs"

questionnaire = [
    dict(id="Q1", text="Is your plant ISO 9001 certified? Attach a valid certificate.", gate=True, type="yes_no+doc"),
    dict(id="Q2", text="Do you comply with food-contact safe board / adhesives (FSSAI-compliant)?", gate=False, type="yes_no"),
    dict(id="Q3", text="Monthly production capacity for corrugated boxes (pieces)?", gate=False, type="number"),
    dict(id="Q4", text="Standard lead time from PO to delivery (days)?", gate=False, type="number"),
    dict(id="Q5", text="Which payment terms can you accept?", gate=False, type="text"),
    dict(id="Q6", text="Customer rejection rate over the last 12 months (%)? (Gate: must be 2% or less)", gate=True, type="number"),
    dict(id="Q7", text="Do you accept our batch inspection at AQL 1.5?", gate=True, type="yes_no"),
    dict(id="Q8", text="How many days is your price valid?", gate=False, type="number"),
    dict(id="Q9", text="Two reference customers of similar volume?", gate=False, type="text"),
    dict(id="Q10", text="Any deviation from the specification or commercial terms?", gate=False, type="text"),
]
rfx = dict(
    title="Corrugated packaging - FY27 annual rate contract",
    buyer="Sunrise Foods Pvt Ltd", category="Corrugated packaging", delivery="Pune plant, Maharashtra",
    currency="INR", issue_date="2026-11-02", due_date="2026-11-11",
    scope="Annual supply of 30 corrugated packaging items (shipper cartons, mailers, partitions, pads, pallet sleeves) "
          "for the Pune and Hosur plants. Estimated annual value about INR 4 crore.",
    terms=["Payment: Net 45 days from invoice", "Delivery within 21 days of PO, to Pune plant",
           "Prices valid for at least 30 days", "Quote freight separately; GST 18% extra",
           "Batch inspection at AQL 1.5; rejected lots replaced at vendor cost"],
    questionnaire=questionnaire, items=[{k: it[k] for k in ("id", "desc", "ply", "size", "wt", "qty", "uom", "last_po")} for it in items],
)
rfx["items"] = [dict(id=it["id"], desc=it["desc"], ply=it["ply"], size=it["size"], unit_weight_kg=it["wt"],
                     annual_qty=it["qty"], uom="pcs", last_po_rate_inr=it["last_po"]) for it in items]
(D / "rfx.json").write_text(json.dumps(rfx, indent=2))

# ---------- vendor price models ----------
factors = {"A": 1.00, "B": 0.955, "C": 1.035, "D": 0.90, "E": 1.0}
def price(it, v):
    base = it["wt"] * it["kg_rate"]
    n = random.uniform(-0.035, 0.035)
    return round(base * factors[v] * (1 + n), 2)

truth = {"fx_usd_inr_in_doc": None, "vendors": {}}
P = {v: {it["id"]: price(it, v) for it in items} for v in "ABCDE"}
# E: stated per-kg for RSC lines, same as last year for the rest
for it in items:
    P["E"][it["id"]] = round(it["wt"] * it["kg_rate"], 2) if it["kind"] == "RSC" else it["last_po"]
E_RATES = {3: 38, 5: 42, 7: 49}
# D: USD, rounded to 3dp
FX = 84.0
D_USD = {k: round(v / FX, 3) for k, v in P["D"].items()}
P["D"] = {k: round(v * FX, 2) for k, v in D_USD.items()}
C_SKIP = [it["id"] for it in items if it["kind"] == "DIE"][:3]  # C quotes 27 of 30
for k in C_SKIP:
    P["C"].pop(k)

# ---------- A: messy Excel ----------
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
wb = Workbook(); ws = wb.active; ws.title = "Quote Rev2"
ws["B2"] = "SHREE PACKWELL INDUSTRIES"; ws["B2"].font = Font(bold=True, size=16)
ws["B3"] = "Plot 44, MIDC Chakan, Pune 410501  |  GSTIN 27AAXXX1234Z1ZP"
ws["B4"] = "QUOTATION against your RFQ dt 02-Nov-26   (our ref SPI/Q/2291)"
ws.merge_cells("B2:G2")
hdr = ["Sr", "Particulars of goods", "Size (mm)", "Annual Qty (nos)", "Rate / Pc (Rs.)", "Remarks"]
for c, h in enumerate(hdr, 2):
    cell = ws.cell(row=7, column=c, value=h); cell.font = Font(bold=True); cell.fill = PatternFill("solid", fgColor="DDDDDD")
for r, it in enumerate(items, 8):
    name = it["desc"].replace("RSC shipper carton", f"{it['ply']} Ply RSC Carton").replace(f", {it['ply']}-ply", "")
    ws.cell(row=r, column=2, value=r - 7); ws.cell(row=r, column=3, value=name.split(", ")[0] if it["kind"] == "RSC" else name)
    ws.cell(row=r, column=4, value=it["size"]); ws.cell(row=r, column=5, value=it["qty"])
    p = P["A"][it["id"]]
    ws.cell(row=r, column=6, value=f"{p}/-" if r % 9 == 0 else p)
    if it["kind"] == "SLEEVE":
        ws.cell(row=r, column=7, value="MOQ 2000 pcs")
    if it["kind"] == "DIE":
        ws.cell(row=r, column=7, value="tooling cost extra, Rs 18,000 one-time")
ws.column_dimensions["C"].width = 44; ws.column_dimensions["G"].width = 38
ws2 = wb.create_sheet("Terms")
for i, t in enumerate(["Rates are per piece, ex-works Chakan.", "Freight extra at actuals (we can arrange).", "GST @18% extra.",
                       "3% cash discount if payment received within 15 days of invoice.", "Price validity: 45 days from quote date."], 2):
    ws2.cell(row=i, column=2, value=t)
ws3 = wb.create_sheet("Technical")
tech = [("Q1 ISO 9001", "Yes - cert no. QMS/2291/IN, copy attached"), ("Q2 Food safe", "Yes, FSSAI compliant adhesives"),
        ("Q3 Capacity", "4,00,000 pcs / month"), ("Q4 Lead time", "14 days"), ("Q5 Payment", "Net 30 preferred"),
        ("Q6 Rejection last 12m", "1.2%"), ("Q7 AQL 1.5", "Accepted"), ("Q8 Validity", "45 days"),
        ("Q9 References", "Britannia (Pune), Haldiram (Nagpur)"), ("Q10 Deviations", "Payment Net 30 instead of Net 45")]
for i, (a, b) in enumerate(tech, 2):
    ws3.cell(row=i, column=2, value=a); ws3.cell(row=i, column=3, value=b)
wb.save(R / "A" / "Shree_Packwell_Quote_Rev2.xlsx")

# ---------- ISO certificate PDFs ----------
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
def cert(path, company, certno, issued, expiry):
    c = canvas.Canvas(str(path), pagesize=A4); w, h = A4
    c.setLineWidth(3); c.rect(15 * mm, 15 * mm, w - 30 * mm, h - 30 * mm)
    c.setFont("Helvetica-Bold", 22); c.drawCentredString(w / 2, h - 60 * mm, "CERTIFICATE OF REGISTRATION")
    c.setFont("Helvetica", 12); c.drawCentredString(w / 2, h - 80 * mm, "This is to certify that the Quality Management System of")
    c.setFont("Helvetica-Bold", 18); c.drawCentredString(w / 2, h - 100 * mm, company)
    c.setFont("Helvetica", 12)
    c.drawCentredString(w / 2, h - 120 * mm, "conforms to the requirements of ISO 9001:2015")
    c.drawCentredString(w / 2, h - 135 * mm, "Scope: Manufacture of corrugated boxes and packaging")
    c.drawString(35 * mm, h - 165 * mm, f"Certificate No: {certno}"); c.drawString(35 * mm, h - 175 * mm, f"Date of issue: {issued}")
    c.drawString(35 * mm, h - 185 * mm, f"Valid until: {expiry}")
    c.drawString(35 * mm, h - 215 * mm, "Certification body: Bureau Veritas Certification (India)")
    c.save()
cert(R / "A" / "ISO9001_certificate.pdf", "Shree Packwell Industries", "QMS/2291/IN", "01 July 2022", "30 June 2025")
cert(R / "B" / "ISO9001_certificate.pdf", "Orient Corrugators Pvt Ltd", "BV-IN-77412", "15 March 2024", "14 March 2027")
cert(R / "D" / "ISO9001_certificate.pdf", "Pacific Packaging Pte Ltd", "SG-QMS-20931", "10 Jan 2025", "09 Jan 2028")

# ---------- B: PDF on letterhead, rates per 100 pcs, discount in footnote ----------
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
st = getSampleStyleSheet()
doc = SimpleDocTemplate(str(R / "B" / "Orient_Corrugators_Offer.pdf"), pagesize=A4, topMargin=18 * mm, bottomMargin=20 * mm)
small = ParagraphStyle("s", parent=st["Normal"], fontSize=6.5, textColor=colors.grey, leading=8)
el = [Paragraph("<font size=17 color='#7a1f1f'><b>ORIENT CORRUGATORS PVT LTD</b></font>", st["Normal"]),
      Paragraph("Survey 118, Sriperumbudur Industrial Area, Tamil Nadu  |  Est. 1994  |  ISO 9001:2015", st["Normal"]),
      Spacer(1, 8), Paragraph("<b>Commercial Offer - Corrugated Boxes - Offer ref OC/SF/0811</b>", st["Heading3"]),
      Paragraph("Dear Sir, we are pleased to submit our offer for the items in your RFQ. We value a long association with Sunrise Foods.", st["Normal"]),
      Spacer(1, 6)]
rows = [["Item", "Description", "Rate*"]] + [[it["id"], it["desc"].replace(", ", " / ", 1), f"{P['B'][it['id']] * 100:,.0f}"] for it in items]
t = Table(rows, colWidths=[18 * mm, 120 * mm, 28 * mm], repeatRows=1)
t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7.5), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                       ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")), ("ALIGN", (2, 0), (2, -1), "RIGHT")]))
el += [t, Spacer(1, 6),
       Paragraph("* Rate in Rs. as stated. Kindly note: all rates are per 100 pcs. Freight extra at actuals. GST 18% extra. "
                 "A volume rebate of 4% on invoice value applies to cumulative orders above Rs 10,00,000 per year. Offer valid 30 days.", small),
       PageBreak(), Paragraph("<b>Technical &amp; Quality Response</b>", st["Heading3"])]
qa = [("Q1. ISO 9001", "Yes. Certificate BV-IN-77412 valid to March 2027 (enclosed)."), ("Q2. Food-safe", "Yes."),
      ("Q3. Capacity", "6,00,000 pcs per month."), ("Q4. Lead time", "10 days."), ("Q5. Payment", "Net 45 acceptable."),
      ("Q6. Rejection rate", "0.8% over last 12 months."), ("Q7. AQL 1.5", "Yes, accepted."), ("Q8. Validity", "30 days."),
      ("Q9. References", "ITC Foods, Pune; Parle Agro, Neemrana."), ("Q10. Deviations", "None.")]
for a, b in qa:
    el.append(Paragraph(f"<b>{a}</b> - {b}", st["Normal"])); el.append(Spacer(1, 4))
doc.build(el)

# ---------- C: Word doc, commercials in a paragraph, 27 of 30 lines ----------
from docx import Document
d = Document()
d.add_heading("METRO CARTONS PVT LTD", 1)
d.add_paragraph("Bhiwandi, Thane | Email: sales@metrocartons.example")
d.add_paragraph("Subject: Offer against your enquiry for corrugated packaging, FY27")
d.add_paragraph("Dear Procurement Team, thank you for the opportunity. We are pleased to offer the following. Please note our "
                "prices are delivered to your Pune plant, so no separate freight will be charged, and GST at 18% will be extra.")
d.add_paragraph("Our rates per piece, in rupees, are as follows: " +
                "; ".join(f"{it['id']} ({it['desc'].split(', ', 1)[1]}) at Rs. {P['C'][it['id']]}" for it in items if it["id"] in P["C"]) +
                f". We are not quoting {', '.join(C_SKIP)} (die-cut mailers) at this stage because we need your tooling drawings first.")
d.add_paragraph("On technical matters: we hold ISO 9001 certification. We can produce 2,50,000 boxes a month with a standard lead time "
                "of 7 days. We can accept Net 45. Our customer rejection rate over the last year was 3.5%. For inspection we would "
                "prefer AQL 2.5 and not 1.5. Our offer is valid for 30 days. References are available on request. "
                "Our FSSAI-compliant board is used for all food-contact orders.")
d.add_paragraph("Regards, Sanjay Mehta, Head - Key Accounts")
d.save(R / "C" / "Metro_Cartons_Offer.docx")

# ---------- D: angled photo of a printed USD rate card + cover email ----------
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np
def font(sz, bold=False):
    for p in ["/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"]:
        try: return ImageFont.truetype(p, sz, index=1 if bold else 0)
        except Exception:
            try: return ImageFont.truetype(p, sz)
            except Exception: pass
    return ImageFont.load_default()
W, H = 1300, 1900
card = Image.new("RGB", (W, H), (250, 248, 240)); dr = ImageDraw.Draw(card)
dr.text((60, 50), "PACIFIC PACKAGING PTE LTD", font=font(46, True), fill=(20, 40, 90))
dr.text((60, 112), "Singapore  |  Export Rate Card  Q4-2026", font=font(28), fill=(60, 60, 60))
dr.text((60, 160), "All prices in US DOLLARS (USD) per piece, CIF Mumbai", font=font(28, True), fill=(150, 30, 30))
y = 230
for x, h_ in [(60, "Code"), (230, "Description"), (900, "Ply"), (1030, "USD / pc")]:
    dr.text((x, y), h_, font=font(26, True), fill=(0, 0, 0))
dr.line((50, y + 40, W - 50, y + 40), fill=(0, 0, 0), width=3); y += 55
for n, it in enumerate(items):
    if n % 2 == 0:
        dr.rectangle((50, y - 8, W - 50, y + 40), fill=(232, 236, 244))
    dr.text((60, y), it["id"], font=font(26), fill=(10, 10, 10))
    dr.text((230, y), f"{it['kind'].title() if it['kind']!='RSC' else 'RSC'} {it['size']} mm", font=font(26), fill=(10, 10, 10))
    dr.text((900, y), f"{it['ply']}P", font=font(26), fill=(10, 10, 10))
    dr.text((1030, y), f"{D_USD[it['id']]:.3f}", font=font(26), fill=(10, 10, 10))
    y += 50
dr.text((60, y + 20), "Customs duty and IGST extra. Validity 30 days. Lead time 35 days (sea).", font=font(24), fill=(60, 60, 60))
bg = Image.new("RGB", (1800, 2300), (120, 95, 70))
rot = card.rotate(4.5, expand=True, resample=Image.BICUBIC, fillcolor=(120, 95, 70))
bg.paste(rot, (230, 180))
bg = bg.filter(ImageFilter.GaussianBlur(1.1))
a = np.array(bg).astype(np.float32)
yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
shade = 1.0 - 0.28 * (xx / a.shape[1]) - 0.10 * (yy / a.shape[0])
a = a * shade[..., None] + np.random.RandomState(3).normal(0, 6, a.shape)
Image.fromarray(np.clip(a, 0, 255).astype("uint8")).save(R / "D" / "IMG_4417.jpg", quality=72)
(R / "D" / "cover_email.txt").write_text(
    "From: Wei Lin Tan <weilin@pacificpack.example>\nSubject: RE: RFQ corrugated - Sunrise Foods\n\n"
    "Hi, attached is a photo of our current export rate card and our ISO certificate. Rates are USD per piece, CIF Mumbai, "
    "duty extra. Answers to your questions: ISO 9001 yes (attached). Food safe yes. Capacity 10 lakh pcs/month. Lead time 35 days by sea. "
    "Payment: 30% advance, balance against B/L copy. Rejection rate 0.5%. AQL 1.5 fine. Valid 30 days. References on request. "
    "Deviation: payment terms as stated.\n\nRegards, Wei Lin")

# ---------- E: one-line email ----------
(R / "E" / "email.txt").write_text(
    "From: Ramesh Iyer <ramesh@kaveripack.example>\nSubject: Re: RFQ\n\n"
    "Sir, rates - Rs 42/kg for the 5-ply boxes, 38 for the 3-ply boxes, 49 for 7-ply, rest same as last year, freight extra. "
    "Validity 60 days. ISO audit is scheduled for next month, we are not yet certified. Capacity 3 lakh/month, lead 12 days, "
    "net 60 payment please. Rejection last year 2.8%. AQL ok. Regards, Ramesh, Kaveri Packaging")

truth["vendors"] = {
    "A": dict(name="Shree Packwell Industries", currency="INR", unit="per piece", prices=P["A"], freight="extra",
              discount="3% if paid within 15 days"),
    "B": dict(name="Orient Corrugators Pvt Ltd", currency="INR", unit="per 100 pcs", prices=P["B"], freight="extra",
              discount="4% above Rs 10 lakh"),
    "C": dict(name="Metro Cartons Pvt Ltd", currency="INR", unit="per piece", prices=P["C"], freight="included", missing=C_SKIP),
    "D": dict(name="Pacific Packaging Pte Ltd", currency="USD", unit="per piece", prices_usd=D_USD, prices=P["D"], freight="CIF, duty extra", fx=FX),
    "E": dict(name="Kaveri Packaging", currency="INR", unit="per kg (RSC), last year (rest)", prices=P["E"], freight="extra",
              inferred=[it["id"] for it in items if it["kind"] != "RSC"]),
}
(D / "ground_truth.json").write_text(json.dumps(truth, indent=2))
tot = sum(it["qty"] * it["last_po"] for it in items)
print("items", len(items), "baseline annual value INR", round(tot))
