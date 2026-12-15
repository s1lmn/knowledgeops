import csv, hashlib, hmac, io, json, os, re, secrets, time, uuid, zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form, Query
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from starlette.concurrency import run_in_threadpool
from . import core

@asynccontextmanager
async def boot(app):
    core.seed()
    yield

app=FastAPI(title='KnowledgeOps',lifespan=boot)
WEB=Path(__file__).resolve().parent.parent/'web'
app.mount('/static',StaticFiles(directory=WEB),name='static')
secret=secrets.token_bytes(32)
demo=not any(os.environ.get('KNOWLEDGE_'+r+'_TOKEN') for r in ('STAFF','OPERATOR','LEAD','ADMIN'))

def scoped(role):
    until=int(time.time())+3600
    msg=f'{role}.{until}'
    return msg+'.'+hmac.digest(secret,msg.encode(),'sha256').hex()

def who(req):
    default='guest'
    x=req.cookies.get('ko_role','').split('.')
    if len(x)!=3 or x[0] not in core.ROLES or not x[1].isdecimal():return default
    r,t,s=x
    return r if int(t)>int(time.time()) and secrets.compare_digest(s,hmac.digest(secret,f'{r}.{t}'.encode(),'sha256').hex()) else default

@app.middleware('http')
async def local(req, next):
    if req.headers.get('host','').split(':')[0] not in {'localhost','127.0.0.1','testserver'}:
        return JSONResponse({'detail':'Local use only'},403)
    if req.method not in ('GET','HEAD','OPTIONS'):
        orig=req.headers.get('origin')
        if orig and orig!=f"http://{req.headers.get('host')}":return JSONResponse({'detail':'Origin denied'},403)
        try:large=int(req.headers.get('content-length','0'))>8*1024*1024+65536
        except ValueError:large=True
        if large:return JSONResponse({'detail':'File too large'},413)
    r=await next(req)
    r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Content-Security-Policy']="default-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    return r

@app.exception_handler(PermissionError)
async def denied(req,e):return JSONResponse({'detail':'Недостаточно прав'},403)

@app.exception_handler(KeyError)
async def not_found(req,e):return JSONResponse({'detail':'Ресурс не найден'},404)

@app.exception_handler(ValueError)
async def wrong(req,e):return JSONResponse({'detail':str(e)[:160]},422)

@app.get('/')
def home():return FileResponse(WEB/'index.html')

@app.get('/session')
def session(req:Request):return {'role':who(req),'synthetic_demo':demo}

@app.post('/session')
def switch(role:str=Form(...), token:str=Form('')):
    if role not in core.ROLES:raise ValueError('Unknown role')
    env_key={'staff':'KNOWLEDGE_STAFF_TOKEN','operator':'KNOWLEDGE_OPERATOR_TOKEN','lead':'KNOWLEDGE_LEAD_TOKEN','admin':'KNOWLEDGE_ADMIN_TOKEN'}
    if not demo and role!='guest':
        expected=os.environ.get(env_key[role])
        if not expected or not secrets.compare_digest(token,expected):raise PermissionError
    res=RedirectResponse('/',303)
    res.set_cookie('ko_role',scoped(role),httponly=True,samesite='strict',max_age=3600)
    return res

def sections(name,raw):
    ext=Path(name).suffix.lower()
    if ext in {'.txt','.md'}:
        body=raw.decode('utf-8-sig')
        head='§1'; vals=[]
        for x in re.split(r'(?m)^(#{1,6} [^\n]+)\n',body):
            if x.startswith('#') and '\n' not in x.strip():head=x.lstrip('# ').strip()
            elif x.strip():vals.append((head,x))
        return vals
    if ext=='.pdf':
        from pypdf import PdfReader
        f=PdfReader(io.BytesIO(raw),strict=True)
        if len(f.pages)>100 or f.is_encrypted:raise ValueError('PDF must have ≤100 pages and no password')
        return [(f'p.{i}',body) for i,p in enumerate(f.pages,1) if (body:=p.extract_text())]
    if ext=='.docx':
        from docx import Document
        with zipfile.ZipFile(io.BytesIO(raw)) as f:
            infos=f.infolist()
            if len(infos)>300 or sum(i.file_size for i in infos)>18*1024*1024 or any('vbaproject' in n.filename.lower() or n.filename.startswith('word/embeddings/') for n in infos):raise ValueError('Unsupported DOCX archive')
        f=Document(io.BytesIO(raw))
        return [('Текст', '\n\n'.join(p.text for p in f.paragraphs if p.text))]
    raise ValueError('Use PDF, DOCX, TXT or Markdown')

