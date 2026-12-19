"""Capability-scoped SQLite persistence for a single-instance portfolio demo."""
from contextlib import contextmanager
from datetime import datetime, timezone, date, timedelta
import hashlib,json,os,sqlite3,uuid
from pathlib import Path

DB=lambda: os.environ.get('RESOLVEIQ_DB',str(Path(__file__).parent/'resolveiq.sqlite'))
def now():return datetime.now(timezone.utc).isoformat()
def workspace(key):return hashlib.sha256(key.encode()).hexdigest()
@contextmanager
def connection():
    with sqlite3.connect(DB(),timeout=10) as c:
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, workspace TEXT NOT NULL, created TEXT NOT NULL, label TEXT NOT NULL, report TEXT NOT NULL)')
        c.execute('CREATE INDEX IF NOT EXISTS runs_workspace ON runs(workspace,created)')
        c.execute('CREATE TABLE IF NOT EXISTS actions (id TEXT PRIMARY KEY, workspace TEXT NOT NULL, run_id TEXT NOT NULL REFERENCES runs(id), version INTEGER NOT NULL, data TEXT NOT NULL, UNIQUE(workspace,run_id,id))')
        c.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, action_id TEXT NOT NULL REFERENCES actions(id), occurred TEXT NOT NULL, event TEXT NOT NULL)')
        yield c
def prune_public(c):
    from security import public_demo
    if not public_demo():return
    cutoff=(datetime.now(timezone.utc)-timedelta(hours=24)).isoformat()
    expired=[r[0] for r in c.execute('SELECT workspace FROM runs GROUP BY workspace HAVING MAX(created)<?',(cutoff,))]
    for w in expired:
        c.execute('DELETE FROM events WHERE action_id IN (SELECT id FROM actions WHERE workspace=?)',(w,))
        c.execute('DELETE FROM actions WHERE workspace=?',(w,))
        c.execute('DELETE FROM runs WHERE workspace=?',(w,))
def save_run(key,label,report):
    token=workspace(key); rid=uuid.uuid4().hex; created=now()
    with connection() as c:
        c.execute('BEGIN IMMEDIATE')
        from security import public_demo
        prune_public(c)
        limit=8 if public_demo() else 50
        if c.execute('SELECT COUNT(*) FROM runs WHERE workspace=?',(token,)).fetchone()[0]>=limit:raise ValueError(f'Workspace run limit reached ({limit}). Delete saved data to continue.')
        if public_demo() and c.execute('SELECT COUNT(*) FROM runs').fetchone()[0]>=500:raise ValueError('Demo storage capacity reached. Retry later.')
        c.execute('INSERT INTO runs VALUES (?,?,?,?,?)',(rid,token,created,label,json.dumps(report)))
    return {'id':rid,'label':label,'created':created,'report':report}
def get_run(c,key,rid):
    r=c.execute('SELECT * FROM runs WHERE id=? AND workspace=?',(rid,workspace(key))).fetchone()
    if not r:raise LookupError('Run not found')
    return {'id':r['id'],'created':r['created'],'label':r['label'],'report':json.loads(r['report'])}
def runs(key):
    with connection() as c:
        return [{'id':r['id'],'label':r['label'],'created':r['created'],'window_end':json.loads(r['report'])['window_end']} for r in c.execute('SELECT * FROM runs WHERE workspace=? ORDER BY created DESC',(workspace(key),))]
def load_run(key,rid):
    with connection() as c:return get_run(c,key,rid)
def action_row(c,key,aid):
    r=c.execute('SELECT * FROM actions WHERE id=? AND workspace=?',(aid,workspace(key))).fetchone()
    if not r:raise LookupError('Action not found')
    return r
def unpack(row):return {'id':row['id'],'version':row['version'],'run_id':row['run_id'],**json.loads(row['data'])}
def actions(key):
    with connection() as c:return [unpack(r) for r in c.execute('SELECT * FROM actions WHERE workspace=? ORDER BY rowid DESC',(workspace(key),))]
def event(c,aid,data):c.execute('INSERT INTO events(action_id,occurred,event) VALUES(?,?,?)',(aid,now(),json.dumps(data)))
def aspect_sample(report,aspect,branch=None):
    """Read exact recent counts, including zero-count aspects, from immutable reports."""
    from engine import wilson
    if branch is None:
        i=next((i for i in report['issues'] if i['aspect']==aspect),None)
        n=report['window_sizes'][1]; k=i['recent_count'] if i else 0
    else:
        b=next((b for b in report['branches'] if b['branch']==branch),None)
        if not b:return None
        n=b['count']
        # v0.2 snapshots stored the exact ratio but not its numerator.
        k=b.get('aspect_counts',{}).get(aspect)
        if k is None:k=round(n*b.get('aspects',{}).get(aspect,0))
    return {'count':k,'n':n,'rate':k/n if n else None,'ci':wilson(k,n)}

