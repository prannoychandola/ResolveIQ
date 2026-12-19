"""Small, CPU-only, real-data sentiment model; independent domain evaluation."""
from pathlib import Path
from functools import lru_cache
import re, json
import numpy as np
from sklearn.pipeline import Pipeline, FeatureUnion
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, f1_score, precision_recall_fscore_support, brier_score_loss, confusion_matrix
from sklearn.model_selection import LeaveOneGroupOut

DATA=Path(__file__).parent/'data'
MODEL_VERSION='word-char-logistic-v1'
def normalize(s): return re.sub(r'[^\w]+',' ',s.casefold()).strip()
def load_data():
    rows=[]
    for f in sorted(DATA.glob('*_labelled.txt')):
        domain=f.stem.replace('_labelled','')
        for line in f.read_text(encoding='utf-8-sig',errors='replace').split('\n'):
            if not line.strip(): continue
            t,y=line.rsplit('\t',1); rows.append((t.strip(),int(y.strip()),domain))
    if not rows: raise RuntimeError('Missing source data')
    labels={}
    for t,y,d in rows: labels.setdefault(normalize(t),set()).add(y)
    seen=set(); unique=[]
    for t,y,d in rows:
        k=normalize(t)
        if k and len(labels[k])==1 and k not in seen: unique.append((t,y,d)); seen.add(k)
    return rows,unique

def make_model(chars=True):
    word=TfidfVectorizer(ngram_range=(1,2),min_df=2,sublinear_tf=True,max_features=25000,strip_accents='unicode')
    features=FeatureUnion([('words',word),('chars',TfidfVectorizer(analyzer='char',ngram_range=(3,5),min_df=2,sublinear_tf=True,max_features=45000))]) if chars else word
    return Pipeline([('features',features),('clf',LogisticRegression(C=3,max_iter=500,random_state=42))])

@lru_cache(maxsize=1)
def model():
    _,rows=load_data(); texts,y,_=zip(*rows); return make_model().fit(texts,y)

def predict(texts):
    if not texts:return []
    return model().predict_proba(texts)[:,0].tolist()

def evaluation():
    raw,rows=load_data()
    x,y,g=map(np.array,zip(*rows)); y=y.astype(int)
    results=[]
    for train,test in LeaveOneGroupOut().split(x,y,g):
        for name,est in [('majority',DummyClassifier(strategy='most_frequent')),('word_tfidf',make_model(False)),(MODEL_VERSION,make_model())]:
            est.fit(x[train],y[train]); pred=est.predict(x[test]); p=est.predict_proba(x[test])[:,0]
            _,rec,_,_=precision_recall_fscore_support(y[test],pred,labels=[0,1],zero_division=0)
            conf=np.maximum(p,1-p); mask=conf>=.65
            results.append(dict(domain=str(g[test][0]),model=name,train=int(len(train)),test=int(len(test)),accuracy=float(accuracy_score(y[test],pred)),macro_f1=float(f1_score(y[test],pred,average='macro')),negative_recall=float(rec[0]),positive_recall=float(rec[1]),brier=float(brier_score_loss(1-y[test],p)),confusion_matrix=confusion_matrix(y[test],pred,labels=[0,1]).tolist(),coverage=float(mask.mean()),covered_accuracy=float(accuracy_score(y[test][mask],pred[mask])) if mask.any() else None))
    return {'protocol':'Leave-one-source-domain-out; normalized exact duplicates and contradictory labels removed globally; vectorizer and classifier fit inside each train fold. Fixed settings; no hyperparameter search.','raw_rows':len(raw),'unique_rows':len(rows),'results':results,'limitations':'Curated binary English sentences only; probabilities are not calibrated. Fixed abstention threshold 0.65 is illustrative, not optimized.'}

if __name__=='__main__':
    report=evaluation(); (Path(__file__).parent/'evaluation.json').write_text(json.dumps(report,indent=2)+'\n'); print(json.dumps(report,indent=2))
