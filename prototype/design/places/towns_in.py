import sys,json,re,csv
sys.path[:0]=["design","feasibility/distill"]
from collections import defaultdict
from kana import canon
import dictionary as d
D='/home/user/furigana-dataset/'; T=defaultdict(lambda: defaultdict(set)); han=lambda c:'一'<=c<='鿿' or c in '々〇ヶケノ'
for r in list(csv.reader(open('/dev/shm/ext/latest.csv',encoding='utf-8')))[1:]:
    a=re.sub("[〇一二三四五六七八九十]+丁目$","",r[8]); b=d.hira(re.sub("[ 　]*[0-9０-９]+$","",r[9])).replace(' ','').replace('　','')
    if len(a)>1 and re.fullmatch('[ぁ-ゖー]+',b or 'x'):
        for c in {r[5],re.sub('^.+?郡(?=.)','',r[5]),*( [re.sub('^.+?市(?=.+区)','',r[5])] )}:
            T[c][a].add(b)
L=max(map(len,T)); rx=re.compile('|'.join(sorted(map(re.escape,T),key=len,reverse=True)))
from collections import Counter
bad=defaultdict(list); n=ok=0
for f in ('train/tatoeba','train/wikipedia','train/web','train/novels','train-net/web','train-net/wikipedia'):
    for no,line in enumerate(open(D+f+'.jsonl',encoding='utf-8')):
        x=json.loads(line); t=x['t']
        if not any(c in t for c in '市区町村'): continue
        at={0:0}; p=0
        for i,y in enumerate(x['s']): p+=len(y[0]); at[p]=i+1
        for m in rx.finditer(t):
            towns=T[m[0]]; a=m.end()
            b=next((b for b in range(min(len(t),a+12),a+1,-1) if t[a:b] in towns),None)
            if not b or b<len(t) and han(t[b]) and t[b] not in '〇一二三四五六七八九十のにでを' or a not in at or b not in at: continue
            s=x['s'][at[a]:at[b]]; r=''.join(y[1] or y[0] for y in s); n+=1; g={canon(z) for z in towns[t[a:b]]}
            if any(y[1] in('?','*','∅') for y in s): bad[m[0],t[a:b],'?'].append((f,no,a,t))
            elif canon(r) in g: ok+=1
            else: bad[m[0],t[a:b],r].append((f,no,a,t))
print(n,ok,sum(len(v) for k,v in bad.items() if k[2]!='?'),sum(len(v) for k,v in bad.items() if k[2]=='?'))
json.dump([[*k,*x] for k,v in bad.items() for x in v],open('/dev/shm/pl/towns_in.json','w'),ensure_ascii=False)
for (c,w,r),v in sorted(bad.items(),key=lambda x:-len(x[1])):
    if r!='?': print(len(v),c,w,r,'<-',*T[c][w],'|',v[0][3][max(0,v[0][2]-12):v[0][2]+len(w)+8].replace('\n',' '))
