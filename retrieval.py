import json
import math
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent

STOPWORDS = set(
    "a an the is are was were do does did what how why when where which who whom "
    "i you he she we they it its this that these those in on at to for of with by from "
    "and or but if then than so as be been being have has had will would can could should "
    "mein hai kya hua tha thi the "
    # contraction tails: "what's" tokenizes to "what" + "s", and a bare "s"
    # matched the "s" in "mm/s", so "What's the lunch menu?" scored as an SOP hit.
    "s t d ll re ve m".split()
)


EXPANSIONS = {
    "mein": ["in"], "hai": ["is"], "kya": ["what"], "hua": ["fix", "fixed", "happened"],
    "tha": [], "thi": [], "last": ["previous", "last", "fix"],
    "fix": ["fix", "fixed", "repair", "replaced"],
    "time": ["time", "previous"],
    "high": ["high", "vibration"],
    "stock": ["stock", "inventory"],
    "seal": ["seal", "mechanical"],
    "torque": ["torque", "gland", "bolts"],
}

def normalize(text: str) -> str:
    t = text.lower()

    t = re.sub(r"(\d+)\s*mm\b", r"\1mm \1 mm", t)
    t = re.sub(r"(\d+)\s*nm\b", r"\1nm \1 nm", t)

    return t

def tokenize(text: str):
    t = normalize(text)
    toks = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)+|[a-z0-9]+", t)

    out = []
    for tok in toks:
        out.append(tok)
        if "-" in tok:
            out.extend(p for p in tok.split("-") if p)
    return [t for t in out if t not in STOPWORDS]

def expand_query(tokens):
    extra = []
    for t in tokens:
        extra.extend(EXPANSIONS.get(t, []))
    return tokens + extra

class LocalRetriever:

    def __init__(self, corpus_path=None):
        path = Path(corpus_path) if corpus_path else HERE / "corpus.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.chunks = data["chunks"]
        self.docs = {d["doc_id"]: d for d in data["docs"]}
        self._build()

    def _build(self):
        self.chunk_tokens = []
        df = Counter()
        for c in self.chunks:

            toks = tokenize(c["title"] + " " + c["text"])
            self.chunk_tokens.append(Counter(toks))
            for t in set(toks):
                df[t] += 1
        n = len(self.chunks)
        self.idf = {t: math.log((n + 1) / (d + 0.5)) + 1.0 for t, d in df.items()}
        self.vocab = set(self.idf)

    def _vector(self, counter):
        return {t: (1 + math.log(c)) * self.idf.get(t, 0.0) for t, c in counter.items() if t in self.idf}

    def search(self, query, top_k=3):
        qtoks = expand_query(tokenize(query))
        if not qtoks:
            return []
        qvec = self._vector(Counter(qtoks))
        qnorm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        equipment_in_query = set(re.findall(r"p-10[1-6]", normalize(query)))
        part_in_query = set(re.findall(r"(?:brg|sel|imp|cpl|oil)-[a-z0-9-]+", normalize(query)))
        scored = []
        for i, c in enumerate(self.chunks):
            cvec = self._vector(self.chunk_tokens[i])
            dot = sum(qvec.get(t, 0.0) * v for t, v in cvec.items())
            cnorm = math.sqrt(sum(v * v for v in cvec.values())) or 1.0
            score = dot / (qnorm * cnorm) if dot else 0.0

            if equipment_in_query and set(e.lower() for e in c["equipment"]) & equipment_in_query:
                score += 0.12
            if part_in_query and any(p in normalize(c["text"]) for p in part_in_query):
                score += 0.15



            chunk_toks = set(self.chunk_tokens[i])
            if "45mm" in qtoks:
                if "45mm" in chunk_toks:
                    score += 0.60
                elif "55mm" in chunk_toks:
                    score -= 0.40
            if "55mm" in qtoks:
                if "55mm" in chunk_toks:
                    score += 0.60
                elif "45mm" in chunk_toks:
                    score -= 0.40


            if "stock" in qtoks and c["doc_id"] == "FV-INV-01":
                score += 0.20
            scored.append((score, i))
        scored.sort(key=lambda x: -x[0])


        hits = []
        seen_docs = set()
        for score, i in scored:
            c = self.chunks[i]
            if c["doc_id"] in seen_docs:
                continue
            seen_docs.add(c["doc_id"])
            hits.append({**c, "score": round(float(score), 4)})
            if len(hits) >= top_k:
                break
        return hits

    def is_match(self, hits):
        return bool(hits) and hits[0]["score"] >= 0.25

    def get_section(self, doc_id, section):
        # Fetch one named section of a doc (e.g. a ticket's "fix") directly,
        # so the answer can lead with the solution instead of only the top
        # chunk, which for a ticket is the summary/diagnosis.
        for c in self.chunks:
            if c["doc_id"] == doc_id and c.get("section") == section:
                return {**c, "score": 1.0}
        return None




