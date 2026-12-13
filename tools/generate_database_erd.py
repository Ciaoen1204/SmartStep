"""Build an editable ER diagram from the project's DDL, without reading user records."""
from html import escape
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs'/'diagrams'
OUT.mkdir(exist_ok=True)
sql=(ROOT/'agent-edition/tools/agent_schema.sql').read_text(encoding='utf-8')
service=(ROOT/'agent-edition/tools/analysis_service.py').read_text(encoding='utf-8')


def split_fields(body):
    parts=[];depth=0;start=0
    for i,c in enumerate(body):
        depth+=(c=='(')-(c==')')
        if c==',' and depth==0:
            parts.append(body[start:i].strip());start=i+1
    return parts+[body[start:].strip()]


def parse(name,body):
    fields=[];constraints=[]
    for declaration in split_fields(body):
        if declaration.startswith(('PRIMARY KEY','UNIQUE','FOREIGN KEY','CONSTRAINT')):
            constraints.append(declaration);continue
        match=re.match(r'"?(\w+)"?\s+(DOUBLE PRECISION|INTEGER|TEXT|BIGINT|BYTEA)\b',declaration)
        assert match,(name,declaration)
        field,kind=match.groups()
        fk=re.search(r'REFERENCES\s+(\w+)\((\w+)\)',declaration)
        fields.append({'name':field,'type':kind,'pk':'PRIMARY KEY' in declaration,
                       'unique':'UNIQUE' in declaration,'nullable':'NOT NULL' not in declaration,
                       'fk':list(fk.groups()) if fk else None})
    for constraint in constraints:
        if constraint.startswith('PRIMARY KEY'):
            keys=re.search(r'\((.*?)\)',constraint)[1].replace(' ','').split(',')
            for f in fields:
                if f['name'] in keys:f['pk']=True
    for f in fields:
        if f['pk']:f['nullable']=False
    return {'fields':fields,'constraints':constraints}


tables={name:parse(name,body) for name,body in re.findall(r'CREATE TABLE\s+(\w+)\s*\((.*?)\);',sql,re.S)}
for name,field in re.findall(r'CREATE UNIQUE INDEX\s+\w+\s+ON\s+(\w+)\((\w+)\)',sql):
    next(f for f in tables[name]['fields'] if f['name']==field)['unique']=True
exports=re.search(r"CREATE TABLE IF NOT EXISTS exports \((.*?)\)'",service)[1]
tables['exports']=parse('exports',exports)
assert len(tables)==13
titles={'users':'使用者','devices':'感測裝置','training_sessions':'訓練場次','training_events':'逐題作答事件',
        'sensor_calibrations':'分區感測器校正','caregivers':'照護者','reports':'照護週報','training_plans':'訓練計畫',
        'tester_credentials':'密碼驗證','tester_sessions':'登入工作階段','tester_names':'登入名稱',
        'agent_settings':'Agent 設定','exports':'分析與 QR 分享快照'}
positions={'reports':(70,210,500),'training_plans':(70,900,500),'caregivers':(70,1440,500),
           'users':(800,210,440),'tester_credentials':(800,570,440),'tester_sessions':(800,875,440),
           'tester_names':(800,1180,440),'agent_settings':(800,1460,440),
           'training_sessions':(1460,550,440),'training_events':(2100,550,450),
           'devices':(1460,1260,440),'sensor_calibrations':(2100,1260,450),'exports':(1460,1730,440)}
W,H=2620,2110
ROW,HEADER,FOOTER=26,64,30
parts=[]


def add(s):parts.append(s)


def text(x,y,value,size=18,color='#253748',weight='400',anchor='start',family='sans-serif'):
    add(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}" font-family="{family}">{escape(str(value))}</text>')


def rect(x,y,w,h,fill,stroke='none',radius=0,extra=''):
    add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}" {extra}/>')


def field_point(name,field,side):
    x,y,w=positions[name]
    index=next(i for i,f in enumerate(tables[name]['fields']) if f['name']==field)
    return (x if side=='left' else x+w,y+HEADER+index*ROW+ROW/2)


