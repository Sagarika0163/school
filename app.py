import os, io, re, csv, hmac, json, time, base64, hashlib, secrets, urllib.request, urllib.parse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps
from flask import Flask, request, session, redirect, url_for, flash, abort, render_template, send_file, Response
from flask_sqlalchemy import SQLAlchemy
from jinja2 import DictLoader
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from openpyxl import Workbook
from fpdf import FPDF
from dotenv import load_dotenv
from templates import TEMPLATES

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))
PROD = bool(os.getenv("VERCEL") or os.getenv("PRODUCTION"))
if PROD:
    missing = [k for k in ("SECRET_KEY", "ADMIN_PASSWORD", "DATABASE_URL") if not os.getenv(k)]
    if missing:
        raise RuntimeError("Set these environment variables: " + ", ".join(missing))

app = Flask(__name__, static_folder=None)
app.jinja_loader = DictLoader(TEMPLATES)
db_url = os.getenv("DATABASE_URL") or "sqlite:///" + os.path.join(HERE, "school.db")
engine = {"pool_pre_ping": True}
db_url = re.sub(r"^mysql://", "mysql+pymysql://", db_url)
db_url = re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", db_url)
if db_url.startswith("postgresql"):
    # prepare_threshold=None is needed for Supabase's transaction pooler
    engine["connect_args"] = {"prepare_threshold": None, "sslmode": os.getenv("PGSSLMODE", "require")}
app.config.update(SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=db_url, SQLALCHEMY_ENGINE_OPTIONS=engine,
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=PROD,
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8), MAX_CONTENT_LENGTH=1024 * 1024)
db = SQLAlchemy(app)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    fails = db.Column(db.Integer, default=0)
    locked_until = db.Column(db.Float, default=0)

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    roll = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    klass = db.Column(db.String(30), nullable=False)
    phone = db.Column(db.String(15), nullable=False)
    fee = db.Column(db.Integer, nullable=False)  # paise
    attendance = db.relationship("Attendance", cascade="all, delete-orphan", lazy="selectin")
    marks = db.relationship("Mark", cascade="all, delete-orphan", lazy="selectin")
    payments = db.relationship("Payment", cascade="all, delete-orphan", lazy="selectin")

    @property
    def paid(self): return sum(p.amount for p in self.payments if p.status == "paid")
    @property
    def due(self): return max(self.fee - self.paid, 0)
    @property
    def percent(self):
        n = len(self.attendance)
        return round(100 * sum(a.present for a in self.attendance) / n, 1) if n else None

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    day = db.Column(db.Date, nullable=False)
    present = db.Column(db.Boolean, nullable=False)
    __table_args__ = (db.UniqueConstraint("student_id", "day"),)

class Mark(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    exam = db.Column(db.String(60), nullable=False)
    subject = db.Column(db.String(60), nullable=False)
    score = db.Column(db.Float, nullable=False)
    maximum = db.Column(db.Float, nullable=False)

class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    amount = db.Column(db.Integer, nullable=False)  # paise
    method = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(10), nullable=False, default="paid")
    ref = db.Column(db.String(40), unique=True, nullable=False)
    day = db.Column(db.Date, nullable=False)

def today():  # India time, also on UTC servers
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()

def paise(text):
    try:
        v = Decimal(text.strip())
        if v.is_finite() and 0 <= v <= 10_000_000 and v == v.quantize(Decimal("0.01")):
            return int(v * 100)
    except (InvalidOperation, AttributeError):
        pass
    raise ValueError("Enter a valid amount, for example 1500 or 1500.50.")

app.jinja_env.filters["rs"] = lambda p: f"₹{p / 100:,.2f}"

def wa(student, text):
    return f"https://wa.me/{student.phone}?text={urllib.parse.quote(text)}"
app.jinja_env.globals.update(wa=wa, pay_on=lambda: bool(os.getenv("RAZORPAY_KEY_ID") and os.getenv("RAZORPAY_KEY_SECRET")))

def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(32)
    return session["csrf"]
app.jinja_env.globals["csrf_token"] = csrf_token

@app.before_request
def csrf_check():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not sent or not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()):
            abort(400)

@app.after_request
def headers(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' https://cdn.jsdelivr.net; script-src 'self'; frame-ancestors 'none'"})
    if PROD:
        r.headers["Strict-Transport-Security"] = "max-age=31536000"
    if "user" in session:
        r.headers["Cache-Control"] = "no-store"
    return r

def login_required(f):
    @wraps(f)
    def inner(*a, **k):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*a, **k)
    return inner

