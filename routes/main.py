import os
from datetime import date, datetime
from calendar import monthrange

from flask import (
    Blueprint, render_template, request, jsonify,
    current_app, abort, send_from_directory
)
from flask_login import login_required, current_user
from sqlalchemy import func, extract
from werkzeug.utils import secure_filename

from models.db import (
    db, Transaction, Category, Invoice, LineItem,
    Client, Budget, Goal
)

main_bp = Blueprint("main", __name__)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "pdf"}


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _month_start(year: int, month: int) -> date:
    return date(year, month, 1)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@main_bp.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", user=current_user)


@main_bp.route("/api/summary")
@login_required
def api_summary():
    today = date.today()
    year, month = today.year, today.month

    # Income this month
    income = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == current_user.id,
        Transaction.type == "income",
        extract("year", Transaction.date) == year,
        extract("month", Transaction.date) == month,
    ).scalar() or 0

    # Expenses this month
    expenses = db.session.query(func.sum(Transaction.amount)).filter(
        Transaction.user_id == current_user.id,
        Transaction.type == "expense",
        extract("year", Transaction.date) == year,
        extract("month", Transaction.date) == month,
    ).scalar() or 0

    # Outstanding invoices
    outstanding = db.session.query(func.sum(Invoice.id)).filter(
        Invoice.user_id == current_user.id,
        Invoice.status.in_(["sent", "overdue"]),
    ).count()

    # Goals summary
    goals = Goal.query.filter_by(user_id=current_user.id).all()
    goals_data = [g.to_dict() for g in goals]

    return jsonify({
        "income": float(income),
        "expenses": float(expenses),
        "net": float(income) - float(expenses),
        "outstanding_invoices": outstanding,
        "goals": goals_data,
        "month": today.strftime("%B %Y"),
    })


@main_bp.route("/api/chart/cashflow")
@login_required
def api_cashflow():
    """Return last 6 months of income vs expense totals for Chart.js."""
    today = date.today()
    results = []
    for i in range(5, -1, -1):
        # Go back i months
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        label = date(y, m, 1).strftime("%b")

        inc = db.session.query(func.sum(Transaction.amount)).filter(
            Transaction.user_id == current_user.id,
            Transaction.type == "income",
            extract("year", Transaction.date) == y,
            extract("month", Transaction.date) == m,
        ).scalar() or 0

        exp = db.session.query(func.sum(Transaction.amount)).filter(
            Transaction.user_id == current_user.id,
            Transaction.type == "expense",
            extract("year", Transaction.date) == y,
            extract("month", Transaction.date) == m,
        ).scalar() or 0

        results.append({"month": label, "income": float(inc), "expenses": float(exp)})

    return jsonify(results)


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------

@main_bp.route("/api/transactions", methods=["GET"])
@login_required
def list_transactions():
    q = Transaction.query.filter_by(user_id=current_user.id)

    ttype = request.args.get("type")
    if ttype in ("income", "expense"):
        q = q.filter(Transaction.type == ttype)

    cat_id = request.args.get("category_id", type=int)
    if cat_id:
        q = q.filter(Transaction.category_id == cat_id)

    date_from = request.args.get("from")
    date_to = request.args.get("to")
    if date_from:
        q = q.filter(Transaction.date >= date_from)
    if date_to:
        q = q.filter(Transaction.date <= date_to)

    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 25, type=int)
    pagination = q.order_by(Transaction.date.desc()).paginate(page=page, per_page=per_page)

    return jsonify({
        "items": [t.to_dict() for t in pagination.items],
        "total": pagination.total,
        "pages": pagination.pages,
        "page": page,
    })


@main_bp.route("/api/transactions", methods=["POST"])
@login_required
def create_transaction():
    data = request.form if request.content_type.startswith("multipart") else request.json

    amount = float(data.get("amount", 0))
    ttype = data.get("type")
    desc = data.get("description", "")
    txn_date = data.get("date") or date.today().isoformat()
    cat_id = data.get("category_id")

    if amount <= 0 or ttype not in ("income", "expense"):
        return jsonify({"error": "Invalid amount or type."}), 400

    txn = Transaction(
        user_id=current_user.id,
        amount=amount,
        type=ttype,
        description=desc,
        date=date.fromisoformat(txn_date),
        category_id=int(cat_id) if cat_id else None,
    )

    # Handle optional receipt upload
    if "receipt" in request.files:
        file = request.files["receipt"]
        if file and _allowed_file(file.filename):
            filename = secure_filename(f"{current_user.id}_{datetime.utcnow().timestamp()}_{file.filename}")
            file.save(os.path.join(current_app.config["UPLOAD_FOLDER"], filename))
            txn.receipt_path = filename

    db.session.add(txn)
    db.session.commit()
    return jsonify(txn.to_dict()), 201


