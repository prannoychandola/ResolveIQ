"""Independent, organization-disjoint multilabel aspect/polarity benchmark.

This model uses FABSA's taxonomy (not the operational six-aspect taxonomy).
Its predictions are secondary evidence, not inputs to intervention/risk alerts.
"""
from functools import lru_cache
from pathlib import Path
import gzip, hashlib, json
from threading import Lock
import numpy as np
from sklearn.model_selection import GroupShuffleSplit
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion
from sklearn.multiclass import OneVsRestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, average_precision_score, precision_recall_fscore_support
from nlp import normalize

BASE=Path(__file__).parent; DATA=BASE/'data'/'fabsa'; REPORT=BASE/'aspect_evaluation.json'
LABELS=tuple(json.loads((DATA/'labels.json').read_text()))
CATEGORIES=tuple(dict.fromkeys(x.rsplit('.',1)[0] for x in LABELS))
MIN_TRAIN_POS=15
LOCK=Lock()

@lru_cache(maxsize=1)
def load():
    with gzip.open(DATA/'reviews.jsonl.gz','rt',encoding='utf8') as f:raw=[json.loads(x) for x in f]
    # Remove ambiguous normalized duplicates across organizations and conflicting annotations.
    groups={}
    for r in raw:
        groups.setdefault(normalize(r['text']),[]).append(r)
    clean=[]
    for k,rr in groups.items():
        if not k or len({r['org'] for r in rr})!=1 or len({tuple(r['labels']) for r in rr})!=1:continue
        clean.append(rr[0])
    x=[r['text'] for r in clean]; y=np.zeros((len(clean),len(LABELS)),dtype=np.int8)
    for i,r in enumerate(clean):y[i,r['labels']]=1
    g=np.asarray([r['org'] for r in clean])
    return raw,clean,x,y,g

def split(g):
    idx=np.arange(len(g))
    dev,test=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=42).split(idx,groups=g))
    train,val=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=17).split(dev,groups=g[dev]))
    return dev[train],dev[val],test

def vectorizer(kind):
    word=TfidfVectorizer(ngram_range=(1,2),min_df=2,max_features=22000,sublinear_tf=True,strip_accents='unicode',dtype=np.float64)
    if kind=='word':return word
    return FeatureUnion([('word',word),('char',TfidfVectorizer(analyzer='char',ngram_range=(3,5),min_df=3,max_features=38000,sublinear_tf=True,dtype=np.float64))])

class AspectModel:
    def __init__(self,kind):self.kind=kind
    def fit(self,texts,y):
        self.active=np.flatnonzero((y.sum(axis=0)>=MIN_TRAIN_POS)&((1-y).sum(axis=0)>=MIN_TRAIN_POS))
        self.vectorizer=vectorizer(self.kind); X=self.vectorizer.fit_transform(texts)
        self.clf=OneVsRestClassifier(LogisticRegression(C=3,solver='liblinear',max_iter=300,random_state=42))
        self.clf.fit(X,y[:,self.active]);return self
    def probabilities(self,texts):
        if not texts:return np.zeros((0,len(LABELS)))
        out=np.zeros((len(texts),len(LABELS)))
        out[:,self.active]=self.clf.predict_proba(self.vectorizer.transform(texts));return out

def threshold_for(y,p):
    candidates=np.arange(.15,.61,.05)
    # Globally selected threshold using validation only, deterministic larger threshold wins ties.
    return float(max(candidates,key=lambda t:(f1_score(y,p>=t,average='micro',zero_division=0),t)))

def grouped_categories(y):
    return y.reshape(len(y),len(CATEGORIES),3).max(axis=2)

def metrics(y,p,t):
    pred=p>=t
    precision,recall,f1,support=precision_recall_fscore_support(y,pred,zero_division=0)
    return {'micro_f1':float(f1_score(y,pred,average='micro',zero_division=0)),
            'macro_f1':float(f1_score(y,pred,average='macro',zero_division=0)),
            'category_micro_f1':float(f1_score(grouped_categories(y),grouped_categories(pred),average='micro',zero_division=0)),
            'micro_average_precision':float(average_precision_score(y.ravel(),p.ravel())),
            'exact_match':float(np.all(y==pred,axis=1).mean()),'coverage':float(pred.any(axis=1).mean()),
            'label_metrics':[{'label':l,'precision':float(a),'recall':float(b),'f1':float(c),'support':int(d)} for l,a,b,c,d in zip(LABELS,precision,recall,f1,support)]}

