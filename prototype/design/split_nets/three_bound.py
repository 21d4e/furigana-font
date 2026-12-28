"""How much can a longer look help? The networks themselves, shown only 1, 2, 3 or 4 characters a side.  usage: bound.py folder a.pt,b.pt"""
import sys
import numpy as np, torch
sys.path.insert(0,'gsub/net-only')
import train as R
from torch.nn import functional as F
N,nets=sys.argv[1:]; torch.set_num_threads(4)
cand=torch.from_numpy(np.load(N+'/numbering.npz')['cand']).long(); nets=[R.load(p,cand) for p in nets.split(',')]
f=np.load(N+'/dev.npz')
C=(.6,.67,.75,.82)
for far in (1,2,3,4):
    out=np.zeros((2,len(C),2))
    for n in ('cc','wiki','tatoeba'):
        w=torch.from_numpy(f[n+'.win']).long(); y,view=f[n+'.y'],f[n+'.view']
        for j in range(9):
            if abs(j-4)>far: w[:,j]=torch.where(w[:,j]>0,1,w[:,j])
        with torch.no_grad(): p=[F.softmax(sum(m(w[k:k+16384]) for m in nets)/len(nets),-1).max(-1) for k in range(0,len(w),16384)]
        v=torch.cat([x.values for x in p]).numpy(); g=torch.cat([x.indices for x in p]).numpy()
        for q in (0,1):
            m=view==q; out[q]+=[[((v>c)&(g!=y))[m].mean(),(v<=c)[m].mean()] for c in C]
    out/=3
    for q,t in enumerate(('whole line','Chromium  ')): print(far,'a side,',t,'  '.join(f'{c}: {a:.2%} / {b:.2%}' for c,(a,b) in zip(C,out[q])),flush=True)
