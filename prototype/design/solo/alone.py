import sys; sys.path[:0]=['gsub','gsub/corrections']
import numpy as np, torch
from torch.nn import functional as F
from network import load_net
from places import read_places
torch.set_num_threads(1)
S='/tmp/claude-0/s/437494147947/scratchpad/solo/'
net,_=load_net('build/net/numbering.npz',S+'net.pt'); net.eval()
for name in ('cc','wiki','tatoeba','wordsdev'):
    win,y,rule,view=read_places(S+'dev.npz:'+name); top=24; P=[]
    with torch.no_grad():
        for k in range(0,len(win),16384):
            w=torch.from_numpy(win[k:k+16384]).long(); P.append(F.softmax(net(w,torch.full((len(w),),top)),-1).max(-1))
    p=np.concatenate([a.values.numpy() for a in P]); j=np.concatenate([a.indices.numpy() for a in P])
    for v,t in enumerate(('line','Chromium')):
        m=view==v; Y=y[m]
        print(name,t,'| always answers',f'{np.mean(j[m]!=Y):.2%}',*(f'| >{c} {np.mean((j[m]!=Y)&(p[m]>c)):.2%} / {np.mean(p[m]<=c):.2%}' for c in (.6,.75,.85)))
