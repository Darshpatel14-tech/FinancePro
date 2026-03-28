import os
from flask import Flask
from flask_login import LoginManager
from models.db import db, User


def create_app():
    app = Flask(__name__)

    # --- Config ---
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-in-prod")
    app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
        "DATABASE_URL", "sqlite:///database.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "uploads")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB max upload

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # --- Extensions ---
    db.init_app(app)

    login_manager = LoginManager()
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # --- Blueprints ---
    from routes.auth import auth_bp
    from routes.main import main_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)

    # --- DB init ---
    with app.app_context():
        db.create_all()
        _seed_default_categories(app)

    return app


def _seed_default_categories(app):
    """Insert built-in categories on first run (no user_id = global defaults)."""
    from models.db import Category

    defaults = [
        ("Payroll", "expense"),
        ("Rent & Utilities", "expense"),
        ("Software & Subscriptions", "expense"),
        ("Marketing", "expense"),
        ("Travel & Meals", "expense"),
        ("Office Supplies", "expense"),
        ("Other Expense", "expense"),
        ("Sales Revenue", "income"),
        ("Consulting Fees", "income"),
        ("Interest Income", "income"),
        ("Other Income", "income"),
    ]
    for name, ctype in defaults:
        if not Category.query.filter_by(name=name, user_id=None).first():
            db.session.add(Category(name=name, type=ctype, user_id=None))
    db.session.commit()


if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)
