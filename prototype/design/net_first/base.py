# what the fuller network-only table shows at every place we know the reading of
import sys,os,pickle
os.environ['ALONE']='1'; sys.path[:0]=['gsub/rnn','gsub/common']
import numpy as np, answers as A
from forked import forked
N='build/net-only/'; d=pickle.load(open(N+'table.pkl','rb')); c=np.load(N+'counts.npz'); fin=A.index(A.choose(d,{k:c[k] for k in c.files})); top=d['cand'].shape[1]
out={}
for file in ('dev','words','texts'):
    f=np.load(N+file+'.npz')
    for n in sorted({k.split('.')[0] for k in f.files}):
        win,y,view=f[n+'.win'],f[n+'.y'],f[n+'.view']
        if n in ('names','real'): k=view==0; win,y,view=win[k],y[k],view[k]
        def job(p):
            w=win[p::12]; st=A.states(d,w)
            return np.array([fin[k].get((top,*x),top) if k in fin else top for k,x in zip(w[:,A.W].tolist(),st.tolist())],np.int8)
        g=np.empty(len(y),np.int8)
        for p,r in enumerate(forked(job,12,3)): g[p::12]=r
        t=('dev-' if file=='dev' else '')+n
        out|={t+'.win':win,t+'.y':y.astype(np.int8),t+'.view':view,t+'.g':g}
        print(t,len(y),f'wrong {np.mean((g!=y)&(g!=top)):.2%} bare {np.mean(g==top):.2%}',flush=True)
np.savez(os.environ['OUT'],top=top,**out)
