import sys,os,pickle
os.environ['ALONE']='1'; sys.path[:0]=['gsub/rnn','gsub/common']
import numpy as np, torch, answers as A
from collections import Counter
from torch.nn import functional as F
from network import load_net,W
N='build/net-only/'; f=np.load(N+'words.npz'); m=f['han.view']==0; win,y,rule=(f['han.'+k][m][:40000] for k in ('win','y','rule'))
torch.set_num_threads(2); net,z=load_net(N+'numbering.npz',N+'net.pt'); net.eval(); top=net.cand.shape[1]
def probs(w):
    with torch.no_grad(): return np.concatenate([F.softmax(net(torch.from_numpy(w[k:k+16384]).long(),torch.from_numpy(rule[k:k+16384]).long()),-1).numpy() for k in range(0,len(w),16384)])
p=probs(win); s,g=p.max(1),p.argmax(1); w2=win.copy()
for j in (0,1,7,8): w2[:,j]=np.where(w2[:,j]>0,1,w2[:,j])
p2=probs(w2); s2,g2=p2.max(1),p2.argmax(1)
d=pickle.load(open(N+'table.pkl','rb')); c=np.load(N+'counts.npz'); st=A.states(d,win); raw=A.index(d['table']); fin=A.index(A.choose(d,{k:c[k] for k in c.files}))
look=lambda t:np.array([t[k].get((r,*x),top) if k in t else top for k,r,x in zip(win[:,W].tolist(),rule.tolist(),st.tolist())])
r,h=look(raw),look(fin)
for tag,a in (('net .6',np.where(s>.6,g,top)),('net, 2 a side .6',np.where(s2>.6,g2,top)),('table, network answers',r),('table, counted',h)): print(f'{tag:26} wrong {np.mean((a!=y)&(a!=top)):.2%} bare {np.mean(a==top):.2%}')
nk=(win[:,:W]>0).sum(1)+(win[:,W+1:]>0).sum(1); 
for n in (0,1,2,3): 
    q=nk==n; print('letters',n+1,q.sum(),'bare: network',f'{np.mean(np.where(s>.6,0,1)[q]):.1%}','table',f'{np.mean((r==top)[q]):.1%}','counted',f'{np.mean((h==top)[q]):.1%}')
# cells of the bare ones: what else is in them
N_=Counter(); keys={}
for x in A.WEIGHTS:
    for k,n in zip((c[x+'.key']).tolist(),c[x+'.n'].tolist()): keys.setdefault(k>>5,{}); keys[k>>5][x,k&31]=n
ch=[str(x) for x in z['chars']]; kana=[str(x)[1:] for x in z['kana']]; cand=z['cand']
B=np.flatnonzero((h==top)&(s>.9)&(g==y)); print('bare though the network is sure and right:',len(B),'of',len(y))
for i in np.random.default_rng(1).choice(B,16,False):
    k=int(win[i,W]); code=(((k<<5|int(rule[i]))<<7|int(st[i,0]))<<7)|int(st[i,1]); t=Counter(); by=Counter()
    for (x,q),n in keys.get(code,{}).items(): t[kana[cand[k][q]] if q<top and cand[k][q]>=0 else '-']+=n; by[x]+=n
    print(''.join(ch[v-2] if v>1 else '' for v in win[i]),ch[k-2],kana[cand[k][y[i]]],'state',st[i].tolist(),'cell',dict(t.most_common(4)),dict(by.most_common(3)))
