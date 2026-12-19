"""Evidence-linked, review-level complaint discovery and temporal analytics."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import hashlib, json, math, re, warnings
import numpy as np
from scipy.stats import fisher_exact
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize
from sklearn.metrics import silhouette_score
from sklearn.exceptions import ConvergenceWarning
from nlp import predict, MODEL_VERSION

ASPECTS={
 'delivery':r'\b(deliver\w*|shipping|courier|arriv\w*|dispatch\w*|parcel|shipment)\b',
 'service':r'\b(staff|support|service|rude|helpful|agent|waiter|manager|representative)\b',
 'quality':r'\b(quality|broken|defect\w*|fresh|taste|damaged|faulty|stale|durab\w*|packaging)\b',
 'pricing':r'\b(price\w*|cost\w*|expensive|refund\w*|charg\w*|billing|payment|overpriced)\b',
 'availability':r'\b(stock|available|missing|sold out|inventory|unavailable|backorder)\b'}
ACTIONS={
 'delivery':'Audit fulfilment handoffs; compare promised and actual delivery times.',
 'service':'Audit support queues and staff training; sample affected interactions.',
 'quality':'Inspect the affected products and trace batches or suppliers.',
 'pricing':'Audit billing records and review refund eligibility.',
 'availability':'Inspect replenishment and stock reconciliation records.',
 'other':'Review source feedback and refine the issue taxonomy before acting.'}
THRESHOLD=.65
def redact(text):
    text=re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}','[email]',text)
    return re.sub(r'(?<!\w)(?:\+?\d[\d .()-]{7,}\d)(?!\w)','[number]',text)
def wilson(k,n,z=1.96):
    if not n:return [None,None]
    p=k/n; den=1+z*z/n; center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,center-half),min(1,center+half)]
def rate(k,n): return k/n if n else None
def clauses(text): return [x.strip() for x in re.split(r'(?<=[.!?;])\s+|\s+(?:but|however|although|yet)\s+',text,flags=re.I) if x.strip()][:24] or [text]

def classify(rows):
    pieces=[clauses(r['text']) for r in rows]
    unique=list(dict.fromkeys(s for group in pieces for s in group)); pr=dict(zip(unique,predict(unique)))
    annotated=[]
    for r,group in zip(rows,pieces):
        tags={}; probs=[]
        for s in group:
            p=pr[s]; probs.append(p)
            negative=p>=THRESHOLD
            # Rating supports an uncertain text prediction, never overrides confidently positive text.
            fallback=1-THRESHOLD<p<THRESHOLD and r['rating']<=2
            if not (negative or fallback): continue
            aspects=[a for a,pattern in ASPECTS.items() if re.search(pattern,s,re.I)] or ['other']
            for a in aspects:
                if a not in tags or p>tags[a]['negative_score']:
                    tags[a]={'clause':s,'negative_score':round(p,4),'method':'text_model' if negative else 'rating_fallback'}
        annotated.append({**r,'tags':tags,'text_negative_score':round(max(probs),4),'rating_disagreement':(max(probs)>=THRESHOLD and r['rating']>=4) or (max(probs)<=1-THRESHOLD and r['rating']<=2)})
    return annotated

def discover(rows):
    neg=[r for r in rows if r['tags']]
    if len(neg)<12:return {'clusters':[],'silhouette':None,'note':'Need at least 12 flagged reviews.'}
    # Cluster complaint clauses rather than positive portions of mixed reviews.
    texts=[' '.join(dict.fromkeys(t['clause'] for t in r['tags'].values())) for r in neg]
    try:
        v=TfidfVectorizer(stop_words='english',ngram_range=(1,2),min_df=2,max_features=8000)
        x=v.fit_transform(texts)
        dims=min(30,x.shape[0]-1,x.shape[1]-1)
        if dims<2:return {'clusters':[],'silhouette':None,'note':'Insufficient lexical diversity.'}
        emb=normalize(TruncatedSVD(n_components=dims,random_state=42).fit_transform(x))
        best=None
        for k in range(2,min(7,len(set(texts)),len(neg)-1)+1):
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',ConvergenceWarning)
                m=KMeans(n_clusters=k,random_state=42,n_init=10).fit(emb)
            if len(set(m.labels_))!=k or min(Counter(m.labels_).values())<2:continue
            score=float(silhouette_score(emb,m.labels_,sample_size=min(1000,len(emb)),random_state=42))
            if best is None or score>best[0]:best=(score,m)
        if best is None:return {'clusters':[],'silhouette':None,'note':'No valid cluster partition.'}
        score,m=best; terms=v.get_feature_names_out(); out=[]
        for j in sorted(set(m.labels_)):
            ix=np.flatnonzero(m.labels_==j); weights=np.asarray(x[ix].mean(axis=0)).ravel()
            ranked=[terms[i] for i in np.argsort(weights)[::-1][:5] if weights[i]>0]
            out.append({'terms':ranked,'count':len(ix),'review_ids':[neg[i]['id'] for i in ix[:100]],'examples':[texts[i][:300] for i in ix[:3]]})
        return {'clusters':sorted(out,key=lambda c:-c['count']),'silhouette':score,'note':'Exploratory LSA + K-means, selected by silhouette; cluster quality is not supervised validation.'}
    except ValueError:return {'clusters':[],'silhouette':None,'note':'Not enough vocabulary to cluster.'}

def forecast(rows,end):
    from temporal import forecast_weekly
    earliest=min(r['_date'] for r in rows)
    count=min(52,max(8,((end-earliest).days+1+6)//7))
    buckets=defaultdict(list)
    for r in rows:
        offset=(end-r['_date']).days//7
        if 0<=offset<count:buckets[offset].append(r)
    weeks=[]
    for i in range(count,0,-1):
        start=end-timedelta(days=7*i-1);stop=start+timedelta(days=6)
        subset=buckets[i-1];n=len(subset);k=sum(bool(r['tags']) for r in subset)
        weeks.append({'start':str(start),'end':str(stop),'count':n,'complaints':k,'rate':rate(k,n)})
    f=forecast_weekly(weeks)
    past=weeks[-4:];n=sum(w['count'] for w in past);k=sum(w['complaints'] for w in past)
    return {**f,'weeks':weeks[-8:],'historical_rate_interval':wilson(k,n) if f['next_rate'] is not None else [None,None]}

def analyze(rows):
    if not rows:return {'count':0,'issues':[],'branches':[],'competitors':[],'clusters':[],'warnings':['No feedback supplied.']}
    if len({r['id'] for r in rows})!=len(rows):raise ValueError('Duplicate review IDs')
    clean=[]
    for r in rows:
        d=date.fromisoformat(r['date']); rating=int(r['rating'])
        if not 1<=rating<=5:raise ValueError('Rating must be 1–5')
        if r.get('source','owned') not in ('owned','competitor'):raise ValueError('Unknown source')
        clean.append({**r,'rating':rating,'text':redact(r['text']),'source':r.get('source','owned'),'_date':d})
    clean.sort(key=lambda r:(r['date'],r['id']))
    annotated=classify(clean); own=[r for r in annotated if r['source']=='owned']; competitors=[r for r in annotated if r['source']=='competitor']
    if not own:raise ValueError('At least one owned review is required')
    end=max(r['_date'] for r in own); recent=end-timedelta(days=29); previous=recent-timedelta(days=30)
    old=[r for r in own if previous<=r['_date']<recent]; new=[r for r in own if recent<=r['_date']<=end]; n0,n1=len(old),len(new)
    issues=[]
    for a in [*ASPECTS,'other']:
        o=[r for r in old if a in r['tags']]; ne=[r for r in new if a in r['tags']]
        if not ne:continue
        p0,p1=rate(len(o),n0),rate(len(ne),n1); delta=p1-p0 if p0 is not None else None
        p=float(fisher_exact([[len(ne),n1-len(ne)],[len(o),n0-len(o)]],alternative='greater').pvalue) if n0 else None
        adj=min(1,p*len([*ASPECTS,'other'])) if p is not None else None
        alert=bool(n0>=20 and n1>=20 and adj is not None and adj<.05)
        # Transparent heuristic, not monetary risk: prevalence, growth, observed count, low-rating severity.
        severe=sum(r['rating']==1 for r in ne)/len(ne)
        parts={'prevalence':min(1,p1/.25)*35,'growth':min(1,max(0,delta or 0)/.15)*30,'volume':min(1,len(ne)/40)*20,'severity':severe*15}
        evidence=[{'id':r['id'],'date':r['date'],'branch':r['branch'],'rating':r['rating'],'text':r['text'],**r['tags'][a]} for r in sorted(ne,key=lambda r:(r['rating'],-r['tags'][a]['negative_score'],r['id']))[:20]]
        issues.append({'aspect':a,'recent_count':len(ne),'previous_count':len(o),'recent_rate':p1,'previous_rate':p0,'delta':delta,'recent_ci':wilson(len(ne),n1),'previous_ci':wilson(len(o),n0),'p_value':p,'adjusted_p':adj,'alert':alert,'evidence':evidence,'branch_counts':dict(Counter(r['branch'] for r in ne)),'action':ACTIONS[a],'priority':round(sum(parts.values()),2),'priority_components':{k:round(v,2) for k,v in parts.items()}})
    def summarize(records):
        groups=defaultdict(list)
        for r in records:groups[r['branch']].append(r)
        out=[]
        for b,rr in sorted(groups.items()):
            k=sum(bool(r['tags']) for r in rr); n=len(rr)
            out.append({'branch':b,'count':n,'mean_rating':round(sum(r['rating'] for r in rr)/n,2),'negative_rate':sum(r['rating']<=2 for r in rr)/n,'complaint_rate':k/n,'complaint_ci':wilson(k,n),'aspect_counts':{a:sum(a in r['tags'] for r in rr) for a in [*ASPECTS,'other']},'aspects':{a:sum(a in r['tags'] for r in rr)/n for a in [*ASPECTS,'other']}})
        return out
    recent_branches=summarize(new); previous_branches=summarize(old)
    rb={b['branch']:b for b in recent_branches}; pb={b['branch']:b for b in previous_branches}
    for issue in issues:
        a=issue['aspect']; breakdown=[]
        for branch in sorted(rb.keys()|pb.keys()):
            b0,b1=pb.get(branch),rb.get(branch)
            n0b=b0['count'] if b0 else 0; n1b=b1['count'] if b1 else 0
            k0=b0['aspect_counts'][a] if b0 else 0; k1=b1['aspect_counts'][a] if b1 else 0
            p0b,p1b=rate(k0,n0b),rate(k1,n1b)
            breakdown.append({'branch':branch,'previous_count':k0,'previous_n':n0b,'previous_rate':p0b,
              'recent_count':k1,'recent_n':n1b,'recent_rate':p1b,'recent_ci':wilson(k1,n1b),
              'delta':p1b-p0b if p0b is not None and p1b is not None else None})
        issue['branch_breakdown']=breakdown
    rank=sorted(issues,key=lambda i:(-i['priority'],i['aspect']))
    comp=summarize([r for r in competitors if recent<=r['_date']<=end])
    clusters=discover(own)
    version=hashlib.sha256(json.dumps([{k:r[k] for k in ('id','date','branch','rating','source','text')} for r in annotated],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return {'count':len(rows),'owned_count':len(own),'competitor_count':len(competitors),'dataset_fingerprint':version,'model_version':MODEL_VERSION,'window_end':str(end),'window_sizes':[n0,n1],'windows':{'previous':[str(previous),str(recent-timedelta(days=1))],'recent':[str(recent),str(end)]},'issues':rank,'branches':recent_branches,'previous_branches':previous_branches,'competitors':comp,'clusters':clusters['clusters'],'cluster_quality':{k:v for k,v in clusters.items() if k!='clusters'},'forecast':forecast(own,end),'summary':{'recent_mean_rating':sum(r['rating'] for r in new)/n1,'recent_complaint_rate':sum(bool(r['tags']) for r in new)/n1,'alerts':sum(i['alert'] for i in issues),'disagreements':sum(r['rating_disagreement'] for r in own)},'warnings':['English binary text model; uncertain clause predictions use a low-rating fallback. Aspect tags are transparent lexical matches, not trained ABSA.','Review counts are denominators, not customer or transaction counts. Multi-label rates need not sum to 100%.','Statistical flags assume independent reviews; no causal or financial risk claim. Competitors show recent descriptive rates only.','Email/number masking is best effort; names, addresses and other personal information may remain.']}
