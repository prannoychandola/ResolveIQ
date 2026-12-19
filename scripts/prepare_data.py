"""Fetch exact licensed upstream data locally; public repo excludes raw review corpora."""
import sys,hashlib,json,io,gzip,zipfile,urllib.request,tempfile
from pathlib import Path
BASE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
from engine import redact
def download(url):
    with urllib.request.urlopen(url,timeout=90) as f:return f.read()
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    data=BASE/'data'
    sums={line.split()[1].split('/')[-1]:line.split()[0] for line in (data/'SHA256SUMS').read_text().splitlines()}
    if not all((data/name).exists() and sha((data/name).read_bytes())==digest for name,digest in sums.items()):
        z=zipfile.ZipFile(io.BytesIO(download('https://archive.ics.uci.edu/static/public/331/sentiment+labelled+sentences.zip')))
        for name,digest in sums.items():
            raw=z.read('sentiment labelled sentences/'+name)
            if sha(raw)!=digest:raise ValueError('UCI source fingerprint mismatch: '+name)
            (data/name).write_bytes(raw)
    dest=data/'fabsa'/'reviews.jsonl.gz';p=json.loads((data/'fabsa'/'provenance.json').read_text())
    if dest.exists() and sha(gzip.open(dest,'rb').read())==p['uncompressed_sha256']:
        print('Verified local UCI and FABSA data');return
    import pyarrow.parquet as pq
    payload=download(p['data_url'])
    if sha(payload)!=p['source_sha256']:raise ValueError('FABSA source fingerprint mismatch')
    rows=pq.read_table(io.BytesIO(payload)).to_pylist()
    out=io.BytesIO()
    with gzip.GzipFile(filename='',fileobj=out,mode='wb',mtime=0) as gz:
        for r in rows:
            obj={'text':redact(r['text']),'labels':sorted(set(r['labels'])),'org':r['org_index'],'industry':r['industry'],'source':r['data_source']}
            gz.write((json.dumps(obj,ensure_ascii=False)+'\n').encode())
    encoded=out.getvalue()
    if sha(gzip.decompress(encoded))!=p['uncompressed_sha256']:raise ValueError('Derived FABSA fingerprint mismatch')
    dest.write_bytes(encoded);print('Downloaded and verified UCI and FABSA')
if __name__=='__main__':main()
