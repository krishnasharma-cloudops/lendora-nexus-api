import os, sqlite3, uuid, hmac, re
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager, asynccontextmanager
from typing import Literal
from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel, Field

BASE=Path(__file__).resolve().parent
DB=os.getenv('DATABASE_URL','')
TOKEN=os.getenv('DEMO_TOKEN','local-demo-only')
SQLITE=os.getenv('SQLITE_PATH',str(BASE/'lendora-demo.db'))
KINDS=('Identity','Income','Address')
def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def uid(prefix): return prefix+'-'+uuid.uuid4().hex[:12].upper()
@contextmanager
def connection():
    if DB:
        import psycopg
        from psycopg.rows import dict_row
        c=psycopg.connect(DB,row_factory=dict_row,connect_timeout=5)
    else:
        c=sqlite3.connect(SQLITE,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON')
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback(); raise
    finally: c.close()
def q(c,sql,args=()): return c.execute(sql.replace('?', '%s') if DB else sql,args)
def one(c,sql,args=()):
    row=q(c,sql,args).fetchone(); return dict(row) if row is not None else None
def many(c,sql,args=()): return [dict(x) for x in q(c,sql,args).fetchall()]
def event(c,loan_id,message): q(c,'INSERT INTO audit_events VALUES (?,?,?,?)',(uid('EV'),loan_id,message,now()))
def require_token(x_demo_token:str=Header(default='')):
    if not hmac.compare_digest(x_demo_token,TOKEN): raise HTTPException(401,'Valid demo token required')
@asynccontextmanager
async def lifespan(app):
    if TOKEN=='REPLACE_WITH_RANDOM_TOKEN' or (DB and TOKEN=='local-demo-only'): raise RuntimeError('Configure a unique DEMO_TOKEN')
    if not DB:
        with connection() as c:
            for p in ('01-schema.sql','02-demo-data.sql'): c.executescript((BASE/'demo'/p).read_text())
    yield
app=FastAPI(title='Lendora Nexus | Synthetic Lending API',version='1.0.0',lifespan=lifespan)
secured=[Depends(require_token)]
class Customer(BaseModel):
    name:str=Field(min_length=2,max_length=80)
    email:str=Field(max_length=100)
    city:str=Field(min_length=2,max_length=60)
class Loan(BaseModel):
    customer_id:str=Field(max_length=40)
    purpose:Literal['Home improvement','Education','Small business','Personal','Vehicle']
    amount:int=Field(ge=10000,le=5000000)
    monthly_income:int=Field(ge=1000,le=10000000)
    tenure_months:int=Field(ge=3,le=84)
class Document(BaseModel):
    kind:Literal['Identity','Income','Address']
class Decision(BaseModel):
    status:Literal['Under Review','Approved','Rejected']
@app.get('/health/live')
def live(): return {'status':'alive'}
@app.get('/health')
def health():
    try:
        with connection() as c: q(c,'SELECT id FROM loans LIMIT 1').fetchone(); q(c,'SELECT loan_id FROM documents LIMIT 1').fetchone()
        return {'status':'ready','mode':'postgresql' if DB else 'sqlite-demo'}
    except Exception: raise HTTPException(503,'Database or schema not ready')
@app.get('/api/dashboard/summary',dependencies=secured)
def summary():
    with connection() as c:
        counts=many(c,'SELECT status, COUNT(*) AS count, SUM(amount) AS amount FROM loans GROUP BY status')
        return {'total':sum(x['count'] for x in counts),'total_amount':sum(x['amount'] for x in counts),'statuses':{x['status']:x['count'] for x in counts},'customers':one(c,'SELECT COUNT(*) AS n FROM customers')['n']}
@app.get('/api/customers',dependencies=secured)
def customers():
    with connection() as c: return many(c,'SELECT * FROM customers ORDER BY created_at DESC,id DESC')
@app.post('/api/customers',status_code=201,dependencies=secured)
def register(x:Customer):
    if not re.fullmatch(r'[A-Za-z0-9._+-]+@example\.(com|org|net)',x.email): raise HTTPException(422,'Use a synthetic example.com, example.org or example.net email')
    if not x.name.strip() or not x.city.strip(): raise HTTPException(422,'Name and city required')
    data={'id':uid('CUST'),'name':x.name.strip(),'email':x.email.lower(),'city':x.city.strip(),'created_at':now()}
    with connection() as c:
        result=q(c,'INSERT INTO customers VALUES (?,?,?,?,?) ON CONFLICT(email) DO NOTHING',tuple(data.values()))
        if result.rowcount!=1: raise HTTPException(409,'Email already registered')
    return data
@app.get('/api/loans',dependencies=secured)
def loans():
    with connection() as c: return many(c,'SELECT l.*, c.name AS customer, c.city, c.email FROM loans l JOIN customers c ON l.customer_id=c.id ORDER BY l.created_at DESC,l.id DESC')
@app.post('/api/loans',status_code=201,dependencies=secured)
def create(x:Loan):
    data={'id':uid('LN'),**x.model_dump(),'status':'Submitted','created_at':now()}
    with connection() as c:
        if not one(c,'SELECT id FROM customers WHERE id=?',(x.customer_id,)): raise HTTPException(404,'Customer not found')
        q(c,'INSERT INTO loans (id,customer_id,purpose,amount,monthly_income,tenure_months,status,created_at) VALUES (?,?,?,?,?,?,?,?)',tuple(data.values())); event(c,data['id'],'Submitted')
    return data
@app.get('/api/loans/{loan_id}',dependencies=secured)
def detail(loan_id:str):
    with connection() as c:
        loan=one(c,'SELECT l.*,c.name AS customer,c.city,c.email FROM loans l JOIN customers c ON l.customer_id=c.id WHERE l.id=?',(loan_id,))
        if not loan: raise HTTPException(404,'Loan not found')
        return {'loan':loan,'documents':many(c,'SELECT * FROM documents WHERE loan_id=? ORDER BY kind',(loan_id,)),'events':many(c,'SELECT * FROM audit_events WHERE loan_id=? ORDER BY created_at,id',(loan_id,))}
def lock_loan(c,loan_id):
    # PostgreSQL serializes edits per loan; SQLite obtains a write lock before reading.
    if not DB: q(c,'BEGIN IMMEDIATE')
    loan=one(c,'SELECT status FROM loans WHERE id=?'+(' FOR UPDATE' if DB else ''),(loan_id,))
    if not loan: raise HTTPException(404,'Loan not found')
    return loan['status']
@app.post('/api/loans/{loan_id}/documents',dependencies=secured)
def attach(loan_id:str,x:Document):
    with connection() as c:
        status=lock_loan(c,loan_id)
        if status not in ('Submitted','Under Review'): raise HTTPException(409,'Finalized loan')
        q(c,'INSERT INTO documents VALUES (?,?,?,0) ON CONFLICT(loan_id,kind) DO NOTHING',(loan_id,x.kind,uid('SYNTHETIC'))); event(c,loan_id,'Demo document referenced: '+x.kind)
    return {'status':'recorded','note':'Synthetic metadata only; no file uploaded'}
@app.post('/api/loans/{loan_id}/documents/{kind}/verify',dependencies=secured)
def verify(loan_id:str,kind:Literal['Identity','Income','Address']):
    with connection() as c:
        if lock_loan(c,loan_id)!='Under Review': raise HTTPException(409,'Loan must be under review')
        if q(c,'UPDATE documents SET verified=1 WHERE loan_id=? AND kind=?',(loan_id,kind)).rowcount!=1: raise HTTPException(404,'Document reference missing')
        event(c,loan_id,'Demo document verified: '+kind)
    return {'status':'verified'}
@app.post('/api/loans/{loan_id}/status',dependencies=secured)
def transition(loan_id:str,x:Decision):
    with connection() as c:
        old=lock_loan(c,loan_id)
        if x.status not in {'Submitted':['Under Review'],'Under Review':['Approved','Rejected']}.get(old,[]): raise HTTPException(409,'Invalid workflow transition')
        if x.status=='Approved' and one(c,'SELECT COUNT(*) AS n FROM documents WHERE loan_id=? AND verified=1',(loan_id,))['n']!=3: raise HTTPException(409,'All three demo document references must be verified')
        q(c,'UPDATE loans SET status=? WHERE id=?',(x.status,loan_id)); event(c,loan_id,x.status)
    return {'status':x.status}
