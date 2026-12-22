"""Uploaded raw files -> checked -> counted -> Excel report, all in memory. Nothing is saved."""
from __future__ import annotations

from . import compute, excel, mfs, mfs_excel, readers
from .excel import shift, short, yy
from .registry import INPUTS, REPORTS


class UploadError(ValueError):
    """Problem with the uploaded files (message is user-facing and written for beginners)."""


def month_label(month: str) -> str:
    return f"{short(month)}-{yy(month)}"


def inspect_file(display: str, path: str, expect: str | None = None, expect_month: str | None = None) -> dict:
    """Read one file, say what it is and which month. If `expect` is given it must be that kind."""
    try:
        r = readers.read_report(path)
    except readers.RawFileError as e:
        raise UploadError(f"{display}: {e}") from None
    except Exception:
        raise UploadError(f"{display}: the file could not be opened. Is it the original export, not edited or damaged?") from None
    if expect and r["kind"] != expect:
        raise UploadError(f"This looks like the {INPUTS[r['kind']].label}, but this box is for the {INPUTS[expect].label}. "
                          f"Please put it in the '{INPUTS[r['kind']].label}' box.")
    if expect_month and r["month"] and r["month"] != expect_month:
        raise UploadError(f"This file is for {month_label(r['month'])}, but this row is for {month_label(expect_month)}.")
    return {**r, "name": display, "label": month_label(r["month"]) if r["month"] else "", "rows": int(len(r["df"]))}


def months_needed(report_id: str, month: str) -> list[str]:
    n = REPORTS[report_id].months
    return [shift(month, k - (n - 1)) for k in range(n)]


def build_report(report_id: str, month: str, files: dict[str, dict[str, tuple[str, str]]]) -> dict:
    """files = {month: {input_kind: (display_name, path)}} for every month the report shows.
    Returns the finished workbook (bytes) plus things worth telling the user."""
    rep = REPORTS[report_id]
    months = months_needed(report_id, month)

    # 1. everything must be there
    for m in months:
        absent = [INPUTS[k].label for k in rep.inputs if k not in files.get(m, {})]
        if absent:
            raise UploadError(f"{month_label(m)}: please add " + ", ".join(absent) + ".")

    # 2. read and check every file (right kind, right month)
    found = {}
    for m in months:
        found[m] = {}
        for k in rep.inputs:
            display, path = files[m][k]
            try:
                found[m][k] = inspect_file(display, path, expect=k, expect_month=m)
            except UploadError as e:
                raise UploadError(f"{month_label(m)}: {e}") from None

    if rep.engine == "mfs":
        return _build_mfs(month, found[month])

    # 3. count, oldest month first (a material's loading group is taken from the newest file that lists it)
    lookup: dict = {"code": {}, "name": {}}
    history: dict = {"months": {}}
    notes: list[str] = []
    warnings: list[str] = []
    for m in months:
        for kind in ("longtail", "pareto"):
            if kind in found[m]:
                compute.update_lookup(lookup, kind, found[m][kind]["df"])
        res = compute.compute_month({k: v["df"] for k, v in found[m].items()}, lookup, compute.DEFAULT_CONFIG)
        if not res["branches"]:
            raise UploadError(f"{month_label(m)}: no branches were found in the files.")
        history["months"][m] = {"branches": res["branches"]}
        pre = f"{month_label(m)}: " if len(months) > 1 else ""
        notes += [pre + x for x in res["notes"]]
        warnings += [pre + x for x in res["warnings"]]

    # 4. a branch that vanished from the last month is worth a second look
    last = history["months"][month]["branches"]
    new, gone = [], []
    if len(months) > 1:
        prev = history["months"][months[-2]]["branches"]
        new = sorted(b["name"] for so, b in last.items() if so not in prev)
        gone = sorted(b["name"] for so, b in prev.items() if so not in last)

    data = excel.render([report_id], history, month, {**compute.DEFAULT_CONFIG, "footnote": ""})
    return {
        "xlsx": data, "filename": excel.file_name(report_id, month), "month": month, "label": month_label(month),
        "branches": len(last), "zones": len({b["zone"] for b in last.values()}),
        "new_branches": new, "missing_branches": gone, "notes": notes, "warnings": warnings,
    }


def _build_mfs(month: str, found: dict) -> dict:
    """MFS + E-com matrix: the two files carry no month; the report month is the one picked on the page."""
    res = mfs.build(found["mfs_primary"]["df"], found["mfs_secondary"]["df"])
    offices = res["offices"]
    n = res["notes"]
    notes, warnings = [], []
    if n["new_offices"]:
        notes.append("New office(s) added to the report: " + ", ".join(o for _, o in n["new_offices"]) + ".")
    if n["unmapped_primary"]:
        warnings.append("These customers in the Primary file are not a known player, so they were put under "
                        "'Local MFS/Others': " + ", ".join(sorted(n["unmapped_primary"])) + ".")
    if n["top_others"]:
        notes.append("Largest retailers under 'Local MFS/Others' (Rs crore): "
                     + ", ".join(f"{a} {b}" for a, b in n["top_others"][:5]) + ".")
    data = mfs_excel.render(res, month)
    zones = {k[0] for k, *_ in offices}
    return {
        "xlsx": data, "filename": f"MFS_ECOM_Branch_x_Player_{short(month).upper()}{yy(month)}.xlsx", "month": month,
        "label": month_label(month), "branches": len(offices), "zones": len(zones),
        "new_branches": [], "missing_branches": [], "notes": notes, "warnings": warnings,
        "total_value": round(res["total_value"], 2),
    }
