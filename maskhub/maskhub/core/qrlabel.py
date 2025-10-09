import io
import os
import re
import tempfile
from datetime import datetime
from uuid import uuid4

import barcode
import qrcode
from PIL import Image
from barcode.writer import ImageWriter
from fpdf import FPDF


def truncate(s, max_length=15):
    """Truncate with an ellipsis"""
    return s if len(s) < max_length else s[: max_length - 3] + "..."


def render_pdf(name, id, table, url, page_size=50, qrcode_size=10, margin=3):
    """Renders the pdf"""
    # Set up the page
    pdf = FPDF(format=(50, 50))
    pdf.set_auto_page_break(False)
    pdf.set_margins(margin, margin, 0)
    pdf.add_page()

    # Write the title and the ID
    pdf.set_font("Arial", "B", 8)
    pdf.cell(page_size - margin * 2, 4, truncate(name), 1, 1)
    pdf.set_font("Courier", "B", 6)
    pdf.cell(page_size - margin * 2, 3, f"#{id}", 1, 1)

    # Draw the table
    pdf.set_font("Arial", "B", 6)
    for key, value in table.items():
        pdf.cell(10, 3, key, 1, 0)
        pdf.cell(page_size - margin * 2 - 10, 3, truncate(value), 1, 1)

    # Timestamp
    pdf.set_font("Arial", "", 5)
    dt = "Printed: " + datetime.now().strftime("%d %B %Y")
    pdf.cell(page_size - margin * 2, 3, dt, 1, 0)

    # Draw the barcode
    barcode_data = re.sub("[^-0-9A-Z.$/+%]", " ", name.upper())[:25]
    ean = barcode.get("code39", barcode_data, writer=ImageWriter())
    barcode_filename = os.path.join(tempfile.gettempdir(), str(uuid4()))
    opts = dict(module_height=5, text_distance=1, write_text=False)
    barcode_filename = ean.save(barcode_filename, opts)
    im = Image.open(barcode_filename)
    w, h = im.size
    aspect_ratio = h / w
    barcode_height = page_size * aspect_ratio
    pdf.image(barcode_filename, 0, page_size - barcode_height, page_size)

    # Draw the QR code
    img = qrcode.make(url, border=0)
    qr_filename = os.path.join(tempfile.gettempdir(), f"{uuid4()}.png")
    img.save(qr_filename)
    pdf.image(
        qr_filename,
        margin,
        page_size - qrcode_size - barcode_height,
        qrcode_size,
    )

    # Save to disk
    pdf_filename = os.path.join(tempfile.gettempdir(), f"{uuid4()}.pdf")
    pdf.output(pdf_filename, "F")

    # Return a buffer
    with open(pdf_filename, "rb") as f:
        return io.BytesIO(f.read())
