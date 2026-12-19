"""Run a scoped synthetic smoke test on the deployed service; cleans only its own test workspace."""
import json,secrets,sys,time,urllib.request
BASE=sys.argv[1].rstrip('/') if len(sys.argv)>1 else 'https://resolveiq-live.onrender.com'
key=secrets.token_hex(32)
def call(path,body=None,method='GET',timeout=120):
    t=time.perf_counter()
    req=urllib.request.Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,method=method,headers={'Content-Type':'application/json','X-Workspace-Key':key})
    with urllib.request.urlopen(req,timeout=timeout) as r:result=json.load(r)
    print(method,path,'OK',round(time.perf_counter()-t,2),'s',flush=True);return result
def main():
    assert call('/health')['version']=='1.0.0';assert call('/config')['public_demo']
    try:
        d=call('/demo');base=call('/runs',{'reviews':d['reviews'],'label':'Sample · baseline'},'POST')
        assert base['report']['summary']['alerts']==1
        a=call('/actions',{'run_id':base['id'],'aspect':'delivery','owner':'Smoke test','branch':'North'},'POST')
        aid=a['id'];call('/actions/'+aid,{'version':1,'status':'in_progress'},'PATCH')
        call('/actions/'+aid,{'version':2,'status':'implemented','effective_date':'2026-10-30'},'PATCH')
        f=call('/demo?followup=true');follow=call('/runs',{'reviews':f['reviews'],'label':'Sample · follow-up'},'POST')
        out=call('/actions/'+aid+'/outcome/'+follow['id'])
        assert out['change_pp']==-35.33 and out['peer_comparison']['status']=='available'
        p=call('/policies/demo');r=call('/draft',{'text':'My delivery was late','aspect':'delivery','policies':p},'POST')
        assert r['status']=='draft' and r['citations'][0]['id']=='P-DEL-01'
        ap=call('/aspects/predict',{'texts':['The app crashes but the staff were wonderful.']},'POST')
        assert len(ap['results'])==1
        assert call('/temporal/evaluation')['benchmark']['test_origins']==50
        print('Live workflow passed, including actual aspect inference.',flush=True)
    finally:call('/workspace',method='DELETE')
if __name__=='__main__':main()
