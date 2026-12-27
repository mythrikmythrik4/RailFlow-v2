"""Booking logic: FIFO virtual queue, seat holds, payment states, waiting list,
automatic seat recovery and duplicate prevention. All state lives in SQLite."""
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import date

from data import TRAINS, fare, leg

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "railflow.db")

WINDOW_SIZE = 3        # people allowed inside the booking window at once
WINDOW_SECONDS = 180   # time to fill the passenger form once admitted
HOLD_SECONDS = 120     # temporary seat hold while paying
SIM_SECONDS = 4        # how long a simulated passenger stays in the window

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings(
  id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, session_id TEXT,
  train_id TEXT, journey_date TEXT, cls TEXT, source TEXT, destination TEXT,
  status TEXT, amount INTEGER, created REAL, hold_until REAL, paid_at REAL, note TEXT);
CREATE TABLE IF NOT EXISTS passengers(
  id INTEGER PRIMARY KEY, booking_id TEXT, name TEXT, age INTEGER, gender TEXT, berth TEXT, seat_no INTEGER);
-- DUPLICATE GUARD 1: one seat can belong to only one booking
CREATE TABLE IF NOT EXISTS seat_locks(
  train_id TEXT, journey_date TEXT, cls TEXT, seat_no INTEGER, booking_id TEXT,
  UNIQUE(train_id, journey_date, cls, seat_no));
-- DUPLICATE GUARD 2: one passenger can hold only one ticket per train per day
CREATE TABLE IF NOT EXISTS passenger_locks(
  train_id TEXT, journey_date TEXT, pkey TEXT, booking_id TEXT,
  UNIQUE(train_id, journey_date, pkey));
CREATE TABLE IF NOT EXISTS queue(
  id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, label TEXT, simulated INTEGER,
  status TEXT, joined REAL, admitted REAL, finished REAL);
