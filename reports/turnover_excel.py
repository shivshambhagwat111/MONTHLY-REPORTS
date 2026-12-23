"""Excel writer for the division turnover report (zone, branch and FFR tables, same look as the existing reports)."""
from __future__ import annotations

import io

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from . import turnover as tn

YELLOW, GREEN = "#FFFF00", "#C6EFCE"
CATS = [c for c, _ in tn.CATEGORIES] + [tn.ALL]
LABELS = {"zone": ["No", "Zone"], "branch": ["No", "Zone", "Branch"], "ffr": ["No", "Zone", "Branch", "FFR"]}
HEAD3 = {"zone": ("Line Cont. to Zone %", "Zone Cont. to Div. %"),
         "branch": ("Line Cont. to Branch %", "Branch Cont. to Zone %"),
         "ffr": ("Line Cont. to FFR %", "FFR Cont. to Branch %")}
BLOCK_ORDER = (("H1", "prev"), ("H2", "prev"), ("FY", "prev"), ("H1", "cur"), ("H2", "cur"), ("FY", "cur"))
NCAT = len(CATS)


def _growth(cy: float, ly: float):
    return "NA" if ly == 0 else (cy - ly) / ly


def _share(a: float, b: float):
    return "NA" if b == 0 else a / b


class _Fmt:
    def __init__(self, wb):
        base = {"font_name": "Calibri", "font_size": 11, "border": 1}
        mk = lambda **kw: wb.add_format({**base, **kw})
        self.h_big = mk(bold=True, bg_color=YELLOW, align="center", valign="vcenter", text_wrap=True)
        self.h_small = mk(bold=True, bg_color=YELLOW, align="center", valign="top", text_wrap=True, font_size=9)
        self.gap_h = mk(bg_color=YELLOW)
        self.title = wb.add_format({"font_name": "Calibri", "font_size": 12, "bold": True})
        self.txt = mk()
        self.num = mk(num_format="#,##0")
        self.pct = mk(num_format="0%", bg_color=GREEN, align="right")
        self.t_no = mk(bold=True, align="center", valign="vcenter")
        self.t_txt = mk(bold=True)
        self.t_num = mk(bold=True, num_format="#,##0")
        self.t_pct = mk(bold=True, num_format="0%", bg_color=GREEN, align="right")
        self.t_blank = mk(bold=True, bg_color=GREEN)
        self.gap = mk(bg_color=YELLOW)


