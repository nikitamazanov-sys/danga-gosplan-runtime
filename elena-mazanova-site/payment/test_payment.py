import os
import tempfile
import unittest
from unittest.mock import patch
from hashlib import sha256

class PaymentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"PAYMENT_DB_PATH":self.tmp.name+"/orders.db","ROBOKASSA_MODE":"test","ROBOKASSA_LOGIN":"demo","ROBOKASSA_TEST_PASSWORD1":"test-one","ROBOKASSA_TEST_PASSWORD2":"test-two","PAYMENT_ADMIN_TOKEN":"x"*40})
        self.env.start()
        from app import app
        from orders import initialize
        initialize()
        self.client=app.test_client()
        self.headers={"Authorization":"Bearer "+"x"*40}
    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()
    def test_checkout_and_callback(self):
        self.assertEqual(self.client.get("/api/admin/orders").status_code,401)
        r=self.client.post("/api/admin/services",headers=self.headers,json={"title":"Test","kopecks":12345,"enabled":True})
        self.assertEqual(r.status_code,200)
        service=r.json["services"][0]["id"]
        r=self.client.post("/api/checkout",json={"service_id":service})
        self.assertEqual(r.status_code,200)
        invoice=str(r.json["invoice"])
        self.assertIn("IsTest=1",r.json["payment_url"])
        amount="123.45"
        sig=sha256(f"{amount}:{invoice}:test-two".encode()).hexdigest()
        payload={"InvId":invoice,"OutSum":amount,"SignatureValue":sig}
        self.assertEqual(self.client.post("/api/robokassa/result",data={**payload,"OutSum":"1.00"}).status_code,400)
        for _ in range(2):
            self.assertEqual(self.client.post("/api/robokassa/result",data=payload).get_data(as_text=True),"OK"+invoice)
        self.assertEqual(self.client.get("/api/admin/orders",headers=self.headers).json["orders"][0]["status"],"paid")
    def test_disabled(self):
        with patch.dict(os.environ,{"ROBOKASSA_MODE":"disabled"}):
            self.assertEqual(self.client.post("/api/checkout",json={"service_id":1}).status_code,503)
    def test_pages(self):
        for path in ("/","/admin","/api/health"):
            self.assertEqual(self.client.get(path).status_code,200)

if __name__=="__main__":
    unittest.main()
