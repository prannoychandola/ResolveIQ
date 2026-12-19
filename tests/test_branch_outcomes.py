"""Regression tests for scoped findings, intervention overlap and peer comparability."""
import unittest,tempfile,os
from pathlib import Path
from fastapi.testclient import TestClient
from app import app
from store import aspect_sample,peer_comparison

class BranchOutcomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.prior=os.environ.get('RESOLVEIQ_DB')
        os.environ['RESOLVEIQ_DB']=str(Path(cls.temp.name)/'scopes.sqlite')
        cls.c=TestClient(app);cls.h={'X-Workspace-Key':'c'*64}
        baseline=cls.c.post('/runs',headers=cls.h,json={'label':'Baseline','reviews':cls.c.get('/demo').json()['reviews']})
        assert baseline.status_code==200,baseline.text
        cls.baseline_run=baseline.json();cls.rid=cls.baseline_run['id'];cls.report=cls.baseline_run['report']
    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()
        if cls.prior is None:os.environ.pop('RESOLVEIQ_DB',None)
        else:os.environ['RESOLVEIQ_DB']=cls.prior
    def create(self,scope,aspect='delivery'):
        return self.c.post('/actions',headers=self.h,json={'run_id':self.rid,'aspect':aspect,'owner':'Operations','branch':scope})
    def test_breakdown_reconciles(self):
        for issue in self.report['issues']:
            b=issue['branch_breakdown']
            self.assertEqual(sum(x['previous_count'] for x in b),issue['previous_count'])
            self.assertEqual(sum(x['recent_count'] for x in b),issue['recent_count'])
            self.assertEqual(sum(x['previous_n'] for x in b),self.report['window_sizes'][0])
            self.assertEqual(sum(x['recent_n'] for x in b),self.report['window_sizes'][1])
    def test_reject_unknown_branch(self):
        self.assertEqual(self.create('Nonexistent').status_code,422)
    def test_branch_workflow(self):
        a=self.create('North');self.assertEqual(a.status_code,200,a.text)
        a=a.json();aid=a['id'];self.assertEqual(a['branch'],'North')
        expected=aspect_sample(self.report,'delivery','North')
        self.assertEqual(a['baseline']['count'],expected['count'])
        self.assertEqual(a['baseline']['n'],150)
        self.assertEqual(self.create('North').status_code,422)
        self.assertEqual(self.create(None).status_code,422)
        # A different location may own a distinct, nonoverlapping action.
        self.assertEqual(self.create('Central').status_code,200)
        for version,status in [(1,'in_progress'),(2,'implemented')]:
            r=self.c.patch('/actions/'+aid,headers=self.h,json={'version':version,'status':status,'effective_date':'2026-10-30'})
            self.assertEqual(r.status_code,200,r.text)
        data=self.c.get('/demo?followup=true').json()['reviews']
        f=self.c.post('/runs',headers=self.h,json={'label':'Followup','reviews':data}).json()
        endpoint='/actions/'+aid+'/outcome/'
        result=self.c.get(endpoint+f['id'],headers=self.h)
        self.assertEqual(result.status_code,200,result.text);o=result.json()
        self.assertEqual(o['branch'],'North');self.assertEqual(o['followup']['n'],150)
        self.assertLess(o['change_pp'],0);p=o['peer_comparison'];self.assertEqual(p['status'],'available')
        self.assertEqual({x['branch'] for x in p['peers']},{'Central','South'})
        self.assertAlmostEqual(sum(x['weight'] for x in p['peers']),1)
        self.assertAlmostEqual(p['peer_adjusted_change_pp'],o['change_pp']-p['peer_change_pp'],places=1)
        # Never silently drop a missing comparator or substitute another branch.
        partial=self.c.post('/runs',headers=self.h,json={'label':'Missing peer','reviews':[r for r in data if r['branch']!='South']}).json()
        result=self.c.get(endpoint+partial['id'],headers=self.h).json()
        self.assertEqual(result['peer_comparison']['status'],'unavailable')
        self.assertAlmostEqual(result['change_pp'],o['change_pp'])
        absent=self.c.post('/runs',headers=self.h,json={'label':'Missing treatment','reviews':[r for r in data if r['branch']!='North']}).json()
        self.assertEqual(self.c.get(endpoint+absent['id'],headers=self.h).status_code,422)
        print('Simulated North result:',o['baseline']['count'],o['followup']['count'],o['change_pp'],'pp; peer-adjusted',p['peer_adjusted_change_pp'],'pp')
    def test_peer_fixed_weights(self):
        action={'branch':'North','aspect':'delivery','peer_eligible':True,'peer_baseline':[
           {'branch':'A','n':20,'count':2,'rate':.1},{'branch':'B','n':80,'count':32,'rate':.4}]}
        f={'branches':[{'branch':'A','count':80,'aspect_counts':{'delivery':16}},
                       {'branch':'B','count':20,'aspect_counts':{'delivery':8}}]}
        p=peer_comparison(action,f,-.2)
        self.assertEqual(p['status'],'available')
        self.assertAlmostEqual(p['baseline_rate'],.34)
        self.assertAlmostEqual(p['followup_rate'],.36)
        self.assertAlmostEqual(p['peer_adjusted_change_pp'],-22)
        f['branches'][0]['count']=19
        self.assertEqual(peer_comparison(action,f,-.2)['status'],'unavailable')
    def test_legacy_branch_counts(self):
        legacy={'branches':[{'branch':'A','count':23,'aspects':{'delivery':7/23}}]}
        self.assertEqual(aspect_sample(legacy,'delivery','A')['count'],7)
        self.assertIsNone(aspect_sample(legacy,'delivery','B'))

if __name__=='__main__':unittest.main()
