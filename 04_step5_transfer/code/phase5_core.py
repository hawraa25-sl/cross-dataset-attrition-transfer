"""Phase5 input verification only; no transformations, feature matrices or model imports."""
from pathlib import Path
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
import csv,io,json,hashlib,math,re,traceback,uuid,zipfile

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def hb(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,default=str)+'\n').encode()
def digest(x):return hb(jb(x))
def need(ok,msg):
    if not ok:raise ValueError(msg)
def parse(b):
    reader=csv.DictReader(io.StringIO(b.decode('utf-8-sig')));heads=reader.fieldnames
    need(heads and len(heads)==len(set(heads)),'Missing/duplicate CSV headings')
    rows=list(reader);need(all(None not in r and all(v is not None for v in r.values()) for r in rows),'Malformed CSV row width')
    return heads,rows
def csvdata(rows,fields):
    s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
    return s.getvalue().encode('utf-8-sig')
def number(v):
    n=Decimal(v);need(n.is_finite(),'Nonfinite numerical value');return n

BASE_FIELDS=['Check_ID','Domain','Check','Expected','Observed','Status','Evidence_File','Comments',
    'Evidence_SHA256','Execution_Mode','Supporting_Evidence_JSON','Missing_Information_Needed','Observed_At_UTC']

class Core:
    def __init__(self,project,spec,code,fixture=False):
        self.project=Path(project);self.spec=spec;self.fixture=fixture
        gov=self.project/'05_source_folds_seeds_uncertainty';gov.mkdir(exist_ok=True);need(gov.is_dir(),'Existing governance folder missing: '+str(gov))
        self.id='PHASE5_SOURCE_VERIFICATION_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
        self.out=gov/self.id;self.out.mkdir(exist_ok=False);self.originals={};self.rows={};self.data={};self.sources={};self.complete=False
        need(hb(code)==spec['Engine_SHA256'],'Phase5 code identity changed')
        self.put('code/phase5_checks.py',code);self.save('code/Phase5_Specification.json',spec)
        self.save('Run_Started.json',{'Phase':5,'Run_ID':self.id,'Status':'NOT_COMPLETE','Phase6_Executed':False,'Model_Fits':0,
            'Existing_Checks_To_Reuse':['Phase3 alignment','D0 rank/preprocessing','Phase2 units'],'Runtime':'LOCAL_FIXTURE' if fixture else 'ACTUAL_GOOGLE_COLAB'})
        self.flush()
    def put(self,rel,b):
        p=self.out/rel;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(b)
        return p
    def save(self,rel,x):return self.put(rel,jb(x))
    def table(self,rel,rows,fields):return self.put(rel,csvdata(rows,fields))
    def ref(self,p):return {'Path':str(p),'SHA256':sha(p)}
    def path(self,p):return Path(self.spec.get('Fixture_Path_Map',{}).get(p,p)) if self.fixture else Path(p)
    def bound(self,path,expected,role):
        p=self.path(path);need(p.is_file(),f'Missing required {role}: {p}; expected SHA256={expected}. Supply this exact registered file or a documented identity resolution; no filename/latest-version fallback.')
        b=p.read_bytes();observed=hb(b)
        need(observed==expected,f'Identity conflict {role}: {p}; recorded={expected}; observed={observed}. Preserve the files; do not substitute versions or replace the recorded hash.')
        self.originals[str(p)]=observed;self.sources[role]={'Path':str(p),'Recorded_Path':path,'Recorded_SHA256':expected,'Observed_SHA256':observed,'SHA256':observed}
        return b
    def control(self,role):
        r=self.spec['Controls'][role];b=self.bound(r['Path'],r['SHA256'],role)
        self.put('reused_evidence/'+role+'/'+Path(r['Path']).name,b)
        return b
    def input(self,role):
        r=self.input_pins[role];return self.bound(r['Path'],r['Recorded_SHA256'],role)
    def step(self,cid,fn,depends=()):
        need(cid in dict((x[0],x[1]) for x in CHECKS),'Unknown Phase5 check')
        need(cid not in self.rows,'Check already recorded. Start a fresh run from Cell1 to retry.')
        before={str(p) for p in self.out.rglob('*') if p.is_file()};blocked=[x for x in depends if self.rows.get(x,{}).get('Status')!='PASS']
        status='BLOCKED' if blocked else 'FAIL'
        try:
            need(not blocked,'Prerequisites not PASS: '+', '.join(blocked));observed=fn() or {};status='PASS'
        except Exception as e:observed={'Failure_Reason':str(e),'Traceback':traceback.format_exc()}
        supporting=[self.ref(p) for p in self.out.rglob('*') if p.is_file() and str(p) not in before]
        at=datetime.now(timezone.utc).isoformat()
        p=self.save('checks/'+cid+'.json',{'Check_ID':cid,'Status':status,'Observed':observed,'Supporting_Evidence':supporting,'Observed_At_UTC':at})
        self.rows[cid]={'Status':status,'Observed':observed,'Evidence':self.ref(p),'Supporting':supporting,'Observed_At_UTC':at}
        self.flush();print(cid,status,observed.get('Failure_Reason',''))
    def flush(self):
        rows=[]
        for cid,title,mode in CHECKS:
            r=self.rows.get(cid,{});reason=r.get('Observed',{}).get('Failure_Reason','')
            rows.append({'Check_ID':cid,'Domain':'PHASE5_SOURCE_UNCERTAINTY','Check':title,'Expected':'Observed assertion passes, or valid unchanged-source evidence reused',
                'Observed':json.dumps(r.get('Observed',{'Reason':'Not yet run'}),ensure_ascii=False),'Status':r.get('Status','NOT_RUN'),
                'Evidence_File':r.get('Evidence',{}).get('Path',''),'Comments':reason,'Evidence_SHA256':r.get('Evidence',{}).get('SHA256',''),
                'Execution_Mode':mode,'Supporting_Evidence_JSON':json.dumps(r.get('Supporting',[]),ensure_ascii=False),'Missing_Information_Needed':reason if reason else '',
                'Observed_At_UTC':r.get('Observed_At_UTC','')})
        (self.out/'Step5_Phase5_Verification_Report.csv').write_bytes(csvdata(rows,BASE_FIELDS))

