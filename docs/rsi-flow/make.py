"""Single-source data-flow diagram, Windows with Microsoft YaHei."""
from pathlib import Path
import os
from math import sin,cos,radians,hypot
from html import escape
import json, xml.etree.ElementTree as ET
from PIL import ImageFont
from functools import lru_cache

root=Path(__file__).resolve().parent
out=root/'out'
out.mkdir(exist_ok=True)
W,H=1560,1200
ink='#192F52';navy='#2A4E89';body='#303C50';muted='#50617A'
violet='#8E60E9';purple='#623BAD';green='#9EC842';olive='#416714'
flow='#454545';light='#F7F5FD';paper='#F7FAF4'
FONT='Microsoft YaHei'
nodes={}; edges=[]; labels=[]
def node(n,kind,x,y,w,h,title,name,lines=(),mode='both'):
    nodes[n]=dict(id=n,kind=kind,x=x,y=y,w=w,h=h,title=title,name=name,lines=list(lines),mode=mode)
# Seven transformations, with their public inputs and persistent artifacts.
def proc(i,x,y,repo,task,mode='both'):
    node('p'+str(i),'proc',x,y,268,130,'1.'+str(i)+'   '+repo,task,mode=mode)

proc(1,572,569,'HybridRSI','制定实验计划')
proc(2,572,263,'HybridAgent','双专家独立设计','bench')
proc(3,982,263,'HybridAgent','匿名评审与授权','bench')
proc(4,1370,564,'HybridInfer','构建候选执行器')
proc(5,978,929,'HybridRSI','执行配对实验')
proc(6,572,921,'HybridRSI','核验精度与收益')
proc(7,184,577,'HybridAgent','修订题库与技能','bench')

node('guide','store',187,263,290,120,'D1   HybridAgent','专家与评审版本',['74 题 · 条件追问 · 评审准则'],'bench')
node('permit','store',1370,263,296,120,'D2   HybridAgent','封存裁决与预测',['verdict.json · authorization.json'],'bench')
node('records','store',187,921,290,120,'D3   HybridAgent','逐轮评测档案',['匿名提案 · 裁决 · 配对实测'],'bench')
node('result','store',572,1102,400,100,'D4   HybridRSI','基线建议与性能报告',['result.json · latest.json · 请求时间线'],'engine')
node('demand','entity',950,430,348,106,'任务方与数据集','模型、硬件、负载与 SLO',['固定负载  /  AgentX 轨迹  /  测试预算'])
node('ref','entity',811,741,319,122,'知识上游  ·  只读参考','RSInfer  ·  RedRSI-Serve',['mindie-agent  ·  DeepInfer','外部调度  /  72 小时同步检查'])
node('impl','entity',1165,741,328,122,'后端仓库  ·  执行依赖','tpot41  ·  vLLM  ·  vllm-ascend',['ascend-dsv41-kernels','tpot41 分别固定单请求与多批版本'])
node('env','entity',1303,1102,426,102,'计算资源与运行材料','本地 CPU  /  昇腾 950DT × 8',['设备须先获配  ·  权重与前缀缓存外置'])
# Explicit port positions. A single cubic curve connects each source and target.
def pt(key,degree):
    n=nodes[key];a=radians(degree);dx=cos(a);dy=sin(a)
    if n['kind']!='proc':
        scale=1/max(abs(dx),abs(dy));dx*=scale;dy*=scale
    return (round(n['x']+n['w']*.5*dx,1),round(n['y']+n['h']*.5*dy,1))
def edge(src,sd,dst,dd,c1,c2,tx,ty,head,detail='',mode='both',dash=False):
    a,b=pt(src,sd),pt(dst,dd)
    eid='e'+str(len(edges)+1)
    edges.append(dict(id=eid,src=src,dst=dst,pts=(a,c1,c2,b),x=tx,y=ty,title=head,desc=detail,mode=mode,dash=dash))

