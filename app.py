"""Monthly reports website.

Local:   python app.py            -> http://127.0.0.1:5000
Server:  gunicorn app:app         (see README: Dockerfile, environment variables, backups)
"""
from __future__ import annotations

import base64
import os
import re
import secrets
import tempfile
from datetime import date, timedelta
from functools import wraps
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, Response, abort, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from reports import auth, excel, pipeline, store
from reports.registry import INPUTS, REPORTS
from reports.templates_xlsx import build_template

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # the raw files are ~70 MB together
app.config["SECRET_KEY"] = auth.secret_key()
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("HTTPS_ONLY", "") == "1"   # set on the server (it serves https)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
if os.environ.get("TRUST_PROXY", "") == "1":     # hosting platforms put a proxy in front of the app
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
auth.bootstrap_from_env()

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
OPEN_PATHS = {"/login", "/healthz", "/setup"}


# ---------------------------------------------------------------- security
def _is_local() -> bool:
    return request.remote_addr in ("127.0.0.1", "::1") and request.host.split(":")[0] in ("127.0.0.1", "localhost")


def _csrf() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(24)
    return session["csrf"]


@app.before_request
def guard():
    if request.path.startswith("/static/") or request.path == "/healthz":
        return
    # every change (POST / DELETE) needs the page's own token, and must come from this site
    if request.method in ("POST", "DELETE", "PUT", "PATCH"):
        origin = request.headers.get("Origin")
        if origin and urlparse(origin).netloc != request.host:
            abort(403)
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Your page is out of date. Please refresh and try again."}), 400
            abort(400)
    if request.path in OPEN_PATHS:
        return
    name = session.get("user")
    users = auth.load_users()
    if name and name in users:
        g.user, g.role = name, users[name]["role"]
        # a person with a temporary password must choose their own before anything else
        if users[name].get("must_change") and request.path not in ("/account", "/logout"):
            if request.path.startswith("/api/") or request.method != "GET":
                return jsonify({"ok": False, "error": "Please change your temporary password first."}), 403
            return redirect(url_for("account"))
        return
    session.pop("user", None)
    if request.path.startswith("/api/") or request.method != "GET":
        return jsonify({"ok": False, "error": "Please sign in again."}), 401
    return redirect(url_for("login", next=request.full_path.rstrip("?")))


def admin_only(fn):
    @wraps(fn)
    def inner(*a, **k):
        if g.get("role") != "admin":
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Only an admin can do this."}), 403
            abort(403)
        return fn(*a, **k)
    return inner


@app.context_processor
def inject():
    return {"csrf": _csrf(), "me": g.get("user"), "is_admin": g.get("role") == "admin"}


@app.after_request
def headers(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                               "img-src 'self' data:; frame-ancestors 'none'")
    return resp


@app.get("/healthz")
def healthz():
    return "ok"


# ---------------------------------------------------------------- helpers
def _report_or_404(report_id: str):
    if report_id not in REPORTS:
        abort(404)
    return REPORTS[report_id]


def _last_month() -> str:
    t = date.today()
    return excel.shift(f"{t.year}-{t.month:02d}", -1)


# ---------------------------------------------------------------- pages
@app.get("/")
def home():
    cards = [{"r": r, "inputs": [INPUTS[k].label for k in r.inputs]} for r in REPORTS.values()]
    return render_template("home.html", cards=cards)


@app.get("/report/<report_id>")
def report_page(report_id):
    r = _report_or_404(report_id)
    inputs = [INPUTS[k] for k in r.inputs]
    default = _last_month()
    if r.period == "fy":                       # yearly reports pick a financial year, keyed by its April
        default = f"{pipeline.fy_start(default)}-04"
    cfg = {"report": r.id, "months": r.months, "period": r.period, "default_month": default,
           "inputs": [{"kind": i.kind, "label": i.label, "hint": i.filename_hint} for i in inputs]}
    return render_template("report.html", r=r, inputs=inputs, cfg=cfg)


# ---------------------------------------------------------------- templates
@app.get("/template/<kind>")
def template(kind):
    if kind not in INPUTS:
        abort(404)
    nxt = _last_month()
    month_text = f"{excel.short(nxt).upper()} {nxt[:4]}"
    name = f"TEMPLATE_{INPUTS[kind].label.upper().replace(' + ', '_').replace(' ', '_')}.xlsx"
    return Response(build_template(kind, month_text), mimetype=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------------------------------------------------------------- API
@app.post("/api/inspect/<kind>")
def api_inspect(kind):
    """Check one file against the box it was dropped in. Nothing is kept."""
    if kind not in INPUTS:
        abort(404)
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"ok": False, "error": "No file received."}), 400
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "upload"
        f.save(p)
        try:
            month = request.form.get("month", "")
            info = pipeline.inspect_file(Path(f.filename).name, str(p), expect=kind,
                                         expect_month=month if MONTH_RE.match(month) else None)
        except pipeline.UploadError as e:
            return jsonify({"ok": False, "error": str(e)})
        except Exception:
            app.logger.exception("inspect failed")
            return jsonify({"ok": False, "error": "This file could not be read."})
    return jsonify({"ok": True, "month": info["month"], "label": info["label"], "rows": info["rows"]})