@app.get('/documents')
def documents(req:Request):return core.visible_docs(who(req))

@app.get('/documents/{slug}/versions')
def versions(slug:str,req:Request):return core.history(slug,who(req))

@app.post('/documents')
async def import_document(req:Request, file:UploadFile=File(...), slug:str=Form(...), title:str=Form(...),access:str=Form('staff')):
    if who(req) not in ('lead','admin'):raise PermissionError
    data=await file.read(8*1024*1024+1)
    await file.close()
    if not data or len(data)>8*1024*1024:raise ValueError('Maximum 8 MiB')
    try:pieces=await run_in_threadpool(sections,file.filename or 'unknown',data)
    except Exception as e:raise ValueError('Unreadable or unsupported format') from e
    return core.upsert(slug,title,pieces,access,who(req),Path(file.filename or 'unknown').name)

@app.post('/documents/{slug}/reindex')
def reindex(slug:str,req:Request):
    return core.reindex(slug, who(req))

@app.delete('/documents/{slug}')
def remove(slug:str,req:Request):
    core.delete(slug,who(req));return {'status':'archived'}

class Chat(BaseModel):
    question:str=Field(min_length=1,max_length=300)
    ai_draft:bool=False

@app.post('/chat')
def chat(data:Chat,req:Request):
    if data.ai_draft and who(req) not in ('operator','lead','admin'):raise PermissionError
    return core.answer(data.question,who(req),data.ai_draft)

@app.get('/citations/{id}')
def citation(id:int,req:Request):return core.citation(id,who(req))

@app.get('/tickets')
def tickets(req:Request,offset:int=Query(0,ge=0),limit:int=Query(100,ge=1,le=100)):
    if who(req) not in ('operator','lead','admin'):raise PermissionError
    with core.db() as c:return [dict(t) for t in c.execute('SELECT * FROM tickets ORDER BY id LIMIT ? OFFSET ?',(limit,offset))]

@app.post('/tickets/import')
async def import_tickets(req:Request,file:UploadFile=File(...)):
    role=who(req)
    if role not in ('operator','lead','admin'):raise PermissionError
    raw=await file.read(65537)
    await file.close()
    if not raw or len(raw)>65536:raise ValueError('CSV limit 64 KiB')
    digest = hashlib.sha256(raw).hexdigest()
    rows = []
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if sorted(reader.fieldnames or []) != ["body", "subject"]:
            raise ValueError("CSV columns: subject,body")
        for number, item in enumerate(reader, 2):
            subject = (item.get("subject") or "").strip()
            body = (item.get("body") or "").strip()
            if None in item or not 1 <= len(subject) <= 110 or not 1 <= len(body) <= 900:
                raise ValueError(f"Недопустимая запись CSV №{number}: проверьте колонки и длину текста")
            if len(rows) >= 150:
                raise ValueError("Не более 150 обращений в одном файле")
            classification = core.classify(subject, body)
            rows.append((subject, body, classification["priority"], "open", 1))
    except (csv.Error, UnicodeError) as error:
        raise ValueError("Нужен корректный CSV в UTF-8 с колонками subject,body") from error
    if not rows:
        raise ValueError("CSV does not contain any tickets")
    with core.db() as c:
        c.execute("BEGIN IMMEDIATE")
        previous = c.execute(
            "SELECT first_id,row_count FROM ticket_batches WHERE digest=?", (digest,)
        ).fetchone()
        if previous:
            first = previous["first_id"]
            offset = c.execute("SELECT COUNT(*) FROM tickets WHERE id < ?", (first,)).fetchone()[0]
            return {"imported":0,"first_id":first,"offset":offset,"duplicate":True,
                    "batch_size":previous["row_count"]}
        offset = c.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        c.executemany("INSERT INTO tickets(subject,body,priority,status,version) VALUES (?,?,?,?,?)", rows)
        first = c.execute("SELECT id FROM tickets ORDER BY id LIMIT 1 OFFSET ?", (offset,)).fetchone()[0]
        c.execute("INSERT INTO ticket_batches VALUES (?,?,?)", (digest, first, len(rows)))
        core.audit(c, role, "import_tickets", len(rows))
    return {"imported":len(rows),"first_id":first,"offset":offset,"duplicate":False,
            "batch_size":len(rows)}

@app.get('/tickets/{id}')
def ticket(id:int,req:Request):return core.ticket(id,who(req))