edge('demand',180,'p1',-54,(719,434),(701,476),711,471,'任务约束')
edge('ref',208,'p1',48,(625,675),(644,656),665,654,'知识引用')
edge('p1',-90,'p2',90,(545,441),(549,382),557,419,'共同任务','同底模 · 同预算','bench')
edge('guide',0,'p2',180,(365,268),(398,268),385,261,'专家技能','仅高级组','bench')
edge('p2',0,'p3',180,(751,249),(805,249),777,256,'匿名方案 A/B','proposal.json','bench')
edge('guide',-69,'p3',-110,(416,115),(765,115),594,144,'评审员技能','ascend-design-review','bench')
edge('p3',0,'permit',180,(1154,269),(1190,269),1169,262,'裁决书','','bench')
edge('permit',90,'p4',-90,(1396,392),(1396,441),1385,410,'按案放行','主选实施  /  仅对照  /  禁止','bench')
edge('p1',0,'p4',180,(865,589),(1068,589),967,581,'常规优化计划  ·  基线与候选','optimization.json  /  设备计划','engine')
edge('impl',-46,'p4',123,(1343,661),(1291,651),1307,658,'固定源码')
edge('p4',66,'p5',0,(1516,829),(1371,918),1385,859,'执行器与配置','create → worker.infer')
edge('env',180,'p5',53,(1011,1098),(1076,1023),1043,1041,'执行环境')
edge('p5',180,'p6',0,(806,911),(749,911),777,913,'输出与时序','A/A · A/B')
edge('p6',180,'records',0,(407,936),(361,936),386,926,'归档','胜负与偏差','bench')
edge('p6',90,'result',-90,(559,1009),(559,1035),565,1021,'逐场景决策','', 'engine')
edge('p6',-92,'p1',92,(526,799),(523,701),518,744,'引擎反馈','基线与校准参数','engine',True)
edge('records',-90,'p7',90,(152,793),(152,705),166,745,'评测反馈','遗漏风险与预测误差','bench',True)
edge('p7',-90,'guide',90,(216,447),(217,386),208,416,'候选版本','留出新题复验','bench',True)

@lru_cache(None)
def font(size,weight):
    default = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / ("msyhbd.ttc" if weight else "msyh.ttc")
    path = os.environ.get("RSI_FONT_BOLD" if weight else "RSI_FONT", str(default))
    return ImageFont.truetype(path, size)
def tw(s,size,bold=False):
    return font(size,bold).getlength(s)
def cubic(pts,t):
    return tuple(sum(p[d]*w for p,w in zip(pts,[(1-t)**3,3*(1-t)**2*t,3*(1-t)*t*t,t**3])) for d in (0,1))

# A single diagram vocabulary is emitted to SVG and mxGraph.
svg=[];sa=svg.append
mx=ET.Element('mxfile',host='app.diagrams.net',version='24.7.17',compressed='false')
sheet=ET.SubElement(mx,'diagram',id='rsi',name='RSI 全流程')
model=ET.SubElement(sheet,'mxGraphModel',grid='1',gridSize='10',page='1',pageWidth=str(W),pageHeight=str(H),math='0',arrows='1',shadow='0',dx=str(W),dy=str(H))
rt=ET.SubElement(model,'root')
ET.SubElement(rt,'mxCell',id='0');ET.SubElement(rt,'mxCell',id='1',parent='0')
def vertex(i,x,y,w,h,style,val='',parent='1'):
    cell=ET.SubElement(rt,'mxCell',id=i,style=style,vertex='1',parent=parent,value=val)
    ET.SubElement(cell,'mxGeometry',x=str(x),y=str(y),width=str(w),height=str(h),**{'as':'geometry'})
    return cell
