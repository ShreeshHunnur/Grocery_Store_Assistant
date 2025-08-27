import os
import json
import sqlite3
from dataclasses import dataclass, asdict
from typing import List, Dict, Optional, Tuple

import numpy as np
from sentence_transformers import SentenceTransformer
from tqdm import tqdm
import faiss  # type: ignore
import requests

try:
    from transformers import pipeline
except Exception:  # pragma: no cover
    pipeline = None  # type: ignore


DEFAULT_DB_PATH = os.path.join("data", "products.db")
DEFAULT_INDEX_DIR = os.path.join("rag_index")
EMBEDDING_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass
class ProductRecord:
    product_id: int
    sku: str
    upc: Optional[str]
    product_name: str
    brand: Optional[str]
    category_name: Optional[str]
    unit_size: Optional[str]
    unit_type: Optional[str]
    description: Optional[str]
    tags: Optional[str]
    price: float
    location_text: str

    def to_corpus_text(self) -> str:
        parts: List[str] = []
        parts.append(f"Product: {self.product_name}")
        if self.brand:
            parts.append(f"Brand: {self.brand}")
        if self.category_name:
            parts.append(f"Category: {self.category_name}")
        if self.unit_size or self.unit_type:
            parts.append(f"Unit: {self.unit_size or ''} {self.unit_type or ''}".strip())
        if self.description:
            parts.append(f"Description: {self.description}")
        if self.tags:
            parts.append(f"Tags: {self.tags}")
        parts.append(f"Price: ${self.price:.2f}")
        if self.location_text:
            parts.append(f"Location: {self.location_text}")
        parts.append(f"SKU: {self.sku}")
        if self.upc:
            parts.append(f"UPC: {self.upc}")
        return " \n".join(parts)


