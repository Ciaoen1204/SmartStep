"""Verified analysis evidence, Gemini-assisted summaries and local QR snapshots."""
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from html import escape
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import statistics
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field

from training_store import database, events_for

ROOT = Path(__file__).resolve().parents[1]
TAIPEI = timezone(timedelta(hours=8))
KINDS = Literal['summary', 'distribution', 'speed_accuracy', 'comparison', 'trends', 'session', 'gonogo', 'table']
TITLES = {'summary':'整體表現統計', 'distribution':'反應時間分布', 'speed_accuracy':'速度與正確率',
          'comparison':'遊戲與難度統計', 'trends':'個人歷次趨勢', 'session':'單場逐題分析',
          'gonogo':'Go/No-Go 與提示使用', 'table':'各場分析數據',
          'ai_session':'單場訓練摘要', 'ai_weekly':'個人週報', 'ai_plan':'下次訓練建議'}
GAMES = {'fruit':'歡樂水果園','animal':'動物回家','daily':'生活小幫手','color':'色彩迷宮','forest':'森林記憶之旅','garden':'花園舞步（舊版）'}
LEVELS = {'easy':'簡單','normal':'普通','hard':'困難'}
DISCLAIMER = '本內容描述遊戲作答表現，不能直接判定認知缺損或訓練療效。反應時間包含理解、動作及通訊延遲。'


class Selection(BaseModel):
    session_ids: list[UUID] = Field(min_length=1, max_length=1000)
    focus_id: UUID | None = None


class Share(Selection):
    kind: KINDS


class Generate(Selection):
    kind: Literal['ai_session', 'ai_weekly', 'ai_plan']
    end_date: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$')
    use_ai: bool = True


def q(a, p):
    if not a:
        return None
    a = sorted(a)
    index = (len(a)-1)*p
    return a[math.floor(index)] + (a[math.ceil(index)]-a[math.floor(index)])*(index % 1)


def valid_rt(e):
    rt = e.get('reaction_time')
    return (bool(e.get('is_correct')) and bool(e.get('actual_zone')) and e.get('trial_type') != 'nogo'
            and isinstance(rt, (int, float)) and not isinstance(rt, bool) and math.isfinite(rt) and rt >= 0)


def metrics(events):
    rt = [e['reaction_time'] for e in events if valid_rt(e)]
    avg = statistics.mean(rt) if rt else None
    sd = statistics.stdev(rt) if len(rt)>1 else None
    rate = lambda part, whole: part/whole*100 if whole else None
    go = [e for e in events if e.get('trial_type') == 'go']
    nogo = [e for e in events if e.get('trial_type') == 'nogo']
    return dict(n=len(events), correct=sum(bool(e.get('is_correct')) for e in events), rtN=len(rt),
                accuracy=rate(sum(bool(e.get('is_correct')) for e in events),len(events)), mean=avg,
                median=q(rt,.5), sd=sd, iqr=q(rt,.75)-q(rt,.25) if len(rt)>1 else None,
                cv=sd/avg*100 if sd is not None and avg else None, p90=q(rt,.9),
                fastest=min(rt) if rt else None, slowest=max(rt) if rt else None,
                hintRate=rate(sum(bool(e.get('hint_used')) for e in events),len(events)),
                goN=len(go), nogoN=len(nogo), goHit=rate(sum(bool(e['is_correct']) for e in go),len(go)),
                omission=rate(sum(not e.get('actual_zone') for e in go),len(go)),
                commission=rate(sum(bool(e.get('actual_zone')) for e in nogo),len(nogo)),
                rejection=rate(sum(bool(e['is_correct']) for e in nogo),len(nogo)))


def condition(r):
    return tuple(r.get(k) for k in ('user_id','game_mode','difficulty','input_mode','ruleset','format')) + (
        bool(r.get('assisted')),r.get('pace',1),r.get('time_limit'))


def label(r):
    return ' · '.join([GAMES.get(r['game_mode'],r['game_mode']),LEVELS.get(r['difficulty'],r['difficulty']),
                      '實體模式' if r['input_mode']=='hardware' else '模擬測試',r.get('ruleset') or 'legacy',
                      f"{r.get('format')}／限時 {r.get('time_limit')} 秒",'有輔助' if r.get('assisted') else '無輔助',
                      f"{r.get('pace',1)} 倍速度"])


