import unittest,json,hashlib,gzip
import numpy as np
from fastapi.testclient import TestClient
from app import app
from aspects import load,split,threshold_for,LABELS,REPORT,DATA
class AspectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=TestClient(app);cls.report=json.loads(REPORT.read_text())
    def test_group_split_and_source(self):
        raw,clean,_,y,g=load();self.assertEqual(len(raw),10000)
        self.assertEqual(len(clean),self.report['unique_rows']);self.assertEqual(y.shape[1],36)
        self.assertEqual(hashlib.sha256(gzip.open(DATA/'reviews.jsonl.gz','rb').read()).hexdigest(),self.report['dataset_sha256'])
        tr,va,te=split(g)
        groups=[set(g[i]) for i in (tr,va,te)]
        self.assertFalse(groups[0]&groups[1] or groups[0]&groups[2] or groups[1]&groups[2])
        self.assertEqual(sum(len(i) for i in (tr,va,te)),len(clean))
    def test_selection_protocol(self):
        r=self.report
        models=[x for x in r['results'] if x['model']!='label_prevalence']
        best=max(models,key=lambda m:(m['validation_micro_f1'],m['model']))
        self.assertEqual(r['selected_model'],best['model']);self.assertEqual(r['selected_threshold'],best['threshold'])
        self.assertEqual(len(best['test']['label_metrics']),len(LABELS))
    def test_threshold(self):
        y=np.array([[1,0],[0,1]])
        p=np.array([[.7,.21],[.2,.8]])
        t=threshold_for(y,p)
        self.assertTrue(np.array_equal(p>=t,y))
    def test_api_benchmark(self):
        r=self.c.get('/aspects/evaluation');self.assertEqual(r.status_code,200);self.assertEqual(r.json()['raw_rows'],10000)
    def test_api_validation(self):
        for data in [{'texts':[]},{'texts':['  ']},{'texts':['x']*101},{'texts':['x'*4001]}]:
            self.assertEqual(self.c.post('/aspects/predict',json=data).status_code,422)
    def test_inference_contract(self):
        texts=['Excellent customer service but the app keeps crashing.','Very expensive and awful phone support.','zxqvzxqvzxqv']
        r=self.c.post('/aspects/predict',json={'texts':texts})
        self.assertEqual(r.status_code,200,r.text[:500]);d=r.json()
        self.assertEqual(d['model'],self.report['selected_model']);self.assertEqual(len(d['results']),len(texts))
        for result in d['results']:
            self.assertEqual(result['abstained'],not result['predictions'])
            for p in result['predictions']:
                self.assertGreaterEqual(p['score']+1e-4,d['threshold'])
                self.assertIn(p['sentiment'],('negative','neutral','positive'))
                self.assertTrue(any(l.startswith(p['category']+'.') for l in LABELS))
        # Model must expose real learned predictions on at least one review.
        self.assertTrue(any(r['predictions'] for r in d['results'][:2]))
if __name__=='__main__':unittest.main()