def marker(point,next_point,kind):
    # Crow's foot marks sit outside the card along its connecting line.
    x,y=point;dx,dy=next_point[0]-x,next_point[1]-y
    length=(dx*dx+dy*dy)**.5;ux,uy=dx/length,dy/length;vx,vy=-uy,ux
    def pos(t,s=0):return (x+ux*t+vx*s,y+uy*t+vy*s)
    def line(a,b):add(f'<path d="M{a[0]},{a[1]} L{b[0]},{b[1]}" stroke="#536b7d" stroke-width="2" fill="none"/>')
    if kind=='one':
        for t in (9,16):line(pos(t,-7),pos(t,7))
    if kind=='optional_one':
        line(pos(9,-7),pos(9,7));cx,cy=pos(23);add(f'<circle cx="{cx}" cy="{cy}" r="5" fill="#fff" stroke="#536b7d" stroke-width="2"/>')
    if kind=='many':
        for s in (-8,0,8):line(pos(0,s),pos(16))
        cx,cy=pos(27);add(f'<circle cx="{cx}" cy="{cy}" r="5" fill="#fff" stroke="#536b7d" stroke-width="2"/>')


def relation(parent,pfield,child,cfield,route,parent_kind='one',child_kind='many',side_parent='left',side_child='right'):
    start=field_point(parent,pfield,side_parent);end=field_point(child,cfield,side_child)
    points=[start,*route,end]
    add('<path d="'+' '.join(('M' if i==0 else 'L')+f'{p[0]},{p[1]}' for i,p in enumerate(points))+'" stroke="#647d90" stroke-width="2" fill="none"/>')
    marker(start,points[1],parent_kind);marker(end,points[-2],child_kind)


add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc">')
add('<title id="title">Smart Step Mat 資料庫關聯圖</title><desc id="desc">Agent 完整版十二張資料表及獨立 QR 分享資料庫。僅呈現 DDL 定義的十條外鍵關聯。</desc>')
add('<style>text{font-family:"Microsoft JhengHei","Noto Sans TC",sans-serif}.field{font-family:Consolas,"Microsoft JhengHei",monospace}</style>')
rect(0,0,W,H,'#fff')
text(70,66,'Smart Step Mat',38,'#15344e','700')
text(70,108,'資料庫關聯圖',28,'#3e617d','600')
text(2550,66,'AGENT EDITION',19,'#426f90','700',anchor='end')
text(2550,103,'12 張主資料表 · 10 條外鍵關聯 · 1 張獨立分享表',18,'#62798b',anchor='end')
add('<path d="M70 142H2550" stroke="#d7e2eb"/>')
text(70,181,'週報、訓練計畫與照護',17,'#6b8294','600')
text(800,181,'使用者與登入',17,'#6b8294','600')
text(1460,509,'遊戲訓練紀錄',17,'#6b8294','600')
text(1460,1222,'感測裝置與校正',17,'#6b8294','600')
rect(1415,1632,1180,330,'#f6f9fc','#a8bac9',14,'stroke-dasharray="9 6"')
text(1450,1673,'獨立 SQLite 資料庫',21,'#3e617d','700')
text(1450,1702,'analysis_exports.sqlite3',17,'#6b8294')
text(1940,1771,'exports 不具有指向主資料庫的外鍵',20,'#3e617d','600')
text(1940,1805,'payload 儲存匯出當下的分析快照',18,'#64798b')
text(1940,1838,'以隨機 token 連結提供 QR 掃碼閱讀',18,'#64798b')
text(1940,1886,'與主資料庫分開保存',17,'#64798b')

# All ten links are checked against the source DDL below.
relations=[
 ('users','id','reports','user_id',[(650,287),(650,313)],'one','many','left','right'),
 ('users','id','training_plans','user_id',[(670,287),(670,1003)],'one','many','left','right'),
 ('users','id','caregivers','user_id',[(630,287),(630,1543)],'one','many','left','right'),
 ('users','id','tester_credentials','user_id',[(750,287),(750,647)],'one','optional_one','left','left'),
 ('users','id','tester_sessions','user_id',[(730,287),(730,978)],'one','many','left','left'),
 ('users','id','tester_names','user_id',[(710,287),(710,1257)],'one','optional_one','left','left'),
 ('users','id','training_sessions','user_id',[(1330,287),(1330,653)],'one','many','right','left'),
 ('devices','id','training_sessions','device_id',[(1400,1337),(1400,679)],'optional_one','many','left','left'),
 ('training_sessions','id','training_events','session_id',[(1990,627),(1990,653)],'one','many','right','left'),
 ('devices','id','sensor_calibrations','device_id',[],'one','many','right','left'),
]
actual={(f['fk'][0],f['fk'][1],name,f['name']) for name,t in tables.items() for f in t['fields'] if f['fk']}
assert {r[:4] for r in relations}==actual
for item in relations:relation(*item)

