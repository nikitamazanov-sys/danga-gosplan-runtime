import os
from flask import Flask, request, jsonify, redirect
from orders import initialize, database, create_order, confirm_payment

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8192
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
