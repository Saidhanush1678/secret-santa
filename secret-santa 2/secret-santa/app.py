"""Office Secret Santa: Flask app.

Run:  python app.py   (then open http://localhost:5000)
"""
import io
import os
import random
import secrets
import sqlite3
from datetime import date, datetime
from functools import wraps
from zoneinfo import ZoneInfo

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("SANTA_DB", os.path.join(BASE_DIR, "santa.db"))
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@office.com").strip().lower()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
APP_TZ = ZoneInfo(os.environ.get("APP_TIMEZONE", "Asia/Kolkata"))


def today():
    """Today in the office timezone (servers like Render run in UTC)."""
    return datetime.now(APP_TZ).date()


# Optional: only allow sign-ups from one company domain, e.g. "tscs.com"
ALLOWED_DOMAIN = os.environ.get("ALLOWED_EMAIL_DOMAIN", "").strip().lower().lstrip("@")


def load_secret_key():
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    path = os.path.join(BASE_DIR, ".secret_key")
    if os.path.exists(path):
        with open(path) as f:
            return f.read().strip()
    key = secrets.token_hex(32)
    with open(path, "w") as f:
        f.write(key)
    return key


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER")),  # HTTPS-only cookies on Render
)

# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    department TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    wish TEXT NOT NULL DEFAULT '',
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assignments (
    giver_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    receiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    revealed_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    defaults = {
        "draw_date": today().isoformat(),
        "budget": "Rs. 500",
        "draw_status": "open",
    }
    for k, v in defaults.items():
        db.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
    if not db.execute("SELECT 1 FROM users WHERE is_admin = 1").fetchone():
        db.execute(
            "INSERT OR IGNORE INTO users(name, email, department, password_hash, is_admin, created_at) "
            "VALUES (?, ?, 'Admin', ?, 1, ?)",
            ("Admin", ADMIN_EMAIL, generate_password_hash(ADMIN_PASSWORD), datetime.now().isoformat()),
        )
    db.commit()
    db.close()


def get_setting(key, default=""):
    row = get_db().execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    db = get_db()
    db.execute(
        "INSERT INTO settings(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    db.commit()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def pretty_date(s):
    d = parse_date(s)
    return d.strftime("%d %B %Y").lstrip("0") if d else "TBD"


def draw_phase():
    """open: draw not finalized | locked: finalized, before draw date | ready: cards can be scratched"""
    if get_setting("draw_status", "open") != "finalized":
        return "open"
    d = parse_date(get_setting("draw_date"))
    return "ready" if (d is None or today() >= d) else "locked"


def make_draw(ids):
    """Random derangement: nobody draws themselves. Falls back to a single random cycle."""
    rnd = random.SystemRandom()
    for _ in range(500):
        receivers = ids[:]
        rnd.shuffle(receivers)
        if all(a != b for a, b in zip(ids, receivers)):
            return list(zip(ids, receivers))
    order = ids[:]
    rnd.shuffle(order)
    return [(order[i], order[(i + 1) % len(order)]) for i in range(len(order))]


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def load_user_and_check_csrf():
    g.user = None
    uid = session.get("uid")
    if uid:
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        if g.user is None:
            session.pop("uid", None)
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
            abort(400, "Your session expired. Refresh the page and try again.")


@app.context_processor
def inject_globals():
    return {"user": g.get("user")}


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if g.user is None:
            flash("Please log in first.", "error")
            return redirect(url_for("login"))
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*a, **kw):
        if not g.user["is_admin"]:
            abort(403)
        return fn(*a, **kw)
    return wrapper


# --------------------------------------------------------------------------
# Public pages and auth
# --------------------------------------------------------------------------
@app.route("/")
def index():
    db = get_db()
    count = db.execute("SELECT COUNT(*) c FROM users WHERE is_admin = 0").fetchone()["c"]
    return render_template(
        "index.html",
        count=count,
        budget=get_setting("budget"),
        draw_date=pretty_date(get_setting("draw_date")),
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    closed = draw_phase() != "open"
    if request.method == "POST" and not closed:
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        dept = request.form.get("department", "").strip()
        wish = request.form.get("wish", "").strip()
        pw = request.form.get("password", "")
        error = None
        if len(name) < 2 or len(name) > 60:
            error = "Enter your full name (2 to 60 characters)."
        elif "@" not in email or "." not in email.split("@")[-1]:
            error = "Enter a valid work email."
        elif ALLOWED_DOMAIN and not email.endswith("@" + ALLOWED_DOMAIN):
            error = f"Use your @{ALLOWED_DOMAIN} work email."
        elif len(pw) < 6:
            error = "Password needs at least 6 characters."
        elif len(wish) < 3:
            error = "Tell your Santa what gift you'd like."
        elif len(wish) > 200:
            error = "Keep your gift wish under 200 characters."
        if error:
            flash(error, "error")
            return render_template("register.html", closed=closed, form=request.form)
        db = get_db()
        try:
            cur = db.execute(
                "INSERT INTO users(name, email, department, password_hash, wish, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (name, email, dept, generate_password_hash(pw), wish, datetime.now().isoformat()),
            )
            db.commit()
        except sqlite3.IntegrityError:
            flash("That email is already registered. Log in instead.", "error")
            return render_template("register.html", closed=closed, form=request.form)
        session.clear()
        session["uid"] = cur.lastrowid
        flash("You're in! Welcome to the exchange.", "ok")
        return redirect(url_for("dashboard"))
    return render_template("register.html", closed=closed, form=request.form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        row = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if row and check_password_hash(row["password_hash"], pw):
            session.clear()
            session["uid"] = row["id"]
            return redirect(url_for("admin" if row["is_admin"] else "dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# --------------------------------------------------------------------------
# Candidate dashboard and scratch card
# --------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    if g.user["is_admin"]:
        return redirect(url_for("admin"))
    db = get_db()
    count = db.execute("SELECT COUNT(*) c FROM users WHERE is_admin = 0").fetchone()["c"]
    iso = get_setting("draw_date")
    return render_template(
        "dashboard.html",
        phase=draw_phase(),
        first_name=g.user["name"].split()[0],
        draw_iso=iso,
        draw_date=pretty_date(iso),
        budget=get_setting("budget"),
        count=count,
    )


@app.post("/dashboard/wish")
@login_required
def update_wish():
    if draw_phase() != "open":
        flash("The draw is final, so wishes can't be changed now.", "error")
        return redirect(url_for("dashboard"))
    wish = request.form.get("wish", "").strip()
    if len(wish) < 3 or len(wish) > 200:
        flash("Gift wish must be 3 to 200 characters.", "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET wish = ? WHERE id = ?", (wish, g.user["id"]))
        db.commit()
        flash("Gift wish saved.", "ok")
    return redirect(url_for("dashboard"))


@app.get("/api/card")
@login_required
def api_card():
    """Receiver details are only sent once the draw is finalized AND the draw date has arrived."""
    phase = draw_phase()
    if phase != "ready":
        return jsonify(status=phase)
    row = get_db().execute(
        "SELECT a.revealed_at, u.name, u.department, u.wish FROM assignments a "
        "JOIN users u ON u.id = a.receiver_id WHERE a.giver_id = ?",
        (g.user["id"],),
    ).fetchone()
    if not row:
        return jsonify(status="none")
    return jsonify(
        status="ready",
        name=row["name"],
        department=row["department"],
        gift=row["wish"],
        budget=get_setting("budget"),
        revealed=bool(row["revealed_at"]),
    )


@app.post("/api/card/revealed")
@login_required
def api_card_revealed():
    if draw_phase() != "ready":
        abort(403)
    db = get_db()
    db.execute(
        "UPDATE assignments SET revealed_at = COALESCE(revealed_at, ?) WHERE giver_id = ?",
        (datetime.now().isoformat(timespec="seconds"), g.user["id"]),
    )
    db.commit()
    return jsonify(ok=True)


# --------------------------------------------------------------------------
# Admin
# --------------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin():
    db = get_db()
    people = db.execute(
        "SELECT u.id, u.name, u.email, u.department, u.wish, a.revealed_at "
        "FROM users u LEFT JOIN assignments a ON a.giver_id = u.id "
        "WHERE u.is_admin = 0 ORDER BY u.name COLLATE NOCASE"
    ).fetchall()
    status = get_setting("draw_status", "open")
    return render_template(
        "admin.html",
        people=people,
        status=status,
        phase=draw_phase(),
        draw_iso=get_setting("draw_date"),
        draw_date=pretty_date(get_setting("draw_date")),
        budget=get_setting("budget"),
        scratched=sum(1 for p in people if p["revealed_at"]),
    )


@app.post("/admin/settings")
@admin_required
def admin_settings():
    d = request.form.get("draw_date", "").strip()
    budget = request.form.get("budget", "").strip()
    if not parse_date(d):
        flash("Pick a valid draw date.", "error")
    elif not budget or len(budget) > 40:
        flash("Enter a budget (up to 40 characters).", "error")
    else:
        set_setting("draw_date", d)
        set_setting("budget", budget)
        flash("Settings saved.", "ok")
    return redirect(url_for("admin"))


@app.post("/admin/draw")
@admin_required
def admin_draw():
    if get_setting("draw_status") == "finalized":
        flash("The draw is already finalized.", "error")
        return redirect(url_for("admin"))
    db = get_db()
    ids = [r["id"] for r in db.execute("SELECT id FROM users WHERE is_admin = 0 ORDER BY id")]
    if len(ids) < 3:
        flash("You need at least 3 participants to run the draw.", "error")
        return redirect(url_for("admin"))
    db.execute("DELETE FROM assignments")
    db.executemany("INSERT INTO assignments(giver_id, receiver_id) VALUES (?, ?)", make_draw(ids))
    db.commit()
    set_setting("draw_status", "finalized")
    flash(f"Draw finalized for {len(ids)} people. Cards unlock on {pretty_date(get_setting('draw_date'))}.", "ok")
    return redirect(url_for("admin"))


@app.post("/admin/reset")
@admin_required
def admin_reset():
    db = get_db()
    db.execute("DELETE FROM assignments")
    db.commit()
    set_setting("draw_status", "open")
    flash("Draw reset. Participants can register again and you can re-run it.", "ok")
    return redirect(url_for("admin"))


@app.post("/admin/delete/<int:uid>")
@admin_required
def admin_delete(uid):
    if get_setting("draw_status") == "finalized":
        flash("Reset the draw before removing participants.", "error")
        return redirect(url_for("admin"))
    db = get_db()
    db.execute("DELETE FROM users WHERE id = ? AND is_admin = 0", (uid,))
    db.commit()
    flash("Participant removed.", "ok")
    return redirect(url_for("admin"))


def style_sheet(ws, headers, widths=None):
    fill = PatternFill("solid", fgColor="C8243F")
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = fill
        c.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"
    for i in range(1, len(headers) + 1):
        longest = max((len(str(c.value or "")) for c in ws[get_column_letter(i)]), default=10)
        ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 3, 14), 48)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")


@app.get("/admin/export")
@admin_required
def admin_export():
    if get_setting("draw_status") != "finalized":
        flash("Finalize the draw before downloading the Excel file.", "error")
        return redirect(url_for("admin"))
    rows = get_db().execute(
        "SELECT gv.name AS giver, gv.email AS giver_email, gv.department AS giver_dept, "
        "rc.name AS receiver, rc.email AS receiver_email, rc.department AS receiver_dept, "
        "rc.wish AS gift, a.revealed_at "
        "FROM assignments a JOIN users gv ON gv.id = a.giver_id JOIN users rc ON rc.id = a.receiver_id "
        "ORDER BY gv.name COLLATE NOCASE"
    ).fetchall()
    budget = get_setting("budget")
    draw_date = pretty_date(get_setting("draw_date"))

    wb = Workbook()
    ws = wb.active
    ws.title = "Draw"
    ws.append(["Giver", "Giver email", "Giver department", "Gifts to", "Receiver email",
               "Receiver department", "Gift wish", "Budget", "Card scratched"])
    for r in rows:
        ws.append([r["giver"], r["giver_email"], r["giver_dept"], r["receiver"], r["receiver_email"],
                   r["receiver_dept"], r["gift"], budget, "Yes" if r["revealed_at"] else "No"])
    style_sheet(ws, ["Giver", "Giver email", "Giver department", "Gifts to", "Receiver email",
                     "Receiver department", "Gift wish", "Budget", "Card scratched"])

    ws2 = wb.create_sheet("Gift list")
    head2 = ["Receiver", "Department", "Gift wish", "Budget", "Given by", "Delivered"]
    ws2.append(head2)
    for r in sorted(rows, key=lambda x: x["receiver"].lower()):
        ws2.append([r["receiver"], r["receiver_dept"], r["gift"], budget, r["giver"], ""])
    style_sheet(ws2, head2)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"secret-santa-draw-{get_setting('draw_date')}.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


init_db()

if __name__ == "__main__":
    # host 0.0.0.0 lets colleagues on the office network open http://<your-pc-ip>:5000
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
