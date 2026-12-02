import os
from flask import Flask, request, jsonify, redirect
from orders import initialize, database, create_order, confirm_payment

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8192
if os.environ.get('ROBOKASSA_MODE') == 'live':
    if os.environ.get('PAYMENT_STORAGE_VERIFIED') != 'yes' or not os.environ.get('PAYMENT_DB_PATH','').startswith('/var/data/'):
        raise RuntimeError('Live payments require verified persistent storage')
initialize()

@app.after_request
def headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@app.get("/api/services")
def services():
    with database() as db:
        rows = db.execute("SELECT id,title,kopecks FROM services WHERE enabled=1 ORDER BY id").fetchall()
    return jsonify(services=[dict(row) for row in rows],
                   checkout_enabled=os.environ.get("ROBOKASSA_MODE") in ("test","live"))

@app.post("/api/checkout")
def checkout():
    if os.environ.get("ROBOKASSA_MODE") not in ("test","live"):
        return jsonify(error="Оплата пока недоступна"), 503
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or type(data.get("service_id")) is not int:
        return jsonify(error="Некорректная услуга"), 400
    try:
        invoice, url = create_order(data["service_id"])
    except ValueError:
        return jsonify(error="Услуга недоступна"), 400
    except (RuntimeError, KeyError):
        return jsonify(error="Оплата пока недоступна"), 503
    return jsonify(invoice=invoice, payment_url=url)

@app.post("/api/robokassa/result")
def result():
    if any(len(request.form.getlist(k)) != 1 for k in request.form):
        return "Invalid parameters", 400
    try:
        return confirm_payment(request.form.to_dict()), 200, {"Content-Type":"text/plain; charset=utf-8"}
    except ValueError:
        return "Invalid payment", 400
    except (RuntimeError, KeyError):
        return "Unavailable", 503

@app.get("/api/health")
def health():
    with database() as db:
        db.execute("SELECT 1")
    return jsonify(status="ok")

@app.get("/payment/success")
def success():
    return "Платёж отправлен. Окончательный статус определяется подтверждением платёжной системы.", 200

@app.get("/payment/fail")
def fail():
    return "Оплата не завершена. Вы можете вернуться на сайт и повторить попытку.", 200

import hmac
from pathlib import Path
from flask import send_from_directory

@app.get("/")
def landing():
    return send_from_directory(Path(__file__).resolve().parent.parent, "index.html")

def admin_allowed():
    secret = os.environ.get("PAYMENT_ADMIN_TOKEN", "")
    supplied = request.headers.get("Authorization", "")
    return len(secret) >= 32 and hmac.compare_digest(supplied, "Bearer " + secret)

@app.get("/api/admin/orders")
def admin_orders():
    if not admin_allowed():
        return jsonify(error="Unauthorized"), 401
    with database() as db:
        rows = db.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify(orders=[dict(row) for row in rows])

@app.route("/api/admin/services", methods=["GET","POST"])
def admin_services():
    if not admin_allowed():
        return jsonify(error="Unauthorized"), 401
    if request.method == "POST":
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify(error="Invalid input"), 400
        title, amount, enabled = data.get("title"), data.get("kopecks"), data.get("enabled")
        if not isinstance(title,str) or not 1<=len(title.strip())<=150 or type(amount) is not int or not 0<amount<=100000000 or type(enabled) is not bool:
            return jsonify(error="Invalid service"), 400
        with database() as db:
            if "id" in data:
                if type(data["id"]) is not int:
                    return jsonify(error="Invalid id"),400
                db.execute("UPDATE services SET title=?,kopecks=?,enabled=? WHERE id=?", (title.strip(),amount,int(enabled),data["id"]))
            else:
                db.execute("INSERT INTO services(title,kopecks,enabled) VALUES(?,?,?)",(title.strip(),amount,int(enabled)))
    with database() as db:
        rows=db.execute("SELECT * FROM services ORDER BY id").fetchall()
    return jsonify(services=[dict(row) for row in rows])

@app.get("/admin")
def admin_page():
    return send_from_directory(Path(__file__).resolve().parent, "admin.html")
