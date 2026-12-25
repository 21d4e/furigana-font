"""Let an open language model choose the reading of a word from a list, as a decision model does: one pass, no text written, a probability for each choice.

usage: decide.py MODEL.gguf pick.jsonl out.jsonl how [wrong=400 right=400]
how: letters (which of A, B, C ... comes next; the list is shuffled) or kana (how likely each reading itself is after the question).
Places are drawn apart from where Mecari is wrong and where it is right; decide_eval.py weighs them back."""

import json
import random
import sys
import time

import numpy as np
import llama_cpp as L
from llama_cpp import Llama

model, src, out, how, *opt = sys.argv[1:]
opt = dict(x.split("=") for x in opt)
rows = [json.loads(x) for x in open(src, encoding="utf-8")]
random.seed(7)
rows = [r for r in rows if r["b"] - r["a"] < 9]
part = []
for ok, n in ((False, int(opt.get("wrong", 400))), (True, int(opt.get("right", 400)))):
    xs = [r for r in rows if r["ok"] == ok]
    ys = random.sample(xs, min(n, len(xs)))
    part += [r | {"of": len(xs)} for r in ys]
random.shuffle(part)  # so that a run cut short is still a fair sample
llm = Llama(model, n_ctx=1024, n_batch=1024, n_ubatch=512, n_threads=int(opt.get("threads", 4)), n_threads_batch=int(opt.get("threads", 4)), flash_attn=True, verbose=False)
tok = lambda s: llm.tokenize(s.encode(), add_bos=False, special=True)  # noqa: E731
CHAT = {"sarashina": ("<|user|>", "</s><|assistant|>"), "Qwen": ("<|im_start|>user\n", "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"), "llm-jp": ("<|start|>user<|message|>", "<|end|><|start|>assistant<|channel|>final<|message|>")}
HEAD, TAIL = next(v for k, v in CHAT.items() if k in model.rsplit("/", 1)[1])
EXAMPLES = [("彼の家は町の外れにある。", "町", ["ちょう", "まち"], 1), ("昨日、駅前の市場で魚を買った。", "市場", ["しじょう", "いちば"], 1), ("その件は行った調査の結果を見て決める。", "行った", ["おこなった", "いった"], 0), ("彼は人気のない道を歩いた。", "人気", ["にんき", "ひとけ"], 1)]
last = []
batch = L.llama_batch_init(1024, 0, 1)
VOCAB = llm.n_vocab()


def logits(ids, start):
    """log-probabilities after each position from `start`; the part shared with the call before is not computed again"""
    global last
    k = 0
    while k < min(len(ids) - 1, len(last), start) and ids[k] == last[k]:
        k += 1
    L.llama_memory_seq_rm(L.llama_get_memory(llm.ctx), 0, k, -1)
    batch.n_tokens = len(ids) - k
    for i, t in enumerate(ids[k:]):
        batch.token[i], batch.pos[i], batch.n_seq_id[i], batch.logits[i] = t, k + i, 1, k + i >= start
        batch.seq_id[i][0] = 0
    assert L.llama_decode(llm.ctx, batch) == 0
    last = ids
    x = np.stack([np.ctypeslib.as_array(L.llama_get_logits_ith(llm.ctx, i - k), (VOCAB,)).astype(np.float32) for i in range(start, len(ids))])
    x -= x.max(1, keepdims=True)
    return x - np.log(np.exp(x).sum(1, keepdims=True))


def cut(t, a, b):
    i, j = max(0, a - 40), min(len(t), b + 25)
    return t[i:a] + "【" + t[a:b] + "】" + t[b:j]


END = "<|im_end|>\n" if "im_start" in HEAD else "</s>" if HEAD == "<|user|>" else "<|end|>"
TELL = "文の中の【】の語の読みを、" + ("候補から選び、記号だけで" if how == "letters" else "ひらがなだけで") + "答えてください。\n"


def ask(t, a, b, cands=()):
    return HEAD + cut(t, a, b) + "".join(f"\n{x}. {c}" for x, c in zip("ABCDEFGH", cands)) + TAIL


SHOTS = "".join(ask(t, t.index(w), t.index(w) + len(w), c if how == "letters" else ()) + ("ABC"[k] if how == "letters" else c[k]) + END for t, w, c, k in EXAMPLES)
SHOTS = tok(SHOTS.replace(HEAD, HEAD + TELL, 1))


def letters(r):
    order = random.sample(range(len(r["c"])), len(r["c"]))
    ids = SHOTS + tok(ask(r["t"], r["a"], r["b"], [r["c"][i] for i in order]))
    x = logits(ids, len(ids) - 1)[-1]
    s = np.zeros(len(order))
    for x1, i in zip("ABCDEFGH", order):
        s[i] = x[tok(x1)[-1]]
    return s


def kana(r):
    base = SHOTS + tok(ask(r["t"], r["a"], r["b"]))
    p = []
    for c in r["c"]:
        y = tok(c + END.strip())
        x = logits(base + y, len(base) - 1)
        p.append(float(sum(x[i, t] for i, t in enumerate(y))))
    return np.array(p)


t0 = time.time()
with open(out, "w", encoding="utf-8") as f:
    for n, r in enumerate(part):
        s = {"letters": letters, "kana": kana}[how](r)
        f.write(json.dumps(r | {"s": [round(float(x), 3) for x in s]}, ensure_ascii=False) + "\n")
        if n % 50 == 49:
            f.flush()
            print(n + 1, f"{time.time() - t0:.0f}s", flush=True)
        if time.time() - t0 > float(opt.get("seconds", 1e9)):
            break
