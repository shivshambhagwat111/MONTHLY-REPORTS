"""Files in -> Excel out. The app's own downloadable templates stand in for real SAP exports."""
import base64
import io
import json
import os


def _gen(user, report, month, files):
    """files = {month: [kinds]}; the template of each kind is made for that month."""
    from reports.templates_xlsx import build_template
    from reports.excel import short
    data = {"month": month}
    for m, kinds in files.items():
        text = f"{short(m).upper()} {m[:4]}"
        for k in kinds:
            data[f"{m}__{k}"] = (io.BytesIO(build_template(k, text)), f"{k}.xlsx")
    return user.c.post(f"/api/report/{report}/generate", data=data, content_type="multipart/form-data",
                       headers={"X-CSRF-Token": user.csrf()})


def test_three_month_report_from_six_files(admin):
    r = _gen(admin, "longtail", "2027-11", {m: ["longtail", "pareto"] for m in ("2027-09", "2027-10", "2027-11")})
    j = r.get_json()
    assert r.status_code == 200 and j["ok"], j
    assert j["report"]["filename"] == "LONG_TAIL_ANALYSIS_ALL_INDIA_(SEP-NOV).xlsx"
    assert base64.b64decode(j["xlsx"])[:2] == b"PK"


def test_every_month_is_required(admin):
    r = _gen(admin, "longtail", "2027-11", {m: ["longtail", "pareto"] for m in ("2027-10", "2027-11")})
    assert r.status_code == 400 and "Sep-27" in r.get_json()["error"]
    r = _gen(admin, "sku", "2027-11", {"2027-09": ["longtail", "pareto"], "2027-10": ["longtail"], "2027-11": ["longtail", "pareto"]})
    assert r.status_code == 400 and "Oct-27" in r.get_json()["error"] and "Pareto" in r.get_json()["error"]


def test_wrong_month_file_is_named(admin):
    from reports.templates_xlsx import build_template
    files = {m: ["longtail", "pareto"] for m in ("2027-09", "2027-10", "2027-11")}
    data = {"month": "2027-11"}
    for m, kinds in files.items():
        for k in kinds:
            text = "AUG 2027" if (m, k) == ("2027-10", "longtail") else f"{m[5:]}"           # Oct row gets an Aug file
            from reports.excel import short
            text = "AUG 2027" if (m, k) == ("2027-10", "longtail") else f"{short(m).upper()} {m[:4]}"
            data[f"{m}__{k}"] = (io.BytesIO(build_template(k, text)), f"{k}.xlsx")
    r = admin.c.post("/api/report/longtail/generate", data=data, content_type="multipart/form-data",
                     headers={"X-CSRF-Token": admin.csrf()})
    assert r.status_code == 400 and "Oct-27" in r.get_json()["error"] and "Aug-27" in r.get_json()["error"]


def test_plan_report_needs_only_longtail_and_dispatch(admin):
    r = _gen(admin, "plan", "2027-11", {"2027-11": ["longtail", "dispatch"]})
    assert r.status_code == 200 and r.get_json()["ok"], r.get_json()
    r = _gen(admin, "plan", "2027-11", {"2027-11": ["dispatch"]})
    assert r.status_code == 400 and "Longtail file" in r.get_json()["error"]


def test_nothing_is_stored(app, admin):
    _gen(admin, "plan", "2027-11", {"2027-11": ["longtail", "dispatch"]})
    left = sorted(p.name for p in app.store.DATA_DIR.rglob("*") if p.is_file())
    assert set(left) <= {"users.json", "secret.key", "audit.jsonl"}, left
    assert not any(n in left for n in ("history.json", "lookup.json"))


def test_activity_is_logged(app, admin):
    _gen(admin, "plan", "2027-11", {"2027-11": ["longtail", "dispatch"]})
    assert any(e["action"] == "report" and e["user"] == "boss" for e in app.store.read_events())


def test_report_needs_sign_in(app):
    c = app.app.test_client()
    assert c.post("/api/report/plan/generate").status_code in (400, 401)


def test_only_admin_creates_users(app, admin):
    from conftest import Client
    app.auth.add_user("ann", "longenough1", "user")
    ann = Client(app)
    ann.login("ann", "longenough1")
    t = ann.csrf()
    for url in ("/admin/users/add", "/admin/users/boss/password"):
        assert ann.c.post(url, data={"csrf": t, "user": "x", "password": "longenough1", "role": "admin"}).status_code == 403
    assert "x" not in app.auth.load_users() and app.auth.load_users()["ann"]["role"] == "user"


