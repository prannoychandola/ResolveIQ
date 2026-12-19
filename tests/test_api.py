import unittest,tempfile,os
from pathlib import Path
from fastapi.testclient import TestClient
from app import app
class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();os.environ['RESOLVEIQ_DB']=str(Path(cls.temp.name)/'db.sqlite')
        cls.c=TestClient(app);cls.h={'X-Workspace-Key':'a'*64};cls.other={'X-Workspace-Key':'b'*64}
    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup();os.environ.pop('RESOLVEIQ_DB',None)
    def test_health(self):self.assertEqual(self.c.get('/health').status_code,200)
    def test_invalid_input(self):
        self.assertEqual(self.c.post('/analyze',json={'reviews':[]}).status_code,422)
        self.assertEqual(self.c.post('/analyze',json={'reviews':[{'id':'1','date':'x','branch':'A','rating':6,'text':'bad'}]}).status_code,422)
        self.assertEqual(self.c.get('/runs',headers={'X-Workspace-Key':'short'}).status_code,401)
    def test_complete_workflow(self):
        data=self.c.get('/demo').json()['reviews']
        r=self.c.post('/runs',headers=self.h,json={'label':'Sample baseline','reviews':data})
        self.assertEqual(r.status_code,200,r.text[:500]);baseline=r.json();rid=baseline['id'];self.assertEqual(self.c.get('/runs/'+rid,headers=self.other).status_code,404)
        r=self.c.post('/actions',headers=self.h,json={'run_id':rid,'aspect':'delivery','owner':'Ops'})
        self.assertEqual(r.status_code,200,r.text);a=r.json();aid=a['id']
        self.assertEqual(self.c.post('/actions',headers=self.h,json={'run_id':rid,'aspect':'delivery','owner':'Ops'}).status_code,422)
        self.assertEqual(self.c.patch('/actions/'+aid,headers=self.other,json={'version':1,'status':'in_progress'}).status_code,404)
        r=self.c.patch('/actions/'+aid,headers=self.h,json={'version':1,'status':'in_progress'});self.assertEqual(r.status_code,200)
        self.assertEqual(self.c.patch('/actions/'+aid,headers=self.h,json={'version':1,'status':'implemented','effective_date':'2026-10-30'}).status_code,409)
        r=self.c.patch('/actions/'+aid,headers=self.h,json={'version':2,'status':'implemented','effective_date':'2026-10-30'});self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.c.get('/actions/'+aid+'/outcome/'+rid,headers=self.h).status_code,422)
        data=self.c.get('/demo?followup=true').json()['reviews']
        r=self.c.post('/runs',headers=self.h,json={'label':'Sample followup','reviews':data});self.assertEqual(r.status_code,200,r.text[:400]);fr=r.json()['id']
        r=self.c.get('/actions/'+aid+'/outcome/'+fr,headers=self.h)
        self.assertEqual(r.status_code,200,r.text);self.assertLess(r.json()['change_pp'],0)
        self.assertEqual(len(self.c.get('/actions/'+aid+'/audit',headers=self.h).json()),3)
        self.assertEqual(len(self.c.get('/runs',headers=self.other).json()),0)
        self.assertEqual(self.c.delete('/workspace',headers=self.h).status_code,200)
        self.assertEqual(self.c.get('/actions',headers=self.h).json(),[])
        self.assertEqual(self.c.get('/runs',headers=self.h).json(),[])
    def test_eval(self):
        r=self.c.get('/evaluation').json();self.assertEqual(r['raw_rows'],3000);self.assertEqual(len(r['results']),9)
if __name__=='__main__':unittest.main()
