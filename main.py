import uvicorn
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.templating import Jinja2Templates
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.lib.pagesizes import A4, landscape, portrait
from num2words import num2words
import textwrap
import traceback

app = FastAPI()
templates = Jinja2Templates(directory="templates")

def clean_text(text):
    if not text: return ""
    text = text.replace("₹", "Rs.")
    return text.encode('ascii', 'ignore').decode('ascii')

@app.get("/")
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/api/convert_words")
async def api_convert_words(amount: str = Form(...)):
    try:
        clean = amount.replace(",", "").strip()
        if not clean: return JSONResponse({"words": ""})
        val = float(clean)
        rupees = int(val)
        paise = int(round((val - rupees) * 100))
        w = []
        if rupees > 0: w.append(num2words(rupees, lang='en_IN').title() + " Rupees")
        elif rupees == 0 and paise == 0: return JSONResponse({"words": "Zero Rupees"})
        if paise > 0: w.append(num2words(paise, lang='en_IN').title() + " Paise")
        res = " and ".join(w) + " Only"
        return JSONResponse({"words": res.replace(",", "")})
    except: return JSONResponse({"words": "Error"})

@app.post("/generate")
async def generate_pdf(
    payee_name: str = Form(...), date_val: str = Form(...),
    amount: str = Form(...), amount_words: str = Form(...),
    is_ac_payee: bool = Form(False), is_bearer_strike: bool = Form(False),
    global_x: float = Form(0.0), global_y: float = Form(0.0),
    date_x: float = Form(161.0), date_y: float = Form(82.0),
    date_size: float = Form(12.0), date_space: float = Form(6.4),
    payee_x: float = Form(18.0), payee_y: float = Form(66.0),
    payee_size: float = Form(11.0), payee_space: float = Form(0.0),
    words_x: float = Form(25.0), words_y: float = Form(54.0),
    words_size: float = Form(10.0), words_space: float = Form(0.0),
    words_wrap_len: int = Form(50),
    num_x: float = Form(165.0), num_y: float = Form(53.0),
    num_size: float = Form(13.0), num_space: float = Form(0.0),
    ac_x: float = Form(45.0), ac_y: float = Form(78.0),
    bear_x: float = Form(188.0), bear_y: float = Form(66.0),
    # New Param: feed_orientation
    feed_orientation: str = Form("horizontal"), # horizontal or vertical
):
    try:
        filename = "cheque_print.pdf"
        
        # LOGIC:
        # If Horizontal: Use Landscape A4. Text is normal.
        # If Vertical: Use Portrait A4. Rotate Grid -90 degrees.
        
        if feed_orientation == "vertical":
            c = canvas.Canvas(filename, pagesize=portrait(A4))
            PAGE_W, PAGE_H = portrait(A4)
            # Setup Vertical Context: Rotate 90 clockwise or counter-clockwise?
            # Standard Short Edge Feed usually requires -90 (270) rotation so text runs up the page.
            c.translate(0, PAGE_H) 
            c.rotate(-90)
            # After rotation, X acts like Y, Y acts like X.
            # We map our Cheque Grid (203x93) into this new space.
            
            # Origin Calculation (Vertical Mode)
            # We treat the "Top Left" of the physical paper as (0,0) in our logic
            ox = global_x * mm
            oy = global_y * mm 
            
        else:
            # Standard Horizontal
            c = canvas.Canvas(filename, pagesize=landscape(A4))
            PAGE_W, PAGE_H = landscape(A4)
            CHEQUE_H = 93 * mm
            # Default to Center Left
            ox = global_x * mm
            oy = ((PAGE_H - CHEQUE_H)/2) + (global_y * mm)

        def draw_text(x_mm, y_mm, text, font="Helvetica-Bold", size=12, space=0):
            safe = clean_text(text)
            text_obj = c.beginText()
            # Coordinates are relative to ox, oy
            text_obj.setTextOrigin(ox + (x_mm * mm), oy + (y_mm * mm))
            text_obj.setFont(font, size)
            text_obj.setCharSpace(space)
            text_obj.textLine(safe)
            c.drawText(text_obj)

        # Date
        date_clean = "".join(filter(str.isdigit, date_val))
        if len(date_clean) == 8 and date_clean.startswith("20"):
             yyyy, mm_val, dd = date_clean[0:4], date_clean[4:6], date_clean[6:8]
             date_clean = dd + mm_val + yyyy

        c.setFont("Helvetica-Bold", date_size)
        for i, char in enumerate(date_clean[:8]):
            tx = ox + (date_x * mm) + (i * date_space * mm)
            ty = oy + (date_y * mm)
            c.drawString(tx, ty, char)

        draw_text(payee_x, payee_y, f"** {payee_name} **", size=payee_size, space=payee_space)

        lines = textwrap.wrap(clean_text(amount_words), width=words_wrap_len)
        if len(lines) > 0: draw_text(words_x, words_y, lines[0], "Helvetica", words_size, words_space)
        if len(lines) > 1: draw_text(words_x - 10, words_y - 7.5, lines[1], "Helvetica", words_size, words_space)

        draw_text(num_x, num_y, f"**{amount}/-", size=num_size, space=num_space)

        if is_ac_payee:
            c.saveState()
            c.translate(ox + ac_x*mm, oy + ac_y*mm)
            c.rotate(35)
            c.setLineWidth(1.2)
            c.line(-12*mm, 2*mm, 12*mm, 2*mm)
            c.line(-12*mm, -2*mm, 12*mm, -2*mm)
            c.setFont("Helvetica-Bold", 7)
            c.drawCentredString(0, -1.5, "A/C PAYEE")
            c.restoreState()

        if is_bearer_strike:
            bx, by = ox + bear_x*mm, oy + bear_y*mm
            c.setLineWidth(1)
            c.line(bx, by, bx + 12*mm, by)

        c.showPage()
        c.save()
        return FileResponse(filename, filename=filename)
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