@app.post("/api/report/<report_id>/generate")
def api_generate(report_id):
    """Make the Excel from the uploaded files and send it back. The files and the result are not stored."""
    r = _report_or_404(report_id)
    month = request.form.get("month", "")
    if not MONTH_RE.match(month):
        return jsonify({"ok": False, "error": "Please choose the report month."}), 400
    with tempfile.TemporaryDirectory() as tmp:
        files: dict = {}
        for m in pipeline.months_needed(report_id, month):
            for kind in r.inputs:
                f = request.files.get(f"{m}__{kind}")
                if f and f.filename:
                    p = Path(tmp) / f"{m}_{kind}"
                    f.save(p)
                    files.setdefault(m, {})[kind] = (Path(f.filename).name, str(p))
        try:
            out = pipeline.build_report(report_id, month, files)
        except pipeline.UploadError as e:
            return jsonify({"ok": False, "error": str(e)}), 400
        except Exception:
            app.logger.exception("report failed")
            return jsonify({"ok": False, "error": "Something went wrong while making the report. "
                                                    "Please check that the files are the original, unedited exports."}), 500
    store.log_event(g.user, "report", f"{r.title} {out['label']}")
    data = out.pop("xlsx")
    return jsonify({"ok": True, "report": out, "xlsx": base64.b64encode(data).decode("ascii")})


# ---------------------------------------------------------------- sign in / out
def _safe_next(url: str) -> str:
    return url if url.startswith("/") and not url.startswith("//") else "/"


@app.route("/login", methods=["GET", "POST"])
def login():
    if not auth.load_users():
        return redirect(url_for("setup"))
    error = None
    if request.method == "POST":
        name = auth.verify(request.form.get("user", ""), request.form.get("password", ""), request.remote_addr or "?")
        if name:
            nxt = request.args.get("next", "/")
            session.clear()
            session.permanent = True
            session["user"] = name
            store.log_event(name, "login")
            return redirect(_safe_next(nxt))
        error = "Wrong user name or password."
        if auth.too_many_failures(f"a:{request.remote_addr}"):
            error = "Too many tries. Please wait 15 minutes."
    return render_template("login.html", error=error)


@app.route("/setup", methods=["GET", "POST"])
def setup():
    """First run only: create the first admin. Allowed from this computer only."""
    if auth.load_users():
        return redirect(url_for("login"))
    if not _is_local():
        return Response("No users exist yet. Set ADMIN_PASSWORD in the server settings and restart.", status=403)
    error = None
    if request.method == "POST":
        if request.form.get("password") != request.form.get("again"):
            error = "The two passwords are different."
        else:
            error = auth.add_user(request.form.get("user", ""), request.form.get("password", ""), "admin")
        if not error:
            return redirect(url_for("login"))
    return render_template("login.html", error=error, setup=True)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- admin
def _admin_page(**extra):
    users = [{"name": n, "role": u["role"], "temp": bool(u.get("must_change"))}
             for n, u in sorted(auth.load_users().items(), key=lambda x: x[0].lower())]
    return render_template("admin.html", users=users, events=store.read_events(80), **extra)


@app.get("/admin")
@admin_only
def admin():
    return _admin_page()


@app.post("/admin/users/add")
@admin_only
def admin_add_user():
    name = request.form.get("user", "").strip()
    err, pw = auth.create_user(name)
    if err:
        return _admin_page(err=err)
    store.log_event(g.user, "add user", name)
    # shown once, in this response only (never put in a link or stored in clear)
    return _admin_page(cred={"name": name, "password": pw, "what": "created"})


@app.post("/admin/users/<name>/password")
@admin_only
def admin_password(name):
    if name == g.user:
        return _admin_page(err="Change your own password from 'Change password' at the top right.")
    err, pw = auth.reset_password(name)
    if err:
        return _admin_page(err=err)
    store.log_event(g.user, "reset password", name)
    return _admin_page(cred={"name": name, "password": pw, "what": "reset"})


# ---------------------------------------------------------------- own password
@app.route("/account", methods=["GET", "POST"])
def account():
    err = done = None
    forced = auth.must_change(g.user)
    if request.method == "POST":
        f = request.form
        err = auth.change_own_password(g.user, f.get("current", ""), f.get("new", ""), f.get("again", ""))
        if not err:
            store.log_event(g.user, "changed own password")
            if forced:
                return redirect("/")
            done, forced = "Your password was changed.", False
    return render_template("account.html", err=err, done=done, forced=forced)


if __name__ == "__main__":
    # local use only; on a server run it with gunicorn instead (see README)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=False)
