"""Reproducibly export only synthetic findings and aggregate model evaluation."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import sample
from engine import analyze
from pathlib import Path
def main():
    a=json.loads(Path('aspect_evaluation.json').read_text());best=next(x for x in a['results'] if x['model']==a['selected_model'])
    t=json.loads(Path('temporal_evaluation.json').read_text())['benchmark'];p=json.loads(Path('policy_evaluation.json').read_text());q=next(x for x in p['results'] if x['model']==p['selected_model'])
    b={'baseline':analyze(sample(False)['reviews']),'followup':analyze(sample(True)['reviews']),'benchmarks':[
      ['Sentiment macro F1','77.81%','UCI held-out domains'],['Joint aspect micro F1',f"{best['test']['micro_f1']*100:.2f}%",'FABSA held-out organizations'],['Forecast reference MAE',f"{t['mae'][t['development_selected_reference']]*100:.2f} pp",'Real dated review negative-rate proxy'],['Policy exact match',f"{q['test']['accuracy']*100:.1f}%",'Authored test cases']],
      'note':'Benchmark tasks differ: sentiment is binary; joint FABSA rare categories are challenging; forecast predicts model-negative rate (not ground truth); policy test is small and authored. No causal or production claims.'}
    Path('docs/sample-data.json').write_text(json.dumps(b,separators=(',',':'))+'\n')
if __name__=='__main__':main()
