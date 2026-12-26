# places where the network, trained on these very texts, is sure of another reading than the one written there
import sys,os,json,collections
R=os.environ['S']+'/ruby-wt'; sys.path[:0]=[R+'/gsub/rnn',R+'/gsub/common']; os.chdir(R)
import numpy as np, torch; from torch.nn import functional as F; from network import load_net,W
torch.set_num_threads(1); N='build/net-only/'; net,z=load_net(N+'numbering.npz',N+'net.pt'); net.eval(); top=net.cand.shape[1]
ch=[str(x) for x in z['chars']]; kana=[str(x)[1:] for x in z['kana']]; cand=z['cand']; f=np.load(N+'texts.npz'); out=[]
for s in ('tatoeba','wiki','cc','novels'):
    m=(f[s+'.view']==0)&(f[s+'.y']>=0); w,y=f[s+'.win'][m],f[s+'.y'][m].astype(int); n=0
    with torch.no_grad():
        for k in range(0,len(w),8192):
            x=torch.from_numpy(w[k:k+8192]).long(); p=F.softmax(net(x,torch.full((len(x),),top)),-1).numpy(); yy=y[k:k+8192]; g=p.argmax(1); q=p[np.arange(len(yy)),yy]
            for i in np.flatnonzero((g!=yy)&(p.max(1)>.9)&(q<.05)):
                v=w[k+i]; c=int(v[W]); t=[ch[a-2] if a>1 else '' for a in v]; out.append((s,''.join(t[:W]),t[W],''.join(t[W+1:]),kana[cand[c][yy[i]]],kana[cand[c][g[i]]],round(float(q[i]),4))); n+=1
    print(s,len(w),n,flush=True)
json.dump(out,open(os.environ['S']+'/r5v/net.json','w'),ensure_ascii=False)
C=collections.Counter((o[2],o[4],o[5]) for o in out); print(len(C)); print('  '.join(f'{k}:{a}→{b} {n}' for (k,a,b),n in C.most_common(150)))
