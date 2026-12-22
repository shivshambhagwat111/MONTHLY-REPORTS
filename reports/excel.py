"""Write the three Excel reports in the same layout as the existing Sep-Nov 2026 files."""
from __future__ import annotations

import io

import xlsxwriter

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FULL = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER",
        "OCTOBER", "NOVEMBER", "DECEMBER"]
SUBTITLE = "( Dairy + Bakery + Oils + Organic + Proteins )"
REPORTS = ("longtail", "sku", "plan")

SHEET_NAMES = {"longtail": "Long Tail", "sku": "SKU Count", "plan": "Plan vs Receipt vs Sales"}


class ReportUnavailable(ValueError):
    """The selected month lacks the data a report needs (message is user-facing)."""


# ---------------------------------------------------------------- month helpers
def _ym(month: str) -> tuple[int, int]:
    y, m = month.split("-")
    return int(y), int(m)


def shift(month: str, delta: int) -> str:
    y, m = _ym(month)
    i = y * 12 + (m - 1) + delta
    return f"{i // 12}-{i % 12 + 1:02d}"


def window(month: str, n: int) -> list[str]:
    return [shift(month, d) for d in range(-(n - 1), 1)]


def short(month: str) -> str:  # Nov
    return MON[_ym(month)[1] - 1]


def yy(month: str) -> str:
    return f"{_ym(month)[0] % 100:02d}"


def file_name(kind: str, month: str, n: int | None = None) -> str:
    from .registry import REPORTS
    n = n or (REPORTS[kind].months if kind in REPORTS else 3)
    w = f"({short(window(month, n)[0]).upper()}-{short(month).upper()})"
    if kind == "longtail":
        return f"LONG_TAIL_ANALYSIS_ALL_INDIA_{w}.xlsx"
    if kind == "sku":
        return f"SKU_COUNT_ANALYSIS_ALL_INDIA_{w}.xlsx"
    if kind == "plan":
        return f"ZONE_BRANCH_WISE_LONG_TAIL_PLAN VS RECEIPT VS ACTUAL SALES_(SKU_COUNT)_{short(month).upper()}{yy(month)}.xlsx"
    return f"LONG_TAIL_REPORTS_{short(month).upper()}{yy(month)}.xlsx"


# ---------------------------------------------------------------- shared building blocks
class _Fmt:
    """Cache of xlsxwriter formats."""

    def __init__(self, wb):
        self.wb, self.cache = wb, {}

    def __call__(self, **kw):
        base = {"font_name": "Calibri", "font_size": 10, "valign": "vcenter"}
        base.update(kw)
        key = tuple(sorted(base.items()))
        if key not in self.cache:
            self.cache[key] = self.wb.add_format(base)
        return self.cache[key]


def _ordered(branches: dict) -> list[tuple[str, dict]]:
    return sorted(branches.items(), key=lambda kv: (kv[1]["zone"].lower(), kv[1]["name"].lower()))


def _scale(ws, rng):
    ws.conditional_format(rng, {"type": "3_color_scale", "min_color": "#F8696B", "mid_type": "percentile",
                                "mid_value": 50, "mid_color": "#FCFCFF", "max_color": "#63BE7B"})


def _footer(ws, fmt, row, last_col, text):
    if text:
        ws.merge_range(row, 0, row, last_col, text,
                       fmt(font_size=12, italic=True, font_color="#595959", align="left", border=0))
        ws.set_row(row, 17)


def _page(ws, landscape, header_rows):
    ws.hide_gridlines(2)
    ws.set_paper(9)
    if landscape:
        ws.set_landscape()
    else:
        ws.set_portrait()
    ws.fit_to_pages(1, 0)
    ws.repeat_rows(0, header_rows - 1)


# ---------------------------------------------------------------- report 1 and 2: 3-month trend
_TREND = {
    "longtail": dict(
        sheet="Long Tail",
        title=lambda ms, n: f"Branch Wise Long Tail Analysis \u2013 {short(ms[0])}'{yy(ms[0])} to {short(ms[-1])}'{yy(ms[-1])} | All India",
        title_fill="#153D64", title_size=23, sub_fill="#ADADAD", block_size=10.5, head_fill="#F2CEEF",
        blocks=[("Total Long Tail Dry SKUs Sold", "dry", "#FFFF00"),
                ("Total Long Tail Chilled SKUs Sold", "chilled", "#FFC000"),
                ("Total Long Tail SKUs Sold", "lt", "#92D050")],
        bands=("#FBE2D5", "#C0E6F5"), month_label=lambda m: f"{short(m)}-{yy(m)}", net_bold="#0E2841"),
    "sku": dict(
        sheet="SKU Count",
        title=lambda ms, n: f"SKU COUNT ANALYSIS \u2013 {short(ms[0])}'{yy(ms[0])} to {short(ms[-1])}'{yy(ms[-1])} |  All-India ({n} Zones)",
        title_fill="#1F4E78", title_size=21, sub_fill="#A6C9EC", block_size=14, head_fill="#B4C6E7",
        blocks=[("Total SKUs Sold", "total", "#FFFF00"),
                ("Pareto SKUs Sold", "pareto", "#FFC000"),
                ("Potential Pareto SKUs Sold", "potential", "#C6E0B4")],
        bands=("#F2DCDB", "#EBF1DE"), month_label=lambda m: f"{short(m)}'{yy(m)}", net_bold=None),
}


