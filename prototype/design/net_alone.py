# the network without the rules' reading, against the rules and both together; the places no font was taught
# run from a checkout of claude/gsub-rules
import sys; sys.path.insert(0,'gsub/corrections')
import numpy as np, torch
from torch.nn import functional as F
from network import load_net, corrected
from places import read_places
torch.set_num_threads(2)
S='/tmp/claude-0/s/437494147947/scratchpad/'
net,_=load_net(S+'verify/numbering.npz',S+'verify/b006.pt'); net.eval()
R=S+'q/r5/'
for name,spec in (('web',R+'new.npz:ccdev'),('wikipedia',R+'new.npz:wikidev'),('words',R+'known.npz:wordsdev')):
    win,y,rule,view=read_places(spec); top=24
    P=[]
    with torch.no_grad():
        for k in range(0,len(win),16384):
            w=torch.from_numpy(win[k:k+16384]).long(); P.append(F.softmax(net(w,torch.full((len(w),),top)),-1).max(-1))
    p=np.concatenate([a.values.numpy() for a in P]); j=np.concatenate([a.indices.numpy() for a in P])
    both=corrected(net,win,rule)
    for v,t in enumerate(('line','Chromium')):
        m=view==v; Y=y[m]
        show=lambda g: f'{np.mean((g!=Y)&(g!=top)):.2%} / {np.mean(g==top):.2%}'
        print(name,t,m.sum(),'| rules',show(rule[m]),'| net alone, always answers',show(j[m]),'| sure>.85',show(np.where(p[m]>.85,j[m],top)),'| >.75',show(np.where(p[m]>.75,j[m],top)),'| both',show(both[m]))
