import sqlite3
import os
from contextlib import contextmanager
from robokassa import verify_result, checkout_url

@contextmanager
def database():
    db = sqlite3.connect(os.environ["PAYMENT_DB_PATH"], timeout=15)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()

def initialize():
    with database() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY, title TEXT NOT NULL,
            kopecks INTEGER NOT NULL CHECK(kopecks > 0),
            enabled INTEGER NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id INTEGER NOT NULL, title TEXT NOT NULL,
            kopecks INTEGER NOT NULL, mode TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            paid_at TEXT)""")

def create_order(service_id):
    mode = os.environ.get("ROBOKASSA_MODE", "disabled")
    if mode not in ("test", "live"):
        raise RuntimeError("Payments disabled")
    with database() as db:
        service = db.execute("SELECT * FROM services WHERE id=? AND enabled=1",
                             (service_id,)).fetchone()
        if service is None:
            raise ValueError("Service unavailable")
        cur = db.execute("INSERT INTO orders(service_id,title,kopecks,mode) VALUES(?,?,?,?)",
                         (service_id, service["title"], service["kopecks"], mode))
        invoice = cur.lastrowid
        url = checkout_url(invoice, service["kopecks"], service["title"])
    return invoice, url

def confirm_payment(params):
    raw = params.get("InvId", "")
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdigit() or len(raw)>18:
        raise ValueError("Invalid invoice")
    invoice = int(raw)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        order = db.execute("SELECT * FROM orders WHERE id=?", (invoice,)).fetchone()
        if order is None or order["mode"] != os.environ.get("ROBOKASSA_MODE"):
            raise ValueError("Unknown invoice")
        if not verify_result(params, invoice, order["kopecks"]):
            raise ValueError("Invalid payment")
        if order["status"] not in ("pending", "paid"):
            raise ValueError("Invalid order status")
        db.execute("UPDATE orders SET status='paid',paid_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending'", (invoice,))
    return "OK"+str(invoice)
