import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).parent
EMBEDDING_MODEL = "gemini-embedding-001"
# Must match retrieval.py, which embeds queries at 768 dims. (This script used to
# say 3072 with no output_dimensionality; standard pgvector HNSW indexes cap at 2,000
# dims, so it could not have built a working 3072 table.) Before re-running
# --create-schema on an existing database, check:
#   SELECT vector_dims(embedding) FROM fieldvoice_chunks LIMIT 1;
EMBEDDING_DIMS = 768

SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS fieldvoice_chunks (
    chunk_id   TEXT PRIMARY KEY,
    doc_id     TEXT NOT NULL,
    doc_type   TEXT NOT NULL,
    title      TEXT NOT NULL,
    equipment  TEXT[] NOT NULL,
    section    TEXT NOT NULL,
    citation   TEXT NOT NULL,
    text       TEXT NOT NULL,
    embedding  vector(768) NOT NULL
);
CREATE INDEX IF NOT EXISTS fv_chunks_hnsw
    ON fieldvoice_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS fv_chunks_doc ON fieldvoice_chunks (doc_id);
"""

SEARCH_SQL = """
SELECT chunk_id, doc_id, citation, title, equipment, section, text,
       1 - (embedding <=> %s::vector) AS score
FROM fieldvoice_chunks
ORDER BY embedding <=> %s::vector
LIMIT %s;
"""


def load_corpus():
    return json.loads((HERE / "corpus.json").read_text(encoding="utf-8"))


def embed_texts(client, texts):
    from google.genai import types
    out = []
    for t in texts:
        r = client.models.embed_content(model=EMBEDDING_MODEL, contents=t,
                                        config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMS))
        out.append(r.embeddings[0].values)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--create-schema", action="store_true")
    p.add_argument("--ingest", action="store_true")
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    if not (args.create_schema or args.ingest or args.test):
        p.print_help()
        sys.exit(2)

    import pg8000.dbapi as pg
    from google import genai

    conn = pg.connect(host=os.environ["ALLOYDB_HOST"], user=os.environ.get("ALLOYDB_USER", "postgres"),
                      password=os.environ["ALLOYDB_PASSWORD"], database=os.environ.get("ALLOYDB_DB", "fieldvoice"))
    client = genai.Client(vertexai=True, project=os.environ.get("GOOGLE_CLOUD_PROJECT"), location=os.environ.get("GOOGLE_CLOUD_LOCATION", "asia-southeast1"))
    cur = conn.cursor()
    if args.create_schema:
        cur.execute(SCHEMA_SQL)
        conn.commit()
        print("schema created")
    if args.ingest:
        data = load_corpus()
        chunks = data["chunks"]
        embs = embed_texts(client, [f"{c['title']}. {c['text']}" for c in chunks])
        for c, e in zip(chunks, embs):
            assert len(e) == EMBEDDING_DIMS, f"embedding dims {len(e)} != {EMBEDDING_DIMS}"
            cur.execute(
                """INSERT INTO fieldvoice_chunks
                   (chunk_id, doc_id, doc_type, title, equipment, section, citation, text, embedding)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (chunk_id) DO UPDATE SET text=EXCLUDED.text, embedding=EXCLUDED.embedding""",
                (c["chunk_id"], c["doc_id"], c["doc_type"], c["title"], c["equipment"],
                 c["section"], c["citation"], c["text"], str(e)))
        conn.commit()
        print(f"ingested {len(chunks)} chunks")
    if args.test:
        sys.path.insert(0, str(HERE))
        from corpus_data import QUERY_BANK
        passed = 0
        for q in QUERY_BANK:
            emb = embed_texts(client, [q["query"]])[0]
            cur.execute(SEARCH_SQL, (str(emb), str(emb), 3))
            got = [row[1] for row in cur.fetchall()]
            ok = any(e in got for e in q["expected_doc_ids"])
            passed += ok
            print(f"{q['id']} {'PASS' if ok else 'FAIL'} expected={q['expected_doc_ids']} got={got}")
        print(f"{passed}/6 passed (AlloyDB)")
    conn.close()


if __name__ == "__main__":
    main()