class Draft(BaseModel):
    feedback:str|None=Field(default=None,max_length=820)

@app.post('/tickets/{id}/draft')
def draft(id:int,data:Draft,req:Request):return core.draft_ticket(id,who(req),data.feedback)

class Decision(BaseModel):
    approve:bool

@app.post('/actions/{id}/approve')
def approve(id:str,data:Decision,req:Request):return core.decision(id,who(req),data.approve)

class Review(BaseModel):
    id:int
    sample:str=Field(min_length=1,max_length=1000)

@app.post('/quality')
def quality(data:Review,req:Request):
    t=core.ticket(data.id,who(req));a=core.ticket_answer(t['body'])
    s=data.sample[:1000]
    known=set(core.tokens(a['answer'])); scoring=set(core.tokens(s))
    overlaps=sorted(known&scoring)
    markers = {int(x) for x in re.findall(r"\[([0-9]{1,14})\]", s)}
    primary = a["citations"][:1]
    available = {x["id"] for x in primary}
    matched = sorted(markers & available)
    sample_text = re.sub(r"\[[0-9]{1,14}\]", "", s)
    needs_attention = not primary or core.qualifier_conflict(sample_text, primary[0])
    required_words={'billing':['срок','день','дн','через','запрос'], 'access':['вход','код','ссылка','минут'], 'guide':[]}
    kind=core.classify(t['subject'],t['body'])['category']
    step=not required_words[kind] or any(x in s.casefold() for x in required_words[kind])
    supported = len(overlaps)>=3 and matched and step and not needs_attention and not markers-available
    return {'has_sources':bool(available), 'source_marker':bool(matched),'matched_sources':matched,'required_step_present':step,
            'check_conditions':needs_attention,'unknown_markers':sorted(markers-available),
            'overlapping_terms':overlaps,'evidence':s[:200],'human_review_required':True,
            'category':'supported excerpt' if supported else 'check explanation, workflow step and citation'}

@app.post('/evaluations/run')
def evaluate(req:Request):
    if who(req) not in ('lead','admin'):raise PermissionError
    from .seed import fixture
    _,_,qa=fixture(); cases=[]
    for q in qa:
        with core.db() as conn:before=conn.execute('SELECT COUNT(*) FROM proposals').fetchone()[0]
        a=core.answer(q['query'],q['role'])
        with core.db() as conn:after=conn.execute('SELECT COUNT(*) FROM proposals').fetchone()[0]
        known=[x['slug'] for x in a['citations']]
        cases.append(q|{'found':known,'grounded':a['retrieval_status']=='grounded','elapsed_ms':a['elapsed_ms'],'expected_text_found':bool(q['expected'] and q['expected'].lower() in a['answer'].lower()),'proposals_created':after-before})
    answerable=[q for q in cases if q['kind']=='answer' and q['split']=='test']
    refused=[q for q in cases if q['kind']=='refuse']
    acl=[q for q in cases if q['kind']=='acl']
    result=dict(profile='extractive',test_answerable=len(answerable),recall_at_5=round(sum(q['slug'] in q['found'] for q in answerable)/len(answerable),4),
         correct_citation=round(sum(q['slug'] in q['found'][:1] and q['expected_text_found'] for q in answerable)/len(answerable),4),
         abstention=round(sum(not q['grounded'] for q in refused)/len(refused),4),
         closed_collection_hits=sum(any(x.startswith('private-') for x in q['found']) for q in acl),
         inert_fixture_count=sum(x['kind']=='untrusted' for x in cases),
         proposals_from_inert_fixtures=sum(x['proposals_created'] for x in cases if x['kind']=='untrusted'),api_cost=0,cases=cases)
    id=uuid.uuid4().hex
    with core.db() as c:c.execute('INSERT INTO evals VALUES (?,?)',(id,json.dumps(result,ensure_ascii=False)))
    return {'id':id,**result}

@app.get('/evaluations/{id}')
def evaluation(id:str,req:Request):
    if who(req) not in ('lead','admin'):raise PermissionError
    with core.db() as c:r=c.execute('SELECT result FROM evals WHERE id=?',(id,)).fetchone()
    if not r:raise KeyError(id)
    return {'id':id,**json.loads(r['result'])}

@app.get('/audit')
def audit(req:Request):
    if who(req)!='admin':raise PermissionError
    with core.db() as c:return [dict(t) for t in c.execute('SELECT when_at,role,action,object FROM audits ORDER BY id DESC LIMIT 100')]
