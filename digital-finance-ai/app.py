"""
Digital Finance AI — Simple Base Project
=========================================
A conversational personal-finance assistant.

Core idea: users manage transactions/budgets like a normal finance app,
but the primary interface is a CHAT box. A lightweight intent-recognition
engine (`interpret()`) parses natural-language questions like:

    "how much did I spend on food?"
    "what's my balance?"
    "am I over budget?"
    "give me savings advice"
    "add expense 500 for groceries"

...and answers using the underlying transaction data. No external AI API
is required to run this base project — the NLU is rule/keyword based so
it works fully offline. Swap `interpret()` / `generate_reply()` for a call
to the Claude API to upgrade it to true LLM-powered reasoning (see the
`ai_client.py` stub and README for how to plug that in).

Run with:  python app.py
Then open: http://127.0.0.1:5000
"""

from flask import Flask, render_template, request, jsonify
import sqlite3
import re
from datetime import datetime, date
import os

from ai_client import get_ai_reply, AI_ENABLED

DB_PATH = os.path.join(os.path.dirname(__file__), "finance.db")
app = Flask(__name__)

CATEGORY_RULES = {
    "Food": ["restaurant", "cafe", "coffee", "grocery", "groceries", "supermarket",
              "food", "swiggy", "zomato", "starbucks", "mcdonald", "pizza", "dinner", "lunch"],
    "Transport": ["uber", "ola", "taxi", "fuel", "petrol", "diesel", "metro",
                  "bus", "train", "flight", "airline", "cab"],
    "Utilities": ["electricity", "water bill", "internet", "wifi", "gas bill",
                  "phone bill", "recharge"],
    "Entertainment": ["netflix", "spotify", "movie", "cinema", "prime video",
                       "game", "concert"],
    "Shopping": ["amazon", "flipkart", "mall", "clothing", "shoes", "myntra"],
    "Health": ["pharmacy", "hospital", "doctor", "medicine", "clinic", "gym"],
    "Rent": ["rent", "landlord", "lease"],
    "Income": ["salary", "payroll", "refund", "interest", "dividend", "bonus"],
}
DEFAULT_CATEGORY = "Other"


def auto_categorize(description: str) -> str:
    desc = description.lower()
    for category, keywords in CATEGORY_RULES.items():
        if any(kw in desc for kw in keywords):
            return category
    return DEFAULT_CATEGORY


# ----------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            txn_date TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS budgets (
            category TEXT PRIMARY KEY,
            monthly_limit REAL NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,        -- 'user' or 'assistant'
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


# ----------------------------------------------------------------------
# Finance data helpers (used by both the API and the chat engine)
# ----------------------------------------------------------------------
def get_month_summary(month_prefix=None):
    conn = get_db()
    month_prefix = month_prefix or date.today().strftime("%Y-%m")

    income = conn.execute(
        "SELECT SUM(amount) as total FROM transactions WHERE amount > 0 AND txn_date LIKE ?",
        (f"{month_prefix}%",)
    ).fetchone()["total"] or 0

    expenses = conn.execute(
        "SELECT SUM(amount) as total FROM transactions WHERE amount < 0 AND txn_date LIKE ?",
        (f"{month_prefix}%",)
    ).fetchone()["total"] or 0

    by_category = conn.execute(
        "SELECT category, SUM(amount) as total FROM transactions "
        "WHERE amount < 0 AND txn_date LIKE ? GROUP BY category ORDER BY total ASC",
        (f"{month_prefix}%",)
    ).fetchall()

    all_time_balance = conn.execute(
        "SELECT SUM(amount) as total FROM transactions"
    ).fetchone()["total"] or 0

    conn.close()
    return {
        "income": income,
        "expenses": abs(expenses),
        "net": income + expenses,
        "balance": all_time_balance,
        "by_category": [{"category": r["category"], "total": abs(r["total"])} for r in by_category],
    }


def get_budgets():
    conn = get_db()
    rows = conn.execute("SELECT * FROM budgets").fetchall()
    conn.close()
    return {r["category"]: r["monthly_limit"] for r in rows}


def spend_for_category(category, month_prefix=None):
    conn = get_db()
    month_prefix = month_prefix or date.today().strftime("%Y-%m")
    row = conn.execute(
        "SELECT SUM(amount) as total FROM transactions "
        "WHERE amount < 0 AND category = ? COLLATE NOCASE AND txn_date LIKE ?",
        (category, f"{month_prefix}%")
    ).fetchone()
    conn.close()
    return abs(row["total"] or 0)


