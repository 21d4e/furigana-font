"""How few bits do the weights of the small Transformer need?  usage: bits.py places-folder small.pt     (THREADS; reads 20,000 places of each set)

each matrix is rounded row by row; "readings" is the last matrix (one row for each reading), by far the largest"""

import sys

import nets
import numpy as np
import torch

folder, path = sys.argv[1:]
torch.set_num_threads(nets.env("THREADS", 1))
cand = torch.from_numpy(np.load(folder + "/numbering.npz")["cand"]).long()
state = torch.load(path, weights_only=True)["net"]
f, dev = np.load(folder + "/dev.npz"), []
for n in ("cc", "wiki", "tatoeba"):
    at = np.random.default_rng(0).permutation(len(f[n + ".y"]))[:20000]
    dev.append((torch.from_numpy(f[n + ".win"][at]), f[n + ".y"][at], f[n + ".view"][at]))


def rounded(w, bits):
    top = 2 ** (bits - 1) - 1
    s = w.abs().amax(1, keepdim=True).clamp(min=1e-9) / top
    return torch.round(w / s).clamp(-top, top) * s


size = {k: v.numel() for k, v in state.items()}
for title, last, rest in (("as trained", 0, 0), ("8 bits", 8, 8), ("readings 4", 4, 8), ("readings 3", 3, 8), ("readings 2 (-1, 0, 1)", 2, 8), ("all 4", 4, 4), ("all 3", 3, 3)):
    new = {k: v if v.ndim < 2 or not last or k == "bias.weight" else rounded(v, last if k == "out.weight" else rest) for k, v in state.items()}
    net = nets.Small(cand)
    net.load_state_dict(new)
    bits = sum(n * (32 if not last else last if k == "out.weight" else rest) for k, n in size.items())
    print(f"{title:22} {bits / 8e6:5.2f} MB  {nets.T.test(net, dev)}", flush=True)
