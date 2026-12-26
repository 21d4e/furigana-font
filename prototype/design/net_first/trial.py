"""One trial of the network that reads alone: other sizes, other learning, or left and right multiplied. Dev cost after every second epoch.
usage: trial.py name epochs key=value ...   keys: EMB STATE WIDE BATCH LR DROP JOINT MASK DECAY"""
import os,sys,time
S=os.environ['S']; sys.path[:0]=[S+'/ruby-wt/gsub/rnn',S+'/ruby-wt/gsub/common']; os.chdir(S+'/ruby-wt'); os.environ['ALONE']='1'
import numpy as np, torch, network as M
from torch import nn; from torch.nn import functional as F
name,epochs,*kv=sys.argv[1:]; o=dict(DROP=0.,JOINT=0,LR=.006,DECAY=0.)
for x in kv:
    k,v=x.split('='); v=float(v) if '.' in v else int(v)
    if k in ('DROP','JOINT','LR','DECAY'): o[k]=v
    else: setattr(M,k,v)
epochs=int(epochs); torch.set_num_threads(int(os.environ.get('THREADS',4))); torch.manual_seed(0); rng=np.random.default_rng(0)
N='build/net-only/'
class Net(M.Net):
    def feats(self,k,own,near):
        e,h=self.emb(near),None
        if self.training and o['DROP']: e=F.dropout(e,o['DROP'])
        for j in range(M.W-1,-1,-1): h=self.cell(k,e[:,j],h)
        f=F.relu(self.mix[k](h)+self.own[k](self.emb(own)))
        return F.dropout(f,o['DROP'],self.training) if o['DROP'] else f
    def forward(self,win,rule):
        W=M.W; c=self.cand[win[:,W]]; q=c.clamp(min=0)
        a,b=self.feats(0,win[:,W],win[:,W-1-torch.arange(W)]),self.feats(1,win[:,W],win[:,W+1:])
        if o['JOINT']: s=(self.out[0](q)@(a+b+a*b)[:,:,None])[...,0]+self.bias(q)[...,0]; return s.masked_fill(c<0,-1e9)
        s=[((self.out[k](q)@f[:,:,None])[...,0]+self.bias(q)[...,0]/2).masked_fill(c<0,-1e9) for k,f in ((0,a),(1,b))]
        s=[(x-x.max(-1,keepdim=True).values)/M.STEP for x in s]
        if not self.training: s=[x.round().clamp(min=1-M.LEVELS) for x in s]
        return ((s[0].clamp(min=-1e6)+s[1].clamp(min=-1e6))*M.STEP).masked_fill(c<0,-1e9)
z=np.load(N+'numbering.npz'); cand=torch.from_numpy(z['cand']).long(); net=Net(cand,int(cand.max())+1); top=cand.shape[1]
want=dict(texts=dict(tatoeba=400000,wiki=700000,cc=600000,novels=400000,newcc=400000,newwiki=300000),words=dict(words=400000,names=-200000,real=-300000,han=-150000))
parts=[]
for file,sets in want.items():
    f=np.load(N+file+'.npz')
    for s,many in sets.items():
        w,y=f[s+'.win'],f[s+'.y']
        if many<0: k=f[s+'.view']==0; w,y=w[k],y[k]
        parts.append((abs(many),torch.from_numpy(w),torch.from_numpy(y),rng.permutation(len(y))))
f=np.load(N+'dev.npz'); dev=[(n,torch.from_numpy(f[n+'.win']),f[n+'.y'],f[n+'.view']) for n in ('cc','wiki','tatoeba')]
def test():
    net.eval(); r=[]; tot=0
    with torch.no_grad():
        for n,w,y,v in dev:
            p=np.concatenate([F.softmax(net(w[k:k+16384].long(),None),-1).numpy() for k in range(0,len(w),16384)]); s,g=p.max(1),p.argmax(1); show=s>.75
            for q in (0,1):
                m=v==q; a,b=(show&(g!=y))[m].mean(),(~show)[m].mean(); r.append(f'{a:.2%}/{b:.2%}'); tot+=a+b/4
    net.train(); return f'cost {tot/6:.3%} | '+' '.join(r)
opt=torch.optim.AdamW(net.parameters(),lr=o['LR'],weight_decay=o['DECAY']); size=sum(p[0] for p in parts); B=M.BATCH; steps=epochs*(size//B)
sched=torch.optim.lr_scheduler.LambdaLR(opt,lambda k:1-.95*min(1,k/steps)); W=M.W
print(name,kv,sum(p.numel() for p in net.parameters())//1000,'k weights',flush=True)
for e in range(epochs):
    t0=time.time(); run=0; X,Y=[],[]
    for many,w,y,order in parts:
        at=torch.from_numpy(np.take(order,np.arange(e*many,(e+1)*many),mode='wrap')); X.append(w[at]); Y.append(y[at])
    X,Y=torch.cat(X),torch.cat(Y); net.train(); mixed=torch.randperm(size)
    for k in range(0,size-B+1,B):
        at=mixed[k:k+B]; x,y=X[at].long(),Y[at].long()
        x=torch.where((torch.rand(x.shape)<M.MASK)&(torch.arange(2*W+1)!=W)&(x>0),1,x)
        p,ok=F.log_softmax(net(x,None),-1),cand[x[:,W]]>=0; doubt=-(p*ok).sum(-1)/ok.sum(-1)
        loss=torch.where(y<0,doubt.clamp(max=20),-p.gather(1,y.clamp(min=0)[:,None])[:,0]).mean()
        opt.zero_grad(set_to_none=True); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(),1.); opt.step(); sched.step(); run+=float(loss.detach())
    print(f'{name} epoch {e+1} {time.time()-t0:.0f}s loss {run/(size//B):.4f}',test() if e%2 or e==epochs-1 else '',flush=True)
torch.save(net.state_dict(),f'{S}/arch/{name}.pt')