def rect(x,y,w,h,fill,stroke='none',sw=0,r=0):
    sa(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
def text(x,y,s,size,color=body,b=False,anchor="middle",maxwidth=0,draw=True):
    length=tw(s,size,b)
    if maxwidth:assert length<maxwidth,(s,length,maxwidth)
    sa(f'<text x="{x}" y="{y+size*.355:.2f}" text-anchor="{anchor}" font-size="{size}" font-weight="{700 if b else 400}" fill="{color}">{escape(s)}</text>')
    if draw:
        k='txt'+str(len(svg))
        off={'start':0,'middle':.5,'end':1}[anchor];w=length+12
        vertex(k,round(x-off*w,2),y-size*.85,w,round(size*1.7,2),f'text;html=1;align='+{'start':'left','middle':'center','end':'right'}[anchor]+f';verticalAlign=middle;spacing=0;resizable=1;whiteSpace=nowrap;fontFamily={FONT};fontSize={size};fontStyle={1 if b else 0};fontColor={color};',escape(s))
def start(n):
    sa(f'<g id="{n["id"]}" data-mode="{n["mode"]}" class="node" tabindex="0" role="button" aria-label="{escape(n["name"])}">')
def line(x1,y1,x2,y2,c,sw):
    sa(f'<path d="M{x1},{y1} L{x2},{y2}" fill="none" stroke="{c}" stroke-width="{sw}"/>')
    vertex('line'+str(len(svg)),x1,y1-sw/2,x2-x1,sw,'strokeColor=none;fillColor='+c+';')
def htmltext(lines):
    return ''.join(f'<div style="font-family:Microsoft YaHei;font-size:{s}px;line-height:{h}px;color:{c};font-weight:{700 if b else 400};">{escape(txt)}</div>' for txt,s,c,b,h in lines)

def paint(n):
    i,x,y,w,h,kind=(n[k] for k in ['id','x','y','w','h','kind'])
    l=x-w/2;t=y-h/2
    style='align=center;verticalAlign=middle;whiteSpace=wrap;spacing=0;html=1;fontFamily=Microsoft YaHei;'
    start(n)

    if kind=='proc':
        sa(f'<ellipse cx="{x}" cy="{y}" rx="{w/2}" ry="{h/2}" fill="{light}" stroke="{violet}" stroke-width="2.5"/>')
        style+=f'ellipse;perimeter=ellipsePerimeter;fillColor={light};strokeColor={violet};strokeWidth=2.5;'
        rows=[(n['title'],16,purple,True,31),(n['name'],22,ink,True,35)]
    elif kind=='store':
        rect(l,t,w,h,paper)
        sa(f'<path d="M{l},{t}h{w} M{l},{t+h}h{w}" stroke="{green}" stroke-width="3" fill="none"/>')
        style+=f'shape=partialRectangle;left=0;right=0;top=1;bottom=1;fillColor={paper};strokeColor={green};strokeWidth=3;'
        rows=[(n['title'],15,olive,True,25),(n['name'],20,ink,True,33),*((z,14,muted,False,25) for z in n['lines'])]
    else:
        rect(l,t,w,h,'#FFFFFF',navy,2)
        style+=f'rounded=0;fillColor=#FFFFFF;strokeColor={navy};strokeWidth=2;'
        rows=[(n['title'],15,navy,True,25),(n['name'],18,ink,True,29),*((z,15,muted,False,23) for z in n['lines'])]
    base=y-sum(r[-1] for r in rows)/2
    for val,size,col,bold,lh in rows:
        text(x,base+lh/2,val,size,col,bold,maxwidth=w-14,draw=False);base+=lh
    vertex(i,l,t,w,h,style,htmltext(rows))
    sa('</g>')

def paint_edge(e):
    i=e['id'];p,c1,c2,q=e['pts'];src=nodes[e['src']];dst=nodes[e['dst']]
    def port(u,v):
        return tuple(round(.5+(v[k]-u[a])/u[b],6) for k,(a,b) in enumerate([('x','w'),('y','h')]))
    ax,ay=port(src,p);bx,by=port(dst,q)
    a=';dashed=1;dashPattern=5 4' if e['dash'] else ''
    st=f'edgeStyle=none;curved=1;rounded=0;endArrow=block;endFill=1;endSize=9;strokeColor={flow};strokeWidth=2;html=1;exitX={ax};exitY={ay};exitPerimeter=0;entryX={bx};entryY={by};entryPerimeter=0{a};'
    cell=ET.SubElement(rt,'mxCell',id=i,style=st,edge='1',source=e['src'],target=e['dst'],parent='1')
    geo=ET.SubElement(cell,'mxGeometry',relative='1',**{'as':'geometry'})
    arr=ET.SubElement(geo,'Array',**{'as':'points'})
    for a1,a2 in (c1,c2):
        ET.SubElement(arr,'mxPoint',x=str(a1),y=str(a2))
    dash='stroke-dasharray="8 6"' if e['dash'] else ''
    sa(f'<g id="{i}" class="wire" data-mode="{e["mode"]}" data-source="{src["id"]}" data-target="{dst["id"]}">')
    sa(f'<path d="M{p[0]},{p[1]} C{c1[0]},{c1[1]} {c2[0]},{c2[1]} {q[0]},{q[1]}" {dash} stroke="{flow}" fill="none" stroke-width="2" marker-end="url(#arrow)"/>')
    sa('</g>')

def paint_label(e):
    x,y=e['x'],e['y'];i=e['id']
    rows=[(e['title'],16,body,True,23)]
    if e['desc']:rows.append((e['desc'],14,muted,False,22))
    w=round(max(tw(s,fs,b) for s,fs,_,b,_ in rows)+14);h=sum(z[-1] for z in rows)+5
    sa(f'<g id="label{i}" class="tag" data-mode="{e["mode"]}" data-source="{e["src"]}" data-target="{e["dst"]}">')
    rect(x-w/2,y-h/2,w,h,'white',r=4)
    top=y-(h-5)/2
    for s,fs,color,b,lh in rows:
        text(x,top+lh/2,s,fs,color,b,draw=False);top+=lh
    sa('</g>')
    labels.append((i,x-w/2,y-h/2,x+w/2,y+h/2))
    vertex('label'+i,x-w/2,y-h/2,w,h,'text;html=1;spacing=0;fillColor=#ffffff;strokeColor=none;align=center;verticalAlign=middle;',htmltext(rows))
def note(x,y,a,b,mode,wide=280):
    sa(f'<g data-mode="{mode}" class="note">')
    text(x,y,a,15,navy,True,maxwidth=wide)
    if b:text(x,y+23,b,14,muted,False,maxwidth=wide)
    sa('</g>')

sa(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Microsoft YaHei, sans-serif">')
sa('<title>RSI 全流程 · 三个核心仓库的输入、输出与反馈</title><defs><marker id="arrow" markerWidth="11" markerHeight="10" refX="10.5" refY="5" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L11 5 L0 10 Z" fill="#454545"/></marker></defs>')
rect(0,0,W,H,'white')
text(46,40,'RSI 全流程',33,ink,True,'start')
text(245,43,'方案评审、引擎执行与实测反馈',23,navy,True,'start')
text(46,83,'从 1.1 开始。BenchRSI 先评审再实施，常规引擎计划直接进入 1.4。',17,muted,False,'start')
for x,k,txt in [(942,'proc','处理过程'),(1080,'entity','外部输入'),(1220,'store','留存数据'),(1365,'arrow','反馈路径')]:
    if k=='proc':
        sa(f'<ellipse cx="{x}" cy="53" rx="16" ry="10" fill="{light}" stroke="{violet}" stroke-width="2"/>')
        vertex('leg'+k,x-16,43,32,20,f'ellipse;strokeColor={violet};fillColor={light};strokeWidth=2;')
    if k=='entity':
        rect(x-14,44,28,18,'white',navy,2)
        vertex('leg'+k,x-14,44,28,18,f'strokeColor={navy};fillColor=#FFFFFF;strokeWidth=2;')
    if k=='store':
        rect(x-14,44,28,18,paper)
        line(x-14,44,x+14,44,green,2.5);line(x-14,62,x+14,62,green,2.5)
    if k=='arrow':
        sa(f'<path d="M{x-18} 53 h36" stroke="{flow}" stroke-width="2" stroke-dasharray="6 3" marker-end="url(#arrow)"/>')
        vertex('leg'+k,x-18,47,36,12,'shape=flexArrow;strokeColor=#454545;fillColor=#454545;dashed=1;endArrow=block;')
    text(x+25,53,txt,16,body,False,'start')
line(44,110,1516,110,'#dce2eb',1.2)
for e in edges:paint_edge(e)
for n in nodes.values():paint(n)
for e in edges:paint_label(e)
note(393,364,'基础专家无附加技能','高级专家用 ascend-serving-eval','bench')
note(1090,151,'盲审允许并列、暂缓或双拒','封存预测后再测量','bench')
note(1370,151,'主持者使用 ascend-bench-rsi','通过 HybridRSI 看板跟踪','bench')
note(186,1099,'每轮只改一项 · 默认最多 5 轮','版本变更须人工确认','bench')
note(186,1033,'实测允许等价或未定','已揭盲的档案仅供复验','bench')

note(982,835,'CPU 功能校验  ·  仿真排序  ·  按需设备实测','', 'both',360)
note(912,1081,'TTFT  ·  TPOT  ·  ITL','吞吐、尾时延与接受率','both',210)
note(1337,972,'TPOT41  ·  单请求与多批','vLLM-Ascend  ·  直调与整引擎对照', 'both',365)

line(44,1171,1516,1171,'#dce2eb',1.2)
text(46,1186,'版本快照   2026-12-31      HybridAgent  da4a2a0      HybridRSI  fb3ded4      HybridInfer  7cafb6e',14,muted,False,'start')
text(1514,1186,'仿真用于排序，实测决定推荐。合入与发布另行审批。',14,navy,True,'end')
sa('</svg>')
(out/'RSI.svg').write_text(''.join(svg),encoding='utf8')
ET.indent(mx)
ET.ElementTree(mx).write(out/'RSI.drawio',encoding='utf-8',xml_declaration=True)
assert min(len(set(r[a] for r in nodes.values() if r['kind']!='entity')) for a in ['x','y'])>=5
def hits(n,x,y,tol=1):
    a,b=abs(x-n['x'])/(n['w']/2+tol),abs(y-n['y'])/(n['h']/2+tol)
    return a*a+b*b<1 if n['kind']=='proc' else max(a,b)<1
for e in edges:
    for n in nodes.values():
        if n['id'] in (e['src'],e['dst']):continue
        assert not any(hits(n,*cubic(e['pts'],a/300)) for a in range(301)),(e['id'],n['id'])
for name,l,t,r,b in labels:
    for n in nodes.values():
        assert not hits(n,min(max(l,n['x']),r),min(max(t,n['y']),b),0),(name,n['id'])
print(len(nodes),'nodes',len(edges),'connections')
