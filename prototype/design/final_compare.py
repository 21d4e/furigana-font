"""Where three analyzers and three fonts read the final test's words differently.  usage: final_compare.py dir (holds read.json; writes rows.json)"""
import sys,json,re
from collections import Counter,defaultdict
F=sys.argv[1]; S=F+'/..'
sys.path[:0]=[S+'/ruby-wt/gsub/common',S+'/ruby-wt/gsub/check']
from reader import reader
from rules import is_han
from kana import canon
D=json.load(open(F+'/read.json'))
R={n:reader(p)[0] for n,p in (('default',S+'/ruby-wt/build/rules/corrected.ttf'),('only7',S+'/arch7/only7.ttf'),('net7',S+'/arch7/even7.ttf'))}
K=('mecari','sudachi','unidic')
def cuts(ws):
    c=[0]
    for w,_ in ws: c.append(c[-1]+len(w))
    return c
rows=[]; stat=defaultdict(Counter)
for n,d in enumerate(D):
    t=d['t']; C={k:cuts(d[k]) for k in K}; assert all(c[-1]==len(t) for c in C.values()),(t,)
    common=sorted(set.intersection(*(set(c) for c in C.values())))
    f={k:g(t) for k,g in R.items()}
    for a,b in zip(common,common[1:]):
        w=t[a:b]
        if not any(map(is_han,w)): continue
        rd={}
        for k in K:
            i=[j for j,x in enumerate(C[k][:-1]) if a<=x<b]; parts=[d[k][j] for j in i]
            rd[k]=''.join(r if re.search('[ぁ-ゖ]',r) else x for x,r in parts)
        for k in R:
            o=''; 
            for i in range(a,b):
                g=f[k][i]
                if is_han(t[i]):
                    if g in (None,'?'): o=None; break
                    o+='' if g=='~' else g.split('/')[0]
                else: o+=t[i]
            rd[k]=o
        h=lambda s:None if s is None else canon(''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in s))
        dig=bool(re.search('[0-9０-９A-Za-zＡ-Ｚａ-ｚ]',w)) or (a>0 and re.match('[0-9０-９]',t[a-1]) is not None)
        base={h(rd[k]) for k in K}; fonts={h(rd[k]) for k in R}-{None}
        kind='split' if len(base)>1 else 'font' if fonts-base else 'agree'
        rows.append(dict(n=n,a=a,b=b,w=w,r=rd,kind=kind,dig=dig)); stat[d['k']][kind+(' digit' if dig else '')]+=1
for k,v in stat.items(): print(k,dict(v))
json.dump(rows,open(F+'/rows.json','w'),ensure_ascii=False)
c=Counter((r['w'],*[r['r'][k] for k in K]) for r in rows if r['kind']=='split'); print(sum(c.values()),len(c),c.most_common(40))
