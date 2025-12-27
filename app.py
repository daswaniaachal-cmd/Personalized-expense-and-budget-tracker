# app.py
# Main backend. Serves API and the static frontend folder.
# Includes edit (PUT) for expenses.

import os
from flask import Flask, request, jsonify, send_from_directory, g
from flask_cors import CORS
from passlib.hash import bcrypt
from datetime import datetime
from .database import engine, SessionLocal, Base
from .models import User, Expense, Budget
from .auth import create_token, token_required

# Create database tables (simple approach for student project)
Base.metadata.create_all(bind=engine)

# Serve frontend files from ../frontend
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "..", "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="/")
CORS(app)

# Serve the frontend index
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")

# ----- Authentication -----
@app.route("/auth/register", methods=["POST"])
def register():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password")
    name = data.get("name")
    if not email or not password:
        return jsonify({"error": "email and password required"}), 400

    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == email).first():
            return jsonify({"error": "User already exists"}), 400
        hashed = bcrypt.hash(password)
        user = User(email=email, password=hashed, name=name)
        db.add(user)
        db.commit()
        db.refresh(user)
        token = create_token(user.id)
        return jsonify({"token": token, "user": {"id": user.id, "email": user.email, "name": user.name}})
    finally:
        db.close()

@app.route("/auth/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password")
    if not email or not password:
        return jsonify({"error": "email and password required"}), 400
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user or not bcrypt.verify(password, user.password):
            return jsonify({"error": "Invalid credentials"}), 401
        token = create_token(user.id)
        return jsonify({"token": token, "user": {"id": user.id, "email": user.email, "name": user.name}})
    finally:
        db.close()

# ----- Expenses endpoints -----
@app.route("/api/expenses", methods=["GET"])
@token_required
def list_expenses():
    user_id = g.user_id
    month = request.args.get("month", type=int)
    year = request.args.get("year", type=int)
    db = SessionLocal()
    try:
        q = db.query(Expense).filter(Expense.user_id == user_id)
        if month and year:
            start = datetime(year, month, 1)
            if month == 12:
                end = datetime(year + 1, 1, 1)
            else:
                end = datetime(year, month + 1, 1)
            q = q.filter(Expense.date >= start, Expense.date < end)
        items = q.order_by(Expense.date.desc()).all()
        result = [{
            "id": e.id,
            "amount": e.amount,
            "category": e.category,
            "note": e.note,
            "date": e.date.isoformat()
        } for e in items]
        return jsonify(result)
    finally:
        db.close()

@app.route("/api/expenses", methods=["POST"])
@token_required
def create_expense():
    user_id = g.user_id
    data = request.get_json() or {}
    amount = data.get("amount")
    category = data.get("category")
    note = data.get("note")
    date_str = data.get("date")
    if amount is None or not category:
        return jsonify({"error": "amount and category required"}), 400
    try:
        date = datetime.fromisoformat(date_str) if date_str else datetime.utcnow()
    except Exception:
        date = datetime.utcnow()
    db = SessionLocal()
    try:
        e = Expense(user_id=user_id, amount=float(amount), category=category, note=note, date=date)
        db.add(e)
        db.commit()
        db.refresh(e)
        return jsonify({"id": e.id, "amount": e.amount, "category": e.category, "note": e.note, "date": e.date.isoformat()})
    finally:
        db.close()

@app.route("/api/expenses/<int:expense_id>", methods=["PUT"])
@token_required
def update_expense(expense_id):
    user_id = g.user_id
    data = request.get_json() or {}
    db = SessionLocal()
    try:
        e = db.query(Expense).filter(Expense.id == expense_id, Expense.user_id == user_id).first()
        if not e:
            return jsonify({"error": "Not found"}), 404
        if "amount" in data:
            try:
                e.amount = float(data["amount"])
            except Exception:
                pass
        if "category" in data:
            e.category = data["category"]
        if "note" in data:
            e.note = data["note"]
        if "date" in data:
            try:
                e.date = datetime.fromisoformat(data["date"])
            except Exception:
                pass
        db.commit()
        return jsonify({"success": True})
    finally:
        db.close()

@app.route("/api/expenses/<int:expense_id>", methods=["DELETE"])
@token_required
def delete_expense(expense_id):
    user_id = g.user_id
    db = SessionLocal()
    try:
        e = db.query(Expense).filter(Expense.id == expense_id, Expense.user_id == user_id).first()
        if not e:
            return jsonify({"error": "Not found"}), 404
        db.delete(e)
        db.commit()
        return jsonify({"success": True})
    finally:
        db.close()

# ----- Budget endpoints -----
@app.route("/api/budget", methods=["GET"])
@token_required
def get_budget():
    user_id = g.user_id
    month = request.args.get("month", type=int)
    year = request.args.get("year", type=int)
    if not month or not year:
        return jsonify({"error": "month and year required"}), 400
    db = SessionLocal()
    try:
        b = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == month, Budget.year == year).first()
        if not b:
            return jsonify(None)
        return jsonify({"id": b.id, "month": b.month, "year": b.year, "amount": b.amount})
    finally:
        db.close()

@app.route("/api/budget", methods=["POST"])
@token_required
def set_budget():
    user_id = g.user_id
    data = request.get_json() or {}
    month = data.get("month")
    year = data.get("year")
    amount = data.get("amount")
    if not month or not year or amount is None:
        return jsonify({"error": "month, year, amount required"}), 400
    db = SessionLocal()
    try:
        b = db.query(Budget).filter(Budget.user_id == user_id, Budget.month == month, Budget.year == year).first()
        if b:
            b.amount = float(amount)
        else:
            b = Budget(user_id=user_id, month=month, year=year, amount=float(amount))
            db.add(b)
        db.commit()
        db.refresh(b)
        return jsonify({"id": b.id, "month": b.month, "year": b.year, "amount": b.amount})
    finally:
        db.close()

if __name__ == "__main__":
    # Start server: opens at http://localhost:5000 and serves frontend files too.
    app.run(host="0.0.0.0", port=5000, debug=True)