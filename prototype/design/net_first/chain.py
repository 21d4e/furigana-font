# where does the network-only font lose? the same places, unseen text, one step of the way at a time
import sys,os,pickle
os.environ['ALONE']='1'
sys.path[:0]=['gsub/rnn','gsub/common']
import numpy as np, torch
from torch.nn import functional as F
from network import load_net,W
torch.set_num_threads(2)
N='build/net-only/'; net,z=load_net(N+'numbering.npz',N+'net.pt'); net.eval(); top=net.cand.shape[1]
f=np.load(N+'dev.npz')
def probs(win,rule):
    out=[]
    with torch.no_grad():
        for k in range(0,len(win),16384): out.append(F.softmax(net(torch.from_numpy(win[k:k+16384]).long(),torch.from_numpy(rule[k:k+16384]).long()),-1).numpy())
    return np.concatenate(out)
def line(tag,p,y,m,extra=''):
    s,g=p.max(1),p.argmax(1); r=[]
    for th in (0,.6,.75,.9):
        show=s>th; w=(show&(g!=y))[m].mean(); b=(~show)[m].mean(); r.append(f'{w:.2%}/{b:.2%}')
    show=s>.75; c=((show&(g!=y))+.25*~show)[m].mean()
    print(f'  {tag:34}',*r,f'cost {c:.2%}',extra,flush=True)
for name in ('cc','wiki','tatoeba'):
    win,y,rule,view=(f[f'{name}.{k}'] for k in ('win','y','rule','view'))
    P={}
    P['net, 4 a side']=probs(win,rule)
    for n in (3,2,1):
        w=win.copy(); 
        # unknown (1) beyond n, but only where something stands
        for j in range(W-n): w[:,j]=np.where(w[:,j]>0,1,w[:,j]); w[:,2*W-j]=np.where(w[:,2*W-j]>0,1,w[:,2*W-j])
        P[f'net, {n} a side']=probs(w,rule)
    np.savez(os.environ['S']+f'/arch/p-{name}.npz',p=P['net, 4 a side'].astype(np.float32),y=y,view=view)
    for v,t in ((0,'whole line'),(1,'Chromium')):
        m=view==v; print(name,t,m.sum(),'kanji: wrong/bare when shown above 0, .6, .75, .9')
        for k,p in P.items(): line(k,p,y,m)