def _col(c: int) -> str:
    return xlsxwriter.utility.xl_col_to_name(c)


def _write_trend(wb, ws, fmt, kind: str, history: dict, month: str, settings: dict):
    spec = _TREND[kind]
    from .registry import REPORTS
    n = REPORTS[kind].months
    ms = window(month, n)
    hist = history["months"]
    rows = _ordered(hist[month]["branches"])
    zones = sorted({b["zone"] for _, b in rows}, key=str.lower)
    zone_idx = {z: i for i, z in enumerate(zones)}

    # column layout: block 1 = No, Zone, Branch, months, net ; blocks 2/3 = No, Branch, months, net
    starts, c = [], 0
    for i in range(3):
        starts.append(c)
        c += (3 if i == 0 else 2) + n + 1 + 1  # +1 spacer
    last_col = c - 2
    widths = []
    for i in range(3):
        widths += ([4, 13, 17] if i == 0 else [4, 17]) + [7] * n + [11] + [2]
    for ci, w in enumerate(widths[:-1]):
        ws.set_column(ci, ci, w - 0.71)  # xlsxwriter adds 0.71 padding; match the original widths

    ws.set_row(0, 40); ws.set_row(1, 18); ws.set_row(2, 28); ws.set_row(3, 28)
    ws.merge_range(0, 0, 0, last_col, spec["title"](ms, len(zones)),
                   fmt(font_size=spec["title_size"], bold=True, font_color="#FFFFFF", bg_color=spec["title_fill"], align="center"))
    ws.merge_range(1, 0, 1, last_col, SUBTITLE, fmt(font_size=12, bold=True, bg_color=spec["sub_fill"], align="center"))

    head = fmt(bold=True, bg_color=spec["head_fill"], border=1, align="left", valign="top", text_wrap=True)
    net_label = f"Net Addn in\n{short(ms[-1])} wrt {short(ms[-2])}"
    first = 4  # first data row (0-based)
    for bi, (btitle, key, color) in enumerate(spec["blocks"]):
        s = starts[bi]
        width = (3 if bi == 0 else 2) + n + 1
        ws.merge_range(2, s, 2, s + width - 1, btitle,
                       fmt(font_size=spec["block_size"], bold=True, bg_color=color, border=1, align="center"))
        labels = (["No.", "Zone", "Branch Name"] if bi == 0 else ["No.", "Branch Name"]) + \
                 [spec["month_label"](m) for m in ms] + [net_label]
        for j, lab in enumerate(labels):
            ws.write(3, s + j, lab, head)
        m0 = s + (3 if bi == 0 else 2)  # first month column
        for r, (so, b) in enumerate(rows):
            band = spec["bands"][zone_idx[b["zone"]] % 2]
            row = first + r
            ws.set_row(row, 14.5)
            fl = fmt(bg_color=band, border=1, align="left")
            fr = fmt(bg_color=band, border=1, align="right")
            ws.write_number(row, s, r + 1, fr)
            if bi == 0:
                ws.write(row, s + 1, b["zone"], fl)
                ws.write(row, s + 2, b["name"], fl)
            else:
                ws.write(row, s + 1, b["name"], fl)
            vals = []
            for j, m in enumerate(ms):
                if m not in hist:
                    ws.write_blank(row, m0 + j, None, fmt(bg_color=color, border=1, align="right"))
                    vals.append(None)
                    continue
                v = int(hist[m]["branches"].get(so, {}).get(key) or 0)
                ws.write_number(row, m0 + j, v, fmt(bg_color=color, border=1, align="right"))
                vals.append(v)
            nf = fmt(border=1, align="right", bold=bool(spec["net_bold"]),
                     font_color=(spec["net_bold"] if bi == 0 else None) or "#000000")  # only the first net column is navy
            nc = m0 + n
            if vals[-1] is not None and vals[-2] is not None:
                a, bcol = _col(m0 + n - 1), _col(m0 + n - 2)
                ws.write_formula(row, nc, f"={a}{row + 1}-{bcol}{row + 1}", nf, vals[-1] - vals[-2])
            else:
                ws.write_blank(row, nc, None, nf)
        _scale(ws, f"{_col(m0 + n)}{first + 1}:{_col(m0 + n)}{first + len(rows)}")

    ws.freeze_panes(4, 0)
    _footer(ws, fmt, first + len(rows) + 1, last_col, settings.get("footnote", ""))
    _page(ws, True, 4)


