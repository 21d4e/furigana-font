# words where people read otherwise than the teaching data, by word: Wikipedia, GSD and PUD only (KWDLC stays for measuring)
import sys,json,collections
import os; G=os.environ['GSUB']; sys.path[:0]=[G+'/check',G+'/common',G+'/data']  # GSUB: the gsub/ folder of main
from kana import canon; from other_text import teacher,words; from rules import is_han
from score_text import verdict,spoken
D=collections.defaultdict(collections.Counter); E={}
for p in ('build/wiki','build/genre/news-gsd','build/genre/news-pud'):
    for g,toks in teacher(p):
        if toks is None: continue
        t=g['t']
        for a,b,gold,said in words(g['g'],toks):
            s=t[a:b]
            if not any(map(is_han,s)): continue
            v=verdict(said,gold); k=(s,said)
            D[k][gold[0] if isinstance(gold,(list,tuple)) else str(gold)]+=1
            if v=='wrong': D[k]['!wrong']+=1; E.setdefault(k,[]).append((t[max(0,a-12):a]+'['+s+']'+t[b:b+12]))
T=collections.defaultdict(collections.Counter)
for f in ('labelled','wikipedia','cc','novel-taught'):
    for l in open(f'build/clean6/{f}.jsonl'):
        w=r=''
        for c,k,first in json.loads(l)['s']+[['','',1]]:
            if first and w: T[w][r]+=1; w=r=''
            w+=c; r+=k if any(map(is_han,c)) else c
json.dump({w:dict(c) for w,c in T.items()},open('build/review5src/taught.json','w'),ensure_ascii=False)
R=[]
for (s,said),c in D.items():
    bad=c.pop('!wrong',0); n=sum(c.values())
    if bad>=2 and bad/n>=.3: R.append((T[s].get(said,0),s,said,bad,n,c.most_common(3),dict(T[s].most_common(4)),E[s,said][:3]))
R.sort(key=lambda x:-x[0]*x[3]/x[4]); print(len(R)); json.dump(R,open('build/review5src/people.json','w'),ensure_ascii=False)
for x in R[:110]: print(x[0],x[1],x[2],f'{x[3]}/{x[4]}',x[5],'| taught',x[6])