def insert_transaction(description, amount, category=None, txn_date=None):
    category = category or auto_categorize(description)
    txn_date = txn_date or date.today().isoformat()
    conn = get_db()
    conn.execute(
        "INSERT INTO transactions (description, amount, category, txn_date, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (description, amount, category, txn_date, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()
    return category


# ----------------------------------------------------------------------
# Chat / Intent engine — the "AI" layer
# ----------------------------------------------------------------------
# This is a rule-based NLU: it matches patterns in the user's message to
# an intent, pulls out any entities (amount, category), then computes a
# grounded answer from real data. This keeps the base project fully
# functional offline. See ai_client.py to route replies through Claude
# instead for open-ended, free-form conversation.

ALL_CATEGORIES = list(CATEGORY_RULES.keys()) + [DEFAULT_CATEGORY]


def find_category_in_text(text):
    text_lower = text.lower()
    for cat in ALL_CATEGORIES:
        if cat.lower() in text_lower:
            return cat
    return None


def interpret(message: str):
    """Classify the user's message into an intent + extracted entities."""
    msg = message.lower().strip()

    # add expense/income: "add expense 500 for groceries" / "spent 200 on uber"
    add_match = re.search(
        r"(?:add (?:an? )?(expense|income)|spent|paid|received)\s*(?:of)?\s*"
        r"(\d+(?:\.\d+)?)\s*(?:rs|rupees|inr|\$)?\s*(?:for|on)?\s*(.*)",
        msg
    )
    if add_match:
        kind, amount_str, rest = add_match.groups()
        amount = float(amount_str)
        if kind == "income" or "received" in msg or "got paid" in msg:
            amount = abs(amount)
        else:
            amount = -abs(amount)
        description = rest.strip() or "Chat entry"
        return {"intent": "add_transaction", "amount": amount, "description": description}

    if any(kw in msg for kw in ["balance", "how much do i have", "net worth"]):
        return {"intent": "balance"}

    if any(kw in msg for kw in ["over budget", "under budget", "on track", "budget status"]):
        return {"intent": "budget_status"}

    if "budget" in msg and any(kw in msg for kw in ["set", "update", "change"]):
        cat = find_category_in_text(msg)
        amt_match = re.search(r"(\d+(?:\.\d+)?)", msg)
        if cat and amt_match:
            return {"intent": "set_budget", "category": cat, "amount": float(amt_match.group(1))}

    if any(kw in msg for kw in ["spend", "spent", "spending", "expense"]) and "how much" in msg:
        cat = find_category_in_text(msg)
        return {"intent": "spend_by_category", "category": cat}

    if any(kw in msg for kw in ["saving", "advice", "tips", "help me save", "reduce spend"]):
        return {"intent": "savings_advice"}

    if any(kw in msg for kw in ["summary", "overview", "how am i doing", "this month"]):
        return {"intent": "summary"}

    if any(kw in msg for kw in ["hello", "hi", "hey"]):
        return {"intent": "greeting"}

    return {"intent": "unknown"}


def generate_reply(message: str) -> str:
    """Turn a user message into a natural-language, data-grounded reply."""
    parsed = interpret(message)
    intent = parsed["intent"]

    if intent == "greeting":
        return ("Hi! I'm your Digital Finance AI. Ask me things like "
                "\"what's my balance?\", \"how much did I spend on food?\", "
                "or say \"spent 500 on groceries\" to log a transaction.")

    if intent == "add_transaction":
        category = insert_transaction(parsed["description"], parsed["amount"])
        kind = "income" if parsed["amount"] > 0 else "expense"
        return (f"Logged {kind} of {abs(parsed['amount']):.2f} for "
                f"\"{parsed['description']}\" under category '{category}'.")

    if intent == "balance":
        summary = get_month_summary()
        return f"Your current balance across all recorded transactions is {summary['balance']:.2f}."

    if intent == "spend_by_category":
        cat = parsed.get("category")
        if cat:
            amount = spend_for_category(cat)
            return f"You've spent {amount:.2f} on {cat} this month."
        summary = get_month_summary()
        if not summary["by_category"]:
            return "You haven't logged any expenses this month yet."
        lines = [f"- {c['category']}: {c['total']:.2f}" for c in summary["by_category"]]
        return "Here's your spending by category this month:\n" + "\n".join(lines)

    if intent == "budget_status":
        budgets = get_budgets()
        if not budgets:
            return "You haven't set any budgets yet. Try: \"set food budget to 6000\"."
        messages = []
        for cat, limit in budgets.items():
            spent = spend_for_category(cat)
            status = "OVER budget" if spent > limit else "within budget"
            messages.append(f"- {cat}: {spent:.2f}/{limit:.2f} ({status})")
        return "Budget status this month:\n" + "\n".join(messages)

    if intent == "set_budget":
        conn = get_db()
        conn.execute(
            "INSERT INTO budgets (category, monthly_limit) VALUES (?, ?) "
            "ON CONFLICT(category) DO UPDATE SET monthly_limit = excluded.monthly_limit",
            (parsed["category"], parsed["amount"])
        )
        conn.commit()
        conn.close()
        return f"Budget for {parsed['category']} set to {parsed['amount']:.2f}/month."

    if intent == "savings_advice":
        summary = get_month_summary()
        if summary["income"] == 0:
            return ("Log some income transactions so I can calculate your savings "
                    "rate and give tailored advice.")
        savings_rate = (summary["income"] - summary["expenses"]) / summary["income"]
        top_category = summary["by_category"][0]["category"] if summary["by_category"] else None
        advice = [f"Your savings rate this month is {savings_rate*100:.0f}%."]
        if savings_rate < 0.2:
            advice.append("That's below the commonly recommended 20% — "
                           "consider trimming discretionary spend.")
        else:
            advice.append("That's a healthy savings rate — keep it up!")
        if top_category:
            advice.append(f"Your biggest spend category is {top_category}; "
                           f"that's usually the best place to look for savings.")
        return " ".join(advice)

    if intent == "summary":
        s = get_month_summary()
        lines = [
            f"This month: income {s['income']:.2f}, expenses {s['expenses']:.2f}, "
            f"net {s['net']:.2f}.",
        ]
        if s["by_category"]:
            top = s["by_category"][0]
            lines.append(f"Top spend category: {top['category']} ({top['total']:.2f}).")
        return " ".join(lines)

    # Unknown intent — optionally hand off to a real LLM if configured
    if AI_ENABLED:
        return get_ai_reply(message, context=get_month_summary())

    return ("I didn't quite catch that. Try things like: \"what's my balance?\", "
            "\"how much did I spend on transport?\", \"set rent budget to 15000\", "
            "or \"spent 300 on coffee\".")


# ----------------------------------------------------------------------
# Routes
# ----------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json()
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "message is required"}), 400

    conn = get_db()
    conn.execute(
        "INSERT INTO chat_history (role, content, created_at) VALUES (?, ?, ?)",
        ("user", message, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

    reply = generate_reply(message)

    conn = get_db()
    conn.execute(
        "INSERT INTO chat_history (role, content, created_at) VALUES (?, ?, ?)",
        ("assistant", reply, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()

    return jsonify({"reply": reply})


@app.route("/api/chat/history", methods=["GET"])
def chat_history():
    conn = get_db()
    rows = conn.execute(
        "SELECT role, content, created_at FROM chat_history ORDER BY id ASC"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/transactions", methods=["GET"])
def list_transactions():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM transactions ORDER BY txn_date DESC, id DESC"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/transactions", methods=["POST"])
def add_transaction_api():
    data = request.get_json()
    description = data.get("description", "").strip()
    amount = float(data.get("amount", 0))
    txn_date = data.get("date")
    category = data.get("category")

    if not description or amount == 0:
        return jsonify({"error": "description and non-zero amount are required"}), 400

    category = insert_transaction(description, amount, category, txn_date)
    return jsonify({"status": "ok", "category": category}), 201


@app.route("/api/transactions/<int:txn_id>", methods=["DELETE"])
def delete_transaction(txn_id):
    conn = get_db()
    conn.execute("DELETE FROM transactions WHERE id = ?", (txn_id,))
    conn.commit()
    conn.close()
    return jsonify({"status": "deleted"})


@app.route("/api/budgets", methods=["GET"])
def list_budgets():
    conn = get_db()
    rows = conn.execute("SELECT * FROM budgets").fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/budgets", methods=["POST"])
def set_budget_api():
    data = request.get_json()
    category = data.get("category", "").strip()
    limit = float(data.get("monthly_limit", 0))
    if not category or limit <= 0:
        return jsonify({"error": "category and positive monthly_limit are required"}), 400

    conn = get_db()
    conn.execute(
        "INSERT INTO budgets (category, monthly_limit) VALUES (?, ?) "
        "ON CONFLICT(category) DO UPDATE SET monthly_limit = excluded.monthly_limit",
        (category, limit)
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "ok"})


@app.route("/api/summary", methods=["GET"])
def summary_api():
    return jsonify(get_month_summary())


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
