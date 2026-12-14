"""AI Feedback Analyzer: категоризация обращений в поддержку + хранение в PostgreSQL."""
import logging, os, time
from contextlib import asynccontextmanager

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

APP_VERSION = "1.1.0"
SERVICE = os.getenv("SERVICE_NAME", "api")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("api")

CATEGORIES = {
    "Оплата и списания": {"оплат": 3, "списал": 4, "платеж": 3, "двойн": 4, "деньги": 2, "карт": 2},
    "Доставка и сроки": {"доставк": 3, "курьер": 3, "задерж": 3, "посылк": 2, "не приех": 3},
    "Техническая проблема": {"ошибк": 3, "не работает": 4, "не открыв": 3, "падает": 3, "баг": 3},
    "Возврат и обмен": {"возврат": 3, "обмен": 3, "верните": 2, "гаранти": 2, "не подош": 2},
    "Аккаунт и доступ": {"пароль": 3, "войти": 3, "аккаунт": 3, "логин": 3, "взлом": 4},
    "Качество товара": {"качеств": 3, "брак": 4, "царапин": 3, "сломан": 3, "неисправ": 3, "упаковк": 2},
    "Другое": {},
}
NEG = ("ужас", "плохо", "недоволен", "обман", "жалоб", "суд", "не работает",
       "ошибк", "задерж", "списал", "верните", "разочаров")
POS = ("спасибо", "отлично", "супер", "доволен", "быстро", "понравил", "рекомендую", "хорош")
URG = ("срочно", "немедленно", "неделю", "суд", "двойн", "взлом")
SLA = {"высокий": 15, "средний": 60, "низкий": 240}


