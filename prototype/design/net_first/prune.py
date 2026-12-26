# keep the network's answer where no example was counted
import sys,os,pickle
os.environ['ALONE']='1'; sys.path[:0]=['gsub/rnn','gsub/common']
import numpy as np, answers as A
N='build/net-only/'; f=np.load(N+'dev.npz'); c=np.load(N+'counts.npz'); c={k:c[k] for k in c.files}
sets=[(n,*(f[f'{n}.{k}'] for k in ('win','y','rule','view'))) for n in ('cc','wiki','tatoeba')]
d0=pickle.load(open(N+'table.pkl','rb')); top=d0['cand'].shape[1]; st=[A.states(d0,s[1]) for s in sets]
def cells(n): 
    keys=np.unique(np.concatenate([c[s+'.key']>>5 for s in A.WEIGHTS])); return set(keys.tolist())
C=cells(0); raw=A.index(d0['table'])
code=lambda k,r,a,b: (((k<<5|r)<<7|a)<<7)|b
def show(tag,says):
    r=[]
    for (n,win,y,rule,view),s in zip(sets,st):
        g=np.array([says[k].get((q,*x),top) if k in says else top for k,q,x in zip(win[:,A.W].tolist(),rule.tolist(),s.tolist())])
        for v in (0,1):
            m=view==v; w=((g!=y)&(g!=top))[m].mean(); b=(g==top)[m].mean(); r.append(f'{w:.2%}/{b:.2%} ({w+b/4:.2%})')
    print(f'{tag:26}',*r,sum(map(len,says.values())),'answers',flush=True)

from collections import defaultdict
L,R,K=defaultdict(float),defaultdict(float),defaultdict(float)
for n,w in A.WEIGHTS.items():
    for x,m in zip((c[n+'.key']>>5).tolist(),(c[n+'.n']*w).tolist()):
        k,a,b=x>>19,(x>>7)&127,x&127; L[k,a]+=m; R[k,b]+=m; K[k]+=m
fin=A.index(A.choose(d0,c)); U=[]
for k,v in raw.items():
    for (r,a,b),j in v.items():
        if code(k,r,a,b) not in C: U.append((L[k,a]*R[k,b]/max(K[k],1),k,r,a,b,j))
U.sort(reverse=True); e=np.array([u[0] for u in U])
print('cc line, cc Chromium, wiki line, wiki Chromium, tatoeba line, tatoeba Chromium: wrong/bare (cost)')
for th in (3,1,.5,.25,.1,.03):
    u={k:dict(v) for k,v in fin.items()}; n=int((e>=th).sum())
    for _,k,r,a,b,j in U[:n]: u.setdefault(k,{})[r,a,b]=j
    show(f'expected >= {th}: +{n}',u)