@main_bp.route("/api/transactions/<int:txn_id>", methods=["PUT"])
@login_required
def update_transaction(txn_id):
    txn = Transaction.query.filter_by(id=txn_id, user_id=current_user.id).first_or_404()
    data = request.json

    if "amount" in data:
        txn.amount = float(data["amount"])
    if "type" in data and data["type"] in ("income", "expense"):
        txn.type = data["type"]
    if "description" in data:
        txn.description = data["description"]
    if "date" in data:
        txn.date = date.fromisoformat(data["date"])
    if "category_id" in data:
        txn.category_id = data["category_id"]

    db.session.commit()
    return jsonify(txn.to_dict())


@main_bp.route("/api/transactions/<int:txn_id>", methods=["DELETE"])
@login_required
def delete_transaction(txn_id):
    txn = Transaction.query.filter_by(id=txn_id, user_id=current_user.id).first_or_404()
    db.session.delete(txn)
    db.session.commit()
    return jsonify({"deleted": txn_id})


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

@main_bp.route("/api/categories", methods=["GET"])
@login_required
def list_categories():
    # Return global defaults + user-specific categories
    cats = Category.query.filter(
        (Category.user_id == None) | (Category.user_id == current_user.id)
    ).all()
    return jsonify([c.to_dict() for c in cats])


@main_bp.route("/api/categories", methods=["POST"])
@login_required
def create_category():
    data = request.json
    name = data.get("name", "").strip()
    ctype = data.get("type")
    if not name or ctype not in ("income", "expense"):
        return jsonify({"error": "Name and type are required."}), 400
    cat = Category(name=name, type=ctype, user_id=current_user.id)
    db.session.add(cat)
    db.session.commit()
    return jsonify(cat.to_dict()), 201


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------

@main_bp.route("/api/invoices", methods=["GET"])
@login_required
def list_invoices():
    q = Invoice.query.filter_by(user_id=current_user.id)
    status = request.args.get("status")
    if status:
        q = q.filter(Invoice.status == status)
    invoices = q.order_by(Invoice.issue_date.desc()).all()
    return jsonify([i.to_dict() for i in invoices])


@main_bp.route("/api/invoices", methods=["POST"])
@login_required
def create_invoice():
    data = request.json

    # Auto-generate invoice number
    count = Invoice.query.filter_by(user_id=current_user.id).count()
    inv_number = data.get("invoice_number") or f"INV-{current_user.id:04d}-{count + 1:04d}"

    inv = Invoice(
        user_id=current_user.id,
        invoice_number=inv_number,
        status=data.get("status", "draft"),
        issue_date=date.fromisoformat(data["issue_date"]) if "issue_date" in data else date.today(),
        due_date=date.fromisoformat(data["due_date"]) if data.get("due_date") else None,
        notes=data.get("notes"),
        client_id=data.get("client_id"),
    )

    for li_data in data.get("line_items", []):
        li = LineItem(
            description=li_data["description"],
            quantity=float(li_data.get("quantity", 1)),
            unit_price=float(li_data["unit_price"]),
        )
        inv.line_items.append(li)

    db.session.add(inv)
    db.session.commit()
    return jsonify(inv.to_dict()), 201


@main_bp.route("/api/invoices/<int:inv_id>/status", methods=["PUT"])
@login_required
def update_invoice_status(inv_id):
    inv = Invoice.query.filter_by(id=inv_id, user_id=current_user.id).first_or_404()
    data = request.json
    status = data.get("status")
    if status not in ("draft", "sent", "paid", "overdue"):
        return jsonify({"error": "Invalid status."}), 400
    inv.status = status
    db.session.commit()
    return jsonify(inv.to_dict())


@main_bp.route("/api/invoices/<int:inv_id>", methods=["DELETE"])
@login_required
def delete_invoice(inv_id):
    inv = Invoice.query.filter_by(id=inv_id, user_id=current_user.id).first_or_404()
    db.session.delete(inv)
    db.session.commit()
    return jsonify({"deleted": inv_id})


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