def rows_for(body):
    keys = sorted(set(str(key) for key in body.session_ids))
    rows = []
    with database() as db:
        # One lookup per explicitly selected ID works with SQLite and the existing PostgreSQL adapter.
        for key in keys:
            r = db.execute('SELECT * FROM training_sessions WHERE id=?',(key,)).fetchone()
            if r is None:
                raise HTTPException(404,'部分場次不存在，請重新載入分析頁')
            r = dict(r)
            if r['status']=='active':
                raise HTTPException(422,'請先結束訓練再產生分析')
            rows.append(r | {'events':[dict(e) for e in events_for(db,key)]})
    return sorted(rows,key=lambda r:(r['started_at'],r['id']))


def groups_for(rows):
    groups={}
    for r in rows:
        groups.setdefault(condition(r),[]).append(r)
    return list(groups.values())


def fmt(value):
    if value is None:
        return '—'
    return f'{value:,.1f}'.rstrip('0').rstrip('.') if isinstance(value,(float,int)) else str(value)


def stats_table(m):
    return table(['指標','數值'],[(title,fmt(m[key])+unit if m[key] is not None else '—') for key,title,unit in [
        ('n','已記錄題數',' 題'),('rtN','有效反應題數',' 題'),('accuracy','正確率','%'),
        ('mean','平均反應時間',' ms'),('median','反應中位數',' ms'),('sd','樣本標準差',' ms'),
        ('iqr','四分位距',' ms'),('p90','第 90 百分位',' ms'),('cv','變異係數','%'),
        ('fastest','最快反應',' ms'),('slowest','最慢反應',' ms')]])


def table(head, rows):
    return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+escape(str(x))+'</th>' for x in head)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'


def plot(points, x_label, y_label, line=False, y_max=None):
    good=[(x,y,text) for x,y,text in points if y is not None and math.isfinite(y)]
    if not good:
        return '<p>沒有可繪製的有效資料。</p>'
    mx=max(1,max(x for x,_,_ in points)); my=max(1,y_max or 0,max(y for _,y,_ in good))
    px=lambda x:65+x/mx*470
    py=lambda y:225-y/my*180
    content=''
    if line:
        segment=[]
        for x,y,text in points+[(0,None,'')]:
            if y is None:
                if segment:
                    content+='<polyline points="'+' '.join(segment)+'" fill="none" stroke="#246c53" stroke-width="2"/>'
                segment=[]
            else:
                segment.append(f'{px(x)},{py(y)}')
    content+=''.join(f'<circle cx="{px(x)}" cy="{py(y)}" r="4" fill="{"#ad5638" if "錯誤" in text else "#246c53"}"><title>{escape(text)}</title></circle>' for x,y,text in good)
    return (f'<svg viewBox="0 0 580 285" role="img" aria-label="{escape(y_label)}"><path d="M65 35V225H535" stroke="#9aaa9e" fill="none"/>'
            +''.join(f'<text x="57" y="{py(my*t)+4}" text-anchor="end">{fmt(my*t)}</text>' for t in (0,.5,1))
            +''.join(f'<text x="{px(mx*t)}" y="246" text-anchor="middle">{fmt(mx*t)}</text>' for t in (0,.5,1))
            +content+f'<text x="65" y="22">{escape(y_label)}</text><text x="300" y="277" text-anchor="middle">{escape(x_label)}</text></svg>')


