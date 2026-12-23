"""Blank Excel templates that show a beginner exactly what each raw file looks like.

The template uses the same layout as the real SAP export (title row, month row, heading row, data rows),
so a real export, or a filled-in template, is accepted by the website.
"""
from __future__ import annotations

import io

import xlsxwriter

from .registry import INPUTS


def build_template(kind: str, month_text: str) -> bytes:
    """month_text like 'DEC 2026'."""
    spec = INPUTS[kind]
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    ws = wb.add_worksheet("Data")
    f = lambda **kw: wb.add_format({"font_name": "Calibri", "font_size": 10, **kw})
    title = f(bold=True, font_size=12)
    grp = f(bold=True, text_wrap=True, valign="top", bg_color="#FFF2CC", border=1)
    head = f(bold=True, bg_color="#B4C6E7", border=1)
    cell = f(border=1)
    num = f(border=1, num_format="0.0000")
    sample = f(border=1, font_color="#7f7f7f", italic=True)

    ncols = len(spec.layout)
    ws.write(0, 0, spec.sap_title, title)
    ws.set_row(2, 44)
    for c, v in enumerate(spec.group_row):
        if v is not None:
            ws.write(2, c, v.replace("{MON}", month_text), grp)
    # heading row: a label followed by None cells is one merged heading
    c = 0
    hdr = list(spec.header_row)
    while c < len(hdr):
        span = 1
        while c + span < len(hdr) and hdr[c + span] is None:
            span += 1
        if span > 1:
            ws.merge_range(3, c, 3, c + span - 1, hdr[c], head)
        else:
            ws.write(3, c, hdr[c] or "", head)
        c += span
    for r, row in enumerate(spec.samples):
        for c, v in enumerate(row):
            col = spec.layout[c]
            ws.write(4 + r, c, v, num if (col in spec.numeric and v != "") else sample if col not in spec.numeric else cell)
    widths = {"zone": 14, "so": 12, "branch": 18, "div": 8, "divname": 16, "matc": 12, "mat": 34, "netwt": 11, "lg": 20}
    for c, col in enumerate(spec.layout):
        ws.set_column(c, c, widths.get(col, 14))
    ws.freeze_panes(4, 0)

    # ---- Read-me sheet
    rd = wb.add_worksheet("Read me")
    rd.set_column(0, 0, 24)
    rd.set_column(1, 1, 90)
    rd.write(0, 0, f"{spec.label} - how this file must look", f(bold=True, font_size=14))
    lines = [
        ("What it is", spec.what),
        ("Where it comes from", spec.how),
        ("Month", f"Cell with the month text (now '{month_text}') in row 3 tells the website which month the file is for. "
                  "Your real SAP export already has it." if spec.has_month else
                  "This file has no month of its own: on the website you choose the report month (or year) and drop "
                  "the file in the matching box."),
        ("Layout", "Keep rows 1-4 exactly as they are. Data starts in row 5. A final 'Result' / 'Overall Result' row is fine, it is ignored."),
        ("Sample rows", "The 3 grey rows in the 'Data' sheet are made up. Delete them and paste your own rows."),
        ("Do not", "Do not round numbers, rename headings, add extra columns or merge your own cells."),
    ]
    for i, (a, b) in enumerate(lines, start=2):
        rd.write(i, 0, a, f(bold=True, valign="top"))
        rd.write(i, 1, b, f(text_wrap=True, valign="top"))
    r0 = len(lines) + 4
    rd.write(r0, 0, "Column", f(bold=True, bg_color="#B4C6E7", border=1))
    rd.write(r0, 1, "What it holds", f(bold=True, bg_color="#B4C6E7", border=1))
    for i, (a, b) in enumerate(spec.columns, start=r0 + 1):
        rd.write(i, 0, a, f(border=1, valign="top"))
        rd.write(i, 1, b, f(border=1, text_wrap=True, valign="top"))
    wb.close()
    return buf.getvalue()