# ---------------------------------------------------------------- report 3: plan vs receipt vs sales
def _write_plan(wb, ws, fmt, history: dict, month: str, settings: dict):
    hist = history["months"]
    branches = hist[month]["branches"]
    if any(b.get("plan") is None or b.get("receipts") is None for b in branches.values()):
        raise ReportUnavailable(
            f"The Plan vs Receipt vs Sales report needs the Dispatch file, which was not uploaded for "
            f"{short(month)}-{yy(month)}. Upload that month's three files to enable it.")
    rows = _ordered(branches)
    zones = sorted({b["zone"] for _, b in rows}, key=str.lower)
    zone_idx = {z: i for i, z in enumerate(zones)}
    tag = f"{short(month).upper()} {_ym(month)[0]}"
    for ci, w in enumerate([4.5, 13, 17, 17, 16, 15, 17, 17]):
        ws.set_column(ci, ci, w - 0.71)
    ws.set_row(0, 45); ws.set_row(1, 18); ws.set_row(2, 48)
    ws.merge_range(0, 0, 0, 7, f"ZONE-WISE BRANCH-WISE LONG TAIL SALES PLAN Vs RECEIPT Vs ACTUAL SALES  (SKU COUNT)\n{FULL[_ym(month)[1] - 1]} {_ym(month)[0]}",
                   fmt(font_size=14, bold=True, font_color="#FFFFFF", bg_color="#1F4E79", align="center", text_wrap=True))
    ws.merge_range(1, 0, 1, 7, SUBTITLE, fmt(font_size=12, bold=True, bg_color="#A6C9EC", align="center"))
    head = fmt(font_size=11, bold=True, bg_color="#FABF8F", border=1, align="left", valign="top", text_wrap=True)
    for j, lab in enumerate(["No.", "Zone", "Branch", f"Long Tail Branch Sales Plan {tag}", f"Actual Receipts in {tag}",
                             f"Long Tail Sales CMCY {tag}", "Sales Adherence to Long Tail Sales Plan",
                             "Sales Adherence to Actual Receipts"]):
        ws.write(2, j, lab, head)
    pct = fmt(border=1, align="right", num_format="0%")
    for r, (so, b) in enumerate(rows):
        row = 3 + r
        ws.set_row(row, 14.5)
        band = ("#DCE6F1", "#EBF1DE")[zone_idx[b["zone"]] % 2]
        fl, fr, fn = fmt(bg_color=band, border=1, align="left"), fmt(bg_color=band, border=1, align="right"), fmt(border=1, align="right")
        ws.write_number(row, 0, r + 1, fr)
        ws.write(row, 1, b["zone"], fl)
        ws.write(row, 2, b["name"], fl)
        plan, rec, sales = int(b["plan"]), int(b["receipts"]), int(b["lt"])
        ws.write_number(row, 3, plan, fn)
        ws.write_number(row, 4, rec, fn)
        ws.write_number(row, 5, sales, fn)
        n_ = row + 1
        ws.write_formula(row, 6, f"=IFERROR(F{n_}/D{n_},0)", pct, sales / plan if plan else 0)
        ws.write_formula(row, 7, f"=IFERROR(F{n_}/E{n_},0)", pct, sales / rec if rec else 0)
    _scale(ws, f"G4:G{3 + len(rows)}")
    _scale(ws, f"H4:H{3 + len(rows)}")
    ws.freeze_panes(3, 0)
    _footer(ws, fmt, 3 + len(rows) + 1, 7, settings.get("footnote", ""))
    _page(ws, False, 3)


# ---------------------------------------------------------------- entry point
def render(kinds, history: dict, month: str, settings: dict) -> bytes:
    """Return an .xlsx (as bytes) containing the requested report(s), one sheet each."""
    if month not in history["months"]:
        raise ReportUnavailable(f"No data for {month}.")
    buf = io.BytesIO()
    wb = xlsxwriter.Workbook(buf, {"in_memory": True})
    fmt = _Fmt(wb)
    try:
        for kind in kinds:
            ws = wb.add_worksheet(SHEET_NAMES[kind])
            if kind == "plan":
                _write_plan(wb, ws, fmt, history, month, settings)
            else:
                _write_trend(wb, ws, fmt, kind, history, month, settings)
    finally:
        wb.close()
    return buf.getvalue()
