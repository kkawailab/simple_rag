# Simple RAG (FastAPI + Chroma + SentenceTransformers + Ollama)

最小構成で動く日本語RAGのサンプルです。ローカルの`docs/`へ置いたPDF/TXT/Markdownを分割→埋め込み→検索し、上位チャンクをコンテキストにLLMで回答します。

## 構成
- API: FastAPI (`/ask`)
- ベクトルDB: Chroma (ローカル永続)
- 埋め込み: `intfloat/multilingual-e5-small`（SBERT）
- 生成: Ollama の軽量モデル（例: `qwen2.5:3b`）

## 1) インストール

```bash
python -m venv .venv
source .venv/bin/activate  # Windowsは .venv\Scripts\activate
pip install -r requirements.txt

# Ollama（別途インストール）: https://ollama.com/
# モデル取得例
ollama pull qwen2.5:3b
```

## 2) ドキュメント配置
`docs/` に .md / .txt / .pdf を配置してください（サンプルの `docs/PLACEHOLDER.md` は削除可）。

## 3) 起動

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
# または
python app.py
```

## 4) 動作確認

```bash
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json"   -d '{"question":"このプロジェクトの目的は？"}'
```

## 5) WordPress に埋め込む最短案
- 同一サーバ上で本APIを起動し、固定ページに次のHTML+JSを貼る（ショートコード不要の最短）。

```html
<div>
  <input id="q" placeholder="質問を入力" style="width:70%">
  <button onclick="ask()">Ask</button>
</div>
<pre id="ans"></pre>
<script>
async function ask(){
  const q = document.getElementById('q').value;
  const r = await fetch('/ask', {
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body: JSON.stringify({question:q})
  });
  const j = await r.json();
  document.getElementById('ans').textContent = j.answer + "\n\n(出典: " + (j.sources||[]).join(", ") + ")";
}
</script>
```

**注意**: APIが別ドメインの場合はCORS設定またはリバースプロキシを設定してください。

## 6) よくあるハマり
- PDFから文字が抜ける: `pypdf`で空になる場合は`pdfminer.six`を利用。
- 日本語検索精度: `intfloat/multilingual-e5-base`や`bge-m3`に切替で改善。
- 幻覚抑制: プロンプトで「不明」回答を許容＋コンテキストのみに限定。

## ライセンス
MIT（サンプルコード一式）。