def content_for(kind, rows, focus_id=None):
    events=[e for r in rows for e in r['events']]
    m=metrics(events)
    if kind=='summary':
        return stats_table(m)
    if kind=='distribution':
        rt=[e['reaction_time'] for e in events if valid_rt(e)]
        if not rt:
            return '<p>沒有正確作答的有效反應時間。</p>'
        lo,hi=min(rt),max(rt); bins=1 if lo==hi else 6; step=(hi-lo)/bins or 1; counts=[0]*bins
        for v in rt:
            counts[min(bins-1,int((v-lo)/step))]+=1
        return ''.join(f'<p>{fmt(lo+i*step)}–{fmt(hi if bins==1 else lo+(i+1)*step)} ms <meter max="{max(counts)}" value="{n}"></meter> {n} 題</p>' for i,n in enumerate(counts)) + '<p>各區間含左端點，最後一區含右端點。</p>'
    if kind=='speed_accuracy':
        points=[]
        for i,r in enumerate(rows,1):
            s=metrics(r['events'])
            if s['mean'] is not None:
                points.append((s['mean'],s['accuracy'],f'第 {i} 場，{fmt(s["mean"])} ms，{fmt(s["accuracy"])}%'))
        return plot(points,'正確作答平均反應時間（ms）','正確率（%）',y_max=100)+'<p>每點一場，同時考量速度與正確率。</p>'
    if kind=='gonogo':
        return table(['指標','數值'],[(name,fmt(m[k])+unit if m[k] is not None else '—') for k,name,unit in [
            ('goN','Go 題數',' 題'),('goHit','Go 命中率','%'),('omission','Go 漏答率','%'),
            ('nogoN','No-Go 題數',' 題'),('commission','No-Go 誤踩率','%'),('rejection','No-Go 正確抑制率','%'),('hintRate','提示使用率','%')]])
    if kind=='comparison':
        values=[]
        for i,group in enumerate(groups_for(rows),1):
            s=metrics([e for r in group for e in r['events']])
            values.append([f'組 {i} · '+label(group[0]),len(group),s['rtN'],fmt(s['accuracy']),fmt(s['mean']),fmt(s['median']),fmt(s['sd'])])
        return table(['完整條件（不同使用者分組）','場次','有效反應題數','正確率 %','平均 ms','中位數 ms','標準差 ms'],values)
    if kind=='trends':
        focus=next((r for r in rows if r['id']==str(focus_id)),rows[0])
        group=[r for r in rows if condition(r)==condition(focus)]
        points=[(i,metrics(r['events'])['median'],r['started_at']) for i,r in enumerate(group,1)]
        accuracy=[(i,metrics(r['events'])['accuracy'],r['started_at']) for i,r in enumerate(group,1)]
        return '<p>'+escape(label(focus))+'</p>'+('<p>只有一場紀錄，尚無法比較歷次變化。</p>' if len(group)<2 else '')+plot(points,'依時間排序的場次','反應中位數（ms）',True)+plot(accuracy,'依時間排序的場次','正確率（%）',True,100)+content_for('table',group)
    if kind=='session':
        focus=next((r for r in rows if r['id']==str(focus_id)),None)
        if not focus:
            raise HTTPException(422,'請選擇要匯出的單場紀錄')
        ev=focus['events']; mid=len(ev)//2
        values=[(e['task_id'],e.get('reaction_time') if e.get('actual_zone') else None,f"第 {e['task_id']} 題，{'正確' if e['is_correct'] else '錯誤'}") for e in ev]
        parts=[metrics(ev[:mid]),metrics(ev[mid:])] if len(ev)>=2 else []
        return '<p>'+escape(label(focus))+'</p>'+stats_table(metrics(ev))+plot(values,'題目編號','逐題反應時間（ms）',True)+table(['區段','題數','有效反應題數','正確率 %','中位數 ms'],[[name,s['n'],s['rtN'],fmt(s['accuracy']),fmt(s['median'])] for name,s in zip(['前半段','後半段'],parts)])+table(['題號','正確','反應 ms','目標區','實際區'],[[e['task_id'],'是' if e['is_correct'] else '否',fmt(e.get('reaction_time')),e['target_zone'],e.get('actual_zone') or '無作答'] for e in ev])
    return table(['條件','開始時間','題數','有效反應題數','正確率 %','平均 ms','中位數 ms','標準差 ms'],[[label(r),r['started_at'],s['n'],s['rtN'],fmt(s['accuracy']),fmt(s['mean']),fmt(s['median']),fmt(s['sd'])] for r in rows for s in [metrics(r['events'])]])


def store_path():
    location=os.getenv('STEP_MAT_ANALYSIS_STORE')
    if location:
        return Path(location)
    return Path(os.getenv('STEP_MAT_DATABASE') or ROOT/'data'/'training.sqlite3').parent/'analysis_exports.sqlite3'