@app.route("/style.css")
def css(): return send_file(os.path.join(HERE, "style.css"))
@app.route("/app.js")
def js(): return send_file(os.path.join(HERE, "app.js"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(username=request.form.get("username", "")).first()
        if u and u.locked_until > time.time():
            flash("Too many attempts. Try again in 15 minutes.")
        elif u and check_password_hash(u.password, request.form.get("password", "")):
            u.fails = 0; db.session.commit()
            session.clear(); session.permanent = True; session["user"] = u.username
            return redirect(url_for("dashboard"))
        else:
            if u:
                u.fails += 1
                if u.fails >= 5:
                    u.fails, u.locked_until = 0, time.time() + 900
                db.session.commit()
            flash("Wrong username or password.")
    return render_template("login.html")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def dashboard():
    q = request.args.get("q", "").strip()
    everyone = Student.query.order_by(Student.klass, Student.roll).all()
    shown = [s for s in everyone if q.lower() in f"{s.name} {s.roll} {s.klass}".lower()]
    return render_template("dashboard.html", students=shown, q=q, total=len(everyone),
        paid=sum(s.paid for s in everyone), due=sum(s.due for s in everyone),
        low=sum(1 for s in everyone if s.percent is not None and s.percent < 75))

@app.post("/students")
@login_required
def add_student():
    f = request.form
    try:
        roll, name, klass = (f.get(k, "").strip() for k in ("roll", "name", "klass"))
        phone = re.sub(r"\D", "", f.get("phone", ""))
        if len(phone) == 10: phone = "91" + phone
        if not (0 < len(roll) <= 30 and 0 < len(name) <= 100 and 0 < len(klass) <= 30 and 11 <= len(phone) <= 15):
            raise ValueError("Fill every field. Phone needs 10 digits, or include the country code.")
        db.session.add(Student(roll=roll, name=name, klass=klass, phone=phone, fee=paise(f.get("fee", ""))))
        db.session.commit(); flash("Student added.")
    except ValueError as e:
        flash(str(e))
    except IntegrityError:
        db.session.rollback(); flash("That roll number already exists.")
    return redirect(url_for("dashboard"))

@app.route("/attendance", methods=["GET", "POST"])
@login_required
def attendance():
    try:
        day = date.fromisoformat(request.values.get("day") or today().isoformat())
    except ValueError:
        abort(400)
    students = Student.query.order_by(Student.klass, Student.roll).all()
    old = {a.student_id: a for a in Attendance.query.filter_by(day=day)}
    if request.method == "POST":
        if day > today():
            flash("You cannot mark attendance for a future date.")
        else:
            for s in students:
                v = request.form.get(f"s{s.id}")
                if v not in ("P", "A"): continue
                if s.id in old: old[s.id].present = v == "P"
                else: db.session.add(Attendance(student_id=s.id, day=day, present=v == "P"))
            db.session.commit(); flash("Attendance saved.")
        return redirect(url_for("attendance", day=day.isoformat()))
    return render_template("attendance.html", students=students, old=old, day=day, today=today())

@app.route("/students/<int:sid>")
@login_required
def student(sid):
    return render_template("student.html", s=db.get_or_404(Student, sid))

@app.post("/students/<int:sid>/delete")
@login_required
def delete_student(sid):
    db.session.delete(db.get_or_404(Student, sid)); db.session.commit()
    flash("Student deleted.")
    return redirect(url_for("dashboard"))

@app.post("/students/<int:sid>/marks")
@login_required
def add_mark(sid):
    db.get_or_404(Student, sid)
    f = request.form
    try:
        score, top = float(f["score"]), float(f["maximum"])
        exam, subject = f["exam"].strip()[:60], f["subject"].strip()[:60]
        if not (exam and subject and 0 <= score <= top <= 1000 and top > 0): raise ValueError
        db.session.add(Mark(student_id=sid, exam=exam, subject=subject, score=score, maximum=top))
        db.session.commit(); flash("Marks saved.")
    except (ValueError, KeyError):
        flash("Check the marks. Score must be between 0 and the maximum.")
    return redirect(url_for("student", sid=sid))

def amount_for(s):
    a = paise(request.form.get("amount", ""))
    if not 100 <= a <= s.due:
        raise ValueError("Amount must be at least ₹1 and not more than the balance due.")
    return a

@app.post("/students/<int:sid>/pay")
@login_required
def pay(sid):
    s = db.get_or_404(Student, sid)
    try:
        method = request.form.get("method")
        if method not in ("Cash", "UPI", "Bank"): raise ValueError("Choose a payment method.")
        db.session.add(Payment(student_id=sid, amount=amount_for(s), method=method, ref=secrets.token_hex(8), day=today()))
        db.session.commit(); flash("Payment recorded.")
    except ValueError as e:
        flash(str(e))
    return redirect(url_for("student", sid=sid))

@app.post("/students/<int:sid>/paylink")
@login_required
def paylink(sid):
    s = db.get_or_404(Student, sid)
    key, secret = os.getenv("RAZORPAY_KEY_ID"), os.getenv("RAZORPAY_KEY_SECRET")
    try:
        if not (key and secret): raise ValueError("Online payment is not set up yet.")
        amount, ref = amount_for(s), secrets.token_hex(12)
        body = {"amount": amount, "currency": "INR", "reference_id": ref, "description": f"School fee, roll {s.roll}",
                "callback_url": url_for("callback", _external=True, _scheme="https" if PROD else "http"), "callback_method": "get"}
        req = urllib.request.Request("https://api.razorpay.com/v1/payment_links", json.dumps(body).encode(),
            {"Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(f"{key}:{secret}".encode()).decode()})
        with urllib.request.urlopen(req, timeout=8) as res:
            link = json.load(res)["short_url"]
        db.session.add(Payment(student_id=sid, amount=amount, method="Online", status="pending", ref=ref, day=today()))
        db.session.commit()
        return redirect(wa(s, f"Fee of ₹{amount/100:.2f} for {s.name}. Pay securely here: {link}"))
    except ValueError as e:
        flash(str(e))
    except (OSError, KeyError):
        flash("The payment service did not respond. Check your Razorpay keys and try again.")
    return redirect(url_for("student", sid=sid))

@app.route("/payment/callback")
def callback():
    a = request.args
    names = ("razorpay_payment_link_id", "razorpay_payment_link_reference_id", "razorpay_payment_link_status", "razorpay_payment_id")
    secret = os.getenv("RAZORPAY_KEY_SECRET", "")
    good = hmac.new(secret.encode(), "|".join(a.get(n, "") for n in names).encode(), hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(good.encode(), a.get("razorpay_signature", "").encode()):
        abort(400)
    p = Payment.query.filter_by(ref=a.get(names[1])).first_or_404()
    if a.get(names[2]) == "paid":
        p.status, p.day = "paid", p.day if p.status == "paid" else today()
        db.session.commit()
    return render_template("thanks.html", p=p)

def report_rows():
    rows = [["Roll", "Name", "Class", "Attendance %", "Marks %", "Fee (INR)", "Paid (INR)", "Due (INR)"]]
    for s in Student.query.order_by(Student.klass, Student.roll):
        top = sum(m.maximum for m in s.marks)
        rows.append([s.roll, s.name, s.klass, s.percent if s.percent is not None else "-",
            round(100 * sum(m.score for m in s.marks) / top, 1) if top else "-",
            s.fee / 100, s.paid / 100, s.due / 100])
    return rows

@app.route("/report.<kind>")
@login_required
def report(kind):
    out = io.BytesIO()
    if kind == "xlsx":
        wb = Workbook(); ws = wb.active; ws.title = "Students"
        for row in report_rows():
            ws.append(row)
            for c in ws[ws.max_row]:
                if isinstance(c.value, str): c.data_type = "s"  # blocks formula injection
        for col in "ABCDEFGH": ws.column_dimensions[col].width = 16
        wb.save(out)
    elif kind == "pdf":
        pdf = FPDF(orientation="L"); pdf.add_page(); pdf.set_font("Helvetica", size=14)
        pdf.cell(0, 10, f"Student report, {today():%d %b %Y}", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=9)
        with pdf.table() as table:
            for row in report_rows():
                table.row([str(v).encode("latin-1", "replace").decode("latin-1") for v in row])
        out.write(bytes(pdf.output()))
    else:
        abort(404)
    out.seek(0)
    return send_file(out, as_attachment=True, download_name=f"students.{kind}")

def init_db():
    db.create_all()
    if db.engine.dialect.name == "postgresql":
        # Row Level Security with no policies: the public Supabase key can read nothing.
        with db.engine.begin() as con:
            for t in db.metadata.tables:
                on = con.execute(db.text("select relrowsecurity from pg_class where oid = to_regclass(:t)"), {"t": f'"{t}"'}).scalar()
                if not on:
                    con.execute(db.text(f'alter table "{t}" enable row level security'))
    if not User.query.first():
        pw = os.getenv("ADMIN_PASSWORD")
        if not pw:
            pw = secrets.token_urlsafe(9)
            print(f"\n  First login -> username: admin   password: {pw}\n", flush=True)
        db.session.add(User(username="admin", password=generate_password_hash(pw)))
        try: db.session.commit()
        except IntegrityError: db.session.rollback()

with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", 5000)))
