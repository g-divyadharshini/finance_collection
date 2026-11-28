import sqlite3
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for

app = Flask(__name__)
DB_PATH = "collection_tracker.db"


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            plan_type TEXT NOT NULL,
            total_amount REAL NOT NULL,
            installment_amount REAL NOT NULL,
            collected_amount REAL NOT NULL DEFAULT 0.0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            paid_at TEXT NOT NULL,
            FOREIGN KEY (account_id) REFERENCES accounts (id) ON DELETE CASCADE
        )
        """
    )
    conn.commit()
    conn.close()


init_db()


@app.route("/", methods=["GET"])
def index():
    plan_filter = request.args.get("filter", "ALL").upper()
    search_query = request.args.get("q", "").strip().lower()

    conn = get_db_connection()
    raw_accounts = conn.execute("SELECT * FROM accounts ORDER BY id DESC").fetchall()
    recent_payments = conn.execute(
        """
        SELECT p.id, p.amount, p.paid_at, a.customer_name, a.plan_type
        FROM payments p
        JOIN accounts a ON p.account_id = a.id
        ORDER BY p.id DESC
        LIMIT 10
        """
    ).fetchall()
    conn.close()

    total_given = 0.0
    total_collected = 0.0
    total_pending = 0.0
    active_count = 0
    accounts_list = []

    for row in raw_accounts:
        total_amt = float(row["total_amount"])
        collected_amt = float(row["collected_amount"])
        balance_amt = round(max(total_amt - collected_amt, 0.0), 2)
        status = "Completed" if balance_amt <= 0.0 else "Pending"

        total_given += total_amt
        total_collected += collected_amt
        total_pending += balance_amt
        if status == "Pending":
            active_count += 1

        if plan_filter == "DAILY" and row["plan_type"] != "Daily":
            continue
        if plan_filter == "WEEKLY" and row["plan_type"] != "Weekly":
            continue
        if plan_filter == "PENDING" and status != "Pending":
            continue

        if search_query:
            if (
                search_query not in row["customer_name"].lower()
                and search_query not in row["phone"].lower()
            ):
                continue

        accounts_list.append(
            {
                "id": row["id"],
                "customer_name": row["customer_name"],
                "phone": row["phone"],
                "plan_type": row["plan_type"],
                "total_amount": round(total_amt, 2),
                "installment_amount": round(float(row["installment_amount"]), 2),
                "collected_amount": round(collected_amt, 2),
                "balance_amount": balance_amt,
                "status": status,
                "created_at": row["created_at"],
            }
        )

    return render_template(
        "index.html",
        accounts=accounts_list,
        recent_payments=recent_payments,
        total_given=round(total_given, 2),
        total_collected=round(total_collected, 2),
        total_pending=round(total_pending, 2),
        active_count=active_count,
        current_filter=plan_filter,
        search_query=request.args.get("q", "").strip(),
    )


@app.route("/add-account", methods=["POST"])
def add_account():
    customer_name = request.form.get("customer_name", "").strip()
    phone = request.form.get("phone", "").strip()
    plan_type = request.form.get("plan_type", "Daily").strip()
    total_raw = request.form.get("total_amount", "").strip()
    installment_raw = request.form.get("installment_amount", "").strip()

    if plan_type not in ("Daily", "Weekly"):
        plan_type = "Daily"

    try:
        total_amount = float(total_raw)
        installment_amount = float(installment_raw)
    except ValueError:
        return redirect(url_for("index"))

    if customer_name and phone and total_amount > 0 and installment_amount > 0:
        created_at = datetime.now().strftime("%d-%m-%Y %I:%M %p")
        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO accounts (
                customer_name, phone, plan_type, total_amount, installment_amount, collected_amount, created_at
            )
            VALUES (?, ?, ?, ?, ?, 0.0, ?)
            """,
            (customer_name, phone, plan_type, total_amount, installment_amount, created_at),
        )
        conn.commit()
        conn.close()

    return redirect(url_for("index"))


@app.route("/collect/<int:account_id>", methods=["POST"])
def collect_payment(account_id):
    amount_raw = request.form.get("collect_amount", "").strip()
    try:
        collect_amt = float(amount_raw)
    except ValueError:
        return redirect(url_for("index"))

    if collect_amt > 0:
        conn = get_db_connection()
        acc = conn.execute(
            "SELECT total_amount, collected_amount FROM accounts WHERE id = ?",
            (account_id,),
        ).fetchone()

        if acc:
            remaining = max(float(acc["total_amount"]) - float(acc["collected_amount"]), 0.0)
            actual_paid = min(collect_amt, remaining) if remaining > 0 else 0.0

            if actual_paid > 0:
                new_collected = float(acc["collected_amount"]) + actual_paid
                paid_at = datetime.now().strftime("%d-%m-%Y %I:%M %p")
                conn.execute(
                    "UPDATE accounts SET collected_amount = ? WHERE id = ?",
                    (new_collected, account_id),
                )
                conn.execute(
                    "INSERT INTO payments (account_id, amount, paid_at) VALUES (?, ?, ?)",
                    (account_id, actual_paid, paid_at),
                )
                conn.commit()
        conn.close()

    return redirect(url_for("index"))


@app.route("/delete/<int:account_id>", methods=["POST"])
def delete_account(account_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM payments WHERE account_id = ?", (account_id,))
    conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("index"))


if __name__ == "_main_":
    app.run(debug=True)