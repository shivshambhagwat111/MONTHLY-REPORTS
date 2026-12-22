"""Read the three raw monthly exports and return clean DataFrames.

The SAP exports are named ".xls" but are really Excel "web archive" files (MIME + HTML).
Genuine .xlsx / .xls files are also accepted, in case the export format changes.

Numbers are taken from the exact `x:num` attribute of each cell, not from the displayed text,
because the displayed text is rounded to 2 decimals (0.0000436 would show as 0.00).
"""
from __future__ import annotations

import email
import html
import re
import zipfile
from email import policy

import pandas as pd

MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

from .registry import INPUTS

KIND_LABEL = {k: v.label for k, v in INPUTS.items()}

_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S | re.I)
_CELL = re.compile(r"<td([^>]*)>(.*?)</td>", re.S | re.I)
_SPAN = re.compile(r"colspan=[\"']?(\d+)", re.I)
_NUM = re.compile(r'x:num="([^"]*)"', re.I)
_BR = re.compile(r"<br\s*/?>", re.I)
_TAG = re.compile(r"<[^>]+>")
_MONTH = re.compile(r"\b(" + "|".join(MONTHS) + r")[A-Z]*\s+(20\d\d)\b", re.I)


class RawFileError(ValueError):
    """Raised with a message that is safe to show to the user."""


def clean_name(s: str) -> str:
    """Strip, collapse whitespace and repair the broken dash seen in 'Bengaluru ? MFS'."""
    s = str(s).replace("\ufffd", "\u2013").replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip()


def norm_key(s: str) -> str:
    """Case/punctuation-insensitive key used to match material names across files."""
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


# ---------------------------------------------------------------- low level readers
def _rows_from_mime_html(raw: bytes) -> list[list]:
    msg = email.message_from_bytes(raw, policy=policy.default)
    page = None
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            page = part.get_content()
            break
    if page is None:
        raise RawFileError("The file looks like a web archive but contains no table.")
    return _rows_from_html(page)


def _rows_from_html(page: str) -> list[list]:
    out = []
    for tr in _ROW.finditer(page):
        row: list = []
        for attrs, body in _CELL.findall(tr.group(1)):
            m = _NUM.search(attrs)
            if m:
                try:
                    val = float(m.group(1))
                except ValueError:
                    val = m.group(1)
            else:
                val = html.unescape(_TAG.sub("", _BR.sub("\n", body))).replace("\xa0", " ").strip()
            span = _SPAN.search(attrs)
            row.append(val)
            row.extend([None] * ((int(span.group(1)) if span else 1) - 1))
        out.append(row)
    return out


def _rows_from_xlsx(path: str) -> list[list]:
    import io

    import openpyxl

    with open(path, "rb") as f:  # from memory: uploads are saved without a file extension, which openpyxl refuses
        wb = openpyxl.load_workbook(io.BytesIO(f.read()), read_only=True, data_only=True)
    try:
        return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    finally:
        wb.close()


def _rows_from_xls(path: str) -> list[list]:
    import xlrd

    sh = xlrd.open_workbook(path).sheet_by_index(0)
    return [sh.row_values(i) for i in range(sh.nrows)]


def read_rows(path: str) -> list[list]:
    with open(path, "rb") as f:
        head = f.read(8)
    if head[:2] == b"PK":
        return _rows_from_xlsx(path)
    if head[:4] == b"\xd0\xcf\x11\xe0":
        return _rows_from_xls(path)
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:20].lstrip().lower().startswith((b"mime-version", b"x-document")) or b"multipart/related" in raw[:400]:
        return _rows_from_mime_html(raw)
    if b"<table" in raw[:200000].lower() or b"<html" in raw[:2000].lower():
        return _rows_from_html(raw.decode("utf-8", errors="replace"))
    raise RawFileError("Unrecognised file format. Please upload the original .xls exports.")


# ---------------------------------------------------------------- interpretation
def _text(row) -> str:
    return " ".join(str(c) for c in row if c not in (None, ""))


def detect(rows: list[list]) -> tuple[str, str, int]:
    """Return (kind, 'YYYY-MM', index of header row whose first cell is 'Zone')."""
    head_idx = next((i for i, r in enumerate(rows[:12]) if r and str(r[0]).strip().lower() == "zone"), None)
    if head_idx is None:
        raise RawFileError("This does not look like the expected file (no heading row starting with 'Zone'). "
                           "Download the template on the report page to see how it should look.")
    head_txt = " ".join(_text(r) for r in rows[: head_idx + 1])
    low = head_txt.lower()
    # files whose title is known are recognised by it first; the others by words in their headings
    kind = next((k for k, spec in INPUTS.items() if spec.title and spec.title in low), None)
    if kind is None:
        kind = next((k for k, spec in INPUTS.items() if not spec.title and any(p in low for p in spec.detect)), None)
    if kind is None:
        raise RawFileError("This does not look like one of the expected files. "
                           "Download the templates on the report page to see what each file must contain.")
    if not INPUTS[kind].has_month:
        return kind, "", head_idx
    m = _MONTH.search(head_txt)
    if not m:
        raise RawFileError("Could not find the month (e.g. 'NOV 2026') in the file header.")
    month = f"{m.group(2)}-{MONTHS.index(m.group(1).upper()) + 1:02d}"
    return kind, month, head_idx


def read_report(path: str) -> dict:
    """Read one raw file. Returns {'kind', 'month', 'df'}."""
    rows = read_rows(path)
    kind, month, head_idx = detect(rows)
    cols = list(INPUTS[kind].layout)
    data = [r[: len(cols)] for r in rows[head_idx + 1:] if len(r) >= len(cols)]
    if not data:
        raise RawFileError(f"The {KIND_LABEL[kind]} file has no data rows.")
    df = pd.DataFrame(data, columns=cols)
    for c in INPUTS[kind].require:      # subtotal lines have no material
        df = df[df[c].notna() & df[c].astype(str).str.strip().ne("")]
    # drop 'Result' / 'Overall Result' / blank lines
    so = df["so"].astype(str).str.strip()
    df = df[df["zone"].astype(str).str.strip().ne("") & so.ne("") & so.ne("None") & ~so.str.lower().eq("result")
            & ~df["zone"].astype(str).str.lower().str.contains("result")].copy()
    for c in INPUTS[kind].numeric:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    for c in ("zone", "so", "branch", "mat", "lg", "matc", "divname"):
        if c in df:
            df[c] = df[c].astype(str).map(clean_name)
    if len(df) == 0:
        raise RawFileError(f"The {KIND_LABEL[kind]} file has no usable rows.")
    return {"kind": kind, "month": month, "df": df.reset_index(drop=True)}