@contextmanager
def snapshots():
    path=store_path();path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.execute('CREATE TABLE IF NOT EXISTS exports (token TEXT PRIMARY KEY,created_at TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL)')
    try:
        with db:
            yield db
    finally:
        db.close()


def save(kind,payload):
    token=secrets.token_urlsafe(24)
    with snapshots() as db:
        db.execute('INSERT INTO exports VALUES (?,?,?,?)',(token,datetime.now(TAIPEI).isoformat(),kind,json.dumps(payload,ensure_ascii=False,allow_nan=False)))
    return {'token':token,'title':TITLES[kind],'path':'/analysis-share/'+token}


def saved(token):
    if len(token)!=32 or not all(c.isalnum() or c in '_-' for c in token):
        raise HTTPException(404,'找不到這份分析分享')
    with snapshots() as db:
        row=db.execute('SELECT kind,payload,created_at FROM exports WHERE token=?',(token,)).fetchone()
    if not row:
        raise HTTPException(404,'找不到這份分析分享')
    return row[0],json.loads(row[1]),row[2]


def base_url(value):
    try:
        p=urlsplit(value.strip())
        port=p.port
        if p.scheme not in ('http','https') or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ('','/'):
            raise ValueError()
        if p.hostname.lower() in ('localhost','0.0.0.0','::'):
            raise ValueError()
        try:
            addr=ipaddress.ip_address(p.hostname)
            if addr.is_loopback or addr.is_unspecified:
                raise ValueError('loopback')
        except ValueError as e:
            if str(e)=='loopback':raise
    except (ValueError,AttributeError):
        raise HTTPException(422,'請填入手機可連線的 http(s) 網站根網址，例如電腦的區域網路 IP；不能使用 localhost')
    return value.strip().rstrip('/')


def lan_urls(request):
    urls=[]
    configured=os.getenv('STEP_MAT_PUBLIC_URL','').strip()
    if configured:
        try:urls.append(base_url(configured))
        except HTTPException:pass
    try:
        host=base_url(str(request.base_url))
        if host not in urls:urls.append(host)
    except HTTPException:pass
    try:
        addresses=socket.gethostbyname_ex(socket.gethostname())[2]
        for address in sorted(set(addresses)):
            ip=ipaddress.ip_address(address)
            if ip.version==4 and ip.is_private and not ip.is_loopback and not ip.is_link_local:
                url=f'http://{address}:{request.url.port or 80}'
                if url not in urls:urls.append(url)
    except (OSError,ValueError):pass
    return urls


def ai_client():
    # Respect the same test/env configuration as the existing agent.
    if os.getenv('STEP_MAT_ENV')!='off':
        from dotenv import load_dotenv
        configured=os.getenv('STEP_MAT_ENV')
        paths=[Path(configured)] if configured else [ROOT/'.env',ROOT/'agent-edition'/'.env',ROOT.parent/'.env']
        for path in paths:
            if path.is_file():load_dotenv(path);break
    key=os.getenv('GEMINI_API_KEY','').strip()
    if not key:return None
    from google import genai
    from google.genai import types
    return genai.Client(api_key=key,http_options=types.HttpOptions(timeout=25000))


FOCUSES=['速度與正確率','反應穩定度','資料完整性','規則與作答','歷次表現']


