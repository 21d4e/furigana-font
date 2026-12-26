"""Rules for exceptions on top of the network's table: how many are needed, and what do they give on unseen text?
usage: except.py base.npz least-gain purity prior"""
import os, sys, numpy as np
S=os.environ.get('S','.')
path,least,purity,prior=sys.argv[1],*map(float,sys.argv[2:5]); hold=len(sys.argv)>5
z=np.load(path); top=int(z['top']); W=4; BARE=float(os.environ.get("BARE",.25))
T=[(1,0),(0,1),(1,1),(2,0),(0,2),(2,1),(1,2),(3,0),(0,3),(2,2)]
weight=dict(cc=1,wiki=1,novels=1,tatoeba=1,newcc=1,newwiki=1,words=2,han=2,names=1,real=.5)
P=np.uint64(0x9E3779B97F4A7C15)
def key(win,t):
    l,r=T[t]; k=win[:,W].astype(np.uint64)*P; ok=np.ones(len(win),bool)
    for j in [W-1-i for i in range(l)]+[W+1+i for i in range(r)]:
        k=(k^(win[:,j].astype(np.uint64)+np.uint64(7)))*P; k^=k>>np.uint64(29); ok&=win[:,j]>1
    return k,ok
cost=lambda g,y:np.where(g==y,0,np.where(g==top,BARE,1.)).astype(np.float32)
names=list(weight); part={n:(z[n+'.win'],z[n+'.y'],z[n+'.g']) for n in names}
# one word in eight of the common ones, and a tenth of the names, are kept for the test
test={}
for n in ('han','names','real'):
    w,y,g=part[n]; h=key(np.sort(w,1),0)[0]*0; 
    s=np.zeros(len(w),np.uint64)
    for j in range(9): s+=(w[:,j].astype(np.uint64)*np.uint64(2654435761))%np.uint64(1000003)
    q=s%np.uint64(8)==0
    if hold: test[n+' (new)']=(w[q],y[q],g[q]); part[n]=(w[~q],y[~q],g[~q])
    test[n+' (taught)']=tuple(x[:300000] for x in part[n])
win=np.concatenate([part[n][0] for n in names]); y=np.concatenate([part[n][1] for n in names]).astype(np.int16); g=np.concatenate([part[n][2] for n in names]).astype(np.int16)
w=np.concatenate([np.full(len(part[n][1]),weight[n],np.float32) for n in names]); del part
sets={}
for n in ('dev-cc','dev-wiki','dev-tatoeba'):
    for v,t in ((0,'line'),(1,'Chromium')):
        m=z[n+'.view']==v; sets[n[4:]+' '+t]=(z[n+'.win'][m],z[n+'.y'][m],z[n+'.g'][m])
sets|=test; found=[]; now={k:v[2].astype(np.int16).copy() for k,v in sets.items()}; total=0
for t in range(len(T)):
    k,ok=key(win,t); at=np.flatnonzero(ok); k=k[at]; o=np.argsort(k,kind='stable'); at,k=at[o],k[o]
    first=np.flatnonzero(np.r_[True,np.diff(k)!=0]); cell=np.repeat(np.arange(len(first)),np.diff(np.r_[first,len(k)])); n=len(first)
    c0=np.bincount(cell,w[at]*cost(g[at],y[at]),n); full=np.bincount(cell,w[at],n)
    use=np.flatnonzero(c0>0); 
    if not len(use): continue
    yy=np.where(y[at]<0,31,y[at]); m=c0[cell]>0; code,inv=np.unique(cell[m].astype(np.int64)*32+yy[m],return_inverse=True); hits=np.bincount(inv,w[at][m])
    hits[code%32==31]=0; best=np.zeros(n); lab=np.full(n,top,np.int16); order=np.argsort(hits,kind='stable'); best[code[order]//32]=hits[order]; lab[code[order]//32]=(code[order]%32)
    lab[best<=0]=top; sure=best>=purity*(full+prior); lab=np.where(sure,lab,top); c1=np.where(lab==top,full*BARE,full-best); gain=c0-c1; keep=(gain>=least)&(c0>0)
    new=lab[cell]; m=keep[cell]; g[at[m]]=new[m]; total+=int(keep.sum()); kk=k[first][keep]; ll=lab[keep]
    for s,(sw,sy,_) in sets.items():
        q,ok=key(sw,t); i=np.searchsorted(kk,q).clip(max=max(len(kk)-1,0)); hit=ok&(kk[i]==q); now[s][hit]=ll[i[hit]]
    found.append((T[t],win[at[first[keep]]],ll))
    print(T[t],int(keep.sum()),'rules',int((ll==top).sum()),'hide',flush=True)
print(f'== least gain {least}, purity {purity}, prior {prior}: {total} rules')
for s,(sw,sy,sg) in sets.items():
    f=lambda g:(np.mean((g!=sy)&(g!=top)),np.mean(g==top)); a,b=f(sg),f(now[s]); print(f'{s:18} {a[0]:.2%}/{a[1]:.2%} ({a[0]+a[1]/4:.2%}) -> {b[0]:.2%}/{b[1]:.2%} ({b[0]+b[1]/4:.2%})')

if not hold:  # into the table
    import json
    q=np.load(S+'/ruby-wt/build/net-only/numbering.npz'); ch=[str(x) for x in q['chars']]; kana=[str(x)[1:] for x in q['kana']]; cand=q['cand']
    d=json.load(open(os.environ.get('TABLE',S+'/arch/u1.json'))); ex={}
    for (l,r),rows,lab in reversed(found):
        for x,j in zip(rows.tolist(),lab.tolist()):
            k=x[W]; ex.setdefault(ch[k-2],[]).append([[ch[x[W-1-i]-2] for i in range(l)],[ch[x[W+1+i]-2] for i in range(r)],'?BARE?' if j==top else kana[cand[k][j]]])
    sys.path.insert(0,S+'/arch/tree/gsub/common'); from rules import BARE as NO
    for v in ex.values():
        for e in v:
            if e[2]=='?BARE?': e[2]=NO
    d['exceptions']={k:v for k,v in ex.items() if k in d['table']}; json.dump(d,open(S+'/arch/'+os.environ.get('NAME','x'+str(least))+'.json','w'),ensure_ascii=False); print(sum(map(len,ex.values())),'written',sum(len(v) for k,v in ex.items() if k not in d['table']),'for kanji without a table')