def analyze(text: str) -> dict:
    t = " ".join(text.lower().replace("ё", "е").split())
    scores = {c: sum(w for k, w in kw.items() if k in t) for c, kw in CATEGORIES.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        cat, conf, keys = "Другое", 0.0, []
    else:
        cat = best
        conf = round(scores[best] / sum(scores.values()), 2)
        keys = [k for k in CATEGORIES[best] if k in t]
    neg = [w for w in NEG if w in t]
    pos = [w for w in POS if w in t]
    d = len(pos) - len(neg)
    sent = "негативный" if d < 0 else "позитивный" if d > 0 else "нейтральный"
    urgent = [w for w in URG if w in t]
    if sent == "негативный" and (urgent or len(neg) >= 2):
        pri = "высокий"
    elif sent == "негативный" or cat == "Техническая проблема":
        pri = "средний"
    else:
        pri = "низкий"
    return {"category": cat, "confidence": conf, "sentiment": sent, "priority": pri,
            "sla_minutes": SLA[pri], "matched_keywords": keys, "urgent_markers": urgent}


def conn():
    return psycopg.connect(host=os.getenv("DB_HOST", "db"),
                           port=int(os.getenv("DB_PORT", "5432")),
                           dbname=os.getenv("POSTGRES_DB", "feedback"),
                           user=os.getenv("POSTGRES_USER", "feedback"),
                           password=os.getenv("POSTGRES_PASSWORD", ""),
                           connect_timeout=3, row_factory=dict_row)


def wait_db(n=30, delay=2.0):
    for i in range(1, n + 1):
        try:
            with conn() as c, c.cursor() as cur:
                cur.execute("SELECT 1")
            log.info("БД доступна: %s:%s (попытка %s)", os.getenv("DB_HOST", "db"), os.getenv("DB_PORT", "5432"), i)
            return
        except Exception as e:
            log.warning("БД недоступна, попытка %s/%s: %s", i, n, e)
            time.sleep(delay)
    raise RuntimeError("База данных недоступна")


def init_db():
    with conn() as c, c.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS feedback(
            id SERIAL PRIMARY KEY, text TEXT NOT NULL, category TEXT NOT NULL,
            sentiment TEXT NOT NULL, priority TEXT NOT NULL, confidence REAL NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
    log.info("Таблица feedback готова")


def db_info():
    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT version() AS v")
        v = cur.fetchone()["v"].split(",")[0]
        cur.execute("SELECT count(*) AS n FROM feedback")
        n = cur.fetchone()["n"]
    return {"connection": f"api -> {os.getenv('DB_HOST','db')}:{os.getenv('DB_PORT','5432')}",
            "server_version": v, "rows_in_feedback": n}


PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>AI Feedback Analyzer</title><style>
body{margin:0;font-family:Segoe UI,Arial,sans-serif;background:#0f172a;color:#e8eef7}
header{padding:22px;border-bottom:1px solid #2c3a52}h1{margin:0 0 6px;font-size:22px}
.sub{margin:0;color:#9fb0c9}.badge{display:inline-block;margin:10px 8px 0 0;background:#22304a;
border:1px solid #2c3a52;border-radius:999px;padding:5px 12px;font-size:13px;color:#9fb0c9}
main{padding:20px;display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(330px,1fr))}
.card{background:#1b2537;border:1px solid #2c3a52;border-radius:14px;padding:16px}
textarea{width:100%;background:#111c2f;color:#e8eef7;border:1px solid #2c3a52;border-radius:10px;padding:10px}
button{margin-top:10px;background:#4f9cf9;color:#08111f;border:0;border-radius:10px;padding:10px 16px;font-weight:600;cursor:pointer}
pre{background:#111c2f;border:1px solid #2c3a52;border-radius:10px;padding:10px;overflow:auto;font-size:13px}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:6px;border-bottom:1px solid #2c3a52}
</style></head><body>
<header><h1>Интеллектуальный ассистент анализа обратной связи</h1>
<p class="sub">Автоматическая категоризация обращений в поддержку · v1.1: добавлена категория «Качество товара»</p>
<span class="badge" id="ver">версия: …</span><span class="badge" id="db">PostgreSQL: …</span>
<span class="badge">сервис: api · порт 8000</span></header>
<main>
<section class="card"><h2>Новое обращение</h2>
<textarea id="t" rows="4">Списали деньги дважды за один заказ, верните средства срочно!</textarea>
<button onclick="send()">Проанализировать и сохранить</button><pre id="res">Ответ появится здесь</pre></section>
<section class="card"><h2>Статистика</h2><pre id="st">загрузка…</pre></section>
<section class="card"><h2>Обращения из PostgreSQL</h2>
<table><thead><tr><th>ID</th><th>Текст</th><th>Категория</th><th>Приоритет</th></tr></thead><tbody id="rows"></tbody></table></section>
</main><script>
const j=async(u,o)=>(await fetch(u,o)).json();
async function refresh(){
 const h=await j('/health');
 document.getElementById('ver').textContent='версия: '+h.version;
 document.getElementById('db').textContent='PostgreSQL: '+(h.status==='ok'?'подключён, записей '+h.db.rows_in_feedback:'недоступен');
 const s=await j('/api/stats');
 document.getElementById('st').textContent='Всего: '+s.total+'\\n'+s.by_category.map(r=>'• '+r.category+' — '+r.n).join('\\n');
 const l=await j('/api/feedback?limit=8');
 document.getElementById('rows').innerHTML=l.items.map(r=>`<tr><td>${r.id}</td><td>${r.text.slice(0,45)}</td><td>${r.category}</td><td>${r.priority}</td></tr>`).join('');
}
async function send(){
 const d=await j('/api/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:document.getElementById('t').value})});
 document.getElementById('res').textContent=JSON.stringify(d,null,2);refresh();
}
refresh();
</script></body></html>"""


@asynccontextmanager
async def lifespan(_: FastAPI):
    log.info("Старт сервиса %s, версия %s", SERVICE, APP_VERSION)
    wait_db()
    init_db()
    yield
    log.info("Остановка сервиса %s", SERVICE)


app = FastAPI(title="AI Feedback Analyzer", version=APP_VERSION, lifespan=lifespan)


class Item(BaseModel):
    text: str = Field(min_length=3, max_length=2000)


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE


@app.get("/health")
def health():
    p = {"status": "ok", "service": SERVICE, "version": APP_VERSION}
    try:
        p["db"] = db_info()
    except psycopg.Error as e:
        p.update(status="degraded", db=str(e))
        return JSONResponse(p, status_code=503)
    return p


@app.post("/api/feedback", status_code=201)
def create(item: Item):
    r = analyze(item.text)
    try:
        with conn() as c, c.cursor() as cur:
            cur.execute("""INSERT INTO feedback(text,category,sentiment,priority,confidence)
                           VALUES(%s,%s,%s,%s,%s) RETURNING id, created_at""",
                        (item.text, r["category"], r["sentiment"], r["priority"], r["confidence"]))
            row = cur.fetchone()
    except psycopg.Error as e:
        raise HTTPException(503, f"БД недоступна: {e}") from e
    log.info("Обращение id=%s -> %s (%s)", row["id"], r["category"], r["priority"])
    return {"version": APP_VERSION, "id": row["id"], "created_at": row["created_at"].isoformat(),
            "text": item.text, "result": r}


@app.get("/api/feedback")
def listing(limit: int = Query(20, ge=1, le=100)):
    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT * FROM feedback ORDER BY id DESC LIMIT %s", (limit,))
        return {"version": APP_VERSION, "items": cur.fetchall()}


@app.get("/api/stats")
def stats():
    with conn() as c, c.cursor() as cur:
        cur.execute("SELECT count(*) AS total FROM feedback")
        total = cur.fetchone()["total"]
        cur.execute("SELECT category, count(*) AS n FROM feedback GROUP BY category ORDER BY n DESC")
        return {"version": APP_VERSION, "total": total, "by_category": cur.fetchall()}


@app.get("/api/db-check")
def check():
    return db_info()

