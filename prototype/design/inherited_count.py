"""How often the teaching text has the inherited mistakes nobody looked at.  usage: inherited_count.py dir   (dir/inh.pkl from inherited_kinds.py -> dir/inh.json)"""
import sys,json,pickle,re
sys.path[:0]=['design','feasibility/distill']
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from distill import is_han,load
from genre_text import hira
from kana import canon
Q=sys.argv[1]
S,O=pickle.load(open(Q+'/inh.pkl','rb')); rv={(x['w'],x['r']) for x in json.load(open('build/review.json'))['rows']}
K={k:v for k,v in S.items() if k not in rv and len(v)>=2 and len(v)>=O[k]}
rx=re.compile('|'.join(sorted({re.escape(w) for w,_ in K},key=len,reverse=True)))
def go(p):
    n=Counter(); ex=defaultdict(list)
    for t,lab in load(p,*([130000] if 'labelled' in p else [])):
        for m in rx.finditer(t):
            r=''.join((lab[i] or '') if is_han(t[i]) else hira(t[i]) for i in range(*m.span())).replace('~','').replace('/','')
            k=m[0],r; n[k]+=1
            if len(ex[k])<3: ex[k].append((t[max(0,m.start()-12):m.start()],t[m.end():m.end()+12]))
    return n,dict(ex)
n=Counter(); ex=defaultdict(list)
with ProcessPoolExecutor(4) as e:
    for a,b in e.map(go,['build/clean/labelled.jsonl','build/clean/wikipedia.jsonl','build/clean/cc.jsonl','build/clean/novel-taught.jsonl']):
        n.update(a); [ex[k].extend(v) for k,v in b.items()]
out=[]
for (w,r),v in sorted(K.items(),key=lambda x:-len(x[1])):
    al={x:c for (a,x),c in n.items() if a==w}; g=Counter(hira(x[0]).replace('ー','う') for x in v).most_common(2)
    me=sum(c for x,c in al.items() if canon(x)==canon(r))
    out.append((w,r,g,len(v),O[w,r],me,sum(al.values()),[y for x in al if canon(x)==canon(r) for y in ex[w,x]][:4],[x[1:] for x in v[:2]]))
    print(w,r,'→',g[0][0],'people differ',len(v),'agree',O[w,r],'| taught so',me,'of',sum(al.values()),'/'.join(a[-4:]+'['+w+']'+b[:4] for a,b in out[-1][7][:2]))
json.dump(out,open(Q+'/inh.json','w'),ensure_ascii=False)
