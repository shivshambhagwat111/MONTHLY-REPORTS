"""Excel writer for the MFS + E-com Branch x Player matrix (six sheets, same look as the existing report)."""
from __future__ import annotations

import io

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from .mfs import GROUPS, LG_COLS

YELLOW, BLUE = "#FFFF00", "#D9E6F3"
FULL_MONTHS = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER",
               "NOVEMBER", "DECEMBER"]


def period_title(month: str) -> str:
    """'APRIL - NOVEMBER 2026' (the financial year runs April to March)."""
    y, m = int(month[:4]), int(month[5:7])
    name = FULL_MONTHS[m - 1]
    if m >= 4:
        return f"APRIL - {name} {y}"
    return f"APRIL {y - 1} - {name} {y}"


SHEETS = (  # (sheet name, metric, mode, title suffix)
    ("SKU - CY Total", "sku", "plain", "SKU COUNT"),
    ("Value - CY Total", "value", "plain", "VALUE RS CR"),
    ("SKU - CY vs LY Total", "sku", "cyly", "SKU COUNT - CY vs LY"),
    ("Value - CY vs LY Total", "value", "cyly", "VALUE RS CR - CY vs LY"),
    ("SKU - CY LY Dry Wet Total", "sku", "dw", "SKU COUNT - DRY/WET/FROZEN/TOTAL"),
    ("Value - CY LY Dry Wet Total", "value", "dw", "VALUE RS CR - DRY/WET/FROZEN/TOTAL"),
)


def _leaves(mode: str):
    """Sub-columns under one player: (header text, year, lg)."""
    if mode == "plain":
        return [("", "cy", None)]
    if mode == "cyly":
        return [("CY", "cy", None), ("LY", "ly", None)]
    out = []
    for yr in ("cy", "ly"):
        for lg in LG_COLS + (None,):
            out.append((f"{yr.upper()} {lg or 'Total'}", yr, lg))
    return out


def render(res: dict, month: str, title_prefix: str = "ALL INDIA MFS + ECOM SALE") -> bytes:
    bio = io.BytesIO()
    wb = xlsxwriter.Workbook(bio, {"in_memory": True})
    head = wb.add_format({"bold": True, "bg_color": YELLOW, "font_color": "#000000", "align": "center", "valign": "vcenter",
                          "text_wrap": True})
    head_l = wb.add_format({"bold": True, "bg_color": YELLOW, "font_color": "#000000", "valign": "vcenter"})
    title = wb.add_format({"bold": True, "font_size": 12})
    txt = wb.add_format({})
    zone_t = wb.add_format({"bold": True, "bg_color": BLUE})
    grand_t = wb.add_format({"bold": True, "bg_color": YELLOW})
    nf = {"value": '#,##0.0;\\(#,##0.0\\);"-"', "sku": '#,##0;\\(#,##0\\);"-"'}
    num = {m: wb.add_format({"num_format": f}) for m, f in nf.items()}
    num_z = {m: wb.add_format({"num_format": f, "bold": True, "bg_color": BLUE}) for m, f in nf.items()}
    num_g = {m: wb.add_format({"num_format": f, "bold": True, "bg_color": YELLOW}) for m, f in nf.items()}

    offices = res["offices"]            # [(key, zone, office)] ordered
    zones: list[tuple[str, str, list]] = []
    for (zk, bk), z, o in [((k[0], k[1]), z, o) for k, z, o in offices]:
        if not zones or zones[-1][0] != zk:
            zones.append((zk, z, []))
        zones[-1][2].append((bk, o))

    period = period_title(month)
    for sheet, metric, mode, suffix in SHEETS:
        ws = wb.add_worksheet(sheet)
        data = res[metric]
        leaves = _leaves(mode)
        n = len(leaves)
        hdr_rows = 2 if mode == "plain" else 3
        first = 2 + hdr_rows            # 0-based index of the first data row
        wide = 11 if mode == "plain" else 13

        # --- column plan: [(player or None, group name or None)], spacers as None
        plan: list = [("TOTAL", None)]
        for gname, players in GROUPS:
            plan.append("gap")
            plan.extend((p, gname) for p in players)
        col = 2
        placed = []                      # (player, first col, group)
        for item in plan:
            if item == "gap":
                ws.set_column(col, col, 1.2)
                col += 1
                continue
            p, g = item
            placed.append((p, col, g))
            ws.set_column(col, col + n - 1, 17.8 if p == "Local MFS/Others" else wide)
            col += n
        last = col - 1
        ws.set_column(0, 0, 16)
        ws.set_column(1, 1, 20)

        ws.merge_range(0, 0, 0, last, f"{title_prefix} ( {period} ) ( {suffix} )", title)
        ws.merge_range(1, 0, 1, last, "", txt)
        for c, label in ((0, "ZONE NAME"), (1, "BRANCH NAME")):
            ws.merge_range(2, c, 1 + hdr_rows, c, label, head_l)

        # header cells: BRANCH TOTAL and single-player groups are one block; ECOM / National MFS have a group
        # band on the first header row with the player names beneath.
        done = set()
        size = dict((g, len(ps)) for g, ps in GROUPS)
        for p, c0, g in placed:
            c1 = c0 + n - 1
            if p == "TOTAL" or size[g] == 1:
                label = "BRANCH TOTAL" if p == "TOTAL" else p
                if mode == "plain":
                    ws.merge_range(2, c0, 3, c1, label, head) if c1 > c0 else ws.merge_range(2, c0, 3, c0, label, head)
                else:
                    ws.merge_range(2, c0, 3, c1, label, head)
            else:
                if g not in done:
                    done.add(g)
                    ws.merge_range(2, c0, 2, c0 + size[g] * n - 1, g, head)
                if c1 > c0:
                    ws.merge_range(3, c0, 3, c1, p, head)
                else:
                    ws.write(3, c0, p, head)
            if mode != "plain":
                for i, (t, _, _) in enumerate(leaves):
                    ws.write(4, c0 + i, t, head)
        ws.set_row(0, 15.5)

        # --- data rows
        def put(r, scope, fmt_num):
            for p, c0, _g in placed:
                player = None if p == "TOTAL" else p
                for i, (_t, yr, lg) in enumerate(leaves):
                    v = data[yr].get((scope, player, lg))
                    if v is not None:
                        ws.write_number(r, c0 + i, v if metric == "value" else int(round(v)), fmt_num)

        r = first
        for zk, zname, branches in zones:
            for bk, oname in branches:
                ws.write(r, 0, zname, txt)
                ws.write(r, 1, oname, txt)
                put(r, ("b", zk, bk), num[metric])
                r += 1
            for c in range(0, last + 1):
                ws.write_blank(r, c, None, zone_t)
            ws.write(r, 0, zname, zone_t)
            ws.write(r, 1, "ZONE TOTAL", zone_t)
            for c in range(0, last + 1):
                pass
            put(r, ("z", zk), num_z[metric])
            r += 1
        for c in range(0, last + 1):
            ws.write_blank(r, c, None, grand_t)
        ws.write(r, 0, "ALL INDIA", grand_t)
        ws.write(r, 1, "GRAND TOTAL", grand_t)
        put(r, ("a",), num_g[metric])
        ws.freeze_panes(first, 2)
        ws.set_landscape()
        ws.fit_to_pages(1, 0)
    wb.close()
    return bio.getvalue()
