"""Generate weekly predicted-negative aggregates from licensed OpinRank London reviews."""
import sys, io,zipfile,json,hashlib,html
from pathlib import Path
from datetime import datetime,date,timedelta
from collections import defaultdict
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nlp import predict,normalize
from temporal import benchmark
def derive(path):
    start=date(2007,1,1);end=date(2009,12,31);rows=[];seen=set();skipped=0
    with zipfile.ZipFile(path) as z:
        with zipfile.ZipFile(io.BytesIO(z.read('OpinRankDataset.zip'))) as inner:
            for name in sorted(n for n in inner.namelist() if n.startswith('hotels/london/') and not n.endswith('/')):
                for line in inner.read(name).decode('utf8',errors='replace').splitlines():
                    fields=line.split('\t',2)
                    if len(fields)!=3:skipped+=1;continue
                    try:d=datetime.strptime(fields[0].strip(),'%b %d %Y').date()
                    except ValueError:skipped+=1;continue
                    if not start<=d<=end:continue
                    t=html.unescape(fields[1]+' '+fields[2]).strip()
                    k=(name,d,normalize(t))
                    if not t or k in seen:continue
                    seen.add(k);rows.append((d,t))
    assert rows,'No valid reviews'
    buckets=defaultdict(lambda:[0,0])
    for i in range(0,len(rows),1000):
        batch=rows[i:i+1000]
        for (d,_),p in zip(batch,predict([t for d,t in batch])):
            monday=d-timedelta(days=d.weekday())
            buckets[monday][0]+=1;buckets[monday][1]+=int(p>=.65)
    # Complete Monday-Sunday weeks only; no text, hotel names or review IDs in output.
    weeks=[];d=start
    while d+timedelta(days=6)<=end:
        n,k=buckets[d];weeks.append({'start':str(d),'end':str(d+timedelta(days=6)),'count':n,'complaints':k,'rate':k/n if n else None});d+=timedelta(days=7)
    return {'dataset':'UCI OpinRank hotel reviews — London, 2007–2009 complete weeks','license':'CC BY 4.0','citation':'Ganesan & Zhai (2011), OpinRank Review Dataset, https://doi.org/10.24432/C5QW4W','source_url':'https://archive.ics.uci.edu/static/public/205/opinrank+review+dataset.zip','source_sha256':hashlib.sha256(Path(path).read_bytes()).hexdigest(),'metric':'UCI sentiment model negative score >= .65 on review title + text, not human-labelled complaint ground truth','reviews_in_full_weeks':sum(w['count'] for w in weeks),'malformed_rows_skipped':skipped,'weeks':weeks,'benchmark':benchmark(weeks),'limitations':'Historical, single-city tourism domain; end-of-collection volume may shift. Negative-rate proxy evaluates forecasts of model outputs, not true complaint rate or causal impact.'}
if __name__=='__main__':
    result=derive(sys.argv[1]);Path('temporal_evaluation.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['reviews_in_full_weeks'],result['benchmark'])
