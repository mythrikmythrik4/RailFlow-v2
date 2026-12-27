"""RailFlow - academic prototype of a fair, queue based Tatkal booking system."""
import os
import random
import secrets
import time
import uuid
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import date, datetime, timedelta

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for

import engine
import photos
from data import CLASSES, STATIONS, TEMPLATES, TRAINS, fare, leg

app = Flask(__name__)
app.secret_key = os.environ.get("RAILFLOW_SECRET") or secrets.token_hex(16)
engine.init_db()

# No built-in admin password: use ADMIN_PASSWORD, or make a new one for this run.
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(9)

# Separate account store; existing booking tables and booking logic remain unchanged.
with engine.connect() as _con:
    _con.execute("CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL)")
    _con.commit()


def login_required(role=None):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not session.get("account_id"):
                flash("Please log in to continue.", "bad")
                return redirect(url_for("user_login"))
            if role and session.get("role") != role:
                flash("This page is for the other account type. Please use the correct login.", "bad")
                if session.get("role") == "admin":
                    return redirect(url_for("admin_dashboard"))
                return redirect(url_for("user_login"))
            return fn(*args, **kwargs)
        return wrapped
    return decorate


def tomorrow():
    return (date.today() + timedelta(days=1)).isoformat()


@app.before_request
def before():
    session.setdefault("uid", uuid.uuid4().hex)
    if not request.path.startswith("/static"):
        engine.tick()


@app.context_processor
def shared():
    return {"picture": photos.picture, "train_picture": photos.train_picture, "STATIONS": STATIONS, "CLASSES": CLASSES, "TRAINS": TRAINS, "today": date.today().isoformat(),
            "last_day": (date.today() + timedelta(days=60)).isoformat()}


@app.template_filter("clock")
def clock(ts):
    return datetime.fromtimestamp(ts).strftime("%H:%M:%S")


def booking_view(booking_id):
    rows = engine.query("SELECT * FROM bookings WHERE id=?", (booking_id,))
    if not rows or rows[0]["train_id"] not in TRAINS:
        abort(404)
    b = rows[0]
    b["passengers"] = engine.query("SELECT * FROM passengers WHERE booking_id=? ORDER BY id", (booking_id,))
    b["train"] = TRAINS[b["train_id"]]
    b["leg"] = leg(b["train"], b["source"], b["destination"])
    b["seconds_left"] = int(max(0, (b["hold_until"] or 0) - time.time()))
    if b["status"] == "WAITLIST":
        b["wl_position"] = engine.query(
            "SELECT COUNT(*) n FROM bookings WHERE status='WAITLIST' AND train_id=? AND journey_date=? AND cls=? "
            "AND created<=?", (b["train_id"], b["journey_date"], b["cls"], b["created"]))[0]["n"]
    return b


@app.route("/login")
def login_choice():
    return render_template("login_choice.html", page="login")


@app.route("/user/register", methods=["GET", "POST"])
def user_register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "bad")
        else:
            try:
                with engine.connect() as con:
                    con.execute("INSERT INTO accounts(name,email,password_hash,role) VALUES(?,?,?,?)",
                                (name, email, generate_password_hash(password), "user"))
                    con.commit()
                flash("Registration successful. Please log in.", "ok")
                return redirect(url_for("user_login"))
            except Exception:
                flash("That email is already registered.", "bad")
    return render_template("auth.html", page="login", heading="Create User Account", action=url_for("user_register"), register=True)


@app.route("/user/login", methods=["GET", "POST"])
def user_login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        rows = engine.query("SELECT * FROM accounts WHERE email=? AND role='user'", (email,))
        if rows and check_password_hash(rows[0]["password_hash"], request.form.get("password", "")):
            session.clear()
            session.update(account_id=rows[0]["id"], account_name=rows[0]["name"], role="user", uid=f"user-{rows[0]['id']}")
            return redirect(url_for("dashboard"))
        flash("Invalid user email or password.", "bad")
    return render_template("auth.html", page="login", heading="User Login", action=url_for("user_login"), register=False)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = os.environ.get("ADMIN_USERNAME", "admin")
        if request.form.get("email", "").strip() == username and request.form.get("password", "") == ADMIN_PASSWORD:
            session.clear()
            session.update(account_id="admin", account_name="Administrator", role="admin", uid=uuid.uuid4().hex)
            return redirect(url_for("admin_dashboard"))
        flash("Invalid admin username or password.", "bad")
    return render_template("auth.html", page="login", heading="Admin Login", action=url_for("admin_login"), register=False, admin=True)


