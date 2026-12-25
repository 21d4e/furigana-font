"""Words the font reads wrongly just as Mecari does, against readings by people, with contexts.  usage: inherited_kinds.py out.pkl   (from prototype/)"""
import sys,json,pickle
sys.path[:0]=['design','feasibility/distill']
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from distill import is_han
from genre_text import hira
from kana import canon
from other_text import KANA,reader,spoken,teacher,verdict,words
def go(p):
    whole=reader('build/nt7-base.ttf')[0]; same=defaultdict(list); ok=Counter()
    for g,toks in teacher(p):
        if toks is None: continue
        t=g['t']; w=whole(t)
        for a,b,gold,said in words(g['g'],toks):
            s=t[a:b]
            if not any(map(is_han,s)) or not all(is_han(x) or KANA.fullmatch(hira(x)) for x in s) or not gold or not all(map(KANA.fullmatch,map(hira,gold))): continue
            v=verdict(said if KANA.fullmatch(hira(said)) else None,gold); sh=spoken(t,w,a,b)
            if v!='wrong': ok[s,hira(said)]+=1
            elif verdict(sh,gold)=='wrong' and canon(hira(said))==canon(hira(sh)): same[s,hira(said)].append((min(map(hira,gold)),t[max(0,a-12):a],t[b:b+12]))
    return dict(same),ok
if __name__=='__main__':
    S=defaultdict(list); O=Counter()
    with ProcessPoolExecutor(4) as e:
        for s,o in e.map(go,['build/web','build/wiki','build/genre/news-gsd','build/genre/news-pud']):
            O.update(o)
            for k,v in s.items(): S[k]+=v
    pickle.dump((dict(S),O),open(sys.argv[1],'wb'))
    rv={(x['w'],x['r']):x['v'] for x in json.load(open('build/review.json'))['rows']}
    an={(x['w'],x['r']):x['v'] for x in json.load(open('design/review_answers.json'))['a'].values()}
    tot=sum(map(len,S.values())); print('same mistakes',tot,'kinds',len(S)); c=Counter()
    for k,v in S.items(): c['you '+an[k] if k in an else 'my '+rv[k] if k in rv else 'not looked at']+=len(v)
    print(c)
    for k,v in sorted(S.items(),key=lambda x:-len(x[1]))[:140]:
        if k in rv or len(v)<3: continue
        print(k,'same',len(v),'agree',O[k],Counter(x[0] for x in v).most_common(2),'/'.join(x[1][-5:]+'['+k[0]+']'+x[2][:5] for x in v[:3]))
