import unittest
from engine import analyze, wilson, redact
from demo import demo
from policy import response, DEMO_POLICIES
from nlp import load_data

class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.rows=demo();cls.report=analyze(cls.rows)
    def test_real_dataset(self):
        raw,unique=load_data();self.assertEqual(len(raw),3000);self.assertLessEqual(len(unique),3000);self.assertGreater(len(unique),2900)
    def test_demo_alert(self):
        r=self.report;i=next(x for x in r['issues'] if x['aspect']=='delivery')
        self.assertTrue(i['alert']);self.assertGreater(i['recent_rate'],i['previous_rate']);self.assertEqual(r['count'],1620);self.assertEqual(r['window_sizes'],[450,450]);self.assertEqual(sum(i['branch_counts'].values()),i['recent_count'])
    def test_evidence(self):
        m={r['id']:r for r in self.rows}
        for i in self.report['issues']:
            for e in i['evidence']:
                self.assertIn(e['id'],m);self.assertEqual(m[e['id']]['source'],'owned');self.assertIn(e['clause'].lower(),e['text'].lower())
                self.assertLessEqual(i['priority'],100);self.assertLessEqual(i['adjusted_p'],1)
    def test_duplicate(self):
        with self.assertRaises(ValueError):analyze([self.rows[0],self.rows[0]])
    def test_empty(self):self.assertEqual(analyze([])['count'],0)
    def test_small_sample(self):self.assertFalse(any(i['alert'] for i in analyze(self.rows[:12])['issues']))
    def test_reproducible(self):self.assertEqual(self.report,analyze(list(reversed(self.rows))))
    def test_competitor_excluded(self):
        rr=analyze([r for r in self.rows if r['source']=='owned'])
        self.assertEqual(rr['issues'],self.report['issues'])
        self.assertTrue(self.report['competitors'])
    def test_forecast(self):
        f=self.report['forecast'];self.assertEqual(len(f['weeks']),8);self.assertGreaterEqual(f['backtest']['folds'],4);self.assertTrue(0<=f['next_rate']<=1)
    def test_redaction(self):
        self.assertNotIn('test@example.com',redact('email test@example.com and 123-456-7890'))
        self.assertNotIn('123-456',redact('123-456-7890'))
    def test_ci(self):
        self.assertEqual(wilson(0,0),[None,None]);lo,hi=wilson(3,10);self.assertLess(lo,.3);self.assertGreater(hi,.3)
    def test_policy_grounding(self):
        p=response('My courier delivery was late',DEMO_POLICIES,'delivery');self.assertEqual(p['citations'][0]['id'],'P-DEL-01');self.assertIn('delivery',p['draft'])
        self.assertEqual(response('astronomy telescope',DEMO_POLICIES)['status'],'abstained')
        self.assertEqual(response('courier',[])['status'],'abstained')

if __name__=='__main__':unittest.main()