def connect_db(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def fetch_products_with_location(conn: sqlite3.Connection) -> List[ProductRecord]:
    sql = """
    SELECT p.product_id, p.sku, p.upc, p.product_name, p.brand, c.category_name,
           p.unit_size, p.unit_type, p.description, p.tags, p.price,
           s.aisle, s.bay, s.shelf_number
    FROM products p
    LEFT JOIN categories c ON c.category_id = p.category_id
    LEFT JOIN product_locations pl ON pl.product_id = p.product_id
    LEFT JOIN shelves s ON s.shelf_id = pl.shelf_id
    ORDER BY p.product_id ASC
    """
    rows = conn.execute(sql).fetchall()

    by_id: Dict[int, Dict] = {}
    for r in rows:
        pid = r["product_id"]
        if pid not in by_id:
            by_id[pid] = dict(r)
            by_id[pid]["locations"] = []
        if r["aisle"] is not None:
            by_id[pid]["locations"].append(
                f"{r['aisle']} - {r['bay']} - {r['shelf_number']}"
            )

    records: List[ProductRecord] = []
    for pid, data in by_id.items():
        loc_text = ", ".join(sorted(set(data["locations"]))) if data["locations"] else "Unknown"
        records.append(
            ProductRecord(
                product_id=data["product_id"],
                sku=data["sku"],
                upc=data["upc"],
                product_name=data["product_name"],
                brand=data["brand"],
                category_name=data["category_name"],
                unit_size=data["unit_size"],
                unit_type=data["unit_type"],
                description=data["description"],
                tags=data["tags"],
                price=float(data["price"]),
                location_text=loc_text,
            )
        )
    return records


def normalize_matrix(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True) + 1e-12
    return mat / norms


def build_index(db_path: str = DEFAULT_DB_PATH, out_dir: str = DEFAULT_INDEX_DIR) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with connect_db(db_path) as conn:
        products = fetch_products_with_location(conn)

    model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    corpus_texts = [p.to_corpus_text() for p in products]

    embeddings = []
    for text in tqdm(corpus_texts, desc="Embedding products"):
        emb = model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
        embeddings.append(emb.astype(np.float32))
    emb_mat = np.vstack(embeddings).astype(np.float32)

    # Build FAISS index with inner product (cosine when vectors are normalized)
    dim = emb_mat.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(emb_mat)

    meta_path = os.path.join(out_dir, "metadata.jsonl")
    info_path = os.path.join(out_dir, "index_info.json")
    faiss_path = os.path.join(out_dir, "faiss.index")

    with open(meta_path, "w", encoding="utf-8") as f:
        for p in products:
            f.write(json.dumps(asdict(p), ensure_ascii=False) + "\n")

    faiss.write_index(index, faiss_path)

    with open(info_path, "w", encoding="utf-8") as f:
        json.dump({
            "model": EMBEDDING_MODEL_NAME,
            "num_items": len(products),
            "db_path": os.path.abspath(db_path),
            "faiss_index": os.path.abspath(faiss_path),
        }, f, ensure_ascii=False, indent=2)


def load_index(index_dir: str = DEFAULT_INDEX_DIR) -> Tuple[faiss.Index, List[ProductRecord]]:
    meta_path = os.path.join(index_dir, "metadata.jsonl")
    faiss_path = os.path.join(index_dir, "faiss.index")
    index = faiss.read_index(faiss_path)

    records: List[ProductRecord] = []
    with open(meta_path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            data = json.loads(line)
            records.append(ProductRecord(**data))
    return index, records


def retrieve(query: str, index_dir: str = DEFAULT_INDEX_DIR, top_k: int = 5) -> List[Tuple[ProductRecord, float]]:
    index, records = load_index(index_dir)
    model = SentenceTransformer(EMBEDDING_MODEL_NAME)
    q_emb = model.encode(query, convert_to_numpy=True, normalize_embeddings=True).astype(np.float32)
    q_emb = q_emb.reshape(1, -1)

    scores, idxs = index.search(q_emb, top_k)
    hits: List[Tuple[ProductRecord, float]] = []
    for i, score in zip(idxs[0].tolist(), scores[0].tolist()):
        if i == -1:
            continue
        hits.append((records[i], float(score)))
    return hits


def format_context(items: List[Tuple[ProductRecord, float]]) -> str:
    if not items:
        return "No matching products found for location hint."
    # Only show top-1 for location hint
    rec, score = items[0]
    return (
        f"TOP_MATCH_PRODUCT: {rec.product_name}\n"
        f"BRAND: {rec.brand or 'N/A'} | CATEGORY: {rec.category_name or 'N/A'}\n"
        f"PRICE: ${rec.price:.2f} | UNIT: {(rec.unit_size or '')} {(rec.unit_type or '')}\n"
        f"LOCATION_HINT: {rec.location_text}\n"
        f"SKU: {rec.sku} | UPC: {rec.upc or 'N/A'}\n"
        f"TAGS: {rec.tags or 'N/A'}\n"
        f"DESCRIPTION: {rec.description or 'N/A'}\n"
    )


def _ollama_chat(query: str, context: str) -> Optional[str]:
    base = os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")
    url = base.rstrip("/") + "/api/chat"
    prompt = (
        "You are a helpful store assistant. First, directly answer the user's question, even if it is a general product-use or comparison question."
        " Then, if the context provides a LOCATION_HINT, add a single concise line at the end: \"Location: <LOCATION_HINT>\" for where the user can find the relevant item."
        " Do not list multiple locations; show only the top-1 location. Keep answers concise and practical.\n\n"
        f"Question: {query}\n\nProduct context (may include a TOP_MATCH_PRODUCT and LOCATION_HINT):\n{context}"
    )
    # Try a list of common local models
    models = os.environ.get("OLLAMA_MODELS", "llama3:instruct,mistral:instruct,qwen2:latest").split(",")
    for model in models:
        model = model.strip()
        try:
            resp = requests.post(url, json={
                "model": model,
                "messages": [
                    {"role": "system", "content": "You answer based on given context."},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.2}
            }, timeout=60)
            if resp.status_code == 200:
                data = resp.json()
                msg = data.get("message", {}).get("content")
                if msg:
                    return msg.strip()
        except Exception:
            continue
    return None


def _transformers_fallback(query: str, context: str) -> Optional[str]:
    if pipeline is None:
        return None
    try:
        # text2text is generally better for instruction following on CPU
        model_name = os.environ.get("RAG_TRANSFORMERS_MODEL", "google/flan-t5-small")
        generator = pipeline("text2text-generation", model=model_name, device_map="auto")
        prompt = (
            "You are a helpful store assistant. First, answer the user's question (including general product-use or comparison questions). "
            "Then, if a LOCATION_HINT is present in the provided context, append a single line at the end: \"Location: <LOCATION_HINT>\"."
            " Show only the top-1 location. Keep the overall answer concise.\n\n"
            f"Question: {query}\n\nProduct context (may include a TOP_MATCH_PRODUCT and LOCATION_HINT):\n{context}\n\nAnswer:"
        )
        out = generator(prompt, max_new_tokens=160, temperature=0.2)
        text = out[0]["generated_text"].strip()
        return text
    except Exception:
        return None


def generate_answer(query: str, context: str) -> str:
    # Preference order: Ollama (local) -> Transformers CPU -> Deterministic fallback
    answer = _ollama_chat(query, context)
    if answer:
        return answer

    answer = _transformers_fallback(query, context)
    if answer:
        return answer

    header = "Here’s what I found based on your request:\n"
    return header + context


def query_index(question: str, index_dir: str = DEFAULT_INDEX_DIR, top_k: int = 1) -> str:
    # Force top-1 default for location hint
    items = retrieve(question, index_dir=index_dir, top_k=top_k)
    context = format_context(items)
    return generate_answer(question, context)


def _cli():
    import argparse

    parser = argparse.ArgumentParser(description="RAG pipeline for product store DB")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build", help="Build embedding index from SQLite DB")
    p_build.add_argument("--db", default=DEFAULT_DB_PATH, help="Path to SQLite DB")
    p_build.add_argument("--out", default=DEFAULT_INDEX_DIR, help="Output index directory")

    p_query = sub.add_parser("query", help="Query the index with a question")
    p_query.add_argument("--index", default=DEFAULT_INDEX_DIR, help="Index directory")
    p_query.add_argument("--question", required=True, help="Natural language question")
    p_query.add_argument("--top_k", type=int, default=1, help="Top K results (default 1)")

    args = parser.parse_args()

    if args.cmd == "build":
        build_index(db_path=args.db, out_dir=args.out)
        print(f"Index built at: {os.path.abspath(args.out)}")
    elif args.cmd == "query":
        result = query_index(question=args.question, index_dir=args.index, top_k=args.top_k)
        print(result)


if __name__ == "__main__":
    _cli()