def test_mfs_report_from_two_files(admin):
    import openpyxl
    r = _gen(admin, "mfs", "2026-11", {"2026-11": ["mfs_primary", "mfs_secondary"]})
    j = r.get_json()
    assert r.status_code == 200 and j["ok"], j
    assert j["report"]["filename"] == "MFS_ECOM_Branch_x_Player_NOV26.xlsx"
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(j["xlsx"])))
    assert len(wb.sheetnames) == 6
    ws = wb["Value - CY Total"]
    assert ws["A1"].value == "ALL INDIA MFS + ECOM SALE ( APRIL - NOVEMBER 2026 ) ( VALUE RS CR )"
    assert "SWEETS" not in ws["A1"].value
    assert ws["A3"].value == "ZONE NAME" and ws["B3"].value == "BRANCH NAME"


def test_mfs_files_are_told_apart_from_pareto():
    """The Primary file has the same title as the Pareto export; its 'Customer group 4' heading tells them apart."""
    from reports.readers import detect
    from reports.registry import INPUTS
    for kind, expect in (("mfs_primary", "mfs_primary"), ("pareto", "pareto"), ("longtail", "longtail")):
        spec = INPUTS[kind]
        grp = [c.replace("{MON}", "NOV 2026") if isinstance(c, str) else c for c in spec.group_row]
        k, _m, _i = detect([[spec.sap_title], [""], grp, list(spec.header_row)])
        assert k == expect


def test_mfs_player_rules_and_period():
    from reports.mfs import _pick_player, LOCAL
    from reports.mfs_excel import period_title
    assert _pick_player("AVENUE SUPERMARTS LTD (KALOL)", "F01") == "D-Mart"
    assert _pick_player("AVENUE SUPERMARTS LTD", "G01") == LOCAL          # local-channel stores stay local
    assert _pick_player("GRAND MART", "F01") == LOCAL                      # not a D-Mart
    assert _pick_player("ZOMATO HYPERPURE PVT LTD", "H01") == "Zomato"
    assert _pick_player("Reliance Retail Ltd", "F01") == "Reliance Retails"
    assert period_title("2026-11") == "APRIL - NOVEMBER 2026"
    assert period_title("2027-01") == "APRIL 2026 - JANUARY 2027"      # financial year crosses New Year


def test_turnover_report_from_four_files(admin):
    """Template files stand in for the two years; the 'last year' of the newer must equal the 'this year' of the older."""
    import openpyxl
    from reports.templates_xlsx import build_template
    import reports.registry as reg
    data = {"month": "2026-04"}
    # newer year's file: this year = FY26, last year = FY25 ; older year's file must carry FY25 as 'this year'
    for m in ("2025-04", "2026-04"):
        for k in ("turnover_total", "turnover_longtail"):
            data[f"{m}__{k}"] = (io.BytesIO(build_template(k, "X")), f"{k}.xlsx")
    r = admin.c.post("/api/report/turnover/generate", data=data, content_type="multipart/form-data",
                     headers={"X-CSRF-Token": admin.csrf()})
    j = r.get_json()
    # the sample rows give identical this-year/last-year columns, so the files do not follow each other
    assert r.status_code == 400 and "do not follow each other" in j["error"], j


def test_turnover_engine_and_workbook():
    import numpy as np
    import pandas as pd
    from reports import turnover as tn, turnover_excel as te

    def raw(scale, zero=False):
        rows = []
        for z, o, ffr in (("Kolkata", "Durgapur", "A ONE"), ("Kolkata", "Durgapur", "B TWO"), ("Patna", "Patna", "C THREE")):
            for div in ("Milk Products", "Fresh Products", "Stock Transfer"):
                d = {"zone": z, "so": o, "ffr": ffr, "div": div}
                for i in range(12):
                    d[f"m{i}_cy"] = 0.0 if (zero or i > 6) else scale * 1e7 * (1 + i)
                    d[f"m{i}_ly"] = scale * 0.5 * 1e7
                rows.append(d)
        return pd.DataFrame(rows)
    f = tn.frame
    M = tn.Turnover(2026, f(raw(2)), f(raw(1)), f(raw(1.5)), f(raw(1, True)))
    # Stock Transfer is not sales; category and All Categories add up; growth is NA when last year is 0
    cy, ly = M.pair("total", "zone", ("Kolkata",), "Dairy", "FY", "cur")
    assert round(cy, 6) == round(2 * 2 * (1 + 2 + 3 + 4 + 5 + 6 + 7), 6)          # two reps x scale 2 x (1..7)
    assert M.pair("total", "zone", ("Kolkata",), tn.ALL, "FY", "cur")[0] == 2 * cy
    assert te._growth(5, 0) == "NA" and te._growth(5, 10) == -0.5
    assert [k[1] for k in M.entities("branch")] == ["Durgapur", "Patna"]
    data = te.render(M)
    import io as _io, openpyxl
    wb = openpyxl.load_workbook(_io.BytesIO(data))
    assert wb.sheetnames[:2] == ["Zone Wise", "Branch Wise"] and len(wb.sheetnames) == 8
    assert wb["Zone Wise"]["B4"].value == "3-Kolkata Zone"