-- DUPLICATE GUARD 3: one active place in the queue per user
CREATE UNIQUE INDEX IF NOT EXISTS one_queue_place ON queue(session_id)
  WHERE status IN ('WAITING','ADMITTED');
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at REAL, kind TEXT, message TEXT);
"""


class BookingError(Exception):
    def __init__(self, message, existing=None):
        super().__init__(message)
        self.existing = existing


def connect():
    con = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    return con


@contextmanager
def tx():
    """A write transaction. BEGIN IMMEDIATE lets only one writer in at a time."""
    con = connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def query(sql, args=()):
    con = connect()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def init_db():
    con = connect()
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    con.close()


def reset_db():
    with tx() as con:
        for t in ("bookings", "passengers", "seat_locks", "passenger_locks", "queue", "events"):
            con.execute(f"DELETE FROM {t}")


def log(con, kind, message):
    con.execute("INSERT INTO events(at,kind,message) VALUES(?,?,?)", (time.time(), kind, message))


def log_blocked(message):
    with tx() as con:
        log(con, "BLOCKED", message)


def capacity(train_id, cls):
    if train_id == "RACE":      # private one-seat train used by the race test
        return 1
    return TRAINS[train_id]["classes"][cls]


def _taken(con, train_id, jdate, cls):
    return {r[0] for r in con.execute(
        "SELECT seat_no FROM seat_locks WHERE train_id=? AND journey_date=? AND cls=?", (train_id, jdate, cls))}


def available(train_id, jdate, cls):
    con = connect()
    try:
        return capacity(train_id, cls) - len(_taken(con, train_id, jdate, cls))
    finally:
        con.close()


def waitlist_length(train_id, jdate, cls):
    return query("SELECT COUNT(*) n FROM bookings WHERE status='WAITLIST' AND train_id=? AND journey_date=? AND cls=?",
                 (train_id, jdate, cls))[0]["n"]


def _pkey(p):
    return f"{' '.join(p['name'].split()).lower()}|{p['age']}|{p['gender']}"


def _allocate(con, b):
    """Give seats to every passenger of booking b. Returns False if not enough seats."""
    people = con.execute("SELECT id FROM passengers WHERE booking_id=?", (b["id"],)).fetchall()
    taken = _taken(con, b["train_id"], b["journey_date"], b["cls"])
    free = [n for n in range(1, capacity(b["train_id"], b["cls"]) + 1) if n not in taken]
    if len(free) < len(people):
        return False
    for person, seat in zip(people, free):
        con.execute("INSERT INTO seat_locks VALUES(?,?,?,?,?)",
                    (b["train_id"], b["journey_date"], b["cls"], seat, b["id"]))
        con.execute("UPDATE passengers SET seat_no=? WHERE id=?", (seat, person["id"]))
    return True


def _release(con, booking_id, status, note, keep_passengers=False):
    """Automatic seat recovery: free the seats and close the booking."""
    con.execute("DELETE FROM seat_locks WHERE booking_id=?", (booking_id,))
    if not keep_passengers:
        con.execute("DELETE FROM passenger_locks WHERE booking_id=?", (booking_id,))
    con.execute("UPDATE passengers SET seat_no=NULL WHERE booking_id=?", (booking_id,))
    con.execute("UPDATE bookings SET status=?, note=?, hold_until=NULL WHERE id=?", (status, note, booking_id))
    log(con, "RECOVERY", f"{booking_id}: {note}")


def _promote(con):
    """Offer free seats to waiting-list bookings, strictly first come first served."""
    blocked = set()
    for b in con.execute("SELECT * FROM bookings WHERE status='WAITLIST' ORDER BY created, rowid").fetchall():
        key = (b["train_id"], b["journey_date"], b["cls"])
        if key in blocked:
            continue
        if _allocate(con, b):
            con.execute("UPDATE bookings SET status='HELD', hold_until=?, note=? WHERE id=?",
                        (time.time() + HOLD_SECONDS, "Promoted from waiting list. Pay before the hold ends.", b["id"]))
            log(con, "PROMOTED", f"{b['id']} moved from waiting list to seat hold")
        else:
            blocked.add(key)


def create_booking(request_key, session_id, train_id, jdate, cls, source, destination,
                   passengers, allow_waitlist=True):
    """Returns (booking_id, is_new)."""
    if train_id == "RACE":
        km = 100
    else:
        train = TRAINS.get(train_id)
        if not train or cls not in train["classes"]:
            raise BookingError("Choose a valid train and class.")
        travel = leg(train, source, destination)
        if not travel:
            raise BookingError("This train does not run between those stations.")
        km = travel["km"]
    try:
        days = (date.fromisoformat(jdate) - date.today()).days
    except (TypeError, ValueError):
        raise BookingError("Choose a valid journey date.")
    if not 0 <= days <= 60:
        raise BookingError("Journey date must be within the next 60 days.")
    if not 1 <= len(passengers) <= 4:
        raise BookingError("Tatkal allows 1 to 4 passengers per booking.")
    for p in passengers:
        if not p["name"].strip() or not 1 <= p["age"] <= 120 or p["gender"] not in ("Male", "Female", "Other"):
            raise BookingError("Enter a valid name, age and gender for every passenger.")

    failure = None
    with tx() as con:
        # DUPLICATE GUARD 4: the same form submitted twice gives back the same booking
        old = con.execute("SELECT id FROM bookings WHERE request_key=?", (request_key,)).fetchone()
        if old:
            log(con, "BLOCKED", f"Repeated submit ignored, returned existing booking {old['id']}")
            return old["id"], False

        keys = [_pkey(p) for p in passengers]
        if len(set(keys)) != len(keys):
            failure = BookingError("The same passenger is entered twice in this form.")
        for p, k in zip(passengers, keys):
            row = con.execute("SELECT booking_id FROM passenger_locks WHERE train_id=? AND journey_date=? AND pkey=?",
                              (train_id, jdate, k)).fetchone()
            if row and not failure:
                failure = BookingError(
                    f"Duplicate booking blocked: {p['name']} already has booking {row['booking_id']} "
                    "on this train for this date.", row["booking_id"])
        if not failure:
            booking_id = "RF-" + uuid.uuid4().hex[:8].upper()
            now = time.time()
            waiting = con.execute("SELECT 1 FROM bookings WHERE status='WAITLIST' AND train_id=? AND journey_date=? "
                                  "AND cls=?", (train_id, jdate, cls)).fetchone()
            con.execute("INSERT INTO bookings(id,request_key,session_id,train_id,journey_date,cls,source,destination,"
                        "status,amount,created) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (booking_id, request_key, session_id, train_id, jdate, cls, source, destination,
                         "WAITLIST", fare(cls, km) * len(passengers), now))
            for p, k in zip(passengers, keys):
                con.execute("INSERT INTO passengers(booking_id,name,age,gender,berth) VALUES(?,?,?,?,?)",
                            (booking_id, p["name"].strip(), p["age"], p["gender"], p.get("berth", "No preference")))
                con.execute("INSERT INTO passenger_locks VALUES(?,?,?,?)", (train_id, jdate, k, booking_id))
            b = con.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
            # nobody may jump ahead of people already on the waiting list
            if not waiting and _allocate(con, b):
                con.execute("UPDATE bookings SET status='HELD', hold_until=? WHERE id=?", (now + HOLD_SECONDS, booking_id))
                log(con, "HOLD", f"{booking_id}: seats held for {HOLD_SECONDS}s")
            elif allow_waitlist:
                log(con, "WAITLIST", f"{booking_id} joined the waiting list")
            else:
                con.execute("DELETE FROM passengers WHERE booking_id=?", (booking_id,))
                con.execute("DELETE FROM passenger_locks WHERE booking_id=?", (booking_id,))
                con.execute("DELETE FROM bookings WHERE id=?", (booking_id,))
                failure = BookingError("No seat left.")
    if failure:
        log_blocked(str(failure))
        raise failure
    return booking_id, True


def pay(booking_id, outcome):
    """Dummy payment. outcome is 'success' or 'fail'."""
    tick()
    with tx() as con:
        b = con.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not b:
            raise BookingError("Booking not found.")
        if b["status"] == "CONFIRMED":
            log(con, "BLOCKED", f"Second payment for {booking_id} ignored, not charged twice")
            return "This ticket is already paid. You were not charged again."
        if b["status"] != "HELD":
            raise BookingError("There is no active seat hold to pay for.")
        if outcome == "success":
            con.execute("UPDATE bookings SET status='CONFIRMED', paid_at=?, hold_until=NULL, note=NULL WHERE id=?",
                        (time.time(), booking_id))
            log(con, "CONFIRMED", f"{booking_id} paid and confirmed")
            return "Payment successful. Ticket confirmed."
        _release(con, booking_id, "FAILED", "Payment failed, seats released")
        _promote(con)
        return "Payment failed. Your seats were released. You can retry."


def retry(booking_id):
    with tx() as con:
        b = con.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not b or b["status"] not in ("FAILED", "EXPIRED"):
            raise BookingError("Only a failed or expired booking can be retried.")
        for p in con.execute("SELECT * FROM passengers WHERE booking_id=?", (booking_id,)).fetchall():
            try:
                con.execute("INSERT INTO passenger_locks VALUES(?,?,?,?)",
                            (b["train_id"], b["journey_date"], _pkey(dict(p)), booking_id))
            except sqlite3.IntegrityError:
                raise BookingError(f"{p['name']} already has another booking on this train.")
        waiting = con.execute("SELECT 1 FROM bookings WHERE status='WAITLIST' AND train_id=? AND journey_date=? AND cls=?",
                              (b["train_id"], b["journey_date"], b["cls"])).fetchone()
        if not waiting and _allocate(con, b):
            con.execute("UPDATE bookings SET status='HELD', hold_until=?, note=NULL WHERE id=?",
                        (time.time() + HOLD_SECONDS, booking_id))
        else:
            con.execute("UPDATE bookings SET status='WAITLIST', created=?, note=NULL WHERE id=?",
                        (time.time(), booking_id))


def cancel(booking_id):
    with tx() as con:
        b = con.execute("SELECT * FROM bookings WHERE id=?", (booking_id,)).fetchone()
        if not b or b["status"] not in ("HELD", "CONFIRMED", "WAITLIST"):
            raise BookingError("This booking cannot be cancelled.")
        _release(con, booking_id, "CANCELLED", "Cancelled by user, seats released")
        _promote(con)


# ---------- virtual queue ----------
def join_queue(session_id, label):
    with tx() as con:
        row = con.execute("SELECT id FROM queue WHERE session_id=? AND status IN ('WAITING','ADMITTED')",
                          (session_id,)).fetchone()
        if row:
            log(con, "BLOCKED", f"Second queue request ignored, you keep token #{row['id']}")
            return row["id"]
        cur = con.execute("INSERT INTO queue(session_id,label,simulated,status,joined) VALUES(?,?,0,'WAITING',?)",
                          (session_id, label, time.time()))
        qid = cur.lastrowid
    tick()
    return qid


def add_rush(count):
    with tx() as con:
        for _ in range(count):
            sid = "sim-" + uuid.uuid4().hex
            con.execute("INSERT INTO queue(session_id,label,simulated,status,joined) VALUES(?,?,1,'WAITING',?)",
                        (sid, "Simulated passenger", time.time()))
    tick()


def tick():
    """Housekeeping, run on every request: expire holds, promote, admit in FIFO order."""
    now = time.time()
    with tx() as con:
        for b in con.execute("SELECT id FROM bookings WHERE status='HELD' AND hold_until<?", (now,)).fetchall():
            _release(con, b["id"], "EXPIRED", "Payment time ran out, seats released")
        _promote(con)
        con.execute("UPDATE queue SET status='DONE', finished=? WHERE status='ADMITTED' AND simulated=1 AND admitted<?",
                    (now, now - SIM_SECONDS))
        con.execute("UPDATE queue SET status='TIMEOUT', finished=? WHERE status='ADMITTED' AND simulated=0 AND admitted<?",
                    (now, now - WINDOW_SECONDS))
        inside = con.execute("SELECT COUNT(*) FROM queue WHERE status='ADMITTED'").fetchone()[0]
        for q in con.execute("SELECT id FROM queue WHERE status='WAITING' ORDER BY id LIMIT ?",
                             (max(0, WINDOW_SIZE - inside),)).fetchall():
            con.execute("UPDATE queue SET status='ADMITTED', admitted=? WHERE id=?", (now, q["id"]))


def queue_place(session_id):
    rows = query("SELECT * FROM queue WHERE session_id=? ORDER BY id DESC LIMIT 1", (session_id,))
    if not rows:
        return None
    q = rows[0]
    q["position"] = 0
    if q["status"] == "WAITING":
        q["position"] = query("SELECT COUNT(*) n FROM queue WHERE status='WAITING' AND id<=?", (q["id"],))[0]["n"]
    q["wait_seconds"] = -(-q["position"] // WINDOW_SIZE) * (SIM_SECONDS + 1)
    q["seconds_left"] = int(max(0, (q["admitted"] or 0) + WINDOW_SECONDS - time.time()))
    return q


def leave_window(session_id):
    with tx() as con:
        con.execute("UPDATE queue SET status='DONE', finished=? WHERE session_id=? AND status='ADMITTED'",
                    (time.time(), session_id))
    tick()


# ---------- reports and tests ----------
def metrics():
    one = lambda sql, a=(): query(sql, a)[0]["n"] or 0
    total = one("SELECT COUNT(*) n FROM bookings WHERE session_id!='demo'")
    final = one("SELECT COUNT(*) n FROM bookings WHERE status IN ('CONFIRMED','FAILED','EXPIRED','CANCELLED') AND session_id!='demo'")
    doubles = one("SELECT COUNT(*) n FROM (SELECT 1 FROM seat_locks GROUP BY train_id,journey_date,cls,seat_no "
                  "HAVING COUNT(*)>1)")
    over = sum(1 for r in query("SELECT train_id,cls,COUNT(*) n FROM seat_locks GROUP BY train_id,journey_date,cls")
               if r["n"] > capacity(r["train_id"], r["cls"]))
    return {
        "total": total,
        "confirmed": one("SELECT COUNT(*) n FROM bookings WHERE status='CONFIRMED'"),
        "failed": one("SELECT COUNT(*) n FROM bookings WHERE status IN ('FAILED','EXPIRED')"),
        "waitlist": one("SELECT COUNT(*) n FROM bookings WHERE status='WAITLIST'"),
        "in_queue": one("SELECT COUNT(*) n FROM queue WHERE status IN ('WAITING','ADMITTED')"),
        "blocked": one("SELECT COUNT(*) n FROM events WHERE kind='BLOCKED'"),
        "avg_wait": round(one("SELECT AVG(admitted-joined) n FROM queue WHERE admitted IS NOT NULL"), 1),
        "throughput": one("SELECT COUNT(*) n FROM queue WHERE finished>?", (time.time() - 60,)),
        "completion": round(100 * final / total) if total else 0,
        "doubles": doubles, "oversold": over,
    }


def race_test(users=20):
    """Many threads try to book the single seat of a private test train at the same moment."""
    jdate = date.today().isoformat()
    _clear_race()
    barrier = threading.Barrier(users)
    results = []

    def worker(i):
        barrier.wait()
        try:
            create_booking(uuid.uuid4().hex, "race", "RACE", jdate, "SL", "A", "B",
                           [{"name": f"Racer {i}", "age": 20, "gender": "Other"}], allow_waitlist=False)
            results.append(True)
        except BookingError:
            results.append(False)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(users)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    seats = query("SELECT COUNT(*) n FROM seat_locks WHERE train_id='RACE'")[0]["n"]
    _clear_race()
    return {"users": users, "won": results.count(True), "rejected": results.count(False), "seats_sold": seats}


def _clear_race():
    with tx() as con:
        con.execute("DELETE FROM passengers WHERE booking_id IN (SELECT id FROM bookings WHERE train_id='RACE')")
        for t in ("seat_locks", "passenger_locks", "bookings"):
            con.execute(f"DELETE FROM {t} WHERE train_id='RACE'")
        con.execute("DELETE FROM events WHERE message='No seat left.'")
