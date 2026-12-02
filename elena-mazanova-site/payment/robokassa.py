"""Payment protocol core. No live payments enabled by default."""
import hashlib
import hmac
import os
import re
from urllib.parse import urlencode

PAYMENT_URL = "https://auth.robokassa.ru/Merchant/Index.aspx"

def amount_string(kopecks):
    if type(kopecks) is not int or kopecks <= 0:
        raise ValueError("Invalid amount")
    return f"{kopecks // 100}.{kopecks % 100:02d}"

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def config():
    mode = os.environ.get("ROBOKASSA_MODE", "disabled")
    if mode not in ("test", "live"):
        raise RuntimeError("Payments disabled")
    prefix = "ROBOKASSA_TEST_" if mode == "test" else "ROBOKASSA_LIVE_"
    return mode, os.environ["ROBOKASSA_LOGIN"], os.environ[prefix+"PASSWORD1"], os.environ[prefix+"PASSWORD2"]

def checkout_url(invoice_id, kopecks, description):
    mode, login, password1, _ = config()
    if type(invoice_id) is not int or invoice_id <= 0:
        raise ValueError("Invalid invoice")
    amount = amount_string(kopecks)
    signature = digest(f"{login}:{amount}:{invoice_id}:{password1}")
    params = dict(MerchantLogin=login, OutSum=amount, InvId=invoice_id,
                  Description=description, SignatureValue=signature, Culture="ru")
    if mode == "test":
        params["IsTest"] = 1
    return PAYMENT_URL + "?" + urlencode(params)

def verify_result(params, expected_invoice, expected_kopecks):
    """Call only against a stored order from the same payment environment.
    Caller must atomically mark the order paid before returning OK<invoice>.
    """
    _, _, _, password2 = config()
    amount = params.get("OutSum", "")
    invoice = params.get("InvId", "")
    signature = params.get("SignatureValue", "")
    if not all(isinstance(v, str) for v in (amount, invoice, signature)):
        return False
    if invoice != str(expected_invoice) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,6})?", amount):
        return False
    from decimal import Decimal
    if Decimal(amount) * 100 != expected_kopecks:
        return False
    if any(k.lower().startswith("shp_") for k in params):
        return False
    expected = digest(f"{amount}:{invoice}:{password2}")
    return hmac.compare_digest(expected, signature.lower())
