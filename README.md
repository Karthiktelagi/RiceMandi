# RiceMandi

**Live rice and paddy rates at the APMC yard.** A B2B marketplace for rice merchants and buyers with live rates, first-come-first-serve queue booking, in-app negotiation, and packet pricing.

Built with **Django 5.2 · Bootstrap 5 · HTMX · Chart.js**

---

## Features

- **Rate Board** — Live min/max/avg prices per variety from APMC yards across Karnataka
- **Variety Management** — CRUD for rice varieties (admin + approved merchants)
- **Lot Posting** — Merchants post lots with price, quantity, moisture, broken %, and photos
- **Packet Pricing** — Auto-calculated packet rates (1 packet = 26 kg)
- **First-Come-First-Serve Queue** — Buyers join a numbered booking queue per lot
- **Price Negotiation** — Buyers and merchants exchange counter-offers in-app
- **Price Alerts** — Users set target prices; notified when the market hits the target
- **Watchlist** — Track favourite varieties
- **Trader Ratings** — 1–5 star ratings after completed bookings
- **30-Day Trend Charts** — Interactive Chart.js price history per variety
- **Chat** — Direct buyer-merchant messaging tied to lots
- **Notifications** — Price drops, new lots, enquiries, messages, approvals
- **Kannada + English** — Full i18n language toggle, persisted per user
- **Google Sign-In** — OAuth2 via django-allauth
- **REST API** — DRF endpoints at `/api/v1/`

---

## Project Structure

The repository is split into two independent folders:

```
RiceMandi/
├── backend/        ← Django application (Python only)
└── frontend/       ← UI layer (templates, static assets, translations)
```

### `backend/`

```
backend/
├── config/
│   ├── settings.py     # All Django settings; FRONTEND_DIR points to ../frontend
│   ├── urls.py         # Root URL config
│   ├── wsgi.py
│   └── asgi.py
├── apps/
│   ├── core/           # Home rate board, language toggle, context processors
│   ├── accounts/       # Custom User model, signup, Google OAuth, merchant approval
│   ├── market/         # Varieties, Lots, Bookings, Negotiations, Ratings, Alerts
│   ├── chat/           # Buyer-merchant Conversation + Message models
│   └── notifications/  # In-app Notification model and bell views
├── manage.py
├── requirements.txt
├── Procfile
└── db.sqlite3          # Dev SQLite (Postgres in production)
```

### `frontend/`

```
frontend/
├── templates/
│   ├── base.html                   # Master layout (Bootstrap, HTMX, site.css)
│   ├── partials/                   # nav.html, footer.html, language_toggle.html
│   ├── core/                       # home.html, terms.html, privacy.html
│   ├── registration/               # login.html, logout.html, signup.html
│   ├── account/                    # allauth email + password reset templates
│   ├── accounts/                   # dashboard_admin/merchant/buyer, profile
│   ├── market/                     # variety_*, lot_*, bookings, negotiations, ratings
│   ├── chat/                       # conversation_list, conversation_detail
│   └── notifications/              # notification_list
├── static/
│   ├── css/site.css                # Custom theme on top of Bootstrap
│   ├── js/site.js                  # HTMX polling orchestration
│   └── img/                        # SVG logos and rice variety icons
└── locale/
    └── kn/LC_MESSAGES/             # Kannada .po/.mo translation files
```

> **How they connect:** `backend/config/settings.py` defines `FRONTEND_DIR = BASE_DIR.parent / "frontend"` and uses it for `TEMPLATES["DIRS"]`, `STATICFILES_DIRS`, and `LOCALE_PATHS`. Django resolves everything at startup — no build step required.

---

## Quick Start

### Prerequisites

- Python 3.11+
- pip

### Setup

```bash
# 1. Clone the repo
git clone https://github.com/Karthiktelagi/RiceMandi.git
cd RiceMandi/backend

# 2. Create and activate virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS / Linux

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment (copy and edit)
cp .env.example .env

# 5. Run migrations
python manage.py migrate

# 6. (Optional) Seed rice variety data
python manage.py seed_varieties

# 7. Create a superuser
python manage.py createsuperuser

# 8. Start the dev server
python manage.py runserver
```

Open **http://127.0.0.1:8000**

### Environment Variables (`.env`)

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | Prod only | Random 50+ char secret |
| `DEBUG` | No | `True` (dev default) |
| `DATABASE_URL` | Prod only | Postgres connection string |
| `ALLOWED_HOSTS` | Prod only | Comma-separated hostnames |
| `GOOGLE_CLIENT_ID` | Optional | Google OAuth2 client ID |
| `GOOGLE_CLIENT_SECRET` | Optional | Google OAuth2 secret |

---

## REST API

Base URL: `/api/v1/`

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/v1/` | None | API health / version |
| `GET` | `/api/v1/varieties/` | None | List all active varieties |
| `GET` | `/api/v1/lots/` | None | List all active, available lots |

Authentication: `Authorization: Token <token>` or session cookie.

---

## Management Commands

```bash
# Run from backend/
cd RiceMandi/backend

# Check active price alerts and fire notifications
python manage.py check_price_alerts

# Seed initial rice variety data
python manage.py seed_varieties
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Web framework** | Django 5.2 |
| **REST API** | Django REST Framework 3.18 |
| **Auth** | Django sessions + django-allauth (Google OAuth2) |
| **Database** | SQLite (dev) · PostgreSQL via psycopg3 (prod) |
| **Templates** | Django Templates (server-side rendered) |
| **CSS** | Bootstrap 5.3 + custom `site.css` |
| **Icons** | Bootstrap Icons 1.11 |
| **Interactivity** | HTMX 1.9 (polling, partial swaps) |
| **Charts** | Chart.js 4.4 (30-day price trend) |
| **i18n** | Django i18n — Kannada (`kn`) + English (`en`) |
| **Static files** | WhiteNoise (compressed, hashed in prod) |
| **Production server** | Gunicorn / Uvicorn |
| **Deployment** | Render (render.yaml) |

---

## License

Proprietary — All rights reserved.
