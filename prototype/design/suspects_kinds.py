"""Suspects by word, reading and other reading; only those where the rules agree, a dictionary lists the other reading, and nobody decided before.  usage: suspects_kinds.py suspects.json jamdict.db out.json"""
import sys,json
sys.path[:0]=['design','feasibility/distill']
from collections import defaultdict,Counter
from doubtful import judging
from kana import canon
judge,listed=judging(sys.argv[2])
R=json.load(open(sys.argv[1]))['rows']
dec={(x['w'],x['r']) for x in json.load(open('build/review.json'))['rows']}
g=defaultdict(list); c=Counter()
for x in R:
    if canon(x['r'])==canon(x['to']): c['sound only']+=1; continue
    j=bool(x['a'][-1:] and '一'<=x['a'][-1]<='鿿' or x['b'][:1] and '一'<=x['b'][0]<='鿿')
    if judge(x['w'],x['to'],j): c['suggestion not in any dictionary']+=1; continue
    if not x['rule']: c['rules disagree']+=1; continue
    if (x['w'],x['r']) in dec: c['decided before']+=1; continue
    c['kept']+=1; g[x['w'],x['r'],x['to']].append(x)
print(c,len(g),'kinds; by least count',{n:(sum(len(v)>=n for v in g.values()),sum(len(v) for v in g.values() if len(v)>=n)) for n in (1,2,3,4,5)})
json.dump([[*k,v] for k,v in sorted(g.items(),key=lambda x:-len(x[1]))],open(sys.argv[3],'w'),ensure_ascii=False)
