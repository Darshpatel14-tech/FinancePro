"""
finance-pro test suite
Run with:  pytest tests/ -v
"""
import pytest
from datetime import date
from app import create_app
from models.db import db as _db, User, Category, Transaction, Invoice, LineItem, Budget, Goal


# ── Fixtures ──────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def app():
    app = create_app()
    app.config.update({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test-secret",
    })
    with app.app_context():
        _db.create_all()
        yield app
        _db.drop_all()


@pytest.fixture
def db(app):
    with app.app_context():
        yield _db
        _db.session.rollback()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def user(db):
    u = User(name="Test User", email="test@example.com")
    u.set_password("password123")
    db.session.add(u)
    db.session.commit()
    yield u
    db.session.delete(u)
    db.session.commit()


@pytest.fixture
def auth_client(client, user):
    """A test client that is already logged in."""
    client.post("/login", data={"email": "test@example.com", "password": "password123"})
    return client


@pytest.fixture
def category(db, user):
    cat = Category(name="Test Expense", type="expense", user_id=user.id)
    db.session.add(cat)
    db.session.commit()
    yield cat
    db.session.delete(cat)
    db.session.commit()


# ── Auth tests ─────────────────────────────────────────────────────────────

class TestAuth:
    def test_login_page_loads(self, client):
        r = client.get("/login")
        assert r.status_code == 200
        assert b"Sign in" in r.data

    def test_register(self, client, db):
        r = client.post("/register", data={
            "name": "New User",
            "email": "new@example.com",
            "password": "securepass",
            "confirm_password": "securepass",
        }, follow_redirects=True)
        assert r.status_code == 200
        u = User.query.filter_by(email="new@example.com").first()
        assert u is not None
        db.session.delete(u)
        db.session.commit()

    def test_register_duplicate_email(self, client, user):
        r = client.post("/register", data={
            "name": "Another",
            "email": "test@example.com",
            "password": "password123",
            "confirm_password": "password123",
        }, follow_redirects=True)
        assert b"already exists" in r.data

    def test_login_correct(self, client, user):
        r = client.post("/login", data={
            "email": "test@example.com",
            "password": "password123",
        }, follow_redirects=True)
        assert r.status_code == 200

    def test_login_wrong_password(self, client, user):
        r = client.post("/login", data={
            "email": "test@example.com",
            "password": "wrongpassword",
        }, follow_redirects=True)
        assert b"Invalid" in r.data

    def test_dashboard_requires_login(self, client):
        r = client.get("/dashboard")
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]

    def test_logout(self, auth_client):
        r = auth_client.post("/logout", follow_redirects=True)
        assert r.status_code == 200


# ── Transaction tests ──────────────────────────────────────────────────────

class TestTransactions:
    def test_create_expense(self, auth_client, category):
        r = auth_client.post("/api/transactions", json={
            "amount": 500.00,
            "type": "expense",
            "date": date.today().isoformat(),
            "description": "Office supplies",
            "category_id": category.id,
        })
        assert r.status_code == 201
        data = r.get_json()
        assert data["amount"] == 500.0
        assert data["type"] == "expense"

    def test_create_income(self, auth_client):
        r = auth_client.post("/api/transactions", json={
            "amount": 10000.00,
            "type": "income",
            "date": date.today().isoformat(),
            "description": "Client payment",
        })
        assert r.status_code == 201
        assert r.get_json()["type"] == "income"

    def test_invalid_amount(self, auth_client):
        r = auth_client.post("/api/transactions", json={
            "amount": -50,
            "type": "expense",
            "date": date.today().isoformat(),
        })
        assert r.status_code == 400

    def test_list_transactions(self, auth_client, db, user):
        t = Transaction(user_id=user.id, amount=100, type="expense", date=date.today())
        db.session.add(t)
        db.session.commit()
        r = auth_client.get("/api/transactions")
        assert r.status_code == 200
        assert r.get_json()["total"] >= 1

    def test_filter_by_type(self, auth_client):
        r = auth_client.get("/api/transactions?type=income")
        data = r.get_json()
        assert all(t["type"] == "income" for t in data["items"])

    def test_update_transaction(self, auth_client, db, user):
        t = Transaction(user_id=user.id, amount=200, type="expense", date=date.today())
        db.session.add(t)
        db.session.commit()
        r = auth_client.put(f"/api/transactions/{t.id}", json={"amount": 250})
        assert r.status_code == 200
        assert r.get_json()["amount"] == 250.0

    def test_delete_transaction(self, auth_client, db, user):
        t = Transaction(user_id=user.id, amount=50, type="expense", date=date.today())
        db.session.add(t)
        db.session.commit()
        tid = t.id
        r = auth_client.delete(f"/api/transactions/{tid}")
        assert r.status_code == 200
        assert Transaction.query.get(tid) is None

    def test_cannot_access_other_users_transaction(self, auth_client, db):
        other = User(name="Other", email="other@example.com")
        other.set_password("pass12345")
        db.session.add(other)
        db.session.commit()
        t = Transaction(user_id=other.id, amount=999, type="expense", date=date.today())
        db.session.add(t)
        db.session.commit()
        r = auth_client.put(f"/api/transactions/{t.id}", json={"amount": 1})
        assert r.status_code == 404


