import os, hashlib, secrets, time, uuid, base64, binascii, json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import Lock
from fastapi import FastAPI, HTTPException, Depends, Header, Response
from pydantic import BaseModel, Field
from typing import Literal
from .db import Database
from .storage import Storage
from .failover import Failover

def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def password_hash(p, salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.pbkdf2_hmac("sha256",p.encode(),bytes.fromhex(salt),600000).hex()
def uuid4(): return str(uuid.uuid4())
class Login(BaseModel):
    email: str = Field(min_length=3,max_length=254)
    password: str = Field(min_length=10,max_length=256)
class Item(BaseModel):
    kind: Literal["task","record","document","message"]
    title: str = Field(min_length=1,max_length=180)
    body: str = Field(default="",max_length=10000)
    status: Literal["open","in_progress","done"] = "open"
class Document(BaseModel):
    title: str = Field(min_length=1,max_length=180)
    content_base64: str = Field(max_length=1400000)
class Probe(BaseModel):
    cloud: Literal["aws","azure","gcp"]
    healthy: bool
    data_ready: bool = True
class Failback(BaseModel):
    cloud: Literal["aws","azure","gcp"]

def create_app(root=None):
    root=root or os.getenv("DATA_DIR","./data")
    db=Database(root); storage=Storage(root); sim=Failover(); lock=Lock()
    simulate=os.getenv("SIMULATION_ENABLED","true").lower()=="true"
    cache=None
    if os.getenv("REDIS_URL"):
        import redis
        cache=redis.Redis.from_url(os.environ["REDIS_URL"],socket_timeout=1)
    @asynccontextmanager
    async def life(app):
        db.init()
        p=os.getenv("BOOTSTRAP_PASSWORD")
        email=os.getenv("BOOTSTRAP_EMAIL","admin@localhost").lower()
        if p and not db.query("SELECT id FROM users WHERE email=?",(email,)):
            if len(p)<12: raise ValueError("Bootstrap password needs at least 12 characters")
            db.execute("INSERT INTO users VALUES(?,?,?,?)",(uuid4(),email,password_hash(p),"admin"))
        yield
    app=FastAPI(title="OmniWorkspace API",lifespan=life)
    def audit(user,action,target):
        db.execute("INSERT INTO audit VALUES(?,?,?,?,?)",(uuid4(),user["id"],action,target,datetime.now(timezone.utc).isoformat()))
        if cache:
            try: cache.delete("stats:"+user["id"])
            except Exception: pass
    def user(authorization: str=Header(default="")):
        if not authorization.startswith("Bearer "): raise HTTPException(401,"Sign in required")
        rows=db.query("SELECT u.id,u.email,u.role FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?",(digest(authorization[7:]),int(time.time())))
        if not rows: raise HTTPException(401,"Invalid session")
        return rows[0]
    def admin(u=Depends(user)):
        if u["role"]!="admin": raise HTTPException(403,"Admin role required")
        return u
    @app.get("/health/live")
    def live(): return {"status":"alive"}
    @app.get("/health/ready")
    def ready():
        try:
            db.query("SELECT 1 AS ok")
            if os.getenv("REQUIRE_WRITE_ROLE","false")=="true":
                if not db.url or db.query("SELECT pg_is_in_recovery() AS replica")[0]["replica"] or os.getenv("WRITE_ROLE_CONFIRMED")!="true":
                    raise ValueError("Writer unconfirmed")
            return {"status":"ready"}
        except Exception: raise HTTPException(503,"Not ready")
    @app.get("/metrics")
    def metrics():
        from prometheus_client import Gauge, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
        registry=CollectorRegistry()
        g=Gauge("omniworkspace_items","Number of workspace items",registry=registry)
        g.set(db.query("SELECT COUNT(*) AS n FROM items")[0]["n"])
        return Response(generate_latest(registry),media_type=CONTENT_TYPE_LATEST)
    @app.post("/api/login")
    def login(body: Login):
        email=body.email.strip().lower()
        rows=db.query("SELECT * FROM users WHERE email=?",(email,))
        stored=rows[0]["password"] if rows else "00"*16+":"+"0"*64
        if not secrets.compare_digest(password_hash(body.password,stored.split(":")[0]),stored) or not rows:
            raise HTTPException(401,"Invalid credentials")
        token=secrets.token_urlsafe(32)
        db.execute("INSERT INTO sessions VALUES(?,?,?)",(digest(token),rows[0]["id"],int(time.time())+3600))
        return {"token":token,"role":rows[0]["role"]}
    @app.post("/api/logout")
    def logout(authorization: str=Header(),u=Depends(user)):
        db.execute("DELETE FROM sessions WHERE token=?",(digest(authorization[7:]),))
        return {"ok":True}
    @app.get("/api/me")
    def me(u=Depends(user)): return u
    @app.post("/api/users",status_code=201)
    def create_user(body: Login,u=Depends(admin)):
        if db.query("SELECT id FROM users WHERE email=?",(body.email.lower(),)): raise HTTPException(409,"Email exists")
        id=uuid4()
        db.execute("INSERT INTO users VALUES(?,?,?,?)",(id,body.email.lower(),password_hash(body.password),"member"))
        audit(u,"user.created",id)
        return {"id":id}
    @app.get("/api/items")
    def items(u=Depends(user)): return db.query("SELECT * FROM items WHERE owner=? ORDER BY title",(u["id"],))
    @app.post("/api/items",status_code=201)
    def create_item(body: Item,u=Depends(user)):
        if body.kind=="document": raise HTTPException(400,"Use document upload")
        i=uuid4()
        db.execute("INSERT INTO items VALUES(?,?,?,?,?,?)",(i,body.kind,body.title,body.body,body.status,u["id"]))
        audit(u,"item.created",i)
        return {"id":i}
    @app.put("/api/items/{i}")
    def update_item(i:str,body:Item,u=Depends(user)):
        rows=db.query("SELECT * FROM items WHERE id=? AND owner=?",(i,u["id"]))
        if not rows: raise HTTPException(404,"Not found")
        if body.kind!=rows[0]["kind"] or body.kind=="document": raise HTTPException(400,"Invalid update")
        db.execute("UPDATE items SET title=?,body=?,status=? WHERE id=? AND owner=?",(body.title,body.body,body.status,i,u["id"]))
        audit(u,"item.updated",i)
        return {"ok":True}
    @app.delete("/api/items/{i}")
    def delete_item(i:str,u=Depends(user)):
        rows=db.query("SELECT kind FROM items WHERE id=? AND owner=?",(i,u["id"]))
        if not rows: raise HTTPException(404,"Not found")
        if rows[0]["kind"]=="document": raise HTTPException(409,"Document deletion requires storage retention handling")
        db.execute("DELETE FROM items WHERE id=? AND owner=?",(i,u["id"]))
        audit(u,"item.deleted",i)
        return {"ok":True}
    @app.post("/api/documents",status_code=201)
    def upload(body:Document,u=Depends(user)):
        try: data=base64.b64decode(body.content_base64,validate=True)
        except (ValueError,binascii.Error): raise HTTPException(400,"Invalid base64")
        if len(data)>1048576: raise HTTPException(413,"1 MiB limit")
        i=uuid4()
        storage.put(i,data)
        db.execute("INSERT INTO items VALUES(?,?,?,?,?,?)",(i,"document",body.title,"","open",u["id"]))
        audit(u,"document.uploaded",i)
        return {"id":i}
    @app.get("/api/documents/{i}")
    def download(i:str,u=Depends(user)):
        if not db.query("SELECT id FROM items WHERE id=? AND owner=? AND kind='document'",(i,u["id"])): raise HTTPException(404,"Not found")
        return Response(storage.get(i),media_type="application/octet-stream",headers={"Content-Disposition":"attachment; filename=document.bin","X-Content-Type-Options":"nosniff"})
    @app.get("/api/stats")
    def stats(u=Depends(user)):
        key="stats:"+u["id"]
        if cache:
            try:
                hit=cache.get(key)
                if hit: return json.loads(hit)
            except Exception: pass
        result=db.query("SELECT kind,status,COUNT(*) AS count FROM items WHERE owner=? GROUP BY kind,status",(u["id"],))
        if cache:
            try: cache.setex(key,15,json.dumps(result))
            except Exception: pass
        return result
    @app.get("/api/audit")
    def history(u=Depends(admin)): return db.query("SELECT * FROM audit ORDER BY at DESC LIMIT 100")
    def simulation():
        if not simulate: raise HTTPException(404,"Simulation disabled")
    @app.get("/api/failover")
    def state(u=Depends(admin)):
        simulation()
        with lock: return sim.snapshot()
    @app.post("/api/failover/probe")
    def probe(p:Probe,u=Depends(admin)):
        simulation()
        with lock: return sim.update(p.cloud,p.healthy,p.data_ready)
    @app.post("/api/failover/failback")
    def failback(p:Failback,u=Depends(admin)):
        simulation()
        with lock:
            try: return sim.failback(p.cloud)
            except ValueError as e: raise HTTPException(409,str(e))
    return app

app=create_app()
