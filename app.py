python
import os, glob, re, hashlib
from typing import List, Tuple
from fastapi import FastAPI, Body
from fastapi.middleware.cors import CORSMiddleware
import chromadb
from sentence_transformers import SentenceTransformer
from pypdf import PdfReader
import uvicorn

# ====== 設定 ======
DOC_DIR = os.environ.get("RAG_DOC_DIR", "./docs")
DB_DIR  = os.environ.get("RAG_DB_DIR", "./chroma_db")
MODEL_EMB = os.environ.get("RAG_EMBED_MODEL", "intfloat/multilingual-e5-small")
MODEL_LLM = os.environ.get("RAG_LLM", "qwen2.5:3b")  # Ollamaモデル名
CHUNK_SIZE = int(os.environ.get("RAG_CHUNK_SIZE", "600"))
CHUNK_OVERLAP = int(os.environ.get("RAG_CHUNK_OVERLAP", "100"))
TOP_K = int(os.environ.get("RAG_TOP_K", "4"))

# ====== LLM (Ollama) ======
# pip install ollama ; mac/linuxでollamaデーモンが起動している前提
import ollama

app = FastAPI(title="Mini RAG")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("RAG_CORS_ALLOW_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ====== ユーティリティ ======
def read_text(path:str) -> str:
    if path.lower().endswith(".pdf"):
        text = []
        with open(path, "rb") as f:
            pdf = PdfReader(f)
            for p in pdf.pages:
                try:
                    text.append(p.extract_text() or "")
                except Exception:
                    text.append("")
        return "\n".join(text)
    else:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

def clean_text(s:str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s

def chunk_text(s:str, size:int, overlap:int) -> List[str]:
    if not s:
        return []
    chunks = []
    start = 0
    n = len(s)
    while start < n:
        end = min(start + size, n)
        chunks.append(s[start:end])
        if end == n:
            break
        start = end - overlap if end - overlap > start else end
    return chunks

def doc_id(path:str) -> str:
    return hashlib.md5(path.encode("utf-8")).hexdigest()[:10]

# ====== 埋め込み（SBERT） ======
_sbert = None
def get_embedder():
    global _sbert
    if _sbert is None:
        _sbert = SentenceTransformer(MODEL_EMB)
    return _sbert

def embed_batch(texts:List[str]) -> List[List[float]]:
    model = get_embedder()
    # normalize=Trueでコサイン類似が内積に一致
    return model.encode(texts, normalize_embeddings=True).tolist()

# ====== ベクトルDB（Chroma） ======
client = chromadb.PersistentClient(path=DB_DIR)
# embedding_functionは自前で渡すため指定しない
collection = client.get_or_create_collection(name="mini_rag")

# ====== 初回インデックス構築 ======
def build_index():
    paths = []
    for ext in ("*.md","*.txt","*.pdf"):
        paths += glob.glob(os.path.join(DOC_DIR, ext))
    if not paths:
        return

    # 既存ID（大量の場合はページング取得を推奨）
    try:
        existing = set(collection.get(include=["metadatas"]).get("ids", []))
    except Exception:
        existing = set()

    for p in paths:
        raw = read_text(p)
        raw = clean_text(raw)
        if not raw:
            continue
        # 見出し強調（先頭のH1/タイトルを各チャンクの頭に複製）
        title = os.path.basename(p)
        chunks = chunk_text(raw, CHUNK_SIZE, CHUNK_OVERLAP)
        chunks = [f"{title}\n{c}" for c in chunks]
        base = doc_id(p)
        ids   = [f"{base}-{i}" for i in range(len(chunks))]

        new_ids, new_docs, metas = [], [], []
        for cid, ch in zip(ids, chunks):
            if cid in existing:
                continue
            new_ids.append(cid)
            new_docs.append(ch)
            metas.append({"source": p})

        if new_ids:
            embs = embed_batch(new_docs)
            collection.add(ids=new_ids, embeddings=embs, documents=new_docs, metadatas=metas)

    print("Index built/updated.")

build_index()

# ====== プロンプト ======
def build_prompt(question:str, contexts:List[Tuple[str,str]]) -> str:
    ctx = "\n\n---\n\n".join([f"[出典: {src}]\n{txt}" for txt, src in contexts])
    return f"""あなたは厳密で簡潔な日本語アシスタントです。
次のコンテキストのみを根拠に質問に答えてください。わからなければ「不明」と答えてください。
不要な前置きは避け、要点→根拠の順に簡潔に述べてください。

# コンテキスト
{ctx}

# 質問
{question}

# 回答フォーマット
- 要点：
- 根拠：出典ファイル名を列挙
"""

# ====== 検索 ======
def retrieve(q:str, k:int=TOP_K) -> List[Tuple[str,str]]:
    # e5系は "query: " 前置でマッチが良くなる場合が多い
    q_emb = embed_batch([f"query: {q}"])[0]
    res = collection.query(query_embeddings=[q_emb], n_results=k, include=["documents","metadatas"])
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    out = []
    for d,m in zip(docs, metas):
        src = os.path.basename(m.get("source","unknown"))
        out.append((d, src))
    return out

# ====== 生成 ======
def generate(prompt:str) -> str:
    r = ollama.chat(model=MODEL_LLM, messages=[{"role":"user","content":prompt}])
    return r["message"]["content"].strip()

# ====== API ======
@app.post("/ask")
def ask(payload: dict = Body(...)):
    q = (payload.get("question") or "").strip()
    if not q:
        return {"answer":"質問を入れてください。", "sources":[]}
    ctxs = retrieve(q, TOP_K)
    prompt = build_prompt(q, ctxs)
    ans = generate(prompt)
    return {"answer": ans, "sources": [s for _,s in ctxs]}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
