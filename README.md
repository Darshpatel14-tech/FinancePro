# finance-pro

Small business finance management — expense tracking, invoicing, budgeting, and financial goals.

## Stack

- **Backend**: Python / Flask, Flask-Login, SQLAlchemy
- **Database**: SQLite (dev) → PostgreSQL (prod)
- **Frontend**: Jinja2 templates, Chart.js, vanilla JS

---

## Quick start

```bash
# 1. Clone and enter the project
cd finance-pro

# 2. Create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set environment variables (or create a .env file)
export SECRET_KEY="change-me-in-production"
# export DATABASE_URL="postgresql://user:pass@localhost/financepro"  # optional

# 5. Run development server
python app.py
```

Visit http://localhost:5000 — register an account and you're in.

---

## Project structure

```
finance-pro/
├── app.py              # Flask app factory
├── database.db         # SQLite file (auto-created)
├── requirements.txt
├── models/
│   └── db.py           # SQLAlchemy models
├── routes/
│   ├── auth.py         # /login /logout /register
│   └── main.py         # /dashboard + all /api/* endpoints
├── templates/
│   ├── login.html
│   └── dashboard.html
├── static/
│   ├── css/style.css
│   ├── css/dashboard.css
│   └── js/charts.js
├── uploads/            # Receipt files (auto-created, outside static/)
└── tests/
    └── test_app.py
```

---

## Running tests

```bash
pip install pytest
pytest tests/ -v
```

Target: >80% coverage. Run with coverage:

```bash
pip install pytest-cov
pytest tests/ --cov=. --cov-report=term-missing
```

---

## API reference

### Auth
| Method | Path | Description |
|--------|------|-------------|
| GET/POST | `/login` | Login |
| GET/POST | `/register` | Register |
| POST | `/logout` | Sign out |

### Transactions
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/transactions` | List (filter: type, from, to, category_id, page) |
| POST | `/api/transactions` | Create |
| PUT | `/api/transactions/:id` | Update |
| DELETE | `/api/transactions/:id` | Delete |

### Invoices
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/invoices` | List (filter: status) |
| POST | `/api/invoices` | Create with line items |
| PUT | `/api/invoices/:id/status` | Update status |
| DELETE | `/api/invoices/:id` | Delete |

### Budgets
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/budgets` | Get budgets + actual spend (filter: year, month) |
| POST | `/api/budgets` | Set or update budget |

### Goals
| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/goals` | List all goals |
| POST | `/api/goals` | Create goal |
| PUT | `/api/goals/:id` | Update (amount, target, name) |
| DELETE | `/api/goals/:id` | Delete |

---

## Production deployment

```bash
# Gunicorn (single worker, adjust as needed)
gunicorn "app:create_app()" -w 2 -b 0.0.0.0:8000

# Nginx config (proxy to gunicorn)
# server {
#   listen 80;
#   location / { proxy_pass http://127.0.0.1:8000; }
#   location /static/ { alias /path/to/finance-pro/static/; }
# }
```

**Checklist before going live:**
- [ ] Set `SECRET_KEY` to a long random string via env var
- [ ] Switch `DATABASE_URL` to PostgreSQL
- [ ] Enable HTTPS (Let's Encrypt / Certbot)
- [ ] Set up daily database backups
- [ ] Configure error monitoring (Sentry recommended)
