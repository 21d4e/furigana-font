// The same lines in two fonts, one above the other.  usage: node compare_shot.js folder-of-the-fonts out.png before.ttf after.ttf line ...
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const [dir,out,A,B,...lines]=process.argv.slice(2);const b=await chromium.launch();const p=await b.newPage({viewport:{width:1040,height:420},deviceScaleFactor:2});
const t=lines.join('<br>');
fs.writeFileSync(dir+'/h.html',`<meta charset=utf-8><style>@font-face{font-family:a;src:url(${A})}@font-face{font-family:b;src:url(${B})}body{margin:16px;width:1000px}p{font-size:30px;line-height:1.9;margin:0}small{font:14px sans-serif;color:#555}</style><small>before</small><p style="font-family:a">${t}</p><hr><small>after</small><p style="font-family:b">${t}</p>`);
await p.goto('file://'+dir+'/h.html');await p.evaluate(()=>document.fonts.ready);await (await p.$('body')).screenshot({path:out});
await p.setContent('');fs.unlinkSync(dir+'/h.html');await b.close()})();