def evidence_for(kind,rows,comparison_rows=None):
    if len({r['user_id'] for r in rows})!=1:
        raise HTTPException(422,'AI 摘要請先選擇一位使用者，避免混合不同人的表現')
    events=[e for r in rows for e in r['events']];m=metrics(events)
    days=len({datetime.fromisoformat(r['started_at']).astimezone(TAIPEI).date() for r in rows})
    seconds=sum(r.get('duration') or 0 for r in rows)
    start=datetime.fromisoformat(rows[0]['started_at']).astimezone(TAIPEI).strftime('%Y-%m-%d %H:%M')
    end=datetime.fromisoformat(rows[-1]['started_at']).astimezone(TAIPEI).strftime('%Y-%m-%d %H:%M')
    facts=[{'id':'f0','text':f"紀錄時間為 {start} 至 {end}（臺灣時間）。納入 {days} 天、{len(rows)} 場、{m['n']} 題紀錄，累計訓練 {fmt(seconds)} 秒，有效反應時間共 {m['rtN']} 題。"}]
    accuracy=f"正確率為 {fmt(m['accuracy'])}%。" if m['n'] else '目前沒有逐題紀錄，無法計算正確率。'
    reaction=f"正確作答反應時間中位數為 {fmt(m['median'])} 毫秒，平均為 {fmt(m['mean'])} 毫秒。" if m['rtN'] else '沒有有效的正確作答反應時間，無法分析反應速度。'
    facts.append({'id':'f1','text':accuracy+reaction})
    if m['sd'] is not None:
        facts.append({'id':'f2','text':f"反應時間樣本標準差為 {fmt(m['sd'])} 毫秒，四分位距為 {fmt(m['iqr'])} 毫秒，第 90 百分位為 {fmt(m['p90'])} 毫秒。"})
    if m['goN'] or m['nogoN']:
        facts.append({'id':'f3','text':f"Go 共 {m['goN']} 題，命中率 {fmt(m['goHit'])}%，漏答率 {fmt(m['omission'])}%；No-Go 共 {m['nogoN']} 題，誤踩率 {fmt(m['commission'])}%。"})
    groups=groups_for(comparison_rows if comparison_rows is not None else rows)
    for i,group in enumerate(groups,1):
        first,last=metrics(group[0]['events']),metrics(group[-1]['events'])
        text=f'比較組 {i}（{label(group[0])}）共 {len(group)} 場。'
        if kind=='ai_session':text='在目前所選紀錄內，本場與前一次相同設定的對照資料共 '+str(len(group))+' 場。'
        if len(group)>1 and first['median'] is not None and last['median'] is not None:
            text+=f"相同設定下，首場至末場反應中位數為 {fmt(first['median'])} → {fmt(last['median'])} 毫秒，正確率為 {fmt(first['accuracy'])}% → {fmt(last['accuracy'])}%。"
        else:text+='資料不足，尚無法比較歷次變化。'
        facts.append({'id':f'g{i}','text':text})
    if kind=='ai_session':
        ev=rows[0]['events'];mid=len(ev)//2
        if len(ev)>=2:
            a,b=metrics(ev[:mid]),metrics(ev[mid:])
            facts.append({'id':'half','text':f"前半段 {a['n']} 題、反應中位數 {fmt(a['median'])} 毫秒、正確率 {fmt(a['accuracy'])}%；後半段 {b['n']} 題、反應中位數 {fmt(b['median'])} 毫秒、正確率 {fmt(b['accuracy'])}%。換規則與題型差異也可能影響前後段表現。"})
    tips=[{'id':'maintain','text':'下次先維持本次所選條件中最近一場的遊戲、難度、速度及輔助設定，讓後續紀錄便於比較。'},
          {'id':'review','text':'開始前先確認規則，訓練後搭配錯題、提示使用與正確率回顧反應時間。'},
          {'id':'collect','text':'累積同一使用者與相同完整設定的多場紀錄，再觀察表現變化。'}]
    if kind=='ai_plan':
        facts.append({'id':'settings','text':'建議草稿的設定基準為所選紀錄中的最近一場，'+label(rows[-1])+'。'})
    if any(r['input_mode']=='simulation' for r in rows):
        facts.append({'id':'simulation','text':'本次包含模擬輸入紀錄，僅能用於開發與功能驗證，不能視為真人訓練結果。'})
    if len(groups)>1:
        facts.append({'id':'mixed','text':'本次含多組遊戲設定，合併數據僅供描述，歷次比較已按完整設定分組。'})
    if any(r['status']!='completed' for r in rows):
        facts.append({'id':'stopped','text':'本次包含未完成的場次，未記錄題目不會列入正確率分母。'})
    return facts,tips,m


