"""The engine as a font would use it, scored as gsub/check/compare_texts.py scores fonts: wrong / bare, % of the kanji.
usage: score.py tiny-cli model.bin[,model.bin...] name=texts.jsonl[:from[:to]] ...        with FONT=font.ttf: that font beside them
       score.py same tiny-cli model.bin small.pt numbering.npz places.npz:name: the 8-bit engine against the network as trained"""

import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

G = os.environ.get("ML", "gsub/ml") + "/.."
sys.path[:0] = [G + "/common", G + "/check"]


def same(cli, model, net, numbering, places):
    import numpy as np
    import torch

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import nets

    z = np.load(numbering)
    cand = torch.from_numpy(z["cand"]).long()
    n = nets.KINDS["small"](cand)
    n.load_state_dict(torch.load(net, weights_only=True)["net"])
    path, name = places.rsplit(":", 1)
    f = np.load(path)
    at = np.random.default_rng(0).permutation(len(f[name + ".y"]))[:60000]
    win, y = f[name + ".win"][at].astype(int), f[name + ".y"][at]
    with torch.no_grad():
        p = torch.softmax(n(torch.from_numpy(win)), -1)
        sure, says = (x.numpy() for x in p.max(-1))
    code = np.array([0, 0xFFFFF] + [ord(str(c)) for c in z["chars"]])[win]
    order = [nets.W] + nets.PLACES
    out = subprocess.run([cli, model, "one"], input="\n".join(" ".join(map(str, r)) for r in code[:, order]), capture_output=True, text=True, check=True).stdout.split("\n")
    kana = z["kana"]
    alike = shown = 0
    gap, bad = [], np.zeros((2, 2))
    for line, own, s, w, r in zip(out, win[:, nets.W], sure, says, y):
        text, span, e = line.split("\t")
        e, want = float(e), str(kana[cand[own, w]])[1:]
        got = "~" if span == "0" else text + (f"/{span}" if int(span) > 1 else "")
        alike += got == want.replace("?", "")
        shown += (e > 0.75) == (s > 0.75)
        gap.append(abs(e - s))
        right = str(kana[cand[own, r]])[1:] if r >= 0 else None
        bad += [[s > 0.75 and want != right, s <= 0.75], [e > 0.75 and got != right, e <= 0.75]]
    print(f"{len(at)} places: same best reading {alike / len(at):.3%}, same decision to show it {shown / len(at):.3%}, sureness differs by {np.mean(gap):.4f} on average")
    print("wrong / bare: as trained {:.2%} / {:.2%}, 8-bit engine {:.2%} / {:.2%}".format(*(bad / len(at)).ravel()))


def main(cli, models, *texts):
    from rules import load
    from views import chromium_runs

    models = models.split(",")
    whole = cuts = have = None
    if os.environ.get("FONT"):
        from reader import reader

        whole, cuts, have = reader(os.environ["FONT"])
    if have is None:
        from fontTools.ttLib import TTFont

        have = set(TTFont(G + "/../build/SawarabiMincho-Regular.ttf").getBestCmap())

    def ask(model, lines):
        out = subprocess.run([cli, model], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True).stdout.split("\n")
        return [x.split("\t") for x in out]

    print("wrong / bare, %".ljust(30) + "".join(m.rsplit("/", 1)[-1][:-4].rjust(16) for m in models + [os.environ.get("FONT", "")] * bool(cuts)))
    for a in texts:
        name, path = a.split("=")
        path, *cut = path.split(":")
        data = load(path)[slice(*[int(x) if x else None for x in [*cut, ""][:2]])]
        for view in ("line", "Chromium"):
            parts = [(t, lab, [(0, len(t))] if view == "line" else chromium_runs(t)) for t, lab in data]
            lines = [t[a:b] for t, _, cs in parts for a, b in cs]
            right = [lab[a:b] for _, lab, cs in parts for a, b in cs]
            with ThreadPoolExecutor(2) as pool:
                said = list(pool.map(lambda m: ask(m, lines), models))
            if cuts:
                said.append([whole(t) for t in lines])
            cells = []
            for got in said:
                c = Counter()
                for t, lab, g in zip(lines, right, got):
                    for ch, x, r in zip(t, lab, g):
                        if x is not None and ord(ch) in have:
                            c["bare" if r in (None, "?") else "right" if r == x else "wrong"] += 1
                cells.append(f"{100 * c['wrong'] / c.total():.2f} / {100 * c['bare'] / c.total():.2f}")
            print(f"{name}, {view} ({c.total()})".ljust(30) + "".join(x.rjust(16) for x in cells), flush=True)


if __name__ == "__main__":
    same(*sys.argv[2:]) if sys.argv[1] == "same" else main(*sys.argv[1:])
