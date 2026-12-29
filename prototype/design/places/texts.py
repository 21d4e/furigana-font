import sys,json
sys.path[:0]=["design","design/places","feasibility/distill"]
from collections import Counter,defaultdict
from kana import canon
D='/home/user/furigana-dataset/'
G=defaultdict(set)
for t,g,k in json.load(open('/dev/shm/pl/test.json')):
    if k=='city' and len(t)>=3 and t[-1] in '都道府県市区町村郡': G[t]|=set(g)
G={t:{canon(x) for x in g} for t,g in G.items()}; L=max(map(len,G)); han=lambda c:'一'<=c<='鿿' or c in '々〇'
bad=defaultdict(list); ok=n=0
for f in ('train/tatoeba','train/wikipedia','train/web','train/novels','train-net/web','train-net/wikipedia'):
    for no,line in enumerate(open(D+f+'.jsonl',encoding='utf-8')):
        d=json.loads(line); t=d['t']
        if not any(c in t for c in '都道府県市区町村郡'): continue
        at={0:0}; p=0
        for i,x in enumerate(d['s']): p+=len(x[0]); at[p]=i+1
        a=0
        while a<len(t):
            for b in range(min(len(t),a+L),a+2,-1):
                if t[a:b] in G and (a==0 or not han(t[a-1]) or t[a-1] in '都道府県市郡') and a in at and b in at:
                    s=d['s'][at[a]:at[b]]; r=''.join(x[1] or x[0] for x in s); n+=1
                    if any(x[1] in('?','*','∅') for x in s): bad[t[a:b],'?'].append((f,no,a,t))
                    elif canon(r) in G[t[a:b]]: ok+=1
                    else: bad[t[a:b],r].append((f,no,a,t))
                    a=b-1; break
            a+=1
print(n,'places',ok,'agree; differ',sum(len(v) for k,v in bad.items() if k[1]!='?'),'bare',sum(len(v) for k,v in bad.items() if k[1]=='?'))
json.dump([[*k,*x] for k,v in bad.items() for x in v],open('/dev/shm/pl/texts.json','w'),ensure_ascii=False)
for (w,r),v in sorted(bad.items(),key=lambda x:-len(x[1])):
    if r!='?': print(len(v),w,r,'<-',*G[w],'|',v[0][3][max(0,v[0][2]-10):v[0][2]+len(w)+10].replace('\n',' '))
