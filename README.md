# SACCO Management System

A Django back-office application for running a SACCO (a savings and credit cooperative):
members, staff, accounts, savings, withdrawals, loans and loan repayments, with a live
dashboard and analytics page.

Built as a university group project and extended afterwards into a deployed portfolio
piece. It is a demonstration application, **not** production banking software (see
[Known limitations](#known-limitations)).

**Live demo:** https://sacco-web-app.onrender.com
(free hosting: the first request after idle time can take about a minute to wake the server)

> **All data is fictional.** Names, phone numbers, addresses and e-mail addresses in the demo
> database are synthetic (e-mails use the reserved `@example.com` domain).
> Demo login (also shown on the login page): username `admin`, password `admin123`. These are
> intentionally public credentials for a shared demo account, not tied to any real person; never reuse
> them anywhere else.
> Because everyone shares one database, other visitors may have changed or deleted records.

## Authors

Farhan Segujja, Lwanga Najib and Bugembe Mahad (group coursework).

## Stack and architecture

| Layer | Choice |
|---|---|
| Framework | Django 6.1 (server-rendered templates, plain function views) |
| Database | SQLite, with a populated demo database committed as `db.sqlite3` |
| Front end | One hand-written stylesheet, a small `modal.js`, Lucide icons; no CSS framework |
| Serving | Gunicorn behind Render's HTTPS proxy, static files via WhiteNoise |
| Tests | Django's test runner (`python manage.py test`) |

One Django app per record type (`members`, `staff`, `accounts`, `savings`, `withdrawals`, `loans`),
plus `dashboard` (statistics, analytics, the `seed` command) and `core` (settings, shared base
model, search helper, sign-up). Each view spells out its Create, Read, Update and Delete steps;
add, edit and delete forms open in a modal and answer `204` on success so the page reloads.

## Functional capabilities

- Dashboard with eight live figures and recent activity; an Analytics page with charts drawn in
  plain HTML/CSS (savings per month, member exits, loan-book repayment, repayments per month,
  savings by payment method).
- Seven record sections, each with search (text and codes such as `MEM-007`), pagination, and
  modal Add / Edit / Delete.
- Human-readable record codes (`MEM-001`, `ACC-001`, `SAV-001`, `LN-001`, `PAY-001`, `WDR-001`, `STF-001`).
- Django Admin with a `ModelAdmin` per model, restyled to match the app.

## Data model and business rules

```
Member 1─* Account 1─* Saving *─1 Staff
Member 1─* Loan 1─* LoanPayment      Staff 1─* Loan
Member 1─* Withdrawal
```

- An account balance is its opening balance plus its savings.
- A saving must use an account that belongs to the selected member.
- A loan's amount still owed is the loan amount minus its payments; a payment cannot exceed it.
- Money fields are whole UGX, unsigned, and must be at least 1.
- Deleting a member deletes their accounts, savings, loans and withdrawals; the delete dialog warns about this.

## Authentication and access control

- Every dashboard, analytics and record view requires login (`@login_required`).
- Destructive actions change data only on `POST`, which Django's CSRF middleware protects;
  `GET` just shows a confirmation dialog. Logout is `POST`-only.
- `/sign-up/` is open. A new account is a plain user: **not staff and not superuser**, so it can
  use the app but is refused by Django Admin.
- Django Admin (`/admin/`) is for staff accounts only. The public demo account `admin` is a superuser
  (see Known limitations); accounts created through sign-up are not.
- There are no roles or per-record permissions: any logged-in user may add, edit or delete any
  record. Members of the SACCO are data, not users.

Design notes: [`docs/2026-11-14-auth-signup-design.md`](docs/2026-11-14-auth-signup-design.md).

## Automated tests

```
python manage.py test
```

234 tests, using Django's temporary test database (the committed `db.sqlite3` is not touched). They cover
models, forms, views, search, analytics numbers, sign-up and access rules, plus regression suites for:

- `core/test_security.py`: anonymous access to every route, CSRF and HTTP-method rules on
  destructive endpoints, privilege boundaries, financial validation.
- `core/test_settings.py`: production settings (secret key required on Render, debug forced
  off, secure cookies), checked in a fresh interpreter.
- `core/test_demo_database.py`: the committed demo database is populated, synthetic, and
  contains no sessions or personal accounts.

## Local development

Requires Python 3.12+ (developed on 3.13) and Git.

```
git clone https://github.com/Al-Farhan-Seg/sacco-web-app.git
cd sacco-web-app
python -m venv venv
venv\Scripts\activate            # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
python manage.py runserver
```

Open http://127.0.0.1:8000/. No environment variables are needed locally: `DEBUG` is on and a
throwaway development key is used. The committed `db.sqlite3` already holds the tables and demo
data, so `migrate` is not required. Using the app modifies that file; restore it with
`git checkout -- db.sqlite3`.

`python manage.py seed` builds a different, smaller, fully synthetic data set into an **empty**
database (`migrate` first). Do not run `seed --reset` on the committed database.

## Deployment

Hosted on Render's free web service, auto-deployed from `main`.

| Setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate` |
| Start command | `gunicorn core.wsgi:application` |
| Environment | `SECRET_KEY` (required), `PYTHON_VERSION` |

`core/settings.py` detects Render (`RENDER` / `RENDER_EXTERNAL_HOSTNAME`): it forces `DEBUG` off,
adds the host to `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, trusts the proxy's HTTPS header,
sets secure session and CSRF cookies, and refuses to start without `SECRET_KEY` rather than fall
back to the development key.

## Known limitations

- **Shared public database.** The demo runs on SQLite on Render's ephemeral disk. Anyone can
  sign up and edit or delete records, and the database resets to the committed copy on each
  deploy or restart. Treat what you see as a snapshot, not stored work.
- No per-user roles, audit trail, loan approval workflow, interest calculation, password reset
  by e-mail, rate limiting or CAPTCHA on sign-up and login.
- The public demo login is a Django superuser, because the original coursework submission
  required `admin` / `admin123` with Django Admin access. That is acceptable only because the
  database is throwaway and fictional; a real deployment would never publish an admin password.
- Hardening warnings from `manage.py check --deploy` that are accepted on purpose: no HSTS
  header and no `SECURE_SSL_REDIRECT` (Render's edge already redirects HTTP to HTTPS), and the
  console e-mail backend (the app sends no e-mail).
- Roboto loads from Google Fonts; offline the app falls back to a system font.

## Repository guide

| Path | Contents |
|---|---|
| `PRODUCT.md`, `DESIGN.md` | Product intent and the visual design system |
| `SACCO Script.sql` | Original database script from the first design stage (reference only) |
| `docs/` | Design notes and the Render deployment write-up |