def evaluate():
    raw,clean,x,y,g=load();tr,va,te=split(g)
    def texts(ix):return [x[i] for i in ix]
    prevalence=y[tr].mean(axis=0);pred=np.tile(prevalence,(len(te),1));vp=np.tile(prevalence,(len(va),1))
    t=threshold_for(y[va],vp)
    results=[{'model':'label_prevalence','threshold':t,'validation_micro_f1':float(f1_score(y[va],vp>=t,average='micro',zero_division=0)),'test':metrics(y[te],pred,t)}]
    trials=[]
    for kind in ['word','word_char']:
        m=AspectModel(kind).fit(texts(tr),y[tr]);val=m.probabilities(texts(va));t=threshold_for(y[va],val)
        vf=float(f1_score(y[va],val>=t,average='micro',zero_division=0))
        trials.append((vf,kind,t,m));print(kind,'validation F1',round(vf,4),flush=True)
    # Selection is exclusively via validation. Test metrics are then reported for all baselines.
    winner=max(trials,key=lambda i:(i[0],i[1]))
    for vf,kind,t,m in trials:
        results.append({'model':kind,'threshold':t,'validation_micro_f1':vf,'active_labels':len(m.active),'test':metrics(y[te],m.probabilities(texts(te)),t)})
    return {'dataset':'Chattermill FABSA (official 10,000-review release)','raw_rows':len(raw),'unique_rows':len(clean),'labels':list(LABELS),
        'splits':{n:{'rows':len(ix),'organizations':len(set(g[ix])),'organization_ids':sorted(map(int,set(g[ix])))} for n,ix in [('train',tr),('validation',va),('test',te)]},
        'dataset_sha256':hashlib.sha256(gzip.open(DATA/'reviews.jsonl.gz','rb').read()).hexdigest(),
        'dataset_hash_type':'canonical uncompressed JSONL','selected_model':winner[1],'selected_threshold':winner[2],'results':results,
        'protocol':'Organization-disjoint group splits (seeds 42/17). Conflicting or cross-organization exact-normalized duplicates excluded globally. Vectorizers and models fit on train only; model and global threshold selected by validation micro F1. Test metrics include all 36 labels including unsupported rare labels. No ratings or organization IDs in features.',
        'limitations':'English app/store/Trustpilot reviews, 7 industries. Different taxonomy to operational complaint rules. Scores are uncalibrated, rare-label support is weak; absence of prediction is not evidence of no complaint. No temporal or causal evaluation.'}

@lru_cache(maxsize=1)
def serving():
    report=json.loads(REPORT.read_text())
    if report['dataset_sha256']!=hashlib.sha256(gzip.open(DATA/'reviews.jsonl.gz','rb').read()).hexdigest():raise RuntimeError('FABSA benchmark data fingerprint mismatch')
    _,_,x,y,g=load();tr,_,_=split(g)
    m=AspectModel(report['selected_model']).fit([x[i] for i in tr],y[tr])
    return m,report['selected_threshold'],report['selected_model']

def infer(texts):
    # lock prevents concurrent duplicate first-load model fits; vectorizer inference outside lock.
    with LOCK:m,threshold,kind=serving()
    p=m.probabilities(texts)
    out=[]
    for text,row in zip(texts,p):
        matches=[{'category':LABELS[i].rsplit('.',1)[0],'sentiment':{'-1':'negative','0':'neutral','1':'positive'}[LABELS[i].rsplit('.',1)[1]],'score':round(float(row[i]),4)} for i in np.argsort(row)[::-1] if row[i]>=threshold]
        out.append({'predictions':matches,'abstained':not matches})
    return {'model':kind,'threshold':threshold,'results':out,'note':'Experimental review-level aspect and sentiment labels; not calibrated confidence or the operational alert taxonomy.'}

if __name__=='__main__':
    r=evaluate();REPORT.write_text(json.dumps(r,indent=2)+'\n')
    for a in r['results']:print(a['model'],a['test']['micro_f1'],a['test']['macro_f1'],a['test']['category_micro_f1'])
