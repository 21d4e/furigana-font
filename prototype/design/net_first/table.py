import sys,os,pickle
os.environ['ALONE']='1'; sys.path[:0]=['gsub/rnn','gsub/common']
import numpy as np, answers as A
N='build/net-only/'; d=pickle.load(open(N+'table.pkl','rb')); f=np.load(N+'dev.npz'); c=np.load(N+'counts.npz')
raw=A.index(d['table']); d['table']=A.choose(d,{k:c[k] for k in c.files}); fin=A.index(d['table']); top=d['cand'].shape[1]
for name in ('cc','wiki','tatoeba'):
    win,y,rule,view=(f[f'{name}.{k}'] for k in ('win','y','rule','view'))
    st=A.states(d,win)
    for tag,says in (('table, net answers (.6)',raw),('table, counted answers (font)',fin)):
        g=np.array([says[k].get((r,*s),top) if k in says else top for k,r,s in zip(win[:,A.W].tolist(),rule.tolist(),st.tolist())])
        for v,t in ((0,'whole line'),(1,'Chromium')):
            m=view==v; w=((g!=y)&(g!=top))[m].mean(); b=(g==top)[m].mean(); print(f'{name} {t} {tag:32} {w:.2%}/{b:.2%} cost {w+b/4:.2%}')