def select_narrative(kind,facts,tips,use_ai):
    default=[f['id'] for f in facts]
    fallback={'focus':'資料完整性' if any('資料不足' in f['text'] for f in facts) else '速度與正確率','fact_ids':default,'tip_ids':[t['id'] for t in tips]}
    if not use_ai:return fallback,'rules','已選擇使用規則摘要'
    try:
        client=ai_client()
        if client is None:return fallback,'rules','未設定 Gemini 金鑰，已使用規則摘要'
        from google.genai import types
        prompt={'task':TITLES[kind],'verified_facts':facts,'approved_tips':tips,'allowed_focus':FOCUSES}
        response=client.models.generate_content(model=os.getenv('GEMINI_MODEL','gemini-3.8-flash'),contents=json.dumps(prompt,ensure_ascii=False),config=types.GenerateContentConfig(
            temperature=.1,response_mime_type='application/json',system_instruction='你是智慧踩踏地墊訓練分析助理。依據已驗證事實，選擇摘要重點與建議。只能輸出 JSON，包含 focus（allowed_focus 其中一項）、fact_ids（verified_facts 的 id 陣列）、tip_ids（approved_tips 的 id 陣列）。優先選擇題數、正確率、速度、穩定度、相同條件趨勢；保留資料不足及模擬輸入提醒。不得撰寫額外句子、數字或診斷。數字與原句會由程式保留。'))
        proposed=json.loads(response.text or '{}')
        allowed_f={f['id'] for f in facts};allowed_t={t['id'] for t in tips}
        if (set(proposed)!={'focus','fact_ids','tip_ids'} or proposed['focus'] not in FOCUSES
            or not isinstance(proposed['fact_ids'],list) or not proposed['fact_ids']
            or not isinstance(proposed['tip_ids'],list)
            or any(not isinstance(k,str) or k not in allowed_f for k in proposed['fact_ids'])
            or any(not isinstance(k,str) or k not in allowed_t for k in proposed['tip_ids'])):
            raise ValueError('unsupported evidence selection')
        required=[f['id'] for f in facts if f['id'] in {'f0','f1','settings','simulation','mixed','stopped'} or '資料不足' in f['text']]
        proposed['fact_ids']=list(dict.fromkeys(required+proposed['fact_ids']))
        if kind=='ai_plan' and not proposed['tip_ids']:proposed['tip_ids']=['maintain','review']
        return proposed,'gemini','Gemini 選擇重點，事實與數值由程式保留原文'
    except Exception as e:
        return fallback,'rules',f'Gemini 未完成或結果未通過查核（{type(e).__name__}），已使用規則摘要'