import os


class AlloyDBRetriever:

    SEARCH_SQL = """
SELECT chunk_id, doc_id, citation, title, equipment, section, text,
       1 - (embedding <=> %s::vector) AS score
FROM fieldvoice_chunks
ORDER BY embedding <=> %s::vector
LIMIT %s;
"""

    def __init__(self, host=None, user=None, password=None, database=None):
        import pg8000.dbapi as pg
        from google import genai

        self.host = host or os.environ["ALLOYDB_HOST"]
        self.user = user or os.environ.get("ALLOYDB_USER", "postgres")
        self.password = password or os.environ["ALLOYDB_PASSWORD"]
        self.database = database or os.environ.get("ALLOYDB_DB", "fieldvoice")
        self._pg = pg





        self._client = genai.Client(
            vertexai=True,
            project=os.environ.get("GOOGLE_CLOUD_PROJECT", "fieldvoice-prototype"),
            location=os.environ.get("GOOGLE_CLOUD_LOCATION", "asia-southeast1"),
        )

    def _connect(self):
        return self._pg.connect(
            host=self.host, user=self.user, password=self.password,
            database=self.database)

    def _embed(self, text):
        from google.genai import types
        r = self._client.models.embed_content(
            model="gemini-embedding-001", contents=text,
            config=types.EmbedContentConfig(output_dimensionality=768))
        return r.embeddings[0].values

    def search(self, query, top_k=3):
        emb = self._embed(query)
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self.SEARCH_SQL, (str(emb), str(emb), top_k))
            rows = cur.fetchall()
        finally:
            conn.close()
        hits = []
        for chunk_id, doc_id, citation, title, equipment, section, text, score in rows:
            hits.append({"chunk_id": chunk_id, "doc_id": doc_id, "citation": citation,
                         "title": title, "equipment": list(equipment or []),
                         "section": section, "text": text, "score": round(float(score), 4)})
        return hits

    def is_match(self, hits):

        return bool(hits) and hits[0]["score"] >= 0.25

    SECTION_SQL = """
SELECT chunk_id, doc_id, citation, title, equipment, section, text,
       1.0 AS score
FROM fieldvoice_chunks
WHERE doc_id = %s AND section = %s
LIMIT 1;
"""

    def get_section(self, doc_id, section):
        # Fetch one named section of a doc (e.g. a ticket's "fix") directly,
        # so the answer can lead with the solution instead of only the top
        # chunk, which for a ticket is the summary/diagnosis.
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(self.SECTION_SQL, (doc_id, section))
            row = cur.fetchone()
        finally:
            conn.close()
        if not row:
            return None
        chunk_id, doc_id, citation, title, equipment, section, text, score = row
        return {"chunk_id": chunk_id, "doc_id": doc_id, "citation": citation,
                "title": title, "equipment": list(equipment or []),
                "section": section, "text": text, "score": round(float(score), 4)}
