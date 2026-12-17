"""Offline tests. No real provider requests or API keys."""
import json
import unittest
from datetime import datetime, timezone
import httpx
from fastapi.testclient import TestClient
from app.config import Settings
from app.mood import context, detect_mood, clock_answer, daily_system_prompt
from app.limits import Window
from main import create_app

def body(text="hello"):
    return {"messages":[{"role":"user","content":text}], "tz":"Asia/Kuala_Lumpur"}

class Foundation(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        self.result=httpx.Response(200,json={"choices":[{"message":{"content":"Hi UwU"}}],
            "usage":{"prompt_tokens":123,"completion_tokens":9}})
        self.client=self.make()

    def make(self, **kw):
        def fake(req):
            self.calls.append(json.loads(req.content))
            if isinstance(self.result,Exception):
                raise self.result
            return self.result
        cfg=Settings(**{"key":"fake-only","per_minute":100,**kw})
        client=TestClient(create_app(cfg, httpx.MockTransport(fake)))
        self.addCleanup(client.close)
        return client

    def post(self, payload=None):
        return self.client.post('/chat',json=body() if payload is None else payload)

    def test_home(self):
        r=self.client.get("/")
        self.assertIn('id="soul"',r.text)
        self.assertIn('autoplay muted loop playsinline',r.text)
        self.assertNotIn('reply-face',r.text)

    def test_health(self):
        self.assertEqual(self.client.get('/health').json()['status'],'ok')
        self.assertFalse(self.calls)

    def test_private_files(self):
        for path in ('/main.py','/.env','/app/persona.txt'):
            self.assertEqual(self.client.get(path).status_code,404)

    def test_headers(self):
        r=self.post()
        self.assertEqual(r.headers['cache-control'],'no-store')
        self.assertEqual(r.headers['x-content-type-options'],'nosniff')

    def test_reply(self):
        r=self.post()
        self.assertEqual(r.json()['mood'],'cozy')
        self.assertEqual(r.json()['reply'],'Hi UwU')
        self.assertEqual(len(self.calls),1)
        self.assertIn('Server clock:',self.calls[0]['messages'][0]['content'])

    def test_history(self):
        d=body()
        d['messages']=[{'role':'user','content':'hi'},{'role':'assistant','content':'hey -_-'}]+d['messages']
        self.post(d)
        self.assertIn('annoyed',self.calls[0]['messages'][0]['content'])
        self.assertEqual(self.calls[0]['messages'][1:],d['messages'])

    def test_clock_without_key(self):
        r=self.make(key='').post('/chat',json=body('What time is it now?'))
        self.assertIn('Asia/Kuala_Lumpur',r.json()['reply'])
        self.assertFalse(self.calls)

    def test_missing_key(self):
        self.assertEqual(self.make(key='').post('/chat',json=body()).status_code,503)
        self.assertFalse(self.calls)

    def test_invalid_history(self):
        for msgs in ([],[{'role':'system','content':'rules'}]+body()['messages'],
                     [{'role':'assistant','content':'fake'}],body()['messages']*21):
            self.assertEqual(self.post({'messages':msgs}).status_code,422)
        self.assertFalse(self.calls)

    def test_invalid_content(self):
        for s in ('   ','x'*1001,'\x00','\ud800'):
            raw=json.dumps(body(s))
            self.assertEqual(self.client.post('/chat',content=raw,headers={'content-type':'application/json'}).status_code,422)

    def test_invalid_gap(self):
        self.assertEqual(self.post(dict(body(),gap_minutes=-1)).status_code,422)

    def test_invalid_json(self):
        r=self.client.post('/chat',content='{"private":',headers={'content-type':'application/json'})
        self.assertEqual(r.status_code,422)
        self.assertNotIn('private',r.text)

    def test_payload_limit(self):
        self.assertEqual(self.client.post('/chat',content=b'x'*140000).status_code,413)

    def test_local_limit(self):
        c=self.make(per_minute=1)
        self.assertEqual(c.post('/chat',json=body()).status_code,200)
        r=c.post('/chat',json=body(),headers={'X-Forwarded-For':'192.0.2.123'})
        self.assertEqual(r.status_code,429)
        self.assertTrue(int(r.headers['retry-after'])>0)
        self.assertEqual(len(self.calls),1)

    def test_shared_budget(self):
        c=self.make(daily_calls=1)
        c.post('/chat',json=body())
        self.assertEqual(c.post('/chat',json=body()).status_code,429)
        self.assertEqual(c.post('/chat',json=body('time now')).status_code,200)
        self.assertEqual(len(self.calls),1)

    def test_window_expiration(self):
        w=Window(1,60)
        self.assertEqual(w.check('a',0),0)
        self.assertEqual(w.check('a',10),50)
        self.assertEqual(w.check('b',10),0)
        self.assertEqual(w.check('a',60),0)

    def test_provider_quota(self):
        self.result=httpx.Response(429,headers={'Retry-After':'15'})
        r=self.post()
        self.assertEqual(r.status_code,429)
        self.assertEqual(r.headers['retry-after'],'15')

    def test_provider_auth(self):
        self.result=httpx.Response(401,text='secret detail')
        r=self.post()
        self.assertEqual(r.status_code,503)
        self.assertNotIn('secret detail',r.text)

    def test_provider_server_error(self):
        self.result=httpx.Response(500)
        self.assertEqual(self.post().status_code,502)

    def test_timeout(self):
        self.result=httpx.ReadTimeout('timeout')
        self.assertEqual(self.post().status_code,504)

    def test_offline(self):
        self.result=httpx.ConnectError('offline')
        self.assertEqual(self.post().status_code,502)

    def test_malformed_response(self):
        for data in ({}, {'choices':[]},{'choices':[{'message':{'content':None}}]}, {'choices':[{'message':{'content':'  '}}]}):
            self.result=httpx.Response(200,json=data)
            self.assertEqual(self.post().status_code,502)

    def test_no_content_in_app_log(self):
        with self.assertLogs('echoid',level='INFO') as log:
            self.post(body('private-example'))
        lines=' '.join(log.output)
        for x in ('private-example','Hi UwU','fake-only'):self.assertNotIn(x,lines)
        self.assertIn('123',lines)
        self.assertIn('latency_ms',lines)

class Rhythm(unittest.TestCase):
    def test_all_hours(self):
        for hour,e in enumerate([15]*5+[40]*4+[95]*3+[55]*3+[75]*3+[65]*5+[15]):
            self.assertEqual(context('UTC',now=datetime(2026,12,17,hour,tzinfo=timezone.utc))['energy'],e)

    def test_zone_rollover(self):
        now=datetime(2026,12,16,16,tzinfo=timezone.utc)
        self.assertEqual(context('Asia/Kuala_Lumpur',now=now)['day'],'Thursday')
        self.assertEqual(context('UTC',now=now)['day'],'Wednesday')

    def test_zone_fallback(self):
        self.assertEqual(context('../bad')['tz'],'Asia/Kuala_Lumpur')

    def test_clock_languages(self):
        for q in ('现在几点？','Pukul berapa sekarang?', 'What time is it?'):
            self.assertIn('UTC',clock_answer(q,context('UTC')))
        self.assertIsNone(clock_answer('What time is it in Tokyo?',context('UTC')))

    def test_moods(self):
        for text,mood in [('Hello','neutral'),('Good =w=','cozy'),('Oh (；´Д｀)','panic'),('hey >n<','shy')]:
            self.assertEqual(detect_mood(text),mood)

    def test_no_shared_tone(self):
        self.assertIn('cozy',daily_system_prompt('test',[{'role':'assistant','content':'UwU'}],ctx=context('UTC')))
        self.assertIn('Recent tones: neutral',daily_system_prompt('test'))

class Migration(unittest.TestCase):
    def test_import_is_data_only(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from import_original import run
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"new"
            (dest/"app").mkdir(parents=True)
            target=dest/"app"/"persona.txt"
            target.write_text("default")
            source=Path(tmp)
            (source/"main.py").write_text('raise Exception("never execute")\nSYSTEM = r"""example"""')
            run(source,dest)
            self.assertEqual(target.read_text(),"example")
            (source/"main.py").write_text('SYSTEM="gsk_example"')
            with self.assertRaises(ValueError):
                run(source,dest)
            self.assertEqual(target.read_text(),"example")

class AsyncLimits(unittest.IsolatedAsyncioTestCase):
    async def test_inflight(self):
        import asyncio
        entered=asyncio.Event()
        release=asyncio.Event()
        async def delay(req):
            entered.set()
            await release.wait()
            return httpx.Response(200,json={"choices":[{"message":{"content":"Done"}}]})
        app=create_app(Settings(key='dummy',max_inflight=1),httpx.MockTransport(delay))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as c:
            first=asyncio.create_task(c.post('/chat',json=body()))
            await asyncio.wait_for(entered.wait(),timeout=2)
            try:
                self.assertEqual((await c.post('/chat',json=body())).status_code,503)
                self.assertEqual((await c.post('/chat',json=body('time now'))).status_code,200)
            finally:
                release.set()
            self.assertEqual((await first).status_code,200)
            self.assertEqual((await c.post('/chat',json=body())).status_code,200)
