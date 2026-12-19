import os,json,unittest,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from app import app
from temporal import forecast_weekly,origins,choose,benchmark,METHODS
from policy import response,DEMO_POLICIES
from security import Guard
class FinalTests(unittest.TestCase):
    def test_temporal_no_future_leakage(self):
        weeks=[{'start':str(i),'end':str(i),'count':100,'complaints':10+i,'rate':(10+i)/100} for i in range(30)]
        a=forecast_weekly(weeks[:20]);weeks[20]['complaints']=100
        self.assertEqual(a,forecast_weekly(weeks[:20]))
        r=benchmark(weeks);self.assertGreater(r['test_origins'],0)
        self.assertIn(r['development_selected_reference'],METHODS)
    def test_sparse_forecast(self):
        w=[{'count':1,'complaints':1}]*8;f=forecast_weekly(w)
        self.assertIsNone(f['next_rate']);self.assertEqual(f['prediction_interval'],[None,None])
    def test_public_mode(self):
        c=TestClient(app);original=os.environ.get('RESOLVEIQ_PUBLIC_DEMO')
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['RESOLVEIQ_PUBLIC_DEMO']='1';old=os.environ.get('RESOLVEIQ_DB');os.environ['RESOLVEIQ_DB']=str(Path(tmp)/'public.sqlite')
            try:
                self.assertTrue(c.get('/config').json()['public_demo'])
                rows=c.get('/demo').json()['reviews'];h={'X-Workspace-Key':'d'*64}
                self.assertEqual(c.post('/runs',headers=h,json={'label':'Sample · baseline','reviews':rows}).status_code,200)
                rows[0]['text']='Private review'
                self.assertEqual(c.post('/runs',headers=h,json={'label':'Sample · baseline','reviews':rows}).status_code,403)
                self.assertEqual(c.post('/draft',json={'text':'test','policies':[]}).status_code,403)
                self.assertEqual(c.post('/aspects/predict',json={'texts':['x'*801]}).status_code,422)
                self.assertEqual(c.post('/aspects/predict',content=b'x'*(768*1024+1)).status_code,413)
                self.assertIn('content-security-policy',c.get('/').headers)
                self.assertEqual(c.get('/runs',headers={'X-Workspace-Key':'e'*64}).json(),[])
            finally:
                if original is None:os.environ.pop('RESOLVEIQ_PUBLIC_DEMO',None)
                else:os.environ['RESOLVEIQ_PUBLIC_DEMO']=original
                if old is None:os.environ.pop('RESOLVEIQ_DB',None)
                else:os.environ['RESOLVEIQ_DB']=old
    def test_policy(self):
        self.assertEqual(response('please report the rude staff',DEMO_POLICIES)['citations'][0]['id'],'P-SVC-01')
        self.assertEqual(response('astronomy telescope observatory',DEMO_POLICIES)['status'],'abstained')
        self.assertEqual(response('delivery',DEMO_POLICIES+[DEMO_POLICIES[0]])['status'],'abstained')
    def test_reports(self):
        c=TestClient(app);r=c.get('/temporal/evaluation').json()
        self.assertEqual(r['reviews_in_full_weeks'],sum(w['count'] for w in r['weeks']))
        self.assertEqual(r['benchmark']['test_origins'],50)
        p=c.get('/policy/evaluation').json()
        self.assertEqual(p['selected_model'],max(p['results'],key=lambda x:(x['development']['accuracy'],-x['development']['unrelated_false_accepts'],x['model']))['model'])
    def test_rate_limit(self):
        g=Guard(None)
        self.assertTrue(all(g.allow('a') for _ in range(90)));self.assertFalse(g.allow('a'));self.assertTrue(g.allow('b'))
if __name__=='__main__':unittest.main()