class _Sheet:
    def __init__(self, wb, name: str, level: str, M, fmt: _Fmt):
        self.ws = wb.add_worksheet(name)
        self.level, self.M, self.f = level, M, fmt
        self.nl = len(LABELS[level])
        self.c_total = self.nl                     # 0-based first column of the Total section
        self.c_lt = self.c_total + NCAT * 5 + 1    # after one spacer
        self.last = self.c_lt + NCAT * 5 - 1
        self._widths()

    def _widths(self):
        ws, lv = self.ws, self.level
        ws.set_column(0, 0, 4)
        ws.set_column(1, 1, 20)
        if lv in ("branch", "ffr"):
            ws.set_column(2, 2, 21.5)
        if lv == "ffr":
            ws.set_column(3, 3, 28.6)
        for c0 in (self.c_total, self.c_lt):
            for k in range(NCAT):
                b = c0 + k * 5
                w = 9.5 if k == NCAT - 1 else 7.5 if (k or lv != "zone") else 8.5
                ws.set_column(b, b + 1, w)
                ws.set_column(b + 2, b + 4, 6.5)
        ws.set_column(self.c_lt - 1, self.c_lt - 1, 1.5)

    # ---- header (3 rows) at 0-based row r; returns the next free row
    def header(self, r: int, block: str, rel: str) -> int:
        ws, f, M = self.ws, self.f, self.M
        lab = tn.period_labels(M.fy if rel == "cur" else M.fy - 1)
        cy_l, ly_l = lab["cy"][block], lab["ly"][block]
        for i, name in enumerate(LABELS[self.level]):
            ws.merge_range(r, i, r + 2, i, name, f.h_big)
        for c0, title in ((self.c_total, "Total (Cr)"), (self.c_lt, "Longtail (Cr)")):
            ws.merge_range(r, c0, r, c0 + NCAT * 5 - 1, title, f.h_big)
            for k, cat in enumerate(CATS):
                b = c0 + k * 5
                ws.merge_range(r + 1, b, r + 1, b + 4, cat, f.h_big)
                for j, t in enumerate((cy_l, ly_l, "% Growth") + HEAD3[self.level]):
                    ws.write(r + 2, b + j, t, f.h_small)
        ws.write_blank(r, self.c_lt - 1, None, f.gap_h)
        ws.write_blank(r + 1, self.c_lt - 1, None, f.gap_h)
        ws.write_blank(r + 2, self.c_lt - 1, None, f.gap_h)
        ws.set_row(r + 2, 40.5)
        return r + 3

    # ---- one row of numbers. kind: 'data' (5 numbers per category) or 'total' (3)
    def numbers(self, r: int, level: str, key: tuple, block: str, rel: str, kind: str, parent: tuple | None = None):
        ws, f, M = self.ws, self.f, self.M
        for side, c0 in (("total", self.c_total), ("lt", self.c_lt)):
            all_cy, _ = M.pair(side, level, key, tn.ALL, block, rel)
            for k, cat in enumerate(CATS):
                b = c0 + k * 5
                cy, ly = M.pair(side, level, key, cat, block, rel)
                ws.write_number(r, b, cy, f.t_num if kind == "total" else f.num)
                ws.write_number(r, b + 1, ly, f.t_num if kind == "total" else f.num)
                g = _growth(cy, ly)
                ws.write(r, b + 2, g, f.t_pct if kind == "total" else f.pct)
                if kind == "total":
                    ws.write_blank(r, b + 3, None, f.t_blank)
                    ws.write_blank(r, b + 4, None, f.t_blank)
                else:
                    ws.write(r, b + 3, _share(cy, all_cy), f.pct)
                    plevel, pkey = parent
                    pcy, _ = M.pair(side, plevel, pkey, cat, block, rel)
                    ws.write(r, b + 4, _share(cy, pcy), f.pct)
        ws.write_blank(r, self.c_lt - 1, None, f.gap)

    def labels(self, r: int, no, zone_label=None, branch=None, ffr=None, total_label=None, kind="data"):
        ws, f = self.ws, self.f
        cells = [no, zone_label, branch, ffr][: self.nl]
        for i, v in enumerate(cells):
            if kind == "data":
                ws.write(r, i, v if v is not None else "", f.txt)
            else:
                ws.write(r, i, v if v is not None else "", f.t_no if i == 0 else f.txt)

    # ---- one period block; returns the next free row
    def block(self, r: int, block: str, rel: str) -> int:
        M, lv, ws, f = self.M, self.level, self.ws, self.f
        r = self.header(r, block, rel)
        zones = M.zones
        if lv == "zone":
            for i, (z, zl) in enumerate(zones):
                self.labels(r, i + 1, zl)
                self.numbers(r, "zone", (z,), block, rel, "data", ("div", ()))
                r += 1
            ws.merge_range(r, 0, r, 1, "Total", self.f.t_no)
            self.numbers(r, "div", (), block, rel, "total")
            return r + 1

        branches = M.entities("branch")
        ffrs = M.ffr_rows(block, rel) if lv == "ffr" else None
        for z, zl in zones:
            zb = [b for b in branches if b[0] == z]
            for bi, (zz, br) in enumerate(zb):
                if lv == "branch":
                    self.labels(r, bi + 1, zl, br)
                    self.numbers(r, "branch", (zz, br), block, rel, "data", ("zone", (zz,)))
                    r += 1
                else:
                    rows = ffrs.get((zz, br), [])
                    if not rows:
                        continue
                    for fi, ff in enumerate(rows):
                        self.labels(r, fi + 1, zl, br, ff)
                        self.numbers(r, "ffr", (zz, br, ff), block, rel, "data", ("branch", (zz, br)))
                        r += 1
                    self.labels(r, None, zl, br, "Total", kind="total")
                    self.numbers(r, "branch", (zz, br), block, rel, "total")
                    r += 1
            if lv == "branch":
                self.labels(r, None, zl, "Total", kind="total")
            else:
                self.labels(r, None, zl, "Zone Total", kind="total")
            self.numbers(r, "zone", (z,), block, rel, "total")
            r += 1
        self.labels(r, None, M.division, "Total", kind="total")
        self.numbers(r, "div", (), block, rel, "total")
        return r + 1


def render(M) -> bytes:
    """M = turnover.Turnover. Sheets: Zone Wise, Branch Wise, then one FFR sheet per period."""
    bio = io.BytesIO()
    wb = xlsxwriter.Workbook(bio, {"in_memory": True})
    fmt = _Fmt(wb)

    for name, level in (("Zone Wise", "zone"), ("Branch Wise", "branch")):
        sh = _Sheet(wb, name, level, M, fmt)
        r = 0
        for i, (block, rel) in enumerate(BLOCK_ORDER):
            if i == 3:                                      # a title row opens the current financial year
                r += 3
                sh.ws.write(r, 0, f"FY {M.fy}-{str(M.fy + 1)[2:]} ", fmt.title)
                sh.ws.set_row(r, 15.5)
                r += 1
            r = sh.block(r, block, rel) + (1 if i != 2 else 0)
        sh.ws.freeze_panes(0, 0)

    for block, rel in (("FY", "prev"), ("H1", "prev"), ("H2", "prev"), ("FY", "cur"), ("H1", "cur"), ("H2", "cur")):
        fy = M.fy if rel == "cur" else M.fy - 1
        sh = _Sheet(wb, "FFR " + tn.block_sheet_name(block, fy), "ffr", M, fmt)
        sh.block(0, block, rel)
        sh.ws.freeze_panes(3, 4)
    wb.close()
    return bio.getvalue()
