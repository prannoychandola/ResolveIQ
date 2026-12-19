"""Conservative retrieval, extractive citations, no invented policy promises."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from engine import ASPECTS, redact
import re
from pathlib import Path
import json
import numpy as np

DEMO_POLICIES=[
 {'id':'P-DEL-01','title':'Delivery investigations','text':'For late delivery or missing courier shipments, staff may investigate tracking records and provide an update. Do not promise a refund or exact delivery date until verified.'},
 {'id':'P-SVC-01','title':'Service escalation','text':'For rude staff or poor customer service, acknowledge the experience and refer the complaint to the location manager for review.'},
 {'id':'P-QA-01','title':'Product condition','text':'For broken, damaged or defective products, request an order reference through an approved private support channel and arrange a quality review.'},
 {'id':'P-PAY-01','title':'Billing disputes','text':'For unclear charges, billing or refund requests, verify transaction details with the customer through an approved private support channel. Eligibility is subject to review.'},
 {'id':'P-STK-01','title':'Stock availability','text':'For missing stock and unavailable products, check current inventory and communicate verified availability. Do not guarantee restocking dates.'}
]
# Small transparent synonym expansion for fictional support workflows.
SYNONYMS={
 'delivery':r'\b(parcel|courier|shipment|tracking|transit|overdue|deliver\w*)\b',
 'service':r'\b(staff|employee|representative|agent|impolite|rude|service|manager|shouted)\b',
 'quality':r'\b(broken|defect\w*|damag\w*|cracked|unusable|faulty)\b',
 'pricing':r'\b(refund\w*|billing|bill|invoice|charge\w*|debit\w*|receipt|transaction)\b',
 'availability':r'\b(stock|availability|inventory|unavailable|sold out|restock\w*)\b',
}
def rank(text,policies,aspect=None,kind='hybrid'):
    if not policies:return []
    docs=[d['title']+' '+d['text'] for d in policies]
    text=redact(text)
    if aspect in ASPECTS and re.search(ASPECTS[aspect],text,re.I):text+=' '+aspect
    def sims(q,chars=False):
        try:
            v=TfidfVectorizer(analyzer='char_wb' if chars else 'word',ngram_range=(3,5) if chars else (1,2),stop_words=None if chars else 'english')
            x=v.fit_transform(docs+[q]);return cosine_similarity(x[-1],x[:-1]).ravel()
        except ValueError:return np.zeros(len(docs))
    score=sims(text)
    if kind=='hybrid':
        expanded=text
        for topic,pat in SYNONYMS.items():
            if re.search(pat,text,re.I):expanded+=' '+topic
        score=.65*sims(expanded)+.35*sims(text,True)
    return sorted([(float(v),i) for i,v in enumerate(score)],key=lambda x:(-x[0],policies[x[1]]['id']))

def choose_label(ranked,policies,threshold,margin):
    if not ranked:return None
    score,i=ranked[0];second=ranked[1][0] if len(ranked)>1 else 0.
    if score<threshold or (len(ranked)>1 and score-second<margin):return None
    return policies[i]['id']

def evaluate():
    cases=json.loads(Path(__file__).with_name('policy_cases.json').read_text())
    def measure(items,pred):
        truths=[q[1] for q in items];n=len(items); relevant=sum(v is not None for v in truths)
        accepted=sum(v is not None for v in pred);correct=sum(p==t and t is not None for p,t in zip(pred,truths))
        return {'n':n,'accuracy':sum(a==b for a,b in zip(pred,truths))/n,'retrieval_recall':correct/relevant if relevant else None,
            'accepted_precision':correct/accepted if accepted else None,'coverage':accepted/n,'unrelated_false_accepts':sum(t is None and p is not None for t,p in zip(truths,pred))}
    results=[]
    for kind in ('word','hybrid'):
        ranked=[rank(t,DEMO_POLICIES,kind=kind) for t,_ in cases['development']]
        candidates=[]
        for threshold in (.04,.06,.08,.10,.12,.15,.18,.20):
            for margin in (0.,.01,.02,.04,.06):
                pred=[choose_label(rr,DEMO_POLICIES,threshold,margin) for rr in ranked]
                result=measure(cases['development'],pred)
                candidates.append((result['accuracy'],-result['unrelated_false_accepts'],threshold,margin,result))
        acc,_,thr,margin,dev=max(candidates,key=lambda x:x[:4])
        results.append({'model':kind,'threshold':thr,'margin':margin,'development':dev})
    selected=max(results,key=lambda x:(x['development']['accuracy'],-x['development']['unrelated_false_accepts'],x['model']))
    for row in results:
        p=[choose_label(rank(t,DEMO_POLICIES,kind=row['model']),DEMO_POLICIES,row['threshold'],row['margin']) for t,_ in cases['test']]
        row['test']=measure(cases['test'],p)
        row['errors']=[{'query':q,'expected':t,'predicted':a} for (q,t),a in zip(cases['test'],p) if t!=a]
    return {'protocol':cases['description']+' Dev only threshold/margin and model selection; test reports top-1 exact policy/abstention.','selected_model':selected['model'],'selected_threshold':selected['threshold'],'selected_margin':selected['margin'],'results':results}
def response(text,policies,aspect=None):
    text=redact(text)
    if not policies:return {'status':'abstained','reason':'No policies supplied.','citations':[]}
    if len({p['id'] for p in policies})!=len(policies):return {'status':'abstained','reason':'Policy identifiers must be unique.','citations':[]}
    settings=json.loads(Path(__file__).with_name('policy_evaluation.json').read_text())
    rr=rank(text,policies,aspect,settings['selected_model'])
    selected=choose_label(rr,policies,settings['selected_threshold'],settings['selected_margin'])
    if not selected:return {'status':'abstained','reason':'Insufficient or ambiguous policy evidence; manual review required.','citations':[]}
    score,idx=rr[0];d=policies[idx]
    labels={'delivery':'delivery experience','service':'customer service experience','quality':'product or service quality','pricing':'billing or pricing concern','availability':'availability concern'}
    matched=[a for a,p in ASPECTS.items() if re.search(p,text,re.I) and re.search(p,d['text'],re.I)]
    topic=labels.get(aspect) if aspect in matched else labels.get(matched[0]) if matched else None
    acknowledgement=('Thank you for sharing your feedback about your '+topic+'.' if topic else 'Thank you for sharing your feedback.')
    return {'status':'draft','draft':acknowledgement+' We are sorry to hear about your concern. We will review the details against our applicable policy and follow up through our approved support channel.','citations':[{'id':d['id'],'title':d['title'],'excerpt':redact(d['text']),'similarity':round(score,4)}],'note':'Generic acknowledgement only; reviewer must check cited policy before sending. No automated sending, refund promise, or generated factual claim.'}
if __name__=='__main__':
    report=evaluate();Path(__file__).with_name('policy_evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
    for row in report['results']:print(row['model'],row['development'],row['test'])
