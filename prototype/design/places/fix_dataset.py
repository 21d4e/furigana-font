"""Corrections of place names in the data set: reading of the address data against ours. Writes fixes.jsonl and places_read.tsv"""
import sys,json,re
sys.path[:0]=['/tmp/claude-0/s/437494147947/scratchpad/ruby-wt/gsub/common','/tmp/claude-0/s/437494147947/scratchpad/ruby-wt/gsub/data']
from collections import defaultdict,Counter
D='/dev/shm/ds/'
P=defaultdict(dict); A={}
for l in open('/dev/shm/pl/places.jsonl'):
    d=json.loads(l); r=''.join(x[1] or x[0] for x in d['s'])
    if d['kind']=='address': A[d['t']]=d['s']
    else: P[d['t']][r]=d['s']
CITY={'久山町':'ひさやままち','和水町':'なごみまち','寒川町':'さむかわまち','下諏訪町':'しもすわまち','幸田町':'こうたちょう','志賀町':'しかまち','上松町':'あげまつまち','住田町':'すみたちょう','東栄町':'とうえいちょう','山北町':'やまきたまち','神戸町':'ごうどちょう'}
# other places of the same name, old names, or other words
SKIP={'西郷村','小谷村','川内村','十島村','八幡市','大和村','古河市','北谷町','那賀郡','野田村','玉川村','吉田郡','井原市','上板町','高山村'}
BARE_SKIP={'滑川町','藤里町','東栄町','池田町','川崎町','小坂町','北広島町','大治町'}
TOWN_SKIP={'北条町','吹張町','柳津町','水沢','塩川町','原町区','小高区','朝日町','築館','三軒茶屋','三十三間堂廻り','真鶴','高茶屋','八幡町'}
todo=[]; notes=[]
def note(kind,w,f,n,a,was,now): notes.append((kind,f,n,a,w,was,now))
rows=[('city',w,w,r,f,n,a,t) for w,r,f,n,a,t in json.load(open('/dev/shm/pl/texts.json'))]+[('town',c,w,r,f,n,a,t) for c,w,r,f,n,a,t in json.load(open('/dev/shm/pl/towns_in.json'))]
for kind,c,w,r,f,n,a,t in rows:
    b=a+len(w); nx=t[b:b+1]; why=None
    if kind=='city':
        says=P[w]; g=CITY.get(w) or (next(iter(says)) if len(says)==1 else None)
        if w in SKIP: why='another place or an old name'
        elif w=='大田市' and ('朝鮮' in t[:a] or nx=='場'): why='another word'
        elif w=='山北町' and '岩船郡' in t: why='another place'
        elif w=='神戸町' and '伝馬' not in t: why='another place'
        elif r=='?' and (w in BARE_SKIP or w=='広川町' and '中川運河' in t or w=='壬生町' and '稲葉' not in t): why='another place'
        elif r!='?' and w[-1] in '町村' and nx and nx in '長民立議政営史内域': why='町長, 町立, 町内: another reading before these'
        s=says.get(g)
    else:
        s=None; x=A.get(c+w)
        if w in TOWN_SKIP: why='the address data is odd'
        elif x:
            k=0; m=0
            while m<len(c): m+=len(x[k][0]); k+=1
            s=x[k:]; 
        g=''.join(y[1] or y[0] for y in s) if s else None
    if not why and not s: why='several readings'
    if why: note('left: '+why,w,f,n,a,r,g or ''); continue
    todo.append((f,n,a,w,r,g,s))
import glob
prev={}
for p in sorted((p for p in glob.glob(D+'review/*/fixes.jsonl') if '/12/' not in p),key=lambda p:int(p.split('/')[-2])):
    for l in open(p):
        y=json.loads(l)
        for i in range(sum(len(c[0]) for c in y['was'])): prev[y['f'],y['n'],y['at']+i]=1
lines={}
for f in {x[0] for x in todo}:
    want={x[1] for x in todo if x[0]==f}
    for i,l in enumerate(open(D+f+'.jsonl',encoding='utf-8')):
        if i in want: lines[f,i]=json.loads(l)
out=[]; done=set()
for f,n,a,w,r,g,s in todo:
    d=lines[f,n]; p=0; seg=[]
    for x in d['s']:
        if a<=p<a+len(w): seg.append((p,x))
        p+=len(x[0])
    if (f,n,a) in done: continue
    done.add((f,n,a))
    old=[[x[0],x[1]] for _,x in seg]; assert ''.join(x[0] for x in old)==w,(w,old)
    r=''.join(x[1] if x[1] not in('∅',None) else '' for x in old) if '?' not in [x[1] for x in old] else '?'
    if r==g: continue
    if w not in('滝川市','津南町') and any((f,n,a+i) in prev for i in range(len(w))): note('left: an earlier review decided it',w,f,n,a,r,g); continue
    firsts={p for p,x in seg if x[2]}
    now=[]; q=a
    for k,y,_ in s: now.append([k,y,q]); q+=len(k)
    # groups on both sides cut at common places
    i=j=0; changed=False; oq=a
    while i<len(old):
        x=[old[i]]; y=[now[j]]; i+=1; j+=1
        while sum(len(z[0]) for z in x)!=sum(len(z[0]) for z in y):
            if sum(len(z[0]) for z in x)<sum(len(z[0]) for z in y): x.append(old[i]); i+=1
            else: y.append(now[j]); j+=1
        y=[z[:2] for z in y]
        if x!=y:
            pos=oq
            cross=False; q=oq
            for k,_ in y:
                cross|=bool(firsts & set(range(q+1,q+len(k)))); q+=len(k)
            if cross:
                note('left: the reading crosses into the next word',w,f,n,a,r,g); break
            out.append({'f':f,'n':n,'at':oq,'was':x,'now':y}); changed=True
        oq+=sum(len(z[0]) for z in x)
    if changed: note('changed',w,f,n,a,r,g)
with open('/dev/shm/pl/fixes.jsonl','w',encoding='utf-8') as h:
    for x in sorted(out,key=lambda x:(x['f'],x['n'],x['at'])): h.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
with open('/dev/shm/pl/places_read.tsv','w',encoding='utf-8') as h:
    print('result','file','line','start','name','before','address data',sep='\t',file=h)
    for x in sorted(notes): print(*x,sep='\t',file=h)
print(len(out),'segments',Counter(x[0] for x in notes)); 

print(*[x for x in notes if 'earlier' in x[0]],sep='\n')
