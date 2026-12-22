import os,tempfile,unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import create_app
from app.failover import Failover

class RecoveryTests(unittest.TestCase):
    def test_threshold_and_order(self):
        f=Failover()
        for _ in range(2): self.assertEqual(f.update("aws",False)["active"],"aws")
        self.assertEqual(f.update("aws",False)["active"],"azure")
        for _ in range(3): s=f.update("azure",False)
        self.assertEqual(s["active"],"gcp")
        self.assertEqual(sum(p["writer"] for p in s["pools"]),1)
        self.assertEqual(f.update("aws",True)["active"],"gcp")
        self.assertEqual(f.failback("aws")["active"],"aws")
    def test_no_unsafe_promotion(self):
        f=Failover()
        f.update("azure",True,False); f.update("gcp",False)
        for _ in range(3): s=f.update("aws",False)
        self.assertIsNone(s["active"])
        with self.assertRaises(ValueError): f.failback("azure")
        self.assertEqual(f.update("azure",True,True)["active"],"azure")

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"BOOTSTRAP_PASSWORD":"test-password-123","SIMULATION_ENABLED":"true"},clear=True)
        self.env.start()
        self.c=TestClient(create_app(self.temp.name)); self.c.__enter__()
        self.admin=self.login("admin@localhost","test-password-123")
    def tearDown(self):
        self.c.__exit__(None,None,None); self.env.stop(); self.temp.cleanup()
    def login(self,email,password):
        r=self.c.post("/api/login",json={"email":email,"password":password})
        self.assertEqual(r.status_code,200,r.text)
        return {"Authorization":"Bearer "+r.json()["token"]}
    def test_workspace_and_rbac(self):
        self.assertEqual(self.c.get("/health/ready").status_code,200)
        self.assertEqual(self.c.get("/api/items").status_code,401)
        r=self.c.post("/api/items",headers=self.admin,json={"kind":"task","title":"Plan"})
        self.assertEqual(r.status_code,201,r.text); i=r.json()["id"]
        self.assertEqual(self.c.put("/api/items/"+i,headers=self.admin,json={"kind":"task","title":"Plan done","status":"done"}).status_code,200)
        self.assertEqual(self.c.get("/api/stats",headers=self.admin).json()[0]["count"],1)
        self.assertEqual(self.c.post("/api/users",headers=self.admin,json={"email":"member@localhost","password":"member-password"}).status_code,201)
        member=self.login("member@localhost","member-password")
        self.assertEqual(self.c.get("/api/items",headers=member).json(),[])
        self.assertEqual(self.c.delete("/api/items/"+i,headers=member).status_code,404)
        self.assertEqual(self.c.get("/api/failover",headers=member).status_code,403)
        self.assertEqual(self.c.delete("/api/items/"+i,headers=self.admin).status_code,200)
        self.assertEqual(self.c.post("/api/logout",headers=member).status_code,200)
        self.assertEqual(self.c.get("/api/items",headers=member).status_code,401)
    def test_documents_and_probes(self):
        r=self.c.post("/api/documents",headers=self.admin,json={"title":"hello.txt","content_base64":"aGVsbG8="})
        self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(self.c.get("/api/documents/"+r.json()["id"],headers=self.admin).content,b"hello")
        for _ in range(3): r=self.c.post("/api/failover/probe",headers=self.admin,json={"cloud":"aws","healthy":False})
        self.assertEqual(r.json()["active"],"azure")
        self.assertEqual(self.c.post("/api/failover/failback",headers=self.admin,json={"cloud":"aws"}).status_code,409)
