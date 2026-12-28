"""A trained small Transformer as the file the engine reads: 8-bit rows, everything about single characters worked out beforehand.
usage: export.py numbering.npz small.pt out.bin [cut 0.75]"""

import struct
import sys

import numpy as np
import torch

numbering, path, out, *rest = sys.argv[1:]
z, d = np.load(numbering), {k: v.numpy().astype(np.float64) for k, v in torch.load(path, weights_only=True)["net"].items()}
cand, kana, chars = z["cand"], [str(x) for x in z["kana"]], [ord(str(c)) for c in z["chars"]]
order = [0, 1] + [i + 2 for i in np.argsort(chars)]  # by code point, for a binary search
size, K = d["emb.weight"].shape[1], d["last.weight"].shape[0]
see = (len(d["at"]) - 1) // 2
emb, at, own = d["emb.weight"][order], d["at"], cand[order]
kanji = [i for i in range(2, len(order)) if own[i, 0] >= 0]
number = np.full(len(order), 0xFFFF, np.uint16)
number[kanji] = np.arange(len(kanji))
pairs = [p for i in kanji for p in own[i] if p >= 0]
first = np.cumsum([0] + [int((own[i] >= 0).sum()) for i in kanji]).astype("<u4")
says, span = [], []
for p in pairs:
    r = kana[p][1:]
    text, _, n = r.partition("/")
    says.append("" if r == "~" else text.rstrip("?"))
    span.append(0 if r == "~" else int(n or 1))
sections, error = [], []


def add(a):
    sections.append(np.asarray(a).tobytes())


def rows(m, top=127):
    s = np.maximum(np.abs(m).max(1), 1e-9) / top
    q = np.round(m / s[:, None])
    error.append(np.abs(q * s[:, None] - m).max() / np.abs(m).max())
    q = q.astype(np.int8)
    add(q if top == 127 else (q[:, ::2] & 15 | q[:, 1::2] << 4).astype(np.int8))  # 4 bits: two in a byte
    add(s.astype("<f4"))


utf = [s.encode() for s in says]
q, k, v = (d[n + ".weight"] for n in "qkv")
add(np.array(sorted(chars), "<u4"))
add(number.astype("<u2"))
add(first)
add(np.cumsum([0] + [len(u) for u in utf]).astype("<u4"))
add(np.frombuffer(b"".join(utf), np.uint8))
add(np.array(span, np.uint8))
add(d["bias.weight"][pairs, 0].astype("<f4"))
add(np.exp(-np.arange(257) / 16).astype("<f4"))
# softmax((q . k) / sqrt(part)): the division goes into the query
root = (size // 4) ** 0.5
add(np.concatenate([(q @ at[0] + d["q.bias"]) / root, at[0] + d["o.bias"], d["a.bias"], d["last.bias"]]).astype("<f4"))
rows(emb @ k.T)
rows(emb @ v.T)
rows(at @ k.T + d["k.bias"])
rows(at @ v.T + d["v.bias"])
rows(emb[kanji] @ q.T / root)
rows(emb[kanji])
for n in ("o", "a", "b", "last"):
    rows(d[n + ".weight"])
rows(d["out.weight"][pairs], 7)
# x + b(relu(a(x))): the bias of b goes in front of the last layer
head, body, at_byte = [], b"", 64 + 8 * len(sections)
for s in sections:
    pad = -at_byte % 4
    body, at_byte = body + b"\0" * pad, at_byte + pad
    head += [at_byte, len(s)]
    body, at_byte = body + s, at_byte + len(s)
last_bias = d["last.bias"] + d["last.weight"] @ d["b.bias"]
raw = bytearray(struct.pack("<4s5If9I", b"TFM1", len(chars), size, K, 4, see, float(rest[0]) if rest else 0.75, *[0] * 9) + struct.pack(f"<{len(head)}I", *head) + body)
where = head[2 * 8] + 4 * (4 * size)
raw[where : where + 4 * K] = last_bias.astype("<f4").tobytes()
open(out, "wb").write(raw)
print(f"{len(chars)} characters, {len(kanji)} kanji, {len(pairs)} readings; {len(raw):,} bytes; readings with a doubt mark: {sum('?' in s for s in kana)}")