for name,t in tables.items():
    x,y,w=positions[name];height=HEADER+len(t['fields'])*ROW+FOOTER
    rect(x+3,y+4,w,height,'#e5ebef',radius=8)
    rect(x,y,w,height,'#fff','#9bb2c4',7)
    rect(x,y,w,HEADER,'#98bdd6',radius=7)
    rect(x,y+HEADER-8,w,8,'#98bdd6')
    rect(x+13,y+15,15,18,'#eaf3fa','#537b99',2)
    add(f'<path d="M{x+17} {y+19}v10m4-10v10m4-10v10" stroke="#86a4bc"/>')
    text(x+39,y+28,name,23,'#15344e','700')
    text(x+16,y+51,titles[name],15,'#31536e')
    for i,f in enumerate(t['fields']):
        yy=y+HEADER+i*ROW
        if i%2==0:rect(x+1,yy,w-2,ROW,'#f1f6fa')
        offset=x+12
        for badge,color in ([('PK','#d8af38')] if f['pk'] else [])+([('FK','#ba675b')] if f['fk'] else [])+([('UQ','#6289aa')] if f['unique'] else []):
            rect(offset,yy+6,24,15,color,radius=3);text(offset+12,yy+17,badge,10,'#fff','700','middle');offset+=27
        if not(f['pk'] or f['fk'] or f['unique']):
            add(f'<path d="M{x+18} {yy+9}l4 4-4 4-4-4Z" fill="{"#6d9eb3" if not f["nullable"] else "#fff"}" stroke="#6d9eb3"/>')
        text(x+94,yy+19,f['name'],17,'#253748',family='Consolas,monospace')
        text(x+w-13,yy+19,f['type'],15,'#6c7d8a',anchor='end',family='Consolas,monospace')
    fy=y+HEADER+len(t['fields'])*ROW
    rect(x+1,fy,w-2,FOOTER-1,'#e1e7ec')
    footer='Indexes'
    if name=='training_events':footer='UNIQUE (session_id, task_id)'
    if name=='sensor_calibrations':footer='PRIMARY KEY (device_id, zone)'
    if name=='users':footer='UNIQUE (code)'
    if name=='tester_names':footer='UNIQUE (login_name)'
    if name=='agent_settings':footer='獨立設定表，未定義外鍵'
    text(x+14,fy+21,footer,14,'#526b7e')

rect(70,1990,2480,1,'#d7e2eb')
text(70,2031,'PK 主鍵    FK 外鍵    UQ 唯一鍵',17,'#426079','600')
text(670,2031,'|| 恰一筆    ○| 零或一筆    ○< 零至多筆',17,'#426079')
text(1480,2031,'JSON 文字欄位未額外定義外鍵。時間欄位型別依現有 DDL。',17,'#64798b')
text(70,2072,'依 agent_schema.sql 與 analysis_service.py 製作。實線僅代表實際宣告的外鍵，未直接查詢雲端實例。',17,'#64798b')
add('</svg>')
svg='\n'.join(parts)
(OUT/'smart_step_mat_erd.svg').write_text(svg,encoding='utf-8')
(OUT/'smart_step_mat_erd.html').write_text('<!doctype html><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:white;overflow:hidden}svg{display:block}</style>'+svg,encoding='utf-8')
(OUT/'smart_step_mat_erd_schema.json').write_text(json.dumps(tables,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('Generated 13 tables,',sum(len(t['fields']) for t in tables.values()),'fields and',len(actual),'foreign keys')
print(OUT/'smart_step_mat_erd.svg')
