import json,collections,re
S='build/review5src/'; P='build/clean6/'; F=dict(tatoeba='labelled',wiki='wikipedia',cc='cc',novels='novel-taught')
net=json.load(open(S+'net.json')); want=collections.defaultdict(dict)
for s,l,k,r,a,b,q in net: want[F[s]][l+k+r,len(l)]=(a,b,q)
han=re.compile('[一-鿿㐀-䶿々]'); T=json.load(open(S+'taught.json'))
# what the user decided: word -> readings to leave alone
keep=collections.defaultdict(set)
for f in ('review','review2','review3'):
    d=json.load(open(f'build/{f}.json')); rows=d if isinstance(d,list) else d['rows']; a=json.load(open(f'design/{f}_answers.json')); a=a.get('a',a)
    for x in rows:
        u=a.get(x.get('i'))
        if u and u['v']=='keep': keep[x['w']].add(x['r'])
        if u and u['v']=='fix': keep[x['w']].add(u['t'])
for u in json.load(open('design/review4_answers.json'))['a'].values(): keep[u['w']].add(u['t'])
out=[]; seen=set(); miss=0
for f,W in want.items():
    left=set(W)
    for n,line in enumerate(open(P+f+'.jsonl')):
        d=json.loads(line); t=d['t']; hit={}
        for i,c in enumerate(t):
            if han.match(c):
                key=(t[max(0,i-4):i+5],min(i,4))
                if key in W: hit[i]=W[key]; left.discard(key)
        if not hit: continue
        at=0; words=[]
        for c,r,first in d['s']:
            if first or not words: words.append([at,'',[]])
            words[-1][1]+=c; words[-1][2].append((at,c,r)); at+=len(c)
        for a0,w,seg in words:
            h=[x for x in range(a0,a0+len(w)) if x in hit]
            if not h: continue
            now=''.join(r if han.search(c) else c for _,c,r in seg); prop=''; same=True
            for x,c,r in seg:
                if x in hit:
                    if hit[x][0]!=r and len(c)==1: same=False
                    prop+=hit[x][1]
                else: prop+=r if han.search(c) else c
            if '?' in now or not same: continue
            out.append([f,n,a0,w,now,prop,t[max(0,a0-14):a0],t[a0+len(w):a0+len(w)+12],min(hit[x][2] for x in h)])
    miss+=len(left)
print(len(net),'found',len(out),'windows not found',miss)
U=[o for o in out if o[4] in keep[o[3]]]; out=[o for o in out if o[4] not in keep[o[3]]]
print('already decided by the user:',len(U),collections.Counter((o[3],o[4]) for o in U).most_common(25))
g=collections.defaultdict(list)
for o in out: g[o[3],o[4],o[5]].append(o)
att=lambda w,r:T.get(w,{}).get(r,0)
A=[k for k in g if att(k[0],k[2])>=2]
print(len(out),'places',len(g),'kinds; the other reading is taught elsewhere:',sum(len(g[k]) for k in A),'places',len(A),'kinds; by source',collections.Counter(o[0] for o in out))
json.dump(out,open(S+'places.json','w'),ensure_ascii=False)
print('  '.join(f'{k[0]}:{k[1]}→{k[2]} {len(g[k])}({att(k[0],k[1])}/{att(k[0],k[2])})' for k in sorted(A,key=lambda k:-len(g[k]))[:260]))
