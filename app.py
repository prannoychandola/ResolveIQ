from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from datetime import date,timedelta
from pathlib import Path
from typing import Literal, Annotated
from functools import lru_cache
import json,re
from engine import analyze, redact
from aspects import infer
from demo import demo
from policy import response, DEMO_POLICIES
import store
from security import Guard,public_demo,bounded
BASE=Path(__file__).parent
app=FastAPI(title='ResolveIQ',version='1.0.0')
app.add_middleware(Guard)
class Review(BaseModel):
    id:str=Field(min_length=1,max_length=100)
    date:date
    branch:str=Field(min_length=1,max_length=100)
    rating:int=Field(ge=1,le=5)
    text:str=Field(min_length=1,max_length=4000)
    source:Literal['owned','competitor']='owned'
class Batch(BaseModel):
    reviews:list[Review]=Field(min_length=1,max_length=5000)
class Run(Batch):
    label:str=Field(min_length=1,max_length=100)
class AspectBatch(BaseModel):
    texts:list[Annotated[str,Field(min_length=1,max_length=4000)]]=Field(min_length=1,max_length=100)
class Policy(BaseModel):
    id:str=Field(min_length=1,max_length=100)
    title:str=Field(min_length=1,max_length=150)
    text:str=Field(min_length=1,max_length=3000)
class Draft(BaseModel):
    text:str=Field(min_length=1,max_length=4000)
    aspect:str|None=None
    policies:list[Policy]=Field(max_length=40,default_factory=list)
class Action(BaseModel):
    run_id:str
    aspect:str
    owner:str=Field(min_length=1,max_length=80)
    branch:str|None=Field(default=None,min_length=1,max_length=100)
class Transition(BaseModel):
    version:int=Field(ge=1)
    status:Literal['in_progress','implemented']
    effective_date:date|None=None
def key(x_workspace_key:str=Header(...)):
    if not re.fullmatch(r'[0-9a-f]{64}',x_workspace_key):raise HTTPException(401,'Invalid workspace capability')
    return x_workspace_key
def call(f,*args):
    try:return f(*args)
    except LookupError as e:raise HTTPException(404,str(e)) from e
    except ValueError as e:raise HTTPException(422,str(e)) from e
    except RuntimeError as e:raise HTTPException(409,str(e)) from e
def rows(batch):return [r.model_dump(mode='json') for r in batch.reviews]
@lru_cache(maxsize=2)
def sample_report(followup):
    return analyze(sample(followup)['reviews'])
def analysis_for(data):
    if not public_demo():return bounded(analyze,data)
    for followup in (False,True):
        if data==sample(followup)['reviews']:return bounded(sample_report,followup)
    raise HTTPException(403,'Public demo permits synthetic sample reviews only. Run locally to upload feedback.')
@app.get('/',response_class=HTMLResponse)
def home():return (BASE/'index.html').read_text()
@app.get('/health')
def health():return {'status':'ok','version':'1.0.0'}
@app.get('/config')
def config():return {'public_demo':public_demo(),'version':'1.0.0'}
@app.get('/demo')
def sample(followup:bool=False):
    reviews=demo()
    if followup:
        # Separate post-intervention comparison period, entirely synthetic.
        later=[dict(r,id='F-'+r['id'],date=str(date.fromisoformat(r['date'])+timedelta(days=91))) for r in reviews if date.fromisoformat(r['date'])<date(2026,8,31)]
        reviews=later
    return {'reviews':reviews,'synthetic':True}
@app.get('/evaluation')
def evaluation():return json.loads((BASE/'evaluation.json').read_text())
@app.get('/temporal/evaluation')
def temporal_benchmark():return json.loads((BASE/'temporal_evaluation.json').read_text())
@app.get('/policy/evaluation')
def policy_benchmark():return json.loads((BASE/'policy_evaluation.json').read_text())
@app.get('/aspects/evaluation')
def aspect_benchmark():return json.loads((BASE/'aspect_evaluation.json').read_text())
@app.post('/aspects/predict')
def aspect_predict(batch:AspectBatch):
    if any(not t.strip() for t in batch.texts):raise HTTPException(422,'Feedback must contain nonblank text')
    if public_demo() and (len(batch.texts)>5 or any(len(t)>800 for t in batch.texts)):raise HTTPException(422,'Demo: at most five reviews of 800 characters each')
    return call(bounded,infer,[redact(t.strip()) for t in batch.texts])
@app.get('/policies/demo')
def policies():return DEMO_POLICIES
@app.post('/draft')
def draft(d:Draft):
    docs=[p.model_dump() for p in d.policies]
    if public_demo() and docs!=DEMO_POLICIES:raise HTTPException(403,'Public demo uses example policies only')
    return response(d.text,docs,d.aspect)
@app.post('/analyze')
def run(batch:Batch):return call(analysis_for,rows(batch))
@app.post('/runs')
def create(run:Run,k:str=Depends(key)):
    if public_demo() and run.label not in ('Sample · baseline','Sample · follow-up'):raise HTTPException(403,'Only sample labels are available in the public demo')
    return call(store.save_run,k,run.label,call(analysis_for,rows(run)))
@app.get('/runs')
def list_runs(k:str=Depends(key)):return store.runs(k)
@app.get('/runs/{rid}')
def get_run(rid:str,k:str=Depends(key)):return call(store.load_run,k,rid)
@app.get('/actions')
def list_actions(k:str=Depends(key)):return store.actions(k)
@app.post('/actions')
def create_action(action:Action,k:str=Depends(key)):return call(store.create_action,k,action.run_id,action.aspect,action.owner,action.branch)
@app.patch('/actions/{aid}')
def transition(aid:str,t:Transition,k:str=Depends(key)):return call(store.transition,k,aid,t.version,t.status,str(t.effective_date) if t.effective_date else None)
@app.get('/actions/{aid}/outcome/{rid}')
def outcome(aid:str,rid:str,k:str=Depends(key)):return call(store.outcome,k,aid,rid)
@app.get('/actions/{aid}/audit')
def audit(aid:str,k:str=Depends(key)):return call(store.audit,k,aid)
@app.delete('/workspace')
def clear_workspace(k:str=Depends(key)):store.clear(k);return {'cleared':True}
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
