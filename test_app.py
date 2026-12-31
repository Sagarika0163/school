import os, re, tempfile, hmac, hashlib
# Never point TEST_DATABASE_URL at real data: the tests add and delete records.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or "sqlite:///" + os.path.join(tempfile.mkdtemp(), "t.db")
os.environ["ADMIN_PASSWORD"] = "test-pass-123"
os.environ["RAZORPAY_KEY_SECRET"] = "s"
from app import app, db, Student, Payment, today

c = app.test_client()
def token():
    with c.session_transaction() as s: return s.get("csrf", "")
def post(url, **data): return c.post(url, data={**data, "csrf": token()}, follow_redirects=True)

assert c.get("/").status_code == 302
assert c.get("/report.pdf").status_code == 302
c.get("/login")
assert c.post("/login", data={}).status_code == 400
assert b"Students" in post("/login", username="admin", password="test-pass-123").data
assert b"added" in post("/students", roll="1", name="=Asha ಆಶಾ", klass="8A", phone="9876543210", fee="1000.50").data
assert b"already exists" in post("/students", roll="1", name="B", klass="8A", phone="9876543210", fee="5").data
assert b"valid amount" in post("/students", roll="2", name="B", klass="8A", phone="9876543210", fee="NaN").data
assert post("/attendance", day=today().isoformat(), s1="A").status_code == 200
assert b"WhatsApp" in c.get("/attendance").data
post("/attendance", day=today().isoformat(), s1="P")
assert b"Marks saved" in post("/students/1/marks", exam="Mid", subject="Maths", score="45", maximum="50").data
assert b"not more than" in post("/students/1/pay", amount="2000", method="Cash").data
assert b"recorded" in post("/students/1/pay", amount="0.50" if False else "400", method="Cash").data
with app.app_context():
    s = db.session.get(Student, 1)
    assert (s.percent, s.due) == (100.0, 60050)
    db.session.add(Payment(student_id=1, amount=100, method="Online", status="pending", ref="r1", day=today())); db.session.commit()
sig = hmac.new(b"s", b"l|r1|paid|p", hashlib.sha256).hexdigest()
q = "/payment/callback?razorpay_payment_link_id=l&razorpay_payment_link_reference_id=r1&razorpay_payment_link_status=paid&razorpay_payment_id=p&razorpay_signature="
assert c.get(q + "bad").status_code == 400
assert b"received" in c.get(q + sig).data
for url in ("/", "/students/1", "/report.pdf", "/report.xlsx", "/style.css", "/app.js"):
    assert c.get(url).status_code == 200, url
import io, app as module
os.environ["RAZORPAY_KEY_ID"] = "k"
module.urllib.request.urlopen = lambda *a, **k: io.BytesIO(b'{"short_url":"https://rzp.io/x"}')
r = c.post("/students/1/paylink", data={"amount": "10", "csrf": token()})
assert r.status_code == 302 and r.location.startswith("https://wa.me/")
assert post("/logout").status_code == 200
post("/login", username="admin", password="test-pass-123")
assert b"deleted" in post("/students/1/delete").data
print("ALL TESTS PASSED")