@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    return render_template("admin_dashboard.html", page="admin", m=engine.metrics(),
                           rows=engine.query("SELECT * FROM bookings WHERE train_id!='RACE' AND session_id!='demo' ORDER BY created DESC LIMIT 30"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "ok")
    return redirect(url_for("login_choice"))


@app.route("/")
def dashboard():
    recent = engine.query("SELECT * FROM bookings WHERE train_id!='RACE' AND session_id!='demo' ORDER BY created DESC LIMIT 8")
    popular = []
    for no in ("90900", "90104", "90201", "90401", "90601"):
        t = TRAINS[no]
        popular.append({"t": t, "free": sum(engine.available(no, tomorrow(), c) for c in t["classes"])})
    # Demonstration only: requests shared round-robin between three imaginary servers
    n = engine.query("SELECT COUNT(*) n FROM queue")[0]["n"]
    servers = [{"name": f"Server {x}", "n": n // 3 + (1 if i < n % 3 else 0)} for i, x in enumerate("ABC")]
    return render_template("dashboard.html", page="home", m=engine.metrics(), recent=recent,
                           popular=popular, servers=servers, total_requests=n)


@app.route("/trains")
def trains():
    src, dst = request.args.get("from", ""), request.args.get("to", "")
    jdate = request.args.get("date") or tomorrow()
    kind = request.args.get("type", "")
    try:
        date.fromisoformat(jdate)
    except ValueError:
        jdate = tomorrow()
    found = []
    for t in TRAINS.values():
        if kind and t["tpl"] != kind:
            continue
        a, b = src or t["route"][0]["station"], dst or t["route"][-1]["station"]
        travel = leg(t, a, b)
        if not travel:
            continue
        seats = [{"cls": c, "free": engine.available(t["no"], jdate, c), "fare": fare(c, travel["km"]),
                  "wl": engine.waitlist_length(t["no"], jdate, c)} for c in t["classes"]]
        found.append({"t": t, "src": a, "dst": b, "leg": travel, "seats": seats})
    found.sort(key=lambda x: (x["t"]["no"] != "90900", x["t"]["no"]))
    return render_template("trains.html", page="trains", found=found, stations=STATIONS, src=src, dst=dst,
                           jdate=jdate, kind=kind, templates=TEMPLATES)


@app.route("/start", methods=["GET", "POST"])
@login_required("user")
def start():
    """Bot check before entering the virtual queue."""
    if request.method == "GET":
        t = TRAINS.get(request.args.get("train", ""))
        if not t:
            return redirect(url_for("trains"))
        choice = {k: request.args.get(k, "") for k in ("train", "cls", "src", "dst", "date")}
        if choice["cls"] not in t["classes"] or not leg(t, choice["src"], choice["dst"]):
            return redirect(url_for("trains"))
        a, b = random.randint(2, 9), random.randint(2, 9)
        session.update(choice=choice, answer=a + b, shown=time.time())
        return render_template("start.html", page="book", train=t, choice=choice, a=a, b=b)
    choice = session.get("choice")
    if not choice:
        return redirect(url_for("trains"))
    bot = (request.form.get("website")                               # hidden trap field
           or time.time() - session.get("shown", 0) < 1.5            # faster than a human
           or request.form.get("answer", "").strip() != str(session.get("answer")))
    if bot:
        engine.log_blocked("Bot check failed (wrong answer, too fast, or trap field filled)")
        flash("Bot check failed. Please answer carefully and try again.", "bad")
        return redirect(url_for("start", **choice))
    engine.join_queue(session["uid"], "You")
    return redirect(url_for("queue_room"))


@app.route("/queue")
@login_required("user")
def queue_room():
    return render_template("queue.html", page="queue", q=engine.queue_place(session["uid"]),
                           choice=session.get("choice"), size=engine.WINDOW_SIZE)


@app.route("/api/queue")
@login_required("user")
def queue_api():
    rows = engine.query("SELECT id,simulated,status,session_id FROM queue WHERE status IN ('WAITING','ADMITTED') "
                        "ORDER BY id LIMIT 60")
    line = [{"id": r["id"], "status": r["status"], "you": r["session_id"] == session["uid"]} for r in rows]
    return jsonify(me=engine.queue_place(session["uid"]), line=line)


@app.route("/rush", methods=["POST"])
@login_required("admin")
def rush():
    engine.add_rush(12)
    flash("12 simulated passengers joined the queue.", "ok")
    return redirect(url_for("queue_room"))


@app.route("/book", methods=["GET", "POST"])
@login_required("user")
def book():
    q = engine.queue_place(session["uid"])
    choice = session.get("choice")
    if not choice:
        flash("Pick a train first.", "bad")
        return redirect(url_for("trains"))
    # A repeated submit of an already processed form must return the same booking
    if request.method == "POST":
        key = request.form.get("request_key", "")
        old = engine.query("SELECT id FROM bookings WHERE request_key=? AND session_id=?", (key, session["uid"]))
        if old:
            engine.log_blocked(f"Repeated submit ignored, returned existing booking {old[0]['id']}")
            flash("Already received. Showing your existing booking.", "ok")
            return redirect(url_for("booking", booking_id=old[0]["id"]))
    if not q or q["status"] != "ADMITTED":
        flash("Join the queue and wait for your turn before booking.", "bad")
        return redirect(url_for("queue_room"))
    train = TRAINS[choice["train"]]
    travel = leg(train, choice["src"], choice["dst"])
    error = None
    if request.method == "POST":
        people = []
        for name, age, gender, berth in zip(*(request.form.getlist(k) for k in ("name", "age", "gender", "berth"))):
            if name.strip():
                people.append({"name": name[:40], "age": int(age) if age.isdigit() else 0,
                               "gender": gender, "berth": berth})
        try:
            bid, _ = engine.create_booking(key or uuid.uuid4().hex, session["uid"], train["no"], choice["date"],
                                           choice["cls"], choice["src"], choice["dst"], people)
            engine.leave_window(session["uid"])
            return redirect(url_for("booking", booking_id=bid))
        except engine.BookingError as e:
            error = e
    return render_template("book.html", page="book", train=train, choice=choice, leg=travel, q=q,
                           fare=fare(choice["cls"], travel["km"]), error=error,
                           free=engine.available(train["no"], choice["date"], choice["cls"]),
                           request_key=uuid.uuid4().hex)


@app.route("/booking/<booking_id>")
@login_required("user")
def booking(booking_id):
    owned = engine.query("SELECT session_id FROM bookings WHERE id=?", (booking_id,))
    if not owned or owned[0]["session_id"] != session["uid"]:
        abort(404)
    return render_template("booking.html", page="bookings", b=booking_view(booking_id))


@app.route("/booking/<booking_id>/<action>", methods=["POST"])
@login_required("user")
def booking_action(booking_id, action):
    owned = engine.query("SELECT session_id FROM bookings WHERE id=?", (booking_id,))
    if not owned or owned[0]["session_id"] != session["uid"]:
        abort(404)
    try:
        if action == "pay":
            msg = engine.pay(booking_id, request.form.get("outcome"))
            flash(msg, "bad" if msg.startswith("Payment failed") else "ok")
        elif action == "retry":
            engine.retry(booking_id)
        elif action == "cancel":
            engine.cancel(booking_id)
            flash("Booking cancelled. Seats released to the next person in line.", "ok")
        else:
            abort(404)
    except engine.BookingError as e:
        flash(str(e), "bad")
    return redirect(url_for("booking", booking_id=booking_id))


@app.route("/bookings")
@login_required("admin")
def bookings():
    rows = engine.query("SELECT * FROM bookings WHERE train_id!='RACE' AND session_id!='demo' ORDER BY created DESC")
    return render_template("bookings.html", page="bookings", rows=rows)


@app.route("/duplicates", methods=["GET", "POST"])
@login_required("admin")
def duplicates():
    result = None
    if request.method == "POST":
        test = request.form.get("test")
        if test == "race":
            r = engine.race_test(20)
            result = {"title": "20 users, 1 seat, same instant",
                      "lines": [f"Users who tried: {r['users']}", f"Got the seat: {r['won']}",
                                f"Safely rejected: {r['rejected']}", f"Seats sold: {r['seats_sold']} of 1"]}
        else:
            result = run_duplicate_demo(test)
    events = engine.query("SELECT * FROM events WHERE kind='BLOCKED' ORDER BY id DESC LIMIT 12")
    return render_template("duplicates.html", page="duplicates", result=result, events=events, m=engine.metrics())


def run_duplicate_demo(test):
    """Books one demo passenger, tries to duplicate it, then cancels the demo booking."""
    t, day = TRAINS["90101"], (date.today() + timedelta(days=59)).isoformat()
    a, b = t["route"][0]["station"], t["route"][-1]["station"]
    person = [{"name": f"Demo {uuid.uuid4().hex[:5]}", "age": 25, "gender": "Female"}]
    key = uuid.uuid4().hex
    first, _ = engine.create_booking(key, "demo", t["no"], day, "SL", a, b, person)
    lines = [f"1st request: booking {first} created"]
    if test == "double_click":
        second, is_new = engine.create_booking(key, "demo", t["no"], day, "SL", a, b, person)
        lines.append(f"2nd click with the same form: returned {second}, new booking created: {'yes' if is_new else 'no'}")
        title = "Double click on the Book button"
    else:
        title = "Same passenger tries to book again"
        try:
            engine.create_booking(uuid.uuid4().hex, "demo", t["no"], day, "3A", a, b, person)
            lines.append("2nd request was accepted (this should never happen)")
        except engine.BookingError as e:
            lines.append(f"2nd request: {e}")
    engine.cancel(first)
    lines.append("Demo booking cancelled and its seat returned.")
    return {"title": title, "lines": lines}


@app.route("/objectives")
def objectives():
    return render_template("objectives.html", page="objectives", m=engine.metrics(), count=len(TRAINS))


@app.route("/status")
def status():
    """PNR style lookup by booking ID."""
    ref = request.args.get("ref", "").strip().upper()
    if ref:
        if engine.query("SELECT 1 FROM bookings WHERE id=? AND train_id!='RACE'", (ref,)):
            return redirect(url_for("booking", booking_id=ref))
        flash(f"No booking found with ID {ref}.", "bad")
    return render_template("status.html", page="status")


@app.route("/how")
def how():
    return render_template("how.html", page="how")


@app.route("/gallery")
def gallery():
    world = [("japan", "Shinkansen", "Japan"), ("france", "TGV", "France"), ("germany", "ICE", "Germany"),
             ("china", "Fuxing", "China"), ("swiss", "Glacier Express", "Switzerland"), ("bolt", "Vande Bharat", "India")]
    return render_template("gallery.html", page="gallery", world=world, credits=photos.all_credits())


@app.route("/reset", methods=["POST"])
@login_required("admin")
def reset():
    engine.reset_db()
    session.clear()
    flash("All demo data cleared.", "ok")
    return redirect(url_for("dashboard"))


if __name__ == "__main__":
    if not os.environ.get("ADMIN_PASSWORD"):
        print(f"\n  Admin password for this run: {ADMIN_PASSWORD}")
    print("\n  RailFlow is running. Open http://127.0.0.1:5000 in your browser.\n")
    app.run(host="127.0.0.1", port=5000, threaded=True)
