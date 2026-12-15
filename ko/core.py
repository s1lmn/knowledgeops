"""Read path uses a role filter in SQLite; local writes are versioned and audited."""
import hashlib, json, math, os, re, sqlite3, time, uuid
from pathlib import Path
from collections import Counter

ROLES={'guest':0,'staff':1,'operator':1,'lead':2,'admin':3}
OS_DB=Path(os.environ.get('KNOWLEDGE_DB','var/knowledgeops.sqlite')).resolve()
OS_DB.parent.mkdir(parents=True,exist_ok=True)
def db():
    c=sqlite3.connect(OS_DB,timeout=6);c.row_factory=sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS docs(slug TEXT PRIMARY KEY,title TEXT,access INTEGER,active_version INTEGER,deleted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS versions(slug TEXT,version INTEGER,hash TEXT,origin TEXT,created INTEGER DEFAULT (unixepoch()), PRIMARY KEY(slug,version));
        CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY,slug TEXT,version INTEGER,locator TEXT,body TEXT,vec TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS keywords USING fts5(body,title,tokenize='unicode61');
        CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,subject TEXT,body TEXT,priority TEXT,status TEXT,version INTEGER,feedback TEXT);
        CREATE TABLE IF NOT EXISTS ticket_batches(
            digest TEXT PRIMARY KEY, first_id INTEGER REFERENCES tickets(id), row_count INTEGER
        );
        CREATE TABLE IF NOT EXISTS proposals(id TEXT PRIMARY KEY,ticket INTEGER,version INTEGER,feedback TEXT,status TEXT);
        CREATE TABLE IF NOT EXISTS proposal_sources(
            proposal TEXT PRIMARY KEY REFERENCES proposals(id),
            chunk INTEGER REFERENCES chunks(id), slug TEXT, version INTEGER
        );
        CREATE TABLE IF NOT EXISTS audits(id INTEGER PRIMARY KEY,when_at INTEGER DEFAULT (unixepoch()),role TEXT,action TEXT,object TEXT);
        CREATE TABLE IF NOT EXISTS evals(id TEXT PRIMARY KEY,result TEXT);
        CREATE INDEX IF NOT EXISTS ix_chunks_doc ON chunks(slug,version);
        """)

def tokens(x):
    # light normalization of inflected words; avoids dependence on external embeddings.
    out=re.findall(r'[a-z0-9а-яё]{2,}',x.lower().replace('ё','е'))
    stop={'как','какая','какие','какое','сколько','когда','какой','при','для','что','это','или','его','the','and','our','does','from','за','на','по','не','до','из','об','от','ли','бы'}
    return [w[:min(5,len(w))] for w in out if w not in stop]

def vector(text):
    # sparse feature hash with fixed digest; zero network.
    vec=Counter()
    for term in tokens(text):vec[str(int.from_bytes(hashlib.blake2b(term.encode(),digest_size=2).digest(),'big')%512)]+=1
    norm=math.sqrt(sum(n*n for n in vec.values())) or 1
    return {k:n/norm for k,n in vec.items()}

def audit(c,role,verb,obj):
    c.execute('INSERT INTO audits(role,action,object) VALUES (?,?,?)',(role,verb,str(obj)[:100]))

def upsert(slug,title,sections,access,role='admin',origin='manual'):
    if role not in ('admin','lead'):raise PermissionError
    if not re.fullmatch(r'[a-zA-Z0-9_-]{2,72}',slug):raise ValueError('Invalid id')
    if access not in ('public','staff','lead'):raise ValueError('Invalid collection')
    if ROLES[role]<{'public':0,'staff':1,'lead':2}[access]:raise PermissionError
    if not sections or len(title)>120 or not title.strip() or sum(len(text) for _,text in sections)>250000:raise ValueError('Invalid document')
    # A parser may return a section with an empty body (for example a DOCX
    # with only images). Never advance the active version without any text
    # to index; an existing policy and its citations must remain available.
    if not any(text.strip() for _, text in sections):
        raise ValueError('В файле нет извлекаемого текста. Загрузите TXT, Markdown или PDF с текстовым слоем.')
    digest=hashlib.sha256(json.dumps(sections,ensure_ascii=False).encode()).hexdigest()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        old=c.execute('SELECT * FROM docs WHERE slug=?',(slug,)).fetchone()
        v=old['active_version']+1 if old else 1
        c.execute("""INSERT INTO docs(slug,title,access,active_version,deleted) VALUES (?,?,?,?,0) ON CONFLICT(slug) DO UPDATE SET title=excluded.title,access=excluded.access,active_version=excluded.active_version,deleted=0""",(slug,title,{'public':0,'staff':1,'lead':2}[access],v))
        c.execute('INSERT INTO versions(slug,version,hash,origin) VALUES (?,?,?,?)',(slug,v,digest,origin[:90]))
        for locator,content in sections:
            paras=re.split(r'\n\s*\n',content)
            for para in paras:
                if not para.strip():continue
                for k in range(0,len(para),700):
                    chunk=para[max(0,k-80):k+700].strip()
                    id=c.execute('INSERT INTO chunks(slug,version,locator,body,vec) VALUES (?,?,?,?,?)',(slug,v,locator[:160],chunk,json.dumps(vector(title+' '+chunk)))).lastrowid
                    c.execute('INSERT INTO keywords(rowid,body,title) VALUES (?,?,?)',(id,' '.join(tokens(chunk)),' '.join(tokens(title))))
        audit(c,role,'index',slug)
    return {'id':slug,'version':v,'hash':digest,'status':'indexed'}

def reindex(slug, role):
    """Refresh search structures without turning overlapping chunks into source text."""
    if role not in ("lead", "admin"):
        raise PermissionError
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("""
            SELECT d.active_version,d.title,v.hash FROM docs d
            JOIN versions v ON v.slug=d.slug AND v.version=d.active_version
            WHERE d.slug=? AND NOT d.deleted AND d.access<=?
        """, (slug, ROLES[role])).fetchone()
        if not row:
            raise KeyError(slug)
        version = row["active_version"]
        chunks = c.execute(
            "SELECT id,body FROM chunks WHERE slug=? AND version=? ORDER BY id",
            (slug, version),
        ).fetchall()
        for chunk in chunks:
            key, text = chunk["id"], chunk["body"]
            vec = json.dumps(vector(row["title"] + " " + text))
            c.execute("UPDATE chunks SET vec=? WHERE id=?", (vec, key))
            c.execute("DELETE FROM keywords WHERE rowid=?", (key,))
            c.execute(
                "INSERT INTO keywords(rowid,body,title) VALUES (?,?,?)",
                (key, " ".join(tokens(text)), " ".join(tokens(row["title"]))),
            )
        audit(c, role, "reindex", slug)
    return {"id":slug, "version":version, "hash":row["hash"], "status":"indexed",
            "chunks":len(chunks)}


def delete(slug,role):
    if role not in ('lead','admin'):raise PermissionError
    with db() as c:
        row=c.execute('SELECT * FROM docs WHERE slug=? AND deleted=0 AND access<=?',(slug,ROLES[role])).fetchone()
        if not row:raise KeyError(slug)
        c.execute('UPDATE docs SET deleted=1 WHERE slug=?',(slug,));audit(c,role,'archive',slug)

def visible_docs(role):
    with db() as c:return [dict(r) for r in c.execute('SELECT slug,title,access,active_version FROM docs WHERE deleted=0 AND access<=? ORDER BY slug',(ROLES[role],))]

def retrieve(question,role,limit=5):
    if not isinstance(question,str) or not 1<=len(question)<=300:raise ValueError('Query length must be 1–300 chars')
    t=tokens(question);rank=ROLES[role]
    if not t:return []
    expr=' OR '.join('"'+x+'"' for x in sorted(set(t)))
    with db() as c:
        records=c.execute("""
        SELECT ch.id,ch.slug,ch.version,ch.body,ch.locator,ch.vec,d.title,1 as matched
        FROM keywords JOIN chunks ch ON ch.id=keywords.rowid JOIN docs d ON d.slug=ch.slug
        WHERE keywords MATCH ? AND d.access<=? AND NOT d.deleted AND d.active_version=ch.version ORDER BY ch.id LIMIT 1000
        """,(expr,rank)).fetchall()
        semantic=c.execute("""SELECT ch.id,ch.slug,ch.version,ch.body,ch.locator,ch.vec,d.title,0 as matched
          FROM chunks ch JOIN docs d ON d.slug=ch.slug WHERE d.access<=? AND NOT d.deleted AND d.active_version=ch.version LIMIT 1000""",(rank,)).fetchall()
    lookup={r['id']:r for r in semantic};lookup.update({r['id']:r for r in records})
    # Repeated footers shared by several visible documents are poor evidence
    # when only the title matches. This count never includes inaccessible text.
    frequency = Counter(row["body"] for row in lookup.values())
    v=vector(question);out=[]
    for r in lookup.values():
        if frequency[r["body"]] > 1 and not set(tokens(r["body"])).intersection(t):
            continue
        dist=sum(x*v.get(k,0) for k,x in json.loads(r['vec']).items())
        overlap=len(set(tokens(r['title']+' '+r['body']))&set(t))
        score=2*dist+(.60*overlap/max(1,len(set(t))) if r["matched"] else 0)
        if overlap<min(2,len(set(t))) or score<.48:continue
        out.append(({k:r[k] for k in ('id','slug','title','body','locator','version')},score))
    out.sort(key=lambda x:(-x[1],x[0]['id']))
    unique=[]
    for row,score in out:
        if not any(i['slug']==row['slug'] for i in unique):unique.append(row|{'score':round(score,3)})
    return unique[:min(5,limit)]

# Specific constraints matter more than lexical similarity. Do not equate an
# upper bound with a lower one or apply a rule to the wrong service/channel.
# These are explicit Russian help-desk policies, not a semantic verifier.
CONDITIONS = tuple(re.compile(pattern) for pattern in (
    r"\b(?:миним(?:альн|ум)|нижн\w* (?:предел|границ|порог)|наименьш|сам\w* маленьк|не (?:может быть )?мен[еь])",
    r"\b(?:максим(?:альн|ум)|верхн\w* (?:предел|границ|порог)|наибольш|сам\w* больш|не (?:может быть )?бол[еь])",
    r"\b(?:использован|уже (?:ис)?пользова(?:л|н)|после использования|частично использ)",
    r"\b(?:неиспользован|без использования)",
    r"\b(?:стар(?:ый|ого|ом|ое|ую|ая)|повторн\w*|существующ\w*)\b",
    r"\bпродл(?:ен|ева|ить)",
    r"\b(?:фотограф|изображен)",
    r"\b(?:письм|почт)",
    r"\bчат(?:а|е|у|ом|ы|ах)?\b",
    r"\b(?:тикет|обращени)",
    r"\b(?:логин|имя пользователя)",
    r"\bпарол",
    r"\bтелефон",
    r"\bкалендарн\w* (?:дн|ден)",
    r"\bрабоч\w* (?:дн|ден|час)",
    r"\bвыходн\w* (?:дн|ден)",
    # Do not silently convert a service interval, price or data-size unit.
    r"\b(?:секунд\w*|сек)\b",
    r"\b(?:минут\w*|мин)\b",
    r"\b(?:час|часа|часов|часах|часы|часу)\b",
    r"\b(?:день|дн(?:ей|я|ях|и|ем|ю)|сутки|суток|суточн\w*)\b(?! недели)",
    r"(?<!день )\b(?:недел\w*|еженедел\w*)\b",
    r"\b(?:месяц\w*|ежемесячн\w*)\b",
    r"\b(?:год|года|ежегодн\w*|годов\w* подпис\w*)\b",
    r"\b(?:мб|мегабайт\w*)\b",
    r"\b(?:гб|гигабайт\w*)\b",
    r"\b(?:тб|терабайт\w*)\b",
    r"\b(?:рубл\w*|руб|rub)\b|₽",
    r"\b(?:стоимост|цен[ауеоы]|сколько стоит|расценк|прайс|доплат|доплач|платить)",
    r"\b(?:поступл|зачисл|придут деньг|приход деньг|получу деньг|вернут деньг)",
    r"\b(?:язык|русск|английск|китайск|испанск|немецк|французск)",
    r"\b(?:размер|вес файл|весит|[кмгт]б\b|[кмгт]егабайт|мегабайт)",
    r"\b(?:включ|выключ|активир|деактивир|вкл\.|выкл\.)",
    r"\b(?:кодировк|кодировани|unicode|utf-?\d+|windows-?\d+)",
    r"\b(?:разделител|делимитер)",
    r"\b(?:лимит попыт|попыт(?:ок|к))",
    r"\b(?:хранения|хранится|хранятся|сохраняются)",
    r"\b(?:удал(?:и|я|е)|стира(?:ни|ют|ет))",
    r"\b(?:бесплатн|без оплаты)",
))


def qualifier_conflict(question, hit):
    """Only trust qualifiers supported by the same, role-visible excerpt."""
    text = (hit["title"] + " " + hit["body"]).casefold().replace("ё","е")
    question = question.casefold().replace("ё","е")
    if re.search("[а-я]", question):
        identifiers = r"\b[a-z][a-z0-9_-]+\b"
        if set(re.findall(identifiers, question)) - set(re.findall(identifiers, text)):
            return True
    # A specific quantity requested by the user cannot be inferred merely
    # because the passage mentions the same object.
    numbers = r"\b\d+(?:[.,:]\d+)?\b"
    if set(re.findall(numbers, question)) - set(re.findall(numbers, text)):
        return True
    return any(pattern.search(question) and not pattern.search(text) for pattern in CONDITIONS)


def answer(question,role,use_model=False):
    start=time.monotonic();cit=retrieve(question,role)
    low=not cit or cit[0]['score']<.86 or qualifier_conflict(question,cit[0])
    result={'answer':'В доступных документах нет достаточного подтверждения. Уточните тариф, услугу или период.' if low else cit[0]['body'],
            'citations':[] if low else cit,'retrieval_status':'refused' if low else 'grounded',
            'model_profile':'Поиск без LLM','draft':None,'human_review_required':True}
    if use_model and not low:
        from .local_llm import synthesize
        draft=synthesize(question,cit[0]['body'])
        if draft:result['draft']=draft;result['model_profile']=draft['model']+' (черновик)'
    result['elapsed_ms']=round((time.monotonic()-start)*1000,2)
    return result

def citation(id,role):
    with db() as c:
        row=c.execute("""SELECT ch.id,ch.slug,ch.version,ch.body,ch.locator,d.title FROM chunks ch JOIN docs d ON d.slug=ch.slug WHERE ch.id=? AND d.access<=? AND NOT d.deleted AND (d.active_version=ch.version OR ?='admin')""",(id,ROLES[role],role)).fetchone()
    if not row:raise KeyError(id)
    return dict(row)

def seed():
    from .seed import fixture
    init()
    docs,tickets,_=fixture()
    for item in docs:
        with db() as c:
            if c.execute('SELECT slug FROM docs WHERE slug=?',(item['slug'],)).fetchone():continue
        upsert(item['slug'],item['title'],[('§1',item['body'])],item['access'],origin='synthetic fixture')
    with db() as c:
        for ticket in tickets:
            c.execute('INSERT OR IGNORE INTO tickets(id,subject,body,priority,status,version) VALUES (:id,:subject,:body,:priority,:status,:version)',ticket)

def ticket(id,role):
    if role not in ('operator','lead','admin'):raise PermissionError
    with db() as c:r=c.execute('SELECT * FROM tickets WHERE id=?',(id,)).fetchone()
    if not r:raise KeyError(id)
    return dict(r)

def ticket_answer(body):
    # The upload format allows longer descriptions than the search API. Do
    # not lose a qualifier by silently truncating the tail of a long ticket.
    if len(body) > 300:
        return {"answer":"В обращении больше 300 символов. Оператору нужно выделить вопрос и сверить условия вручную.",
                "citations":[], "retrieval_status":"refused", "human_review_required":True}
    return answer(body, "operator")


def draft_ticket(id,role,feedback=None):
    t=ticket(id,role)
    # Ticket responses are shared with operators, even if a lead prepares them.
    a=ticket_answer(t["body"])
    primary = a["citations"][0] if a["citations"] else {}
    text=feedback or a['answer']
    if len(text)>820 or not text.strip():raise ValueError('Draft must be 1–820 chars')
    key=uuid.uuid4().hex
    with db() as c:
        c.execute('INSERT INTO proposals VALUES (?,?,?,?,?)',(key,id,t['version'],text,'pending'))
        c.execute(
            "INSERT INTO proposal_sources(proposal,chunk,slug,version) VALUES (?,?,?,?)",
            (key,primary.get("id"),primary.get("slug"),primary.get("version")),
        )
        audit(c,role,'propose',key)
    label=classify(t['subject'],t['body'])
    return {'id':key,'ticket':id,'version':t['version'],'before':t['feedback'],'after':text,'status':'pending','citations':a['citations'],**label}

def current_source(c, proposal):
    """Check inside the ticket write transaction. Old unbound proposals fail closed."""
    row=c.execute("""
        SELECT s.chunk, ch.id AS active
        FROM proposal_sources s
        LEFT JOIN docs d ON d.slug=s.slug AND NOT d.deleted
            AND d.active_version=s.version AND d.access<=?
        LEFT JOIN chunks ch ON ch.slug=d.slug AND ch.version=d.active_version AND ch.id=s.chunk
        WHERE s.proposal=?
    """,(ROLES["operator"],proposal)).fetchone()
    # Null chunk is explicitly recorded for a refusal or a manual note without a citation.
    return row is not None and (row["chunk"] is None or row["active"] is not None)


def decision(id,role,approve):
    if role not in ('operator','lead','admin'):raise PermissionError
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        p=c.execute('SELECT * FROM proposals WHERE id=?',(id,)).fetchone()
        if not p:raise KeyError(id)
        # The decision receipt omits the body; an old citation may be restricted now.
        receipt = {field:p[field] for field in ("id","ticket","version","status")}
        if p['status']!='pending':return receipt
        state='rejected'
        if approve and not current_source(c,id):
            state='stale_source'
        elif approve:
            n=c.execute('UPDATE tickets SET feedback=?,version=version+1 WHERE id=? AND version=?',(p['feedback'],p['ticket'],p['version'])).rowcount
            state='approved' if n else 'stale'
        c.execute('UPDATE proposals SET status=? WHERE id=?',(state,id));audit(c,role,state,id)
    return receipt|{'status':state}


def classify(subject,body):
    text=(subject+' '+body).lower()
    urgent=re.search(r'работа остановлена|сервис недоступен|не работает у всех|критический',text)
    payment=re.search(r'оплат|возврат|плат[её]ж|сч[её]т',text)
    sign_in=re.search(r'вход|авторизац|парол|приглаш',text)
    rule=payment or sign_in
    category='billing' if payment else ('access' if sign_in else 'guide')
    return {'category':category,'priority':'high' if urgent else 'normal',
            'reason':f"Найден признак: «{(urgent or rule)[0]}»." if urgent or rule else 'Информационный запрос без признака остановки работы.'}

def history(slug,role):
    with db() as c:
        a=c.execute('SELECT * FROM docs WHERE slug=? AND access<=? AND deleted=0',(slug,ROLES[role])).fetchone()
        if not a:raise KeyError(slug)
        rows=c.execute('SELECT version,hash,origin,created FROM versions WHERE slug=? AND (version=? OR ?=?) ORDER BY version DESC',(slug,a['active_version'],role,'admin'))
        return [dict(v)|{'current':v['version']==a['active_version']} for v in rows]