# ── Invoice tests ──────────────────────────────────────────────────────────

class TestInvoices:
    def test_create_invoice(self, auth_client):
        r = auth_client.post("/api/invoices", json={
            "issue_date": date.today().isoformat(),
            "line_items": [
                {"description": "Consulting", "quantity": 2, "unit_price": 5000},
            ],
        })
        assert r.status_code == 201
        data = r.get_json()
        assert data["total"] == 10000.0
        assert data["status"] == "draft"

    def test_invoice_number_auto(self, auth_client):
        r = auth_client.post("/api/invoices", json={
            "issue_date": date.today().isoformat(),
            "line_items": [{"description": "X", "quantity": 1, "unit_price": 100}],
        })
        assert "INV-" in r.get_json()["invoice_number"]

    def test_update_invoice_status(self, auth_client, db, user):
        inv = Invoice(user_id=user.id, invoice_number="INV-TEST-001",
                      status="draft", issue_date=date.today())
        db.session.add(inv)
        db.session.commit()
        r = auth_client.put(f"/api/invoices/{inv.id}/status", json={"status": "sent"})
        assert r.status_code == 200
        assert r.get_json()["status"] == "sent"

    def test_invalid_status(self, auth_client, db, user):
        inv = Invoice(user_id=user.id, invoice_number="INV-TEST-002",
                      status="draft", issue_date=date.today())
        db.session.add(inv)
        db.session.commit()
        r = auth_client.put(f"/api/invoices/{inv.id}/status", json={"status": "invalid"})
        assert r.status_code == 400


# ── Budget tests ───────────────────────────────────────────────────────────

class TestBudgets:
    def test_set_budget(self, auth_client, category):
        r = auth_client.post("/api/budgets", json={
            "category_id": category.id,
            "limit_amount": 20000,
            "month": date.today().replace(day=1).isoformat(),
        })
        assert r.status_code == 200
        assert float(r.get_json()["limit_amount"]) == 20000.0

    def test_update_existing_budget(self, auth_client, category):
        month = date.today().replace(day=1).isoformat()
        auth_client.post("/api/budgets", json={"category_id": category.id, "limit_amount": 5000, "month": month})
        r = auth_client.post("/api/budgets", json={"category_id": category.id, "limit_amount": 7500, "month": month})
        assert float(r.get_json()["limit_amount"]) == 7500.0

    def test_list_budgets(self, auth_client):
        r = auth_client.get("/api/budgets")
        assert r.status_code == 200
        assert isinstance(r.get_json(), list)


# ── Goal tests ─────────────────────────────────────────────────────────────

class TestGoals:
    def test_create_goal(self, auth_client):
        r = auth_client.post("/api/goals", json={
            "name": "Emergency Fund",
            "target_amount": 500000,
            "current_amount": 50000,
        })
        assert r.status_code == 201
        data = r.get_json()
        assert data["progress_pct"] == 10.0

    def test_update_goal_amount(self, auth_client, db, user):
        g = Goal(user_id=user.id, name="Test Goal", target_amount=100000, current_amount=0)
        db.session.add(g)
        db.session.commit()
        r = auth_client.put(f"/api/goals/{g.id}", json={"current_amount": 25000})
        assert r.status_code == 200
        assert r.get_json()["progress_pct"] == 25.0

    def test_delete_goal(self, auth_client, db, user):
        g = Goal(user_id=user.id, name="Del Goal", target_amount=1000, current_amount=0)
        db.session.add(g)
        db.session.commit()
        gid = g.id
        r = auth_client.delete(f"/api/goals/{gid}")
        assert r.status_code == 200
        assert Goal.query.get(gid) is None


# ── Model unit tests ───────────────────────────────────────────────────────

class TestModels:
    def test_password_hashing(self, db):
        u = User(name="Hash Test", email="hash@example.com")
        u.set_password("mysecretpassword")
        assert u.password_hash != "mysecretpassword"
        assert u.check_password("mysecretpassword")
        assert not u.check_password("wrongpassword")

    def test_invoice_total(self, db, user):
        inv = Invoice(user_id=user.id, invoice_number="INV-MODEL-001",
                      status="draft", issue_date=date.today())
        inv.line_items = [
            LineItem(description="Item A", quantity=3, unit_price=1000),
            LineItem(description="Item B", quantity=1, unit_price=2500),
        ]
        db.session.add(inv)
        db.session.commit()
        assert float(inv.total) == 5500.0

    def test_goal_progress(self, db, user):
        g = Goal(user_id=user.id, name="Progress Test",
                 target_amount=200000, current_amount=50000)
        assert g.progress_pct == 25.0

    def test_goal_progress_caps_at_100(self, db, user):
        g = Goal(user_id=user.id, name="Over Target",
                 target_amount=1000, current_amount=9999)
        assert g.progress_pct == 100