@main_bp.route("/api/clients", methods=["GET"])
@login_required
def list_clients():
    clients = Client.query.filter_by(user_id=current_user.id).all()
    return jsonify([c.to_dict() for c in clients])


@main_bp.route("/api/clients", methods=["POST"])
@login_required
def create_client():
    data = request.json
    client = Client(
        user_id=current_user.id,
        name=data.get("name", "").strip(),
        email=data.get("email"),
        address=data.get("address"),
    )
    db.session.add(client)
    db.session.commit()
    return jsonify(client.to_dict()), 201


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------

@main_bp.route("/api/budgets", methods=["GET"])
@login_required
def list_budgets():
    today = date.today()
    year = request.args.get("year", today.year, type=int)
    month = request.args.get("month", today.month, type=int)
    month_start = _month_start(year, month)

    budgets = Budget.query.filter_by(user_id=current_user.id, month=month_start).all()

    results = []
    for b in budgets:
        # Actual spend in that month for this category
        actual = db.session.query(func.sum(Transaction.amount)).filter(
            Transaction.user_id == current_user.id,
            Transaction.category_id == b.category_id,
            Transaction.type == "expense",
            extract("year", Transaction.date) == year,
            extract("month", Transaction.date) == month,
        ).scalar() or 0

        d = b.to_dict()
        d["actual"] = float(actual)
        d["remaining"] = max(0, float(b.limit_amount) - float(actual))
        results.append(d)

    return jsonify(results)


@main_bp.route("/api/budgets", methods=["POST"])
@login_required
def set_budget():
    data = request.json
    cat_id = int(data["category_id"])
    limit = float(data["limit_amount"])
    month_str = data.get("month") or date.today().replace(day=1).isoformat()
    month_date = date.fromisoformat(month_str).replace(day=1)

    existing = Budget.query.filter_by(
        user_id=current_user.id, category_id=cat_id, month=month_date
    ).first()

    if existing:
        existing.limit_amount = limit
    else:
        existing = Budget(
            user_id=current_user.id,
            category_id=cat_id,
            month=month_date,
            limit_amount=limit,
        )
        db.session.add(existing)

    db.session.commit()
    return jsonify(existing.to_dict()), 200


# ---------------------------------------------------------------------------
# Goals
# ---------------------------------------------------------------------------

@main_bp.route("/api/goals", methods=["GET"])
@login_required
def list_goals():
    goals = Goal.query.filter_by(user_id=current_user.id).all()
    return jsonify([g.to_dict() for g in goals])


@main_bp.route("/api/goals", methods=["POST"])
@login_required
def create_goal():
    data = request.json
    goal = Goal(
        user_id=current_user.id,
        name=data["name"],
        target_amount=float(data["target_amount"]),
        current_amount=float(data.get("current_amount", 0)),
        target_date=date.fromisoformat(data["target_date"]) if data.get("target_date") else None,
    )
    db.session.add(goal)
    db.session.commit()
    return jsonify(goal.to_dict()), 201


@main_bp.route("/api/goals/<int:goal_id>", methods=["PUT"])
@login_required
def update_goal(goal_id):
    goal = Goal.query.filter_by(id=goal_id, user_id=current_user.id).first_or_404()
    data = request.json
    if "current_amount" in data:
        goal.current_amount = float(data["current_amount"])
    if "target_amount" in data:
        goal.target_amount = float(data["target_amount"])
    if "name" in data:
        goal.name = data["name"]
    if "target_date" in data:
        goal.target_date = date.fromisoformat(data["target_date"]) if data["target_date"] else None
    db.session.commit()
    return jsonify(goal.to_dict())


@main_bp.route("/api/goals/<int:goal_id>", methods=["DELETE"])
@login_required
def delete_goal(goal_id):
    goal = Goal.query.filter_by(id=goal_id, user_id=current_user.id).first_or_404()
    db.session.delete(goal)
    db.session.commit()
    return jsonify({"deleted": goal_id})


# ---------------------------------------------------------------------------
# Receipt file serving (protected)
# ---------------------------------------------------------------------------

@main_bp.route("/uploads/<filename>")
@login_required
def serve_upload(filename):
    # Only serve files belonging to the current user (filename prefixed with user_id)
    if not filename.startswith(f"{current_user.id}_"):
        abort(403)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filename)
