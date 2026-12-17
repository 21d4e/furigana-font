// For each character: which neighbours could the font see while shaping? (decoded from advance widths)
const { chromium } = require('playwright');
const lines = process.argv.slice(2);
(async () => { const b = await chromium.launch(); const p = await b.newPage();
  require('fs').writeFileSync(__dirname+'/../build/measure.html','<meta charset=utf-8>'+`<style>@font-face{font-family:probe;src:url(probe.ttf)}
   @font-face{font-family:plain;src:url(probe.ttf);font-feature-settings:"rclt" 0}
   div{font-size:100px;white-space:pre}.a{font-family:probe}.b{font-family:plain;font-feature-settings:"rclt" 0}</style>`
   + lines.map(l=>`<div class=a>${l}</div><div class=b>${l}</div>`).join(''));
  await p.goto('file://'+__dirname+'/../build/measure.html');
  await p.evaluate(() => document.fonts.load('100px probe').then(()=>document.fonts.load('100px plain')));
  const out = await p.evaluate(() => { const ds=[...document.querySelectorAll('div')]; const res=[];
    const w=(d)=>{const t=d.firstChild,r=document.createRange(),a=[];const cs=[...t.data];let o=0;
      for(const c of cs){r.setStart(t,o);r.setEnd(t,o+c.length);a.push([c,r.getBoundingClientRect().width]);o+=c.length}return a};
    for(let i=0;i<ds.length;i+=2){const A=w(ds[i]),B=w(ds[i+1]);
      res.push(A.map((x,k)=>[x[0],Math.round((x[1]-B[k][1])/5)]))} return res});
  for(const r of out){ let s=''; r.forEach(([c,v],k)=>{ const l=v&1, rr=v&2; s+=(l?'':(k?'|':''))+c; if(k<r.length-1 && !rr && !(r[k+1][1]&1)){} });
    // print boundaries: a boundary exists between k and k+1 unless k sees right AND k+1 sees left
    let t=''; r.forEach(([c,v],k)=>{ t+=c; if(k<r.length-1){ const a=(v&2)>0,b2=(r[k+1][1]&1)>0; t+= a&&b2?'':(a||b2?'?':' | ');} });
    console.log(t); console.log('   codes', r.map(x=>x[1]).join('')); }
  await b.close(); })();