def register_analysis(app:FastAPI):
    @app.get('/api/analysis/status')
    def status(request:Request):
        return {'share_bases':lan_urls(request),'snapshot_storage':'server_local','ai_mode':'gemini_or_rules'}

    @app.post('/api/analysis/share')
    def share(body:Share):
        rows=rows_for(body)
        if body.kind=='session':rows=[r for r in rows if r['id']==str(body.focus_id)]
        if body.kind=='trends':
            focus=next((r for r in rows if r['id']==str(body.focus_id)),rows[0])
            rows=[r for r in rows if condition(r)==condition(focus)]
        if not rows:raise HTTPException(422,'請選擇一場紀錄')
        return save(body.kind,{'html':content_for(body.kind,rows,body.focus_id),'sessions':len(rows),'tasks':sum(len(r['events']) for r in rows),'note':'固定快照，依匯出時選取的紀錄計算。不同使用者以獨立組別呈現，不包含姓名或帳號。'})

    @app.post('/api/analysis/generate')
    def generate(body:Generate):
        rows=rows_for(body)
        comparison_rows=None
        if len({r['user_id'] for r in rows})!=1:
            raise HTTPException(422,'AI 摘要請先選擇一位使用者，避免混合不同人的表現')
        if body.kind=='ai_session':
            selected_rows=rows
            rows=[r for r in rows if r['id']==str(body.focus_id)]
            if not rows:raise HTTPException(422,'請先選擇要生成摘要的場次')
            comparison_rows=[r for r in selected_rows if condition(r)==condition(rows[0]) and r['started_at']<=rows[0]['started_at']][-2:]
        if body.kind=='ai_weekly':
            try:end=datetime.strptime(body.end_date,'%Y-%m-%d').date() if body.end_date else datetime.now(TAIPEI).date()
            except ValueError:raise HTTPException(422,'週報結束日期無效')
            start=end-timedelta(days=6)
            rows=[r for r in rows if start<=datetime.fromisoformat(r['started_at']).astimezone(TAIPEI).date()<=end]
            if not rows:raise HTTPException(422,'所選紀錄在這七天內沒有場次，請調整週報日期或分析篩選')
        facts,tips,m=evidence_for(body.kind,rows,comparison_rows)
        selected,source,note=select_narrative(body.kind,facts,tips,body.use_ai)
        by_fact={f['id']:f['text'] for f in facts};by_tip={t['id']:t['text'] for t in tips}
        paragraphs=[by_fact[k] for k in selected['fact_ids']]
        suggestions=[by_tip[k] for k in dict.fromkeys(selected['tip_ids'])]
        if body.kind=='ai_plan':paragraphs.insert(0,'以下為建議草稿，請由陪同者或工作人員確認後使用。')
        html='<p class="badge">'+('Gemini 整理重點' if source=='gemini' else '規則摘要')+'</p><h2>'+escape(selected['focus'])+'</h2>'+''.join('<p>'+escape(p)+'</p>' for p in paragraphs)
        if suggestions:html+='<h2>下次訓練建議</h2><ul>'+''.join('<li>'+escape(p)+'</li>' for p in suggestions)+'</ul>'
        html+='<h2>統計依據</h2>'+stats_table(m)+'<p>'+escape(note)+'</p>'
        payload={'html':html,'sessions':len(rows),'tasks':m['n'],'note':note}
        if body.kind=='ai_weekly':payload['period']={'start':start.isoformat(),'end':end.isoformat()}
        shared=save(body.kind,payload)
        return shared|{'source':source,'note':note,'focus':selected['focus'],'paragraphs':paragraphs,'suggestions':suggestions,'metrics':m,'period':payload.get('period')}

    @app.get('/api/analysis/share/{token}/qr.png')
    def qr_png(token:str,base:str):
        saved(token)
        url=base_url(base)+'/analysis-share/'+token
        import qrcode
        image=qrcode.make(url,error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=10,border=4)
        output=io.BytesIO();image.save(output,format='PNG')
        return Response(output.getvalue(),media_type='image/png',headers={'Content-Disposition':f'attachment; filename="analysis-{token[:8]}-qr.png"','Cache-Control':'no-store'})

    @app.get('/analysis-share/{token}',response_class=HTMLResponse)
    def shared_page(token:str):
        kind,payload,created=saved(token)
        body=f'<p class="eyebrow">SMART STEP MAT · ANALYSIS</p><h1>{escape(TITLES[kind])}</h1><p>建立時間 {escape(created)} · {payload["sessions"]} 場 · {payload["tasks"]} 題</p>'
        if payload.get('period'):body+='<p>週報區間 '+escape(payload['period']['start'])+' 至 '+escape(payload['period']['end'])+'</p>'
        body+='<p>'+escape(payload['note'])+'</p>'+payload['html']+'<footer>'+escape(DISCLAIMER)+'</footer>'
        page='<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>'+escape(TITLES[kind])+'</title><style>body{font-family:system-ui,"Microsoft JhengHei",sans-serif;background:#f3f3ed;color:#20352e;margin:0;padding:24px;line-height:1.8}main{max-width:960px;margin:auto;padding:28px;background:#fffef8;border:1px solid #dde2d9;border-radius:16px}h1{font-size:1.8rem}h2{font-size:1.2rem}.eyebrow,.badge{color:#246c53;font-weight:700}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;margin:16px 0;font-size:.9rem}td,th{border-bottom:1px solid #dce2da;padding:10px;text-align:left}th{background:#e7efe4}svg{width:100%;max-height:400px}svg text{font-size:12px;fill:#20352e}meter{width:35%;margin:0 10px}footer{border-top:1px solid #ddd;margin-top:30px;padding-top:18px;font-size:.85rem;color:#56645e}@media(max-width:600px){body{padding:12px}main{padding:18px}td,th{min-width:90px}}@media print{body{background:white;padding:0}main{border:0}}</style></head><body><main>'+body+'</main></body></html>'
        return HTMLResponse(page,headers={'Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'"})
