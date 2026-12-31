# Register: student attendance, marks and fees

## Connect Supabase
1. In your Supabase project, click Connect and copy the Transaction pooler string.
2. Put your database password into it (reset it under Database settings if forgotten).
   Encode special characters, for example @ as %40 and # as %23.
3. Copy .env.example to .env and set DATABASE_URL, SECRET_KEY and ADMIN_PASSWORD.
The publishable key is not used. Tables are created on first start with Row Level Security on.
Use a project with no existing tables named user, student, attendance, mark or payment.

## Run on your computer (Python 3.10+)
    pip install -r requirements.txt
    python app.py
Open http://localhost:5000 and log in as admin. Without .env it uses a local SQLite file.

## GitHub
Upload all files to a private repository. Never upload .env.

## Vercel
Import the repository, add DATABASE_URL, SECRET_KEY and ADMIN_PASSWORD as environment variables, then deploy.
ADMIN_PASSWORD is used only when the first account is created.

## Squarespace
Squarespace cannot run Python. Deploy on Vercel, then add a button on your Squarespace site that links to it,
or point a subdomain (for example portal.yourschool.com) to Vercel using Squarespace DNS settings.

## Online payment (optional)
Add RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET. Start with test keys. Payment is confirmed when the payer is
redirected back; there is no webhook, so check the Razorpay dashboard if a payment stays missing.

## Limits
One admin account. No password-change screen. WhatsApp messages open pre-filled and you press Send.
PDF replaces non-Latin characters (such as Kannada) with "?"; Excel keeps them.

## Tests
    python test_app.py