def create_action(key,run_id,aspect,owner,branch=None):
    with connection() as c:
        c.execute('BEGIN IMMEDIATE')
        run=get_run(c,key,run_id); report=run['report']; issue=next((i for i in report['issues'] if i['aspect']==aspect),None)
        if not issue:raise LookupError('Finding not found')
        sample=aspect_sample(report,aspect,branch)
        if not sample or not sample['count']:raise ValueError('No supporting complaints in selected location')
        if sample['n']<20:raise ValueError('Need at least 20 baseline reviews in selected scope')
        existing=c.execute('SELECT * FROM actions WHERE workspace=? AND run_id=?',(workspace(key),run_id)).fetchall()
        for row in existing:
            a=unpack(row); prior=a.get('branch')
            if a['aspect']==aspect and (prior is None or branch is None or prior==branch):
                raise ValueError('An overlapping action already exists for this finding')
        peers=[]
        if branch is not None:
            # Freeze original peer membership and baseline review-volume weights.
            for b in report['branches']:
                if b['branch']!=branch:
                    peers.append({'branch':b['branch'],**aspect_sample(report,aspect,b['branch'])})
        peer_eligible=bool(peers) and all(p['n']>=20 for p in peers)
        aid=uuid.uuid4().hex
        data={'aspect':aspect,'branch':branch,'owner':owner,'status':'planned','created':now(),
          'baseline':{**sample,'window':report['windows']['recent'],'fingerprint':report['dataset_fingerprint'],'model_version':report['model_version']},
          'peer_baseline':peers,'peer_eligible':peer_eligible,
          'recommendation':issue['action'],'effective_date':None}
        c.execute('INSERT INTO actions VALUES(?,?,?,?,?)',(aid,workspace(key),run_id,1,json.dumps(data)))
        event(c,aid,{'type':'created','owner':owner,'branch':branch,'aspect':aspect})
        return {'id':aid,'version':1,'run_id':run_id,**data}
def transition(key,aid,version,status,effective_date):
    with connection() as c:
        c.execute('BEGIN IMMEDIATE');r=action_row(c,key,aid); d=json.loads(r['data'])
        if r['version']!=version:raise RuntimeError('Action version conflict; refresh and retry')
        allowed={'planned':'in_progress','in_progress':'implemented'}
        if allowed.get(d['status'])!=status:raise ValueError('Invalid transition')
        if status=='implemented':
            if not effective_date:raise ValueError('Implementation date required')
            if date.fromisoformat(effective_date)<date.fromisoformat(d['baseline']['window'][1]):raise ValueError('Implementation date cannot precede baseline end')
            d['effective_date']=effective_date
        d['status']=status
        c.execute('UPDATE actions SET version=?,data=? WHERE id=? AND version=?',(version+1,json.dumps(d),aid,version));event(c,aid,{'type':'transition','status':status,'effective_date':effective_date})
        return {'id':aid,'version':version+1,'run_id':r['run_id'],**d}
def peer_comparison(action,report,target_change):
    """Descriptive fixed-weight peer adjustment. Do not interpret as causal DiD."""
    if action.get('branch') is None:return {'status':'not_applicable','reason':'Network-wide intervention has no internal peer group.'}
    if not action.get('peer_eligible'):
        return {'status':'unavailable','reason':'Baseline requires at least one peer and 20 reviews per peer.'}
    peers=action['peer_baseline']; total=sum(p['n'] for p in peers); pairs=[]
    for before in peers:
        after=aspect_sample(report,action['aspect'],before['branch'])
        if not after or after['n']<20:
            return {'status':'unavailable','reason':f"Peer {before['branch']} missing or has fewer than 20 follow-up reviews."}
        pairs.append({'branch':before['branch'],'weight':before['n']/total,'baseline':before,'followup':after})
    pre=sum(p['weight']*p['baseline']['rate'] for p in pairs)
    post=sum(p['weight']*p['followup']['rate'] for p in pairs)
    change=post-pre
    return {'status':'available','baseline_rate':pre,'followup_rate':post,'peer_change_pp':round(100*change,2),
      'peer_adjusted_change_pp':round(100*(target_change-change),2),'peers':pairs,
      'note':'Fixed baseline peer weights; descriptive comparison only. Peer actions, confounding, spillovers and pre-trend differences are not controlled.'}

def outcome(key,aid,rid):
    with connection() as c:
        a=unpack(action_row(c,key,aid));r=get_run(c,key,rid)['report']
        if a['status']!='implemented':raise ValueError('Mark action implemented first')
        b=a['baseline']; start,end=r['windows']['recent']
        if start<=b['window'][1] or start<=a['effective_date']:raise ValueError('Follow-up window must start after baseline and implementation date')
        if b['model_version']!=r['model_version']:raise ValueError('Model versions differ; re-evaluate baseline')
        after=aspect_sample(r,a['aspect'],a.get('branch'))
        if not after or min(after['n'],b['n'])<20:raise ValueError('Need at least 20 reviews in the same scope per comparison window')
        change=after['rate']-b['rate']
        return {'branch':a.get('branch'),'baseline':b,'followup':{'window':[start,end],**after},'change_pp':round(100*change,2),
          'peer_comparison':peer_comparison(a,r,change),
          'note':'Descriptive before/after comparison; changes in customer mix, seasonality, volume or other interventions may explain differences. Not a causal impact estimate.'}
def audit(key,aid):
    with connection() as c:
        action_row(c,key,aid)
        return [{'occurred':r['occurred'],**json.loads(r['event'])} for r in c.execute('SELECT * FROM events WHERE action_id=? ORDER BY id',(aid,))]
def clear(key):
    with connection() as c:
        c.execute('BEGIN IMMEDIATE');w=workspace(key)
        c.execute('DELETE FROM events WHERE action_id IN (SELECT id FROM actions WHERE workspace=?)',(w,))
        c.execute('DELETE FROM actions WHERE workspace=?',(w,));c.execute('DELETE FROM runs WHERE workspace=?',(w,))
