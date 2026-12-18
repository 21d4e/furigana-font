"""usage: gen_lattice.py dic.bin mdl.bin feats log2_weights [--names]
Tables for lattice.c: every JMdict written form and reading (and JMnedict names with --names) as word hashes,
and made-up int16 weights. The hash must match mix() in lattice.c."""
import random
import struct
import sys

from jamdict import Jamdict

M = 0xFFFFFFFF


def mix(h):
    h ^= h >> 16
    h = (h * 0x7FEB352D) & M
    h ^= h >> 15
    h = (h * 0x846CA68B) & M
    h ^= h >> 16
    return h


def word_hash(w):
    h = 0x9E3779B9
    for c in w:
        h = mix(h ^ ord(c))
    return h or 1


dic_path, mdl_path, feats, logw = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
jam = Jamdict()
words = set()
with jam.jmdict.ctx() as ctx:
    for (form,) in ctx.execute("SELECT text FROM Kanji"):
        words.add(form)
    for (form,) in ctx.execute("SELECT text FROM Kana"):
        words.add(form)
if "--names" in sys.argv:
    with jam.jmnedict.ctx() as ctx:
        for (form,) in ctx.execute("SELECT text FROM NEKanji"):
            words.add(form)
words = {w for w in words if 2 <= len(w) <= 8}
nslots = 1
while nslots < 2 * len(words):
    nslots *= 2
slots = [0] * nslots
for w in words:
    h = word_hash(w)
    k = h & (nslots - 1)
    while slots[k] and slots[k] != h:
        k = (k + 1) & (nslots - 1)
    slots[k] = h
with open(dic_path, "wb") as f:
    f.write(struct.pack("<I", nslots) + struct.pack(f"<{nslots}I", *slots))
rnd = random.Random(1)
nw = 1 << logw
with open(mdl_path, "wb") as f:
    f.write(struct.pack("<II", feats, nw))
    f.write(rnd.randbytes(2 * nw))
print(f"words={len(words)} slots={nslots} dic={4 + 4 * nslots} bytes, weights={nw} ({2 * nw} bytes), feats={feats}")
