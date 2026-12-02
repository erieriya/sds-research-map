"""論文と修論題目を埋め込む（BAAI/bge-m3、GPU のあるサーバーで実行）。同じ文章は再計算しない。

版（引数）:
  orig     原文のまま（論文は「題名. 要旨」または題名、修論は題目）
  en       日本語を英訳してから（translations.json を使う）
  en_title 英訳した題名だけ（論文も修論も同じ形式にそろえる）
出力: data/clean/emb_docs_{版}.npy（corpus.jsonl の順）, data/clean/emb_theses_{版}.npy（master_theses.csv の順）
"""
import csv, hashlib, json, sys
import numpy as np
from common import CLEAN

MODEL = "BAAI/bge-m3"
CACHE = CLEAN / "emb_cache_bge-m3.npz"


def texts_for(variant, docs, theses):
    tr = json.loads((CLEAN / "translations.json").read_text(encoding="utf-8")) if variant != "orig" else {}
    t = lambda s: tr.get(s, s)
    if variant == "orig":
        return [d["text"] for d in docs], [x["title"] for x in theses]
    if variant == "en":
        return [f"{t(d['title'])}. {t(d['abstract'])}" if d["abstract"] else t(d["title"]) for d in docs], [t(x["title"]) for x in theses]
    if variant == "en_title":
        return [t(d["title"]) for d in docs], [t(x["title"]) for x in theses]
    sys.exit(f"unknown variant {variant}")


def main():
    variant = sys.argv[1] if len(sys.argv) > 1 else "orig"
    from sentence_transformers import SentenceTransformer
    docs = [json.loads(l) for l in open(CLEAN / "corpus.jsonl", encoding="utf-8")]
    theses = list(csv.DictReader(open(CLEAN / "master_theses.csv", encoding="utf-8")))
    dt, tt = texts_for(variant, docs, theses)
    texts = dt + tt
    keys = [hashlib.sha1(t.encode()).hexdigest() for t in texts]
    cache = dict(np.load(CACHE)) if CACHE.exists() else {}
    todo = sorted({k: t for k, t in zip(keys, texts) if k not in cache}.items())
    if todo:
        import torch
        if not torch.cuda.is_available():
            sys.exit("GPU がない機械では動かさない（手元の PC はメモリが足りない）。研究室のサーバーで実行する。")
        m = SentenceTransformer(MODEL, device="cuda")
        m.max_seq_length = 1024
        vec = m.encode([t for _, t in todo], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        cache.update({k: v for (k, _), v in zip(todo, vec)})
        np.savez(CACHE, **cache)
    E = np.stack([cache[k] for k in keys]).astype(np.float32)
    np.save(CLEAN / f"emb_docs_{variant}.npy", E[: len(docs)])
    np.save(CLEAN / f"emb_theses_{variant}.npy", E[len(docs):])
    print(f"[{variant}] 新しく埋め込んだ {len(todo)}、論文 {len(docs)}、修論 {len(theses)}、次元 {E.shape[1]}")


if __name__ == "__main__":
    main()
