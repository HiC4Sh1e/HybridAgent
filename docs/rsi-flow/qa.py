from pathlib import Path
import os, shutil
from PIL import Image
import tempfile,subprocess,json,xml.etree.ElementTree as ET
from html import unescape
import re
root=Path(__file__).resolve().parent
d=root/'out'
check="""<script>
(async()=>{
await document.fonts.ready;
let errors=[],overlaps=[],size=svg.getBoundingClientRect();
const chk=(ok,m)=>{if(!ok)errors.push(m)};
chk(Object.keys(catalog).length===15,'catalog');
for(let n of all('.node')){
 n.dispatchEvent(new Event('click'));
 chk(focus===n.id && info.querySelector('h2').textContent===catalog[n.id].name, n.id);
 chk(info.querySelectorAll('.links a').length===catalog[n.id].links.length,n.id+' source');
 chk(info.scrollWidth<=info.clientWidth+1,n.id+' overflow');
}
for(const b of all('[data-tab]')){
 b.click();chk(mode===b.dataset.tab,mode);
}
$('#fold').click();chk($('main').classList.contains('wide'),'wide');
$('#fold').click();$('#in').click();chk(z>1,'zoom');$('#fit').click();chk(z===1,'reset');
const ts=all('svg text').filter(t=>t.textContent.trim().length);
function cr(a,b){return a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top}
function label(el){return el.textContent.slice(0,40)}
ts.forEach((t,i)=>{
 let rect=t.getBoundingClientRect();
 ts.slice(i+1).forEach(tt=>{if(cr(rect,tt.getBoundingClientRect()))overlaps.push([label(t),label(tt)])});
});
for (let t of all('svg .note text')){
 let bb=t.getBBox();
 for(let edge of all('.wire path')){
  const lng=edge.getTotalLength();
  for(let k=0;k<lng;k+=2){
   let a=edge.getPointAtLength(k);
   if(a.x>bb.x-1&&a.x<bb.x+bb.width+1&&a.y>bb.y-1&&a.y<bb.y+bb.height+1) {errors.push('note '+label(t));break;}
  }
 }
}
for(let box of all('.tag rect')){
 const r=box.getBoundingClientRect();
 for(let n of all('.node text')) if(cr(r,n.getBoundingClientRect()))errors.push('tag vs node '+label(n))
}
const res=document.createElement('div');res.id='qares';res.textContent=JSON.stringify({errors,overlaps,labels:ts.length,nodes:all('.node').length,edges:all('.wire').length});document.body.append(res)
})()
</script>"""
mx=ET.parse(d/'RSI.drawio')
s=ET.parse(d/'RSI.svg')
ids={n.attrib['id'] for n in mx.findall('.//mxCell')}
edges=mx.findall('.//mxCell[@edge="1"]')
assert len(edges)==18 and all(q.attrib['source'] in ids and q.attrib['target'] in ids for q in edges)
assert len(ids)==len(mx.findall('.//mxCell'))
chrome = os.environ.get("RSI_CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or str(
    Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
)
with tempfile.TemporaryDirectory() as tmp:
    args=[chrome,'--user-data-dir='+tmp,'--no-first-run','--disable-background-networking','--disable-default-apps','--no-default-browser-check','--disable-gpu','--headless','--hide-scrollbars','--force-device-scale-factor=1','--disable-extensions','--no-pdf-header-footer','--virtual-time-budget=1800']
    page=Path(tmp)/'qa.html'
    page.write_text((d/'RSI.html').read_text(encoding='utf8').replace('</body>',check+'</body>'),encoding='utf8')
    target=Path(tmp)/'preview.png'
    def call(argv):
        r=subprocess.run(args+argv,capture_output=True,timeout=30)
        r.check_returncode()
        return r.stdout.decode('utf8')
    for size in ['1640,1120','400,740']:
        data=call(['--window-size='+size,'--dump-dom',page.as_uri()])
        report=re.search('<div id="qares">(.*?)</div>',data)
        if not report:raise ValueError(data[-380:])
        result=json.loads(unescape(report[1]))
        print(size,result)
        if result['errors'] or result['overlaps'] or (result['nodes'],result['edges']) != (15,18):
            raise ValueError(result)
    call(['--window-size=1640,1120','--screenshot='+str(target),(d/'RSI.html').as_uri()])
    with Image.open(target) as im:
        print(im.size)
