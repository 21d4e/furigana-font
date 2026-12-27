"""Read the picked sentences with Mecari, Sudachi and UniDic.  usage: final_read.py dir (holds picked.json and lib/ with sudachipy, sudachidict_core, fugashi, unidic-lite; writes read.json)"""
import sys,json,subprocess,re
sys.path[:0]=[sys.argv[1]+'/lib',sys.argv[1]+'/../ruby-wt/gsub/common',sys.argv[1]+'/../ruby-wt/gsub/check']
F=sys.argv[1]; D=json.load(open(F+'/picked.json')); T=[d['t'] for d in D]
hira=lambda s:''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in s)
import sudachipy
from sudachipy import Dictionary,SplitMode
tok=Dictionary(dict='core').create(); 
import fugashi
u=fugashi.GenericTagger(f'-d {F}/lib/u/unidic-lite-1.0.8/unidic_lite/dicdir -r {F}/lib/u/unidic-lite-1.0.8/unidic_lite/dicdir/mecabrc')
for d in D:
    t=d['t']; d['sudachi']=[(m.surface(),hira(m.reading_form())) for m in tok.tokenize(t,SplitMode.C)]
    w=[]
    for m in u(t):
        f=m.feature; w.append((m.surface,hira(f[17]) if len(f)>17 and f[17]!='*' else (hira(f[9]) if len(f)>9 else '')))
    d['unidic']=w
open(F+'/t.txt','w').write('\n'.join(T)+'\n')
r=subprocess.run(['feasibility/wasm/mecari-rs/target/release/mecari-cli','build/mecari-rs.bin',F+'/t.txt'],capture_output=True,text=True).stdout.splitlines()
for d,l in zip(D,r,strict=True): d['mecari']=[(x[0],x[1]) for x in json.loads(l)['s']]
json.dump(D,open(F+'/read.json','w'),ensure_ascii=False)
for i in (3,310,620,930,1300):
    print(D[i]['t'])
    for k in ('mecari','sudachi','unidic'): print('  ',k,' '.join(f'{a}:{b}' if a!=b else a for a,b in D[i][k]), ''.join(a for a,_ in D[i][k])==D[i]['t'])
