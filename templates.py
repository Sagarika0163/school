C = '<input type="hidden" name="csrf" value="{{ csrf_token() }}">'
def page(body):
    return "{% extends 'base.html' %}{% block body %}" + body.replace("@C", C) + "{% endblock %}"

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Register: school records</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css">
<link rel="stylesheet" href="/style.css"></head><body>
<header><a class="brand" href="/">Register</a>{% if session.user %}<nav><a href="/">Students</a><a href="/attendance">Attendance</a>
<a href="/report.pdf">PDF</a><a href="/report.xlsx">Excel</a>
<form method="post" action="/logout">@C<button class="btn btn-sm btn-outline-light">Log out</button></form></nav>{% endif %}</header>
<main class="container py-4">{% for m in get_flashed_messages() %}<div class="alert alert-warning" role="status">{{ m }}</div>{% endfor %}
{% block body %}{% endblock %}</main><script src="/app.js"></script></body></html>""".replace("@C", C)

TEMPLATES = {"base.html": BASE,
"login.html": page("""<form method="post" class="sheet login">@C<h1>Open the register</h1>
<label>Username<input class="form-control" name="username" required autocomplete="username"></label>
<label>Password<input class="form-control" type="password" name="password" required autocomplete="current-password"></label>
<button class="btn btn-main w-100">Log in</button></form>"""),
"dashboard.html": page("""<h1>Students</h1>
<div class="stats"><div><b>{{ total }}</b>enrolled</div><div><b>{{ paid|rs }}</b>fees collected</div>
<div><b>{{ due|rs }}</b>fees due</div><div><b>{{ low }}</b>below 75% attendance</div></div>
<details class="sheet"><summary>Add a student</summary><form method="post" action="/students" class="grid">@C
<input class="form-control" name="roll" placeholder="Roll number" required maxlength="30">
<input class="form-control" name="name" placeholder="Full name" required maxlength="100">
<input class="form-control" name="klass" placeholder="Class and section" required maxlength="30">
<input class="form-control" name="phone" placeholder="Parent WhatsApp number" required inputmode="tel">
<input class="form-control" name="fee" placeholder="Total fee (₹)" required inputmode="decimal">
<button class="btn btn-main">Add student</button></form></details>
<form class="my-3"><input class="form-control" name="q" value="{{ q }}" placeholder="Search name, roll or class, then press Enter"></form>
<div class="sheet table-responsive"><table class="table"><tr><th>Roll</th><th>Name</th><th>Class</th><th>Attendance</th><th>Due</th></tr>
{% for s in students %}<tr><td>{{ s.roll }}</td><td><a href="/students/{{ s.id }}">{{ s.name }}</a></td><td>{{ s.klass }}</td>
<td class="{{ 'low' if s.percent is not none and s.percent < 75 }}">{{ '%s%%'|format(s.percent) if s.percent is not none else 'Not marked' }}</td><td>{{ s.due|rs }}</td></tr>
{% else %}<tr><td colspan="5">No students found. Use “Add a student” above.</td></tr>{% endfor %}</table></div>"""),
"attendance.html": page("""<h1>Attendance</h1><form class="d-flex gap-2 mb-3"><input class="form-control w-auto" type="date" name="day" value="{{ day }}" max="{{ today }}" required><button class="btn btn-outline-secondary">Show date</button></form>
<form method="post">@C<input type="hidden" name="day" value="{{ day }}"><button type="button" class="btn btn-outline-secondary mb-2" id="all">Mark all present</button>
<div class="sheet">{% for s in students %}<fieldset class="row-line"><legend>{{ s.roll }}. {{ s.name }} <small>{{ s.klass }}</small></legend>
{% for v, label in [('P','Present'),('A','Absent')] %}<label class="pick {{ v }}"><input type="radio" name="s{{ s.id }}" value="{{ v }}" {{ 'checked' if s.id in old and old[s.id].present == (v == 'P') }}> {{ label }}</label>{% endfor %}
{% if s.id in old and not old[s.id].present %}<a target="_blank" rel="noopener" href="{{ wa(s, s.name ~ ' was marked absent on ' ~ day ~ '.') }}">Tell parent on WhatsApp</a>{% endif %}</fieldset>
{% else %}<p>Add students first.</p>{% endfor %}</div><button class="btn btn-main mt-3">Save attendance</button></form>"""),
"student.html": page("""<h1>{{ s.name }}</h1><p>Roll {{ s.roll }}, class {{ s.klass }}. Attendance: {{ '%s%%'|format(s.percent) if s.percent is not none else 'not marked' }}.</p>
<div class="stats"><div><b>{{ s.fee|rs }}</b>total fee</div><div><b>{{ s.paid|rs }}</b>paid</div><div><b>{{ s.due|rs }}</b>due</div></div>
<a class="btn btn-outline-secondary mb-3" target="_blank" rel="noopener" href="{{ wa(s, 'Fee reminder for ' ~ s.name ~ ': balance ' ~ s.due|rs) }}">Send fee reminder on WhatsApp</a>
{% if s.due %}<form method="post" action="/students/{{ s.id }}/pay" class="sheet grid">@C<h2>Fees</h2><input class="form-control" name="amount" placeholder="Amount (₹)" required inputmode="decimal">
<select class="form-select" name="method"><option>Cash</option><option>UPI</option><option>Bank</option></select><button class="btn btn-main">Record payment</button>
{% if pay_on() %}<button class="btn btn-outline-secondary" formaction="/students/{{ s.id }}/paylink">Send online payment link</button>{% endif %}</form>{% endif %}
<ul>{% for p in s.payments if p.status == 'paid' %}<li>{{ p.day }}: {{ p.amount|rs }} by {{ p.method }} (receipt {{ p.ref }})</li>{% endfor %}</ul>
<form method="post" action="/students/{{ s.id }}/marks" class="sheet grid">@C<h2>Marks</h2><input class="form-control" name="exam" placeholder="Exam" required><input class="form-control" name="subject" placeholder="Subject" required>
<input class="form-control" name="score" type="number" step="0.01" min="0" placeholder="Score" required><input class="form-control" name="maximum" type="number" step="0.01" min="1" placeholder="Out of" required><button class="btn btn-main">Save marks</button></form>
<table class="table">{% for m in s.marks %}<tr><td>{{ m.exam }}</td><td>{{ m.subject }}</td><td>{{ m.score }} / {{ m.maximum }}</td></tr>{% endfor %}</table>
<form method="post" action="/students/{{ s.id }}/delete" data-confirm="Delete this student and all their records?">@C<button class="btn btn-sm btn-outline-danger">Delete student</button></form>"""),
"thanks.html": page("""<div class="sheet login"><h1>{{ 'Payment received' if p.status == 'paid' else 'Payment pending' }}</h1><p>{{ p.amount|rs }}, reference {{ p.ref }}</p></div>"""),
}
