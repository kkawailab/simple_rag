# SPEC.md — 技術仕様（Technical Specification）

## 1. アーキテクチャ概要
```
Client (curl/JS) ──HTTP──> FastAPI (/ask)
                       │
                  Retriever (Chroma: cosine)
                       │
                 Embeddings (SBERT: multilingual-e5)
                       │
                Local Docs (docs/*.md|txt|pdf)
                       │
                    LLM (Ollama: qwen2.5:3b など)
```
- ベクトルDBはChromaのローカル永続ストアを使用
- 埋め込みはSentenceTransformersを直接呼び、明示的にChromaへ渡す
- 生成はOllamaの`/api/chat`（Pythonクライアント経由）

## 2. データフロー
1) 起動時に`docs/`を走査 → テキスト抽出（pdfは`pypdf`）  
2) 正規化（空白縮約）→ チャンク分割（size=600, overlap=100）  
3) SBERTで埋め込み計算（正規化有り）→ Chromaへ`ids, embeddings, documents, metadatas`で追加  
4) `/ask`で質問受領 → `query:`前置し埋め込み → Top-k検索  
5) コンテキストを連結してプロンプト化 → Ollamaで生成 → JSON返却

## 3. API 仕様
### POST /ask
- **Request**: `{"question": "<文字列>"}`  
- **Response**:
```json
{
  "answer": "<文字列>",
  "sources": ["<ファイル名>", "..."]
}
```
- **エラーレスポンス**: 400/500相当はFastAPI既定。空質問は`{"answer":"質問を入れてください。","sources":[]}`。

## 4. 検索・再ランキング
- 既定はコサイン類似のみ（Chroma）。
- 必要に応じてTop-k=8取得→BM25再ランクなどは拡張領域。

## 5. モデル
- **埋め込み**: `intfloat/multilingual-e5-small`（既定、環境変数で変更可）  
  - `RAG_EMBED_MODEL` で差し替え（例: `intfloat/multilingual-e5-base`, `bge-m3`）。
- **LLM**: `qwen2.5:3b`（Ollama）  
  - `RAG_LLM` で差し替え（`llama3.2:3b-instruct`等）。

## 6. 環境変数
- `RAG_DOC_DIR`（既定: `./docs`）
- `RAG_DB_DIR`（既定: `./chroma_db`）
- `RAG_EMBED_MODEL`（既定: `intfloat/multilingual-e5-small`）
- `RAG_LLM`（既定: `qwen2.5:3b`）
- `RAG_CHUNK_SIZE`（既定: 600）
- `RAG_CHUNK_OVERLAP`（既定: 100）
- `RAG_TOP_K`（既定: 4）
- `RAG_CORS_ALLOW_ORIGINS`（既定: `*`）

## 7. セキュリティ・運用
- 外部公開時はCORSを許可ドメインに限定／Reverse Proxy越し推奨
- APIキー不要構成のため、ネット公開は必ず制限（BASIC認証/社内NW等）
- ドキュメントに機微情報が含まれる場合、サーバアクセス制御を厳格化

## 8. 依存関係
- `fastapi`, `uvicorn`, `chromadb`, `sentence-transformers`, `pypdf`, `ollama`

## 9. 既知の制約
- `pypdf`で抽出できないPDFがある → `pdfminer.six`へ切替で改善
- 大量文書の初回インデックスは時間・メモリを消費（将来はバッチ/監視に分離）

