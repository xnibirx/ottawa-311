"""Finds the right city service from everyday words.

    python -m src.search "raccoon in my bin"
    python -m src.search --index            prepares any services that are new
"""
import os
import re
import sys
from functools import lru_cache

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

from src.db import connect

# name -> (download id, how it sums up a sentence, words it expects before a search)
MODELS = {
    "minilm": ("sentence-transformers/all-MiniLM-L6-v2", "mean", ""),
    "bge": ("BAAI/bge-base-en-v1.5", "first", "Represent this sentence for searching relevant passages: "),
}

WORDS = """
SELECT s.id, ts_rank(to_tsvector('english', s.name_en), q) AS score
FROM city.service s, (SELECT replace(plainto_tsquery('english', %(search)s)::text, '&', '|')::tsquery AS q) x
WHERE to_tsvector('english', s.name_en) @@ q
  AND EXISTS (SELECT 1 FROM city.service_embedding e WHERE e.service_id = s.id)
ORDER BY score DESC, s.id LIMIT %(depth)s
"""

# <=> is cosine distance: 0 means the same meaning.
MEANING = """
SELECT service_id AS id, 1 - (embedding <=> %(vector)s::vector) AS score
FROM city.service_embedding WHERE model = %(model)s
ORDER BY embedding <=> %(vector)s::vector, service_id LIMIT %(depth)s
"""

# Both lists, merged by place: 1/(60 + place) from each. The scores themselves can't be compared.
BOTH = f"""
WITH words AS (SELECT id, row_number() OVER (ORDER BY score DESC, id) AS place FROM ({WORDS}) w),
   meaning AS (SELECT id, row_number() OVER (ORDER BY score DESC, id) AS place FROM ({MEANING}) m)
SELECT id, coalesce(1.0 / (60 + w.place), 0) + coalesce(1.0 / (60 + m.place), 0) AS score
FROM words w FULL JOIN meaning m USING (id)
ORDER BY score DESC, id
"""
QUERIES = {"words": WORDS, "meaning": MEANING, "both": BOTH}


@lru_cache
def load_model(name: str):
    from transformers import AutoModel, AutoTokenizer, logging
    logging.disable_progress_bar()
    path = MODELS[name][0]
    try:  # use the copy on this computer if there is one
        return (AutoTokenizer.from_pretrained(path, local_files_only=True),
                AutoModel.from_pretrained(path, local_files_only=True).eval())
    except OSError:
        return AutoTokenizer.from_pretrained(path), AutoModel.from_pretrained(path).eval()


def embed(texts: list[str], name: str, is_search: bool = False) -> list[str]:
    """Each text as a pgvector value such as '[0.1,0.2,...]'."""
    import torch
    tokenizer, model = load_model(name)
    _, pooling, prefix = MODELS[name]
    if is_search:
        texts = [prefix + t for t in texts]
    found = []
    for start in range(0, len(texts), 64):
        batch = tokenizer(texts[start:start + 64], padding=True, truncation=True, return_tensors="pt")
        with torch.no_grad():
            words = model(**batch).last_hidden_state
        if pooling == "first":
            vectors = words[:, 0]
        else:  # the average, ignoring padding
            mask = batch["attention_mask"].unsqueeze(-1)
            vectors = (words * mask).sum(1) / mask.sum(1)
        found += torch.nn.functional.normalize(vectors).tolist()
    return ["[" + ",".join(f"{x:.7f}" for x in v) + "]" for v in found]


def describe(department: str, name: str) -> str:
    """Spells out the city's short forms, so the model has real words to work with."""
    for short, full in [(r"\bMaint\. Hole", "Manhole"), (r"\bCatchbasin", "Storm drain (catch basin)"),
                        (r"\bSWC?\b", "Curbside collection"), (r"\bInfo\b", "Information"),
                        (r"Travelled Surface", "Road surface"), (r"\bH-Vac\b", "Ventilation")]:
        name = re.sub(short, full, name)
    return f"{name} ({department})"


def index_services(conn, names=tuple(MODELS)) -> int:
    """Only does the work for services that are new or whose text changed."""
    rows = conn.execute("""SELECT s.id, d.name, s.name_en FROM city.service s
                           JOIN city.department d ON d.id = s.department_id
                           WHERE s.name_en <> 'Not specified' AND s.name_en !~* 'not cc use'""").fetchall()
    texts = {id_: describe(department, name) for id_, department, name in rows}
    done = 0
    for model in names:
        have = dict(conn.execute("SELECT service_id, content FROM city.service_embedding WHERE model = %s", (model,)))
        todo = [(i, t) for i, t in texts.items() if have.get(i) != t]
        todo.sort(key=lambda item: len(item[1]))  # similar lengths together means less padding
        if todo:
            vectors = embed([t for _, t in todo], model)
            with conn.cursor() as cur:
                cur.executemany("""INSERT INTO city.service_embedding VALUES (%s, %s, %s, %s)
                                   ON CONFLICT (service_id, model) DO UPDATE
                                   SET content = EXCLUDED.content, embedding = EXCLUDED.embedding""",
                                [(i, model, t, v) for (i, t), v in zip(todo, vectors)])
        conn.commit()
        done += len(todo)
    return done


def search(conn, text: str, method: str = "meaning", model: str = "bge", limit: int = 5) -> list[tuple]:
    """The best matches: (service id, department, service, score)."""
    vector = None if method == "words" else embed([text], model, is_search=True)[0]
    depth = 50 if method == "both" else limit  # merging needs longer lists than it gives back
    return conn.execute(f"""SELECT s.id, d.name, s.name_en, round(f.score::numeric, 3)
                            FROM ({QUERIES[method]}) f JOIN city.service s USING (id)
                            JOIN city.department d ON d.id = s.department_id
                            ORDER BY f.score DESC, s.id LIMIT %(limit)s""",
                        {"search": text, "vector": vector, "model": model, "limit": limit, "depth": depth}).fetchall()


def main(args: list[str]) -> None:
    if args == ["--index"]:
        with connect() as conn:
            print(f"{index_services(conn)} services prepared")
    elif args:
        with connect("reader") as conn:
            for _, department, service, score in search(conn, " ".join(args)):
                print(f"{score:.2f}  {service}  ({department})")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
