"""Leakage-aware weekly rate prediction and benchmark utilities."""
from datetime import timedelta
import math, numpy as np
METHODS=('last_week','pooled_4w','ewma_4w','linear_4w')
def valid(weeks):return len(weeks)==4 and all(w['count']>=5 for w in weeks) and sum(w['count'] for w in weeks)>=40
def predictions(past):
    if not valid(past):return {}
    n=np.array([w['count'] for w in past],float);k=np.array([w['complaints'] for w in past],float)
    p=(k+.5)/(n+1);w=np.array([.125,.25,.5,1.])
    # weighted least-squares trend, clip to a valid probability
    coef=np.polyfit(np.arange(4),p,1,w=np.sqrt(n))
    return {'last_week':float(p[-1]),'pooled_4w':float((k.sum()+.5)/(n.sum()+1)),
      'ewma_4w':float((np.dot(w,k)+.5)/(np.dot(w,n)+1)),
      'linear_4w':float(np.clip(np.polyval(coef,4),0,1))}
def origins(weeks):
    out=[]
    for j in range(4,len(weeks)):
        pp=predictions(weeks[j-4:j]);actual=weeks[j]
        if not pp or actual['count']<5:continue
        y=actual['complaints']/actual['count']
        out.append({'index':j,'actual':y,'predictions':pp,'errors':{m:abs(v-y) for m,v in pp.items()}})
    return out
def choose(past_origins):
    if len(past_origins)<4:return 'pooled_4w'
    return min(METHODS,key=lambda m:(sum(o['errors'][m] for o in past_origins[-16:])/len(past_origins[-16:]),METHODS.index(m)))
def forecast_weekly(weeks):
    history=origins(weeks); pp=predictions(weeks[-4:]);method=choose(history)
    # Each adaptive backtest prediction picks a method using strictly earlier origins.
    residuals=[o['errors'][choose(history[:i])] for i,o in enumerate(history)]
    next_rate=pp.get(method)
    # Finite-sample empirical absolute residual band; time series dependence prevents a coverage guarantee.
    q=float(np.quantile(residuals,.9,method='higher')) if len(residuals)>=10 else None
    return {'next_rate':next_rate,'selected_method':method,'prediction_interval':[max(0,next_rate-q),min(1,next_rate+q)] if q is not None and next_rate is not None else [None,None],
       'backtest':{'folds':len(history),'moving_rate_mae':float(np.mean([o['errors']['pooled_4w'] for o in history])) if history else None,'last_week_mae':float(np.mean([o['errors']['last_week'] for o in history])) if history else None,
       'adaptive_mae':float(np.mean(residuals)) if residuals else None,'method_mae':{m:float(np.mean([o['errors'][m] for o in history])) if history else None for m in METHODS}},
       'note':'Recent eligible historical origins select among fixed baselines; forecasts abstain with sparse data. Residual band needs 10 origins and is empirical, not a guaranteed prediction interval.'}
def benchmark(weeks):
    h=origins(weeks);cut=max(4,int(len(h)*2/3));test=h[cut:]
    if not test:raise ValueError('Need temporal test origins')
    errors={m:[] for m in (*METHODS,'adaptive')};choices={m:0 for m in METHODS}
    for j,origin in enumerate(test,cut):
        method=choose(h[:j]);choices[method]+=1
        for m in METHODS:errors[m].append(origin['errors'][m])
        errors['adaptive'].append(origin['errors'][method])
    development_mae={m:float(np.mean([o['errors'][m] for o in h[:cut]])) for m in METHODS}
    reference=min(METHODS,key=lambda m:(development_mae[m],METHODS.index(m)))
    return {'development_mae':development_mae,'development_selected_reference':reference,'eligible_origins':len(h),'development_origins':cut,'test_origins':len(test),'test_start':weeks[test[0]['index']]['start'],'test_end':weeks[test[-1]['index']]['end'],
        'mae':{m:float(np.mean(v)) for m,v in errors.items()},'adaptive_choices':choices,'protocol':'Chronological rolling-origin, final third held out. Adaptive method uses only earlier realized errors (up to 16 origins). Equal-weight MAE on rates. No future volume used.'}
