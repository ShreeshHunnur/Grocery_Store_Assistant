## RAG Pipeline for Product Store

This project adds a simple Retrieval-Augmented Generation (RAG) pipeline over the SQLite database created by `db_script.py`.

### 1) Prepare the database

Create and seed the database:

```bash
python db_script.py
```

This will generate `data/products.db`.

### 2) Install dependencies

```bash
pip install -r requirements.txt
```

Optional (free local LLM): install and run Ollama, then pull a model like `llama3` or `mistral`:

```bash
ollama pull llama3:instruct
# or
ollama pull mistral:instruct
```

You can configure which models to try via `OLLAMA_MODELS` (comma-separated). Default: `llama3:instruct,mistral:instruct,qwen2:latest`.

### 3) Build the embedding index

```bash
python rag_pipeline.py build --db data/products.db --out rag_index
```

### 4) Query

Ask natural-language questions about products, locations, price, etc.:

```bash
python rag_pipeline.py query --index rag_index --question "Where can I find gluten-free bread and what's the price?"
```

Answer generation prefers free/local options:
- Tries Ollama at `http://localhost:11434` first (set `OLLAMA_BASE_URL` to change)
- Falls back to a local Transformers CPU model. Default is a small edge-friendly model: `google/flan-t5-small`.
  - Override with `RAG_TRANSFORMERS_MODEL` (e.g., `google/flan-t5-small`, `google/flan-t5-base`, `t5-small`).
- If neither is available, prints a concise deterministic summary of retrieved items


