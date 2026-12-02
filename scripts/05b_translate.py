"""日本語の題名・要旨・修論題目を PLaMo 3 Translate 8B（pfnet/plamo-3-translate-8b）で英訳する。
GPU のあるサーバーで、vLLM 用の仮想環境（.venv-plamo3、vllm 0.31 + numba）から実行する。訳したものは貯めておき、再実行で訳し直さない。
PLaMo 2 Translate は vLLM 0.26 以降で動かない（0.31 では対応が外れ、0.26 では rms_norm のカーネルで落ちる）ため、PLaMo 3 を使う。
プロンプトはモデルカードの PFML3 形式。訳文は PLaMo Community License の OUTPUT にあたる（公開時は PLaMo の出力だと明記する）。
出力: data/clean/translations.json（{原文: 英訳}）, data/clean/translations_meta.json
"""
import csv, json, sys
from datetime import datetime
from pathlib import Path
from common import CLEAN, is_japanese

MODEL = "pfnet/plamo-3-translate-8b"
PROMPT = ("<|plamo:tag|>dataset<|plamo:msg|>translation"
          "<|plamo:tag|>input<|plamo:key|>lang<|plamo:val|>ja<|plamo:msg|>{src}"
          "<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>en<|plamo:msg|>")


def main():
    docs = [json.loads(l) for l in open(CLEAN / "corpus.jsonl", encoding="utf-8")]
    theses = list(csv.DictReader(open(CLEAN / "master_theses.csv", encoding="utf-8")))
    src = {d["title"] for d in docs if is_japanese(d["title"])} | {d["abstract"] for d in docs if is_japanese(d["abstract"])} \
        | {t["title"] for t in theses if is_japanese(t["title"])}
    path = CLEAN / "translations.json"
    out = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    todo = sorted(s for s in src if s not in out)
    if todo:
        import os, shutil
        # torch で CUDA を初期化すると vLLM の子プロセスが落ちるので、GPU の有無は nvidia-smi の有無で見る
        if not shutil.which("nvidia-smi"):
            sys.exit("GPU がない機械では動かさない。研究室のサーバーで実行する。")
        os.environ.setdefault("VLLM_WORKER_MULTIPROC_METHOD", "spawn")
        os.environ["PATH"] = str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
        import vllm
        from vllm import LLM, SamplingParams
        llm = LLM(model=MODEL, trust_remote_code=True, max_model_len=4096, gpu_memory_utilization=0.90)
        sp = SamplingParams(temperature=0, max_tokens=1536, stop=["<|plamo:tag|>", "<|plamo:bos|>"])
        res = llm.generate([PROMPT.format(src=s) for s in todo], sp)
        for s, r in zip(todo, res):
            out[s] = r.outputs[0].text.strip()
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        (CLEAN / "translations_meta.json").write_text(json.dumps({
            "model": MODEL, "vllm": vllm.__version__, "date": datetime.now().isoformat(timespec="seconds"),
            "decoding": "greedy (temperature=0)", "prompt": "PFML3, source lang=ja, target lang=en", "n": len(out),
            "note": "Built with PLaMo. 訳文は PLaMo 3 Translate の出力"}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"訳す対象 {len(src)}、今回訳した {len(todo)}")
    for s in todo[:6]:
        print(" ", s[:50], "→", out[s][:100])


if __name__ == "__main__":
    main()
