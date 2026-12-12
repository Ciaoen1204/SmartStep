"""Deterministic server metrics, AI evidence validation and QR snapshots."""
import importlib
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from analysis_browser_test import fixtures

ROOT=Path(__file__).resolve().parents[1]


def main():
    edition=ROOT/'agent-edition' if '--agent' in sys.argv else ROOT
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        db=Path(temp)/'training.sqlite3';keys=fixtures(edition,db)
        os.environ.update(STEP_MAT_DATABASE=str(db),STEP_MAT_ENV='off',GEMINI_API_KEY='',STEP_MAT_ANALYSIS_STORE=str(Path(temp)/'shares.sqlite3'))
        sys.path.insert(0,str(edition/'tools'))
        service=importlib.import_module('analysis_service')
        app=FastAPI();service.register_analysis(app)
        with TestClient(app) as client:
            selected={'session_ids':keys[:3],'focus_id':keys[0]}
            for kind in service.TITLES:
                if kind.startswith('ai_'):continue
                response=client.post('/api/analysis/share',json=selected|{'kind':kind})
                assert response.status_code==200,(kind,response.text)
                data=response.json();page=client.get(data['path'])
                assert page.status_code==200
                assert 'noindex' in page.headers['x-robots-tag']
                assert service.TITLES[kind] in page.text
                assert 'session_ids' not in page.text
                assert keys[0] not in page.text
                url='http://192.168.1.22:8000'
                import qrcode
                original=qrcode.make
                with patch.object(qrcode,'make',wraps=original) as make:
                    qr=client.get(f'/api/analysis/share/{data["token"]}/qr.png',params={'base':url})
                    assert qr.status_code==200,qr.text
                    assert make.call_args.args[0]==url+data['path']
                with Image.open(io.BytesIO(qr.content)) as image:
                    assert image.format=='PNG' and image.width>=290
                assert 'attachment' in qr.headers['content-disposition']
                assert client.get(f'/api/analysis/share/{data["token"]}/qr.png',params={'base':'http://localhost:8000'}).status_code==422
            result=client.post('/api/analysis/generate',json=selected|{'kind':'ai_session','use_ai':False}).json()
            assert result['metrics']['median']==150
            assert result['metrics']['rtN']==2
            assert result['source']=='rules'
            assert client.get(result['path']).status_code==200
            compared=client.post('/api/analysis/generate',json=selected|{'kind':'ai_session','focus_id':keys[1],'use_ai':False}).json()
            assert any('對照資料共 2 場' in p for p in compared['paragraphs'])
            assert any('150 → 150' in p for p in compared['paragraphs'])
            weekly=client.post('/api/analysis/generate',json=selected|{'kind':'ai_weekly','end_date':'2099-01-01','use_ai':False}).json()
            assert weekly['period']=={'start':'2098-12-26','end':'2099-01-01'}
            assert weekly['metrics']['n']==8 and weekly['metrics']['rtN']==4
            assert client.post('/api/analysis/generate',json=selected|{'kind':'ai_weekly','end_date':'2099-02-31'}).status_code==422
            assert client.post('/api/analysis/generate',json=selected|{'kind':'ai_weekly','end_date':'2090-01-01'}).status_code==422
            plan=client.post('/api/analysis/generate',json=selected|{'kind':'ai_plan','use_ai':False}).json()
            assert len(plan['suggestions'])>=1 and '草稿' in plan['paragraphs'][0]
            def fake(text):
                return SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw:SimpleNamespace(text=text)))
            with patch.object(service,'ai_client',return_value=fake(json.dumps({'focus':'反應穩定度','fact_ids':['f2'],'tip_ids':['review']}))):
                valid=client.post('/api/analysis/generate',json=selected|{'kind':'ai_weekly','end_date':'2099-01-01'}).json()
                assert valid['source']=='gemini'
                assert any('納入' in p for p in valid['paragraphs'])
                assert any('正確率' in p for p in valid['paragraphs'])
            with patch.object(service,'ai_client',return_value=fake('{"focus":"診斷","fact_ids":["invented"],"tip_ids":[]}')):
                invalid=client.post('/api/analysis/generate',json=selected|{'kind':'ai_plan'}).json()
                assert invalid['source']=='rules'
                assert '未通過查核' in invalid['note']
            assert client.post('/api/analysis/share',json=selected|{'kind':'unknown'}).status_code==422
            assert client.post('/api/analysis/share',json={'session_ids':[],'kind':'summary'}).status_code==422
            assert client.get('/analysis-share/'+'x'*32).status_code==404
            assert client.get('/analysis-share/invalid').status_code==404
            for bad in ['https://name:secret@example.com','file:///tmp','http://127.0.0.1:8000','http://0.0.0.0','http://example.com/?x=1','http://[::1]:8000']:
                try:service.base_url(bad)
                except Exception:pass
                else:raise AssertionError(bad)
        print(edition.name+': 8 QR export types, PNG payloads, persistent snapshots, AI evidence selection and fallback passed')


if __name__=='__main__':main()
