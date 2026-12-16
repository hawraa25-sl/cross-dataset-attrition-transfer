from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import json,hashlib,os,uuid,io,csv,gzip
import numpy as np
import pandas as pd

def need(ok,why):
    if not ok:raise ValueError(why)
def hb(b):return hashlib.sha256(b).hexdigest()
def sha(p):return hb(Path(p).read_bytes())
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def digest(x):return hb(jb(x))
def utc():return datetime.now(timezone.utc).isoformat()
def readcsv(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def csvbytes(rows,fields=None):
    rows=list(rows);fields=fields or list(dict.fromkeys(k for r in rows for k in r));s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows);return s.getvalue().encode('utf-8-sig')
def atomic(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.parent/(uuid.uuid4().hex[:16]+'.tmp')
    with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p);return p
def immutable(p,b):
    p=Path(p)
    if p.is_file():need(p.read_bytes()==b,'Immutable execution evidence changed: '+str(p))
    else:atomic(p,b)
    return p
def ref(p):return {'Path':str(p),'SHA256':sha(p)}
