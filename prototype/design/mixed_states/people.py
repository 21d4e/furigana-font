"""Fonts against readings given by people, in words with kanji, with 95% ranges of the difference to the first font (texts drawn again).
usage: people.py prefix font.ttf font.ttf ...      prefix: as in ../other_text.py (build/web, build/genre/news-gsd)"""

import os
import sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from other_text import *
import numpy as np
prefix,*fonts=sys.argv[1:]
R={f.split('/')[-1][:-4]:reader(f)[:2] for f in fonts}
C={(k,v):Counter() for k in R for v in (0,1)}; per={k:[] for k in C}
for g,toks in teacher(prefix):
    if toks is None: continue
    t=g['t']; got={(k,v):R[k][v](t) for k,v in C}; W=[]
    for a,b,gold,_ in words(g['g'],toks):
        s=t[a:b]
        if any(map(is_han,s)) and all(is_han(c) or KANA.fullmatch(hira(c)) for c in s) and gold and all(map(KANA.fullmatch,map(hira,gold))): W.append((a,b,gold))
    for k in C:
        v=[verdict(spoken(t,got[k],a,b),gold) for a,b,gold in W]; C[k].update(v); per[k].append((len(v),v.count('wrong'),v.count('bare')))
print(prefix.split('/')[-1], sum(C[next(iter(C))].values()),'words; wrong / bare by people')
rng=np.random.default_rng(0); base=list(R)[0]
for (k,v),c in C.items():
    n=c.total(); line=f"  {k:10} {'Chromium  ' if v else 'whole line'} {c['wrong']/n:.2%} / {c['bare']/n:.2%}"
    if k!=base:
        d=np.array(per[k,v])-np.array(per[base,v]); N=np.array(per[k,v])[:,0]; q=[]
        for _ in range(400):
            i=rng.integers(0,len(d),len(d)); q.append(d[i,1:].sum(0)/N[i].sum())
        lo,hi=np.quantile(q,(.025,.975),axis=0)*100; m=d[:,1:].sum(0)/N.sum()*100
        line+=f"   against {base}: wrong {m[0]:+.2f} [{lo[0]:+.2f}, {hi[0]:+.2f}], bare {m[1]:+.2f} [{lo[1]:+.2f}, {hi[1]:+.2f}]"
    print(line)
