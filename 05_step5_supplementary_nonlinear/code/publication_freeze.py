"""Correction 3.1: byte preservation only. Standard library; no predictive imports."""
from pathlib import Path, PurePosixPath
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv, gzip, hashlib, io, json, os, platform, re, shutil, sys, uuid, zipfile

ROOT = Path('/content/drive/MyDrive/Step5_Supplementary_Nonlinear')
LABEL = 'Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
RULE = ('Frozen numerical results and original artifacts remain unchanged. Later reporting uses traceable versioned successors. '
        'Any discovered scientific error requires an explicit documented amendment; it must not be silently corrected or substituted into the frozen baseline.')
ROLES = ['S12_COMPLETION_REPORT','EXECUTED_NOTEBOOK','PREDICTION_OUTPUTS','MODEL_FAMILY_COMPARISON',
         'COMPENSATION_RESULTS','FAIRNESS_RESULTS_SUPPORT_LIMITATIONS','SCIENTIFIC_VERIFICATION',
         'INVENTORIES_HASHES_RECEIPTS','SUBMITTED_WORD_1','SUBMITTED_WORD_2','HTML_ATLAS_PACKAGE']
CHECKS = ['PREDECESSOR_AUTHORITY','REQUIRED_ROLE_COVERAGE','RECORDED_HASH_AGREEMENT','SUBMITTED_WORD_IDENTIFICATION',
          'ATLAS_IDENTITY_DEPENDENCIES','BYTE_IDENTICAL_PRESERVATION','ORIGINAL_FILE_PRESERVATION',
          'EXECUTION_CODE_CONFIGURATION','ARCHIVE_READBACK','MANIFEST_RECEIPT_CONSISTENCY']
NAMES = {k:'Supplementary_Nonlinear_Publication_Freeze_'+k+'_v1.'+('json' if k in ['Environment','Receipt'] else 'csv')
         for k in ['Role_Crosswalk','Manifest','Verification_Report','Issues','Environment','Receipt']}
CHUNK = 8*1024*1024

def utc(): return datetime.now(timezone.utc).isoformat()
def jb(v): return (json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode('utf-8')
def digest(b): return hashlib.sha256(b).hexdigest()
def need(v, message):
    if not v: raise ValueError(message)
def pin(p):
    p=Path(p); h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(CHUNK),b''): h.update(b)
    return {'Path':str(p),'SHA256':h.hexdigest(),'Bytes':p.stat().st_size}
def write_exact(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists(): need(p.read_bytes()==b,'Immutable file differs; preserve and create a successor: '+str(p)); return pin(p)
    q=p.with_name('.stage_'+uuid.uuid4().hex)
    with q.open('xb') as f: f.write(b);f.flush();os.fsync(f.fileno())
    need(not p.exists(),'Concurrent writer detected: '+str(p));os.replace(q,p)
    return pin(p)
def save(p,v): return write_exact(p,jb(v))
def table(p,rows,fields=None):
    fields=fields or list(dict.fromkeys(k for r in rows for k in r)) or ['Analysis_Label','Status','Reason']
    s=io.StringIO(newline='');w=csv.DictWriter(s,fields,extrasaction='raise',lineterminator='\n');w.writeheader()
    for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in r.items()})
    return write_exact(p,s.getvalue().encode('utf-8-sig'))
def csvrows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))
def refs(v,trail='$'):
    if isinstance(v,dict):
        if isinstance(v.get('Path'),str) and re.fullmatch('[a-fA-F0-9]{64}',str(v.get('SHA256',''))): yield trail,v
        else:
            for k,x in v.items():yield from refs(x,trail+'/'+str(k))
    elif isinstance(v,list):
        for i,x in enumerate(v):yield from refs(x,trail+'/'+str(i))
def safe(n):
    p=PurePosixPath(n)
    return bool(n) and not p.is_absolute() and '..' not in p.parts and '\\' not in n and ':' not in n
def under(p,root): return Path(p).resolve().is_relative_to(Path(root).resolve())

class AssetParser(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.css=[];self.js=[];self.current=None;self.base=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='base' and a.get('href'):self.base=a['href']
        for key in ['src','poster','data']:
            if a.get(key) and (key!='data' or tag=='object'):self.links.append((a[key],tag+'/'+key,True))
        if a.get('href'):
            required=tag=='link' and bool(set(a.get('rel','').split())&{'stylesheet','preload','modulepreload','icon'})
            self.links.append((a['href'],tag+'/href',required))
        if a.get('srcset'):
            if a['srcset'].lstrip().startswith('data:'):self.links.append((a['srcset'].split()[0],'srcset embedded',True))
            else:
                for item in a['srcset'].split(','):self.links.append((item.strip().split()[0],'srcset',True))
        if a.get('style'):self.css.append(a['style'])
        if tag in ['style','script']:self.current=tag
    def handle_endtag(self,tag):
        if tag==self.current:self.current=None
    def handle_data(self,s):
        if self.current=='style':self.css.append(s)
        if self.current=='script':self.js.append(s)

def text_assets(text,kind):
    if kind=='css':
        return [(m.group(2),'CSS url',True) for m in re.finditer(r'url\(\s*([\'\"]?)(.*?)\1\s*\)',text,re.I)] + [(m.group(1),'CSS import',True) for m in re.finditer(r'@import\s+[\'\"]([^\'\"]+)',text,re.I)]
    # JSDoc type imports and source comments are not runtime dependencies. Strip comments
    # lexically while retaining quoted resource strings; no JS interpreter is invoked.
    chars=[];i=0;quote=None
    while i<len(text):
        ch=text[i]
        if quote:
            chars.append(ch)
            if ch=='\\' and i+1<len(text):chars.append(text[i+1]);i+=2;continue
            if ch==quote:quote=None
            i+=1;continue
        if ch in ['\"',"'",'`']:quote=ch;chars.append(ch);i+=1;continue
        if text.startswith('/*',i):
            end=text.find('*/',i+2);i=len(text) if end<0 else end+2;chars.append(' ');continue
        if text.startswith('//',i):
            end=text.find('\n',i+2);i=len(text) if end<0 else end;chars.append(' ');continue
        chars.append(ch);i+=1
    text=''.join(chars)
    patterns=[r'(?:fetch|import|importScripts|Worker|SharedWorker)\s*\(\s*[\'\"]([^\'\"]+)',r'new\s+URL\(\s*[\'\"]([^\'\"]+)',r'\bfrom\s*[\'\"](\.[^\'\"]+)']
    return [(m.group(1),'JS static resource',True) for pat in patterns for m in re.finditer(pat,text)]

class Freeze:
    def __init__(self,config_path):
        self.config_path=Path(config_path); self.cfg=json.loads(self.config_path.read_bytes());self.root=Path(self.cfg['Root'])
        need(self.root.resolve()==ROOT.resolve(),'Only the registered nonlinear root is permitted')
        self.run_id=self.cfg['Freeze_Run_ID'];need(re.fullmatch(r'NONLINEAR_PUBLICATION_FREEZE_[A-Za-z0-9_]+',self.run_id),'Invalid freeze ID')
        self.out=self.root/'09_verification'/self.run_id;need(under(self.config_path,self.out),'Configuration must be in exact freeze run')
        self.out.mkdir(parents=True,exist_ok=True);self.cat={};self.rows=[];self.evidence=[];self.issues=[];self.assets=[];self.catalog_ready=False
        self.statuses={c:{'Check_ID':c,'Status':'NOT RUN','Reason':''} for c in CHECKS}
        self.module_pin=pin(Path(__file__));self.config_pin=pin(self.config_path)
        need(self.module_pin['SHA256']==self.cfg['Execution_Module_SHA256'],'Execution module changed')
        self.seed_path=self.out/'source'/'authority_seed.json';self.seed=json.loads(self.seed_path.read_bytes())
        need(pin(self.seed_path)['SHA256']==self.cfg['Authority_Seed_SHA256'],'Supplied authority seed changed')
        self.env=save(self.out/NAMES['Environment'],{'Analysis_Label':LABEL,'Freeze_Run_ID':self.run_id,'UTC_Started':self.cfg['Created_UTC'],
            'Python':platform.python_version(),'Executable':sys.executable,'Platform':platform.platform(),'Package_Installation':False,
            'Scientific_Libraries_Imported':False,'Execution_Module':self.module_pin,'Configuration':self.config_pin})
    def resolve(self,p):
        original=p['Path'];matches=[a for a in self.cfg.get('Recorded_Path_Aliases',[])+getattr(self,'issued_aliases',[]) if a['Original_Path']==original and a['Recorded_Expected_SHA256']==p['SHA256']]
        if matches:
            need(len(matches)==1,'Ambiguous exact alias: '+original);a=matches[0]
            need(a.get('Authority_Reference') and a.get('Reason'),'Alias must document authority and reason')
            q=Path(a['Resolved_Path'])
        else:q=Path(original)
        need(under(q,self.root),'Required path outside nonlinear root requires an exact within-root preservation binding: '+str(q))
        need(not under(q,self.out/'payload'),'Original cannot be a preservation output')
        need(q.is_file(),'Missing exact file: '+str(q)+' | expected '+p['SHA256'])
        return q
    def verify(self,p):
        q=self.resolve(p);observed=pin(q);need(observed['SHA256']==p['SHA256'],'Recorded SHA256 mismatch: '+str(q))
        if p.get('Bytes') is not None:need(int(p['Bytes'])==observed['Bytes'],'Recorded byte length mismatch: '+str(q))
        return q,observed
    def obj(self,p):
        q,_=self.verify(p)
        with (gzip.open(q,'rt',encoding='utf-8') if q.suffix=='.gz' else q.open(encoding='utf-8-sig')) as f:return json.load(f)
    def add(self,p,role,authority,restricted=False,meta=None,basis='RECORDED_EXPECTED_SHA256',submission='NOT_APPLICABLE',dest=None):
        need(role in ROLES,'Unknown required role '+role)
        need(re.fullmatch('[0-9a-fA-F]{64}',str(p.get('SHA256',''))),'Missing artifact identity: '+str(p))
        key=(p['Path'],p['SHA256']);aid=hashlib.sha256(jb(key)).hexdigest()[:24]
        if any(k[0]==p['Path'] and k[1]!=p['SHA256'] for k in self.cat):raise ValueError('Conflicting recorded identities: '+p['Path'])
        if key not in self.cat:self.cat[key]={'Artifact_ID':aid,'Pin':dict(p),'Roles':[],'Authorities':[],'Restricted':restricted,'Identity_Basis':basis,'Submission_Identity_Status':submission,'Dependencies':'NOT_APPLICABLE','Metadata':[],'Dest':dest}
        r=self.cat[key];r['Restricted']|=restricted
        if role not in r['Roles']:r['Roles'].append(role)
        if authority not in r['Authorities']:r['Authorities'].append(authority)
        if meta and meta not in r['Metadata']:r['Metadata'].append(meta)
        if dest:r['Dest']=dest
        return r
    def evidence_add(self,p,authority,restricted=False):return self.add(p,'INVENTORIES_HASHES_RECEIPTS',authority,restricted)
    def authority(self):
        self.active_check='PREDECESSOR_AUTHORITY'
        cp=self.seed['External_Receipts']['Completion'];dp=self.seed['External_Receipts']['Delivery']
        self.complete=self.obj(cp);delivery=self.obj(dp)
        need(self.complete.get('S12_Complete') is True and self.complete.get('Supplementary_Nonlinear_Analysis_Complete') is True and not self.complete.get('Blockers'),'Predecessor not complete')
        need(self.complete==self.seed['S12_Final_Status'],'Receipt content differs from supplied final status')
        need(delivery['Completion']['SHA256']==cp['SHA256'] and delivery.get('Archive_Readback')=='PASS' and delivery.get('S12_Complete') is True,'Predecessor delivery is inconsistent')
        checks=self.complete['Mandatory_Checks'];need(len(checks)==10 and len({r['Check_ID'] for r in checks})==10 and all(r['Status']=='PASS' for r in checks),'Mandatory S12 checks not all PASS')
        self.evidence_add(cp,'Supplied exact final status and external receipts');self.evidence_add(dp,'Supplied external delivery')
        for c in checks:
            p=c.get('Evidence') or {'Path':c['Evidence_Path'],'SHA256':c['Evidence_SHA256']}
            self.verify(p);self.evidence_add(p,'S12 mandatory check '+c['Check_ID'],True)
        self.outputs=self.complete['Outputs']
        for k in ['Final_Verification_Report','Final_Inventory','Payload_Inventory','Payload_Hash_List','Reproducibility_Hash_List','Artifact_Crosswalk','Notebook']:
            need(k in self.outputs,'Missing required S12 output '+k);self.verify(self.outputs[k])
        vr=csvrows(self.resolve(self.outputs['Final_Verification_Report']))
        need(len(vr)==10 and all(r['Status']=='PASS' for r in vr),'Final scientific verification table incomplete')
        self.evidence_add(self.outputs['Final_Verification_Report'],'S12 Outputs');self.add(self.outputs['Final_Verification_Report'],'SCIENTIFIC_VERIFICATION','S12 Outputs')
        # Read both issued archive hash lists; verify old ZIP identities but do not nest the old ZIPs.
        for hk,zk in [('Payload_Hash_List','Review_ZIP'),('Reproducibility_Hash_List','Reproducibility_Index_ZIP')]:
            self.obj(self.outputs[hk]);self.verify(self.outputs[zk]);self.evidence_add(self.outputs[hk],'S12 Outputs')
        for k,p in self.outputs.items():
            if not isinstance(p,dict) or not p.get('SHA256') or k.endswith('_ZIP'):continue
            if k=='Notebook':self.add(p,'EXECUTED_NOTEBOOK','S12 Outputs immutable snapshot',True);continue
            role='MODEL_FAMILY_COMPARISON' if k=='Comparison_Table' else 'INVENTORIES_HASHES_RECEIPTS'
            if k not in ['Final_Verification_Report']:self.add(p,role,'S12 Outputs/'+k, k in ['Restricted_Dependencies','Persistence_Unit_Checkpoint_Index','Persistence_Schema_Crosswalk'])
        self.cross=csvrows(self.resolve(self.outputs['Artifact_Crosswalk']))
        need(self.cross,'Empty final role crosswalk')
        requestpin=self.complete.get('Finalization_Execution_Request')
        if requestpin:
            request=self.obj(requestpin);self.evidence_add(requestpin,'S12 finalization request',True)
            issuedcfg=request['Configuration'];aliaspin=issuedcfg.get('Evidence_Path_Alias_Receipt')
            if aliaspin:
                aliases=self.obj(aliaspin);self.evidence_add(aliaspin,'Issued S12 documented evidence relocations')
                need(aliases['Aliases']==issuedcfg['Evidence_Path_Aliases'],'Issued alias configuration/receipt differs')
                self.issued_aliases=[]
                for alias in aliases['Aliases']:
                    old=alias['Recorded_Reference'];target=alias['Drive_Target']
                    need(old['SHA256']==target['SHA256'] and alias['Match']=='EXACT_SHA256','Recorded alias changes identity')
                    self.issued_aliases.append({'Original_Path':old['Path'],'Recorded_Expected_SHA256':old['SHA256'],'Resolved_Path':target['Path'],
                        'Authority_Reference':aliaspin,'Reason':'Exact byte alias documented in the issued S12 finalization request and verified alias receipt'})
        # All included result-role pins are explicit, not discovered by modification time.
        for row in self.cross:
            name=Path(row['Path']).name;logical=row['Logical_Role'];p={'Path':row['Path'],'SHA256':row['SHA256']}
            if name.lower().endswith(('.pkl','.pickle','.joblib','.cbm','.npz')):continue
            if logical=='EXECUTED_NOTEBOOK':self.add(p,'EXECUTED_NOTEBOOK','S12 Artifact_Crosswalk',True);continue
            if logical.startswith('S9:') and name.endswith('.csv'):
                role='MODEL_FAMILY_COMPARISON' if name=='Supplementary_Model_Family_Comparison.csv' else 'INVENTORIES_HASHES_RECEIPTS'
                self.add(p,role,'S12 crosswalk/'+logical, name=='S9_Comparison_Source_Bindings.csv')
            if logical.startswith('S10:'):self.add(p,'COMPENSATION_RESULTS','S12 crosswalk/'+logical)
            if logical.startswith('S11:'):self.add(p,'FAIRNESS_RESULTS_SUPPORT_LIMITATIONS','S12 crosswalk/'+logical,not name.endswith('.csv'))
        # The final reports' explicit output pins identify the completion report (not filename guessing).
        reports=[(k,p) for k,p in self.outputs.items() if isinstance(p,dict) and 'Path' in p and '/10_reports/' in p['Path'] and Path(p['Path']).suffix.lower() in ['.docx','.html','.txt','.md','.pdf']]
        need(reports,'No final S12 report output binding found')
        for k,p in reports:self.add(p,'S12_COMPLETION_REPORT','S12 Outputs/'+k)
        s11=self.obj(self.complete['Authority']);s10=self.obj(s11['Authority_S10']);self.s9=self.obj(s10['Original_S9']);self.s10=s10
        for p in [self.complete['Authority'],s11['Authority_S10'],s10['Original_S9']]:self.evidence_add(p,'Recorded predecessor chain')
        s8=self.obj(self.s9['S8_Completion']);specpin=s8['Original_S8_Binding']['Spec'];spec=self.obj(specpin)
        self.evidence_add(self.s9['S8_Completion'],'Recorded S9 to S8 authority');self.evidence_add(specpin,'S8 governing frozen specification')
        self.evidence_add(spec['Frozen_Plan_Composite']['Original_Plan_Unchanged'],'Frozen specification original plan')
        for p in spec['Register_Successors'].values():self.evidence_add(p,'Frozen specification register successor')
        need(self.complete['Coverage']['Base_Outer']==120 and self.complete['Coverage']['Base_Full']==8 and self.complete['Coverage']['Conditional_Full']==16,'Issued coverage differs from this explicitly scoped preservation code; do not silently adapt scope')
        self.statuses['PREDECESSOR_AUTHORITY'].update(Status='PASS',Reason='Exact supplied completion, delivery, 10 checks, reports, inventories and recorded predecessor chain verified')
        self.limitations=list(self.complete.get('Limitations',[]))+[json.dumps(self.complete.get('Historical_Limitations_As_Issued',{}),ensure_ascii=False)]
        self.limitations += ['Historical recovery and unavailable-interval limitations are preserved as issued; no historical checkpoint bytes are newly certified.',
            'Newly observed hashes establish current byte identity, not historical submission identity.',
            'Compact review ZIP is not a complete reproducibility archive. Restricted prediction/notebook bytes are in the preservation archive only.']

    def rolepin(self,name):
        hits=[r for r in self.cross if Path(r['Path']).name==name]
        unique={(r['Path'],r['SHA256']) for r in hits};need(len(unique)==1,'Missing/ambiguous exact crosswalk role '+name)
        p,h=next(iter(unique));return {'Path':p,'SHA256':h}
    def predictions(self):
        self.active_check='REQUIRED_ROLE_COVERAGE'
        binding=self.rolepin('S9_Comparison_State_Binding.json');statepin=self.obj(binding)['State'];state=self.obj(statepin)
        self.evidence_add(binding,'S12 crosswalk comparison-state binding',True);self.add(statepin,'PREDICTION_OUTPUTS','S9 saved normalized predictions (includes fixed LR comparison streams)',True,{'Kind':'NORMALIZED_SAVED_PREDICTIONS','No_Reconstruction':True})
        ds=state['Datasets'];need(isinstance(ds,dict),'Unrecognized saved prediction-state schema')
        groups={};fitpins={}
        for key,d in ds.items():
            if d['Procedure'] not in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:continue
            m=d['Meta'];uid=m['Unit_ID'];groups.setdefault(uid,[]).append((d['Population'],d['Stream']))
            meta={k:m.get(k,'') for k in ['Unit_ID','Procedure_ID','Direction','Configuration','Fit_Scope','Repetition','Outer_Fold','Compensation']}
            meta.update(Population=d['Population'],Probability_Stream=d['Stream'],Analysis_Scope='BASE',Prediction_Kind='EVALUATION_JOINED')
            ev=d['Evidence'];self.add(ev['Prediction'],'PREDICTION_OUTPUTS','Saved S9 dataset '+key,True,meta)
            self.add(ev['Master'],'PREDICTION_OUTPUTS','Saved S9 dataset '+key,True,{**meta,'Population':'EXTERNAL_MASTER','Prediction_Kind':'LOCKED_BEFORE_OUTCOME_JOIN'})
            self.evidence_add(ev['Completion'],'Saved S9 dataset '+key,True);fitpins[uid]=ev['Fitting_Receipt']
        need(len(groups)==128,'Expected 128 base prediction units; observed '+str(len(groups)))
        for proc in ['CB01','CB02','CB03','CB04','LG01','LG02','LG03','LG04']:
            wanted={proc+'_FULL'}|{f'{proc}_R{r}_F{f}' for r in [1,2,3] for f in range(1,6)}
            need(wanted<=set(groups),'Missing exact 3x5/full prediction-unit roles '+proc)
        for uid,pairs in groups.items():
            expected={(p,s) for p in (['EXTERNAL'] if uid.endswith('_FULL') else ['EXTERNAL','SOURCE_HELDOUT']) for s in ['RAW','CALIBRATED']}
            need(len(pairs)==len(expected) and set(pairs)==expected,'Missing/duplicate saved population/stream '+uid)
            fp=fitpins[uid];fit=self.obj(fp);self.evidence_add(fp,'Prediction provenance '+uid,True)
            locks=[fit.get('Prediction_Lock'),fit.get('Source_Held_Out_Lock')]
            for x in locks:
                if not x:continue
                lock=self.obj(x) if isinstance(x,dict) and 'Path' in x else x
                for field in ['Predictions','Prediction']:
                    if isinstance(lock.get(field),dict) and lock[field].get('Path'):self.add(lock[field],'PREDICTION_OUTPUTS','Saved lock '+uid,True,{'Unit_ID':uid,'Kind':'ORIGINAL_LOCKED_PREDICTIONS','Analysis_Scope':'BASE'})
            for _,p in refs(fit):
                if '/05_predictions/' in p['Path']:self.add(p,'PREDICTION_OUTPUTS','Saved fitting receipt '+uid,True,{'Unit_ID':uid,'Kind':'ORIGINAL_PREDICTION_OUTPUT_OR_LOCK','Analysis_Scope':'BASE'})
        # Conditional completion pins are taken from the issued observed manifest, not assumed folder names.
        op=self.s10['Outputs']['Observed_Execution_Manifest'];manifest=csvrows(self.resolve(op));self.evidence_add(op,'Issued S10 observed manifest',True);active=[]
        for row in manifest:
            parsed={}
            for k,v in row.items():
                if isinstance(v,str) and v.lstrip().startswith(('{','[')):
                    try:parsed[k]=json.loads(v)
                    except json.JSONDecodeError:pass
            hits={(p['Path'],p['SHA256']) for _,p in refs(parsed) if Path(p['Path']).name=='S10_Unit_Completion.json'}
            if not hits:continue
            need(len(hits)==1,'Ambiguous conditional completion '+str(row.get('Unit_ID')));path,h=next(iter(hits));cp={'Path':path,'SHA256':h};done=self.obj(cp)
            need(done.get('Status')=='PASS','Conditional unit not PASS');u=done['Unit'];uid=u['Unit_ID'];active.append(uid)
            need(u['Compensation'] in ['RAW_MONTHLY','TRANSDUCTIVE_PERCENTILE'] and u['Fit_Scope']=='FULL_SOURCE','Unexpected conditional scope')
            self.evidence_add(cp,'Issued S10 observed manifest',True);fp=done['Fitting_Receipt'];fit=self.obj(fp);self.evidence_add(fp,'Conditional '+uid,True)
            for value in [done.get('Required_Artifacts'),fit.get('Required_Artifacts')]:
                for _,p in refs(value):
                    if '/05_predictions/' in p['Path']:self.add(p,'PREDICTION_OUTPUTS','Conditional '+uid,True,{'Unit_ID':uid,'Analysis_Scope':'COMPENSATION_SENSITIVITY','Fit_Scope':'FULL_SOURCE','Population':'AS_RECORDED_IN_FILE','Probability_Stream':'RAW_AND_CALIBRATED_AS_SAVED'})
            panelpin=done['Paired_Evaluation'];panel=self.obj(panelpin);self.add(panelpin,'PREDICTION_OUTPUTS','Saved conditional paired panels '+uid,True,{'Unit_ID':uid,'Analysis_Scope':'COMPENSATION_SENSITIVITY','Kind':'SAVED_PAIRED_LR_PARENT_AND_NEW_PREDICTIONS'})
            need(set(panel['Panels'])=={'NEW_RAW','NEW_CALIBRATED','PARENT_RAW','PARENT_CALIBRATED','LR_RAW','LR_CALIBRATED'},'Saved conditional panel-stream coverage differs '+uid)
        need(len(active)==len(set(active))==16,'Activated conditional prediction scope is not exactly 16')
        self.prediction_coverage={'Base_Units':128,'Base_Full_Source':8,'Base_Outer_Refits':120,'Base_Population_Stream_Roles':sum(map(len,groups.values())),
            'Conditional_Full_Source':16,'Conditional_Source_Heldout':'NOT_APPLICABLE: no registered conditional outer-refit schedule',
            'Raw_And_Calibrated':'Distinct saved metadata; files may hold both streams; no probability calculation',
            'LR_Comparators':'Exact saved normalized S9 state and S10 paired panels preserved; primary LR original files outside this nonlinear root are not moved or changed'}

    def documents(self):
        self.active_check='SUBMITTED_WORD_IDENTIFICATION'
        ident=self.cfg['Submitted_Documents'];need(len(ident)==2 and all(r.get('Researcher_Identified_As_Submitted') is True for r in ident),'Explicit submitted-document identification required')
        need(len({r['Filename'] for r in ident})==2,'Two distinct submitted documents required')
        for i,d in enumerate(ident,1):
            need(d.get('Identification_Basis') and d.get('Identification_Record'),'Document identification must name the actual researcher statement')
            p=d['Pin'];need(Path(p['Path']).name==d['Filename'],'Submitted filename differs');self.verify(p)
            record=d.get('Prior_Delivery_Record')
            if record:
                prior=self.obj(record)[d['Prior_Delivery_Field']]
                need(prior['SHA256']==p['SHA256'] and int(prior['Bytes'])==int(p['Bytes']),'Submitted bytes differ from prior delivery record')
                self.evidence_add(record,'Prior delivery identity for submitted document '+str(i))
            hist=d.get('Historical_Submission_SHA256');need(not hist or hist==p['SHA256'],'Historical submission identity differs')
            status='HISTORICAL_SUBMISSION_HASH_MATCH' if hist else 'RESEARCHER_IDENTIFIED_SUBMITTED_VERSION; HISTORICAL_SUBMISSION_HASH_UNAVAILABLE'
            self.add(p,'SUBMITTED_WORD_'+str(i),d['Identification_Record'],False,{'Filename':d['Filename'],'Delivery_Hash_Reference':d.get('Delivery_Hash_Reference','')},
                     basis='RECORDED_PRIOR_DELIVERY_HASH_AND_RESEARCHER_IDENTIFICATION',submission=status)
            self.limitations.append(d['Filename']+': '+status+'. Prior delivery hash is not a historical submission receipt.')
        self.statuses['SUBMITTED_WORD_IDENTIFICATION'].update(Status='PASS',Reason='Two exact documents explicitly identified by Hawraa; prior delivery identities verified; historical submission hashes not invented')
    def atlas(self):
        self.active_check='ATLAS_IDENTITY_DEPENDENCIES'
        a=self.cfg['Atlas'];p=a['Pin'];q,_=self.verify(p)
        need(p['SHA256']=='07e701cdd1b44d6154aa535144346cc3616196e35ff1dfdf8b9fd38bee0f9cae','Supplied atlas identity differs')
        root=Path(a['Asset_Root']);need(under(q,root) and under(root,self.out/'source'),'Atlas bundle must be inside this run source binding')
        visited=set();queue=[q];base=root;missing=[]
        while queue:
            f=queue.pop(0)
            if f in visited:continue
            visited.add(f);txt=f.read_text(encoding='utf-8-sig',errors='strict');links=[]
            if f.suffix.lower() in ['.html','.htm']:
                parser=AssetParser();parser.feed(txt);links+=parser.links
                if parser.base:need(parser.base in ['./','.'],'Nontrivial HTML base requires explicit dependency review: '+parser.base)
                for s in parser.css:links+=text_assets(s,'css')
                for s in parser.js:links+=text_assets(s,'js')
            else:links+=text_assets(txt,'css' if f.suffix.lower()=='.css' else 'js')
            for url,kind,required in links:
                u=urlsplit(url.strip());status='';destination=''
                if not url or url.startswith('#'):status='INTERNAL_ANCHOR'
                elif u.scheme in ['data','blob']:status='EMBEDDED_OR_RUNTIME_BLOB'
                elif u.scheme in ['http','https'] or url.startswith('//'):
                    status='EXTERNAL_REQUIRED_OFFLINE_UNAVAILABLE' if required else 'EXTERNAL_REFERENCE_NOT_REQUIRED_OFFLINE'
                    if required:missing.append(url)
                elif u.scheme in ['mailto','tel','javascript']:status='NON_FILE_LINK'
                elif u.scheme:status='UNSUPPORTED_SCHEME';missing.append(url) if required else None
                else:
                    path=unquote(u.path)
                    if not path:status='INTERNAL_REFERENCE'
                    else:
                        need(not path.startswith(('/','\\')),'Root-absolute atlas link requires explicit binding: '+url)
                        target=(f.parent/path).resolve();need(under(target,base),'Atlas dependency escapes its supplied bundle: '+url)
                        destination=str(target)
                        if not target.is_file():status='MISSING_REQUIRED_LOCAL_ASSET' if required else 'MISSING_LOCAL_LINKED_ASSET';missing.append(url)
                        else:
                            pp=pin(target);dest='atlas/'+target.relative_to(base).as_posix()
                            self.add(pp,'HTML_ATLAS_PACKAGE','Static atlas dependency '+str(f.relative_to(base))+': '+url,False,
                                     {'Dependency_From':str(f),'URL':url,'Kind':kind},basis='FIRST_OBSERVED_DURING_FREEZE_NOT_HISTORICAL_SUBMISSION',dest=dest)
                            status='LOCAL_ASSET_BOUND_CURRENT_BYTES'
                            if target.suffix.lower() in ['.html','.htm','.css','.js','.mjs']:queue.append(target)
                self.assets.append({'Source':str(f),'URL':url,'Kind':kind,'Required_For_Offline':required,'Status':status,'Resolved_Path':destination})
        need(not missing,'Atlas package incomplete; required assets/external resources: '+json.dumps(sorted(set(missing))))
        r=self.add(p,'HTML_ATLAS_PACKAGE','User supplied previously observed atlas SHA256',False,basis='PREVIOUSLY_OBSERVED_NOT_PROOF_OF_SUBMISSION',
            submission='HISTORICAL_SUPERVISOR_SUBMISSION_IDENTITY_NOT_ESTABLISHED',dest='atlas/'+q.relative_to(base).as_posix());r['Dependencies']='STATIC_DEPENDENCIES_COVERED_NO_SCRIPT_EXECUTION'
        self.atlas_result={'HTML_Exact_Identity':'PASS','Static_Local_Dependency_Coverage':'PASS','Offline_Required_External_Resources':0,
            'Embedded_Scripts_Executed':False,'Dynamic_Resources':'Static literal resource references inspected; no browser rendering or interactive functional certification claimed',
            'Local_Asset_Count':len(visited)-1,'External_Reference_Count':sum(r['Status']=='EXTERNAL_REFERENCE_NOT_REQUIRED_OFFLINE' for r in self.assets)}
        self.statuses['ATLAS_IDENTITY_DEPENDENCIES'].update(Status='PASS',Reason='Exact HTML and statically identified local resource closure preserved; no embedded script executed')
    def catalog(self):
        self.authority();self.predictions();self.documents();self.atlas()
        need(set(r for a in self.cat.values() for r in a['Roles'])==set(ROLES),'Required freeze-role coverage incomplete')
        # Safety: checkpoints are distinct from result artifacts; never preserve predictive objects here.
        for a in self.cat.values():
            need('/checkpoints/' not in a['Pin']['Path'] and Path(a['Pin']['Path']).suffix.lower() not in ['.pkl','.pickle','.joblib','.cbm'],'Checkpoint accidentally selected: '+a['Pin']['Path'])
            a['Resolved_Source']=str(self.resolve(a['Pin']))
        self.catalog_ready=True
        self.statuses['REQUIRED_ROLE_COVERAGE'].update(Status='PASS',Reason='11 roles enumerated; 128 base units and 16 conditional units; artifacts shared across roles deduplicated by recorded path/hash')
        self.statuses['EXECUTION_CODE_CONFIGURATION'].update(Status='PASS',Reason='Exact module, configuration and environment saved before preservation')
        return self.snapshot()
    def snapshot(self):
        return {'Analysis_Label':LABEL,'Freeze_Run_ID':self.run_id,'Artifacts':list(self.cat.values()),'Checks':self.statuses,'Issues':self.issues,
                'Limitations':getattr(self,'limitations',[]),'Prediction_Coverage':getattr(self,'prediction_coverage',{}),
                'Atlas':getattr(self,'atlas_result',{}),'Atlas_Dependencies':self.assets,'Catalog_Complete':self.catalog_ready}
    def restore(self):
        p=self.out/'Catalog_Commit.json';need(p.exists(),'Run catalog cell successfully first');commit=json.loads(p.read_bytes());s=self.obj(commit['Catalog'])
        need(commit['Configuration']==self.config_pin and commit['Code']==self.module_pin,'Catalog code/configuration differs')
        self.cat={(a['Pin']['Path'],a['Pin']['SHA256']):a for a in s['Artifacts']};self.statuses=s['Checks'];self.limitations=s['Limitations'];self.prediction_coverage=s['Prediction_Coverage'];self.atlas_result=s['Atlas'];self.assets=s['Atlas_Dependencies'];self.catalog_ready=s['Catalog_Complete'];need(self.catalog_ready,'Catalog incomplete')
        self.complete=self.obj(self.seed['External_Receipts']['Completion'])
        # Preserve documented source resolution from the exact catalog, without rerunning authority discovery.
        self.issued_aliases=[]
        for a in self.cat.values():
            resolved=a.get('Resolved_Source')
            if resolved and resolved!=a['Pin']['Path']:self.issued_aliases.append({'Original_Path':a['Pin']['Path'],'Recorded_Expected_SHA256':a['Pin']['SHA256'],
                'Resolved_Path':resolved,'Authority_Reference':a['Authorities'],'Reason':'Exact documented relocation retained in verified catalog'})
    def commit_catalog(self):
        self.catalog();p=save(self.out/'catalog'/'Catalog.json',self.snapshot());save(self.out/'Catalog_Commit.json',{'Catalog':p,'Configuration':self.config_pin,'Code':self.module_pin});self.report('CATALOG_READY');return p
    def copy_one(self,a):
        p=a['Pin'];source,observed=self.verify(p);destrel=a.get('Dest') or 'artifacts/'+a['Artifact_ID']+'/'+source.name
        need(safe(destrel),'Unsafe copy member');target=self.out/'payload'/'preservation'/destrel;target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():need(pin(target)['SHA256']==observed['SHA256'] and target.stat().st_size==observed['Bytes'],'Existing preserved copy differs; never overwrite: '+str(target))
        else:
            partial=target.with_name(target.name+'.part');offset=partial.stat().st_size if partial.exists() else 0
            need(offset<=observed['Bytes'],'Oversized interrupted copy: '+str(partial))
            # Verify an interrupted prefix before resuming; never trust an offset alone.
            with source.open('rb') as sf:
                if offset:
                    with partial.open('rb') as pf:
                        left=offset
                        while left:
                            n=min(CHUNK,left);need(pf.read(n)==sf.read(n),'Partial copy prefix differs; preserve it: '+str(partial));left-=n
                with partial.open('ab' if offset else 'xb') as out:
                    for chunk in iter(lambda:sf.read(CHUNK),b''):out.write(chunk)
                    out.flush();os.fsync(out.fileno())
            copied=pin(partial);need(copied['SHA256']==observed['SHA256'] and copied['Bytes']==observed['Bytes'],'Interrupted/completed copy hash mismatch '+str(partial))
            need(not target.exists(),'Concurrent target writer');os.replace(partial,target)
        copy=pin(target);after=pin(source);need(after==observed,'Original changed during preservation: '+str(source))
        row={'Freeze_Run_ID':self.run_id,'Artifact_ID':a['Artifact_ID'],'Required_Role':';'.join(a['Roles']),'Original_Filename':source.name,
             'Original_Path':p['Path'],'Resolved_Original_Path':str(source),'Frozen_Copy_Path':str(target),'Authority_Reference':a['Authorities'],
             'Recorded_Expected_SHA256':p['SHA256'] if not a['Identity_Basis'].startswith('FIRST_OBSERVED') else '',
             'Observed_Original_SHA256':after['SHA256'],'Observed_Copy_SHA256':copy['SHA256'],'Bytes':copy['Bytes'],'Identity_Basis':a['Identity_Basis'],
             'Submission_Identity_Status':a['Submission_Identity_Status'],'Dependency_Status':a['Dependencies'],'Verification_Status':'PASS',
             'Limitation_or_Failure_Reason':'','Verified_UTC':utc(),'Restricted':a['Restricted'],'Scope_Metadata':a['Metadata']}
        save(self.out/'copy_commits'/(a['Artifact_ID']+'.json'),{'Artifact_ID':a['Artifact_ID'],'Original':after,'Copy':copy,'Configuration':self.config_pin,'Execution_Module':self.module_pin,'Manifest_Row':row})
        return row
    def preserve(self,max_artifacts=None):
        self.active_check='BYTE_IDENTICAL_PRESERVATION'
        self.restore();need(max_artifacts is None or type(max_artifacts) is int and max_artifacts>0,'Positive max_artifacts or None required')
        pending=[]
        for a in self.cat.values():
            cp=self.out/'copy_commits'/(a['Artifact_ID']+'.json')
            if cp.exists():
                r=json.loads(cp.read_bytes());need(r['Configuration']==self.config_pin and r['Execution_Module']==self.module_pin,'Copy commit identity differs')
            else:pending.append(a)
        selected=pending if max_artifacts is None else pending[:max_artifacts];fail=[]
        with ThreadPoolExecutor(max_workers=self.cfg.get('Copy_Workers',2)) as pool:
            tasks={pool.submit(self.copy_one,a):a for a in selected}
            for future in as_completed(tasks):
                a=tasks[future]
                try:future.result();print('Preserved',a['Artifact_ID'],Path(a['Pin']['Path']).name,flush=True)
                except Exception as e:fail.append({'Role':a['Roles'],'Path':a['Pin']['Path'],'Reason':str(e)})
        if fail:self.issues+=fail;self.report('PRESERVATION_BLOCKED');raise ValueError(json.dumps(fail))
        left=sum(not (self.out/'copy_commits'/(a['Artifact_ID']+'.json')).exists() for a in self.cat.values())
        self.report('PRESERVATION_READY' if left==0 else 'PRESERVATION_IN_PROGRESS')
        print('Remaining preservation copies:',left,'| no scientific calculation')
        return left==0
    def audit_copies(self):
        self.active_check='ORIGINAL_FILE_PRESERVATION'
        self.restore();self.rows=[]
        for i,a in enumerate(self.cat.values(),1):
            cp=self.out/'copy_commits'/(a['Artifact_ID']+'.json');need(cp.exists(),'Preservation not complete: '+a['Pin']['Path']);c=json.loads(cp.read_bytes())
            need(c['Configuration']==self.config_pin and c['Execution_Module']==self.module_pin,'Copy execution identities differ')
            source,current=self.verify(a['Pin']);copy=pin(c['Copy']['Path'])
            need(current==c['Original'] and copy==c['Copy'] and current['SHA256']==copy['SHA256'] and current['Bytes']==copy['Bytes'],'Original/copy changed since preservation: '+str(source))
            row=c['Manifest_Row'];row['Verified_UTC']=utc();self.rows.append(row)
            if i%25==0:print('Verified preserved originals/copies:',i,'/',len(self.cat),flush=True)
        for cid in ['RECORDED_HASH_AGREEMENT','BYTE_IDENTICAL_PRESERVATION','ORIGINAL_FILE_PRESERVATION']:self.statuses[cid].update(Status='PASS',Reason='Every selected original and preservation copy rehashed; exact bytes and lengths agree')
        self.statuses['EXECUTION_CODE_CONFIGURATION'].update(Status='PASS',Reason='Saved code/configuration pins still match')
        return self.report('PREPACKAGE_VERIFIED')
    def report(self,stage):
        tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:6];folder=self.out/'reports'/tag
        if not self.rows:
            self.rows=[json.loads(p.read_bytes())['Manifest_Row'] for p in sorted((self.out/'copy_commits').glob('*.json'))]
        manifest=table(folder/NAMES['Manifest'],self.rows,fields=['Freeze_Run_ID','Artifact_ID','Required_Role','Original_Filename','Original_Path','Resolved_Original_Path','Frozen_Copy_Path','Authority_Reference','Recorded_Expected_SHA256','Observed_Original_SHA256','Observed_Copy_SHA256','Bytes','Identity_Basis','Submission_Identity_Status','Dependency_Status','Verification_Status','Limitation_or_Failure_Reason','Verified_UTC','Restricted','Scope_Metadata'])
        cross=[{'Required_Role':role,'Artifact_ID':a['Artifact_ID'],'Original_Path':a['Pin']['Path'],
                'Recorded_Expected_SHA256':a['Pin']['SHA256'] if not a['Identity_Basis'].startswith('FIRST_OBSERVED') else '',
                'First_Observed_Identity':a['Pin']['SHA256'] if a['Identity_Basis'].startswith('FIRST_OBSERVED') else '',
                'Identity_Basis':a['Identity_Basis'],
                'Restricted':a['Restricted'],'Multiple_Roles_Same_Artifact':len(a['Roles'])>1,'Metadata':a['Metadata']} for a in self.cat.values() for role in a['Roles']]
        crosspin=table(folder/NAMES['Role_Crosswalk'],cross)
        issuepin=table(folder/NAMES['Issues'],[{'Analysis_Label':LABEL,'Severity':'BLOCKER',**x} for x in self.issues]+[{'Analysis_Label':LABEL,'Severity':'LIMITATION','Reason':str(s)} for s in getattr(self,'limitations',[])])
        verification=table(folder/NAMES['Verification_Report'],list(self.statuses.values()))
        assets=table(folder/'Atlas_Static_Dependency_Crosswalk.csv',self.assets)
        summary=save(folder/'Status.json',{'Analysis_Label':LABEL,'Freeze_Run_ID':self.run_id,'Stage':stage,'Publication_Freeze_Complete':False,
            'Reports':{'Manifest':manifest,'Role_Crosswalk':crosspin,'Verification_Report':verification,'Issues':issuepin,'Atlas_Dependencies':assets},
            'Required_Roles':len(ROLES),'Unique_Artifacts':len(self.cat),'Preserved_Artifacts':len(self.rows),'Checks':self.statuses,
            'Prediction_Coverage':getattr(self,'prediction_coverage',{}),'Atlas':getattr(self,'atlas_result',{}),
            'No_Scientific_Recalculation':True,'No_Step6_Files_Created_Or_Modified':True})
        # Mutable operational pointer only; all scientific/report versions remain immutable.
        q=self.out/('.pointer_'+uuid.uuid4().hex);q.write_bytes(jb(summary));os.replace(q,self.out/'Current_Diagnostic.json')
        return summary
    def packages(self):
        self.active_check='ARCHIVE_READBACK'
        # Packaging reruns verify an existing committed archive set, never overwrite archives.
        existing=self.out/'Packaging_Commit.json'
        if existing.exists():
            pc=json.loads(existing.read_bytes());need(pc['Configuration']==self.config_pin and pc['Code']==self.module_pin,'Packaging identity differs')
            for p in pc['Archives'].values():self.verify_new_archive(p)
            return pc
        planpath=self.out/'Packaging_Plan.json'
        if planpath.exists():
            plan=json.loads(planpath.read_bytes());need(plan['Configuration']==self.config_pin and plan['Code']==self.module_pin,'Packaging plan identity differs')
            self.restore();self.rows=[json.loads(p.read_bytes())['Manifest_Row'] for p in sorted((self.out/'copy_commits').glob('*.json'))]
            pre=plan['Originals_Audit'];reportpins=plan['Reports']
        else:
            pre=self.audit_copies();state=json.loads(Path(pre['Path']).read_bytes());reportpins=state['Reports']
            save(planpath,{'Configuration':self.config_pin,'Code':self.module_pin,'Originals_Audit':pre,'Reports':reportpins})
        members={}
        for row in self.rows:
            path=Path(row['Frozen_Copy_Path']);name=path.relative_to(self.out/'payload'/'preservation').as_posix();members['preserved/'+name]=path
        common={name:Path(p['Path']) for name,p in reportpins.items()}
        common={ 'reports/'+p.name:p for p in common.values()}
        common.update({'execution/publication_freeze.py':Path(__file__),'execution/Freeze_Configuration.json':self.config_path,'execution/'+NAMES['Environment']:Path(self.env['Path']),
            'authority/authority_seed.json':self.seed_path})
        for p in self.out.joinpath('source','historical_records').glob('*'):
            if p.is_file():common['authority/historical_records/'+p.name]=p
        # Aggregate copies explicitly allowed; notebook, normalized predictions and provenance states are excluded.
        review={}
        for row in self.rows:
            a=next(a for a in self.cat.values() if a['Artifact_ID']==row['Artifact_ID']);path=Path(row['Frozen_Copy_Path'])
            if a['Restricted']:continue
            if path.suffix.lower()=='.csv':
                with path.open(encoding='utf-8-sig',newline='') as f:header=next(csv.reader(f),[])
                private={'row_id','employee_id','source_row_id','external_row_id','probability','observed_target','outcome','predicted_class','ids','y','p'}
                need(not private&{x.lower() for x in header},'Private columns cannot enter review ZIP: '+str(path))
            need(path.suffix.lower() not in ['.ipynb','.gz','.pkl','.pickle','.joblib','.cbm','.parquet','.npz'],'Restricted extension in compact review')
            review['preserved/'+path.relative_to(self.out/'payload'/'preservation').as_posix()]=path
        # Same atlas tree is retained intact in both packages; no path flattening.
        archives={};hashes={};verifications={}
        for label,mm in [('Restricted_Preservation',{**members,**common}),('Compact_Review',{**review,**common})]:
            commitpath=self.out/'archive_commits'/(label+'.json')
            if commitpath.exists():
                old=json.loads(commitpath.read_bytes());need(old['Configuration']==self.config_pin and old['Code']==self.module_pin,'Archive commit identity differs')
                verifications[label]=self.verify_new_archive(old['Archive']);archives[label]=old['Archive'];hashes[label]=old['Hash_List'];continue
            need(len(mm)==len(set(mm)) and all(safe(n) for n in mm),'Unsafe/duplicate package member')
            entries=[{'Member_Path':n,**{k:v for k,v in pin(p).items() if k!='Path'}} for n,p in sorted(mm.items())]
            hp=save(self.out/'hashlists'/label/'Payload_SHA256.json',{'Analysis_Label':LABEL,'Freeze_Run_ID':self.run_id,'Package':label,'Members':entries,'Excludes':'This list itself, archives, post-archive verification and external receipts'})
            hashes[label]=hp;mm['Payload_SHA256.json']=Path(hp['Path']);folder=self.out/'archives';folder.mkdir(exist_ok=True)
            zp=folder/(self.run_id+'_'+label+'.zip');partial=zp.with_suffix('.zip.part')
            if partial.exists():
                # Preserve interrupted ZIP, then rebuild only packaging (not preservation/science).
                os.replace(partial,partial.with_name(partial.name+'.interrupted_'+uuid.uuid4().hex))
            need(not zp.exists(),'Uncommitted existing archive must be diagnosed; not overwritten: '+str(zp))
            with zipfile.ZipFile(partial,'x',zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
                for n,p in sorted(mm.items()):z.write(p,n)
            os.replace(partial,zp);pp=pin(zp);verifications[label]=self.verify_new_archive(pp);archives[label]=pp
            print('Archive read-back PASS:',label,'members',len(mm),'bytes',pp['Bytes'],flush=True)
            save(commitpath,{'Configuration':self.config_pin,'Code':self.module_pin,'Archive':pp,'Hash_List':hp})
        pc={'Analysis_Label':LABEL,'Configuration':self.config_pin,'Code':self.module_pin,'Archives':archives,'Hash_Lists':hashes,'Archive_Verifications':verifications,'Prearchive_Reports':reportpins,
            'Restricted_Predictions_Bundled':True,'Compact_Review_Self_Contained_Reproducibility':False,'Originals_Checked_Before_Packaging':pre}
        save(existing,pc);return pc
    def verify_new_archive(self,p):
        need(pin(p['Path'])==p,'Preservation archive identity changed')
        with zipfile.ZipFile(p['Path']) as z:
            names=z.namelist();need(len(names)==len(set(names)) and all(safe(n) for n in names),'Unsafe/duplicate ZIP members')
            need('Payload_SHA256.json' in names,'Archive missing hash list');d=json.loads(z.read('Payload_SHA256.json'));entries=d['Members']
            need(len({r['Member_Path'] for r in entries})==len(entries),'Duplicate hash-list members')
            need(set(names)=={r['Member_Path'] for r in entries}|{'Payload_SHA256.json'},'Archive member coverage mismatch')
            for i,r in enumerate(entries,1):
                h=hashlib.sha256();size=0
                with z.open(r['Member_Path']) as f:
                    for b in iter(lambda:f.read(CHUNK),b''):h.update(b);size+=len(b)
                need(h.hexdigest()==r['SHA256'] and size==r['Bytes'],'Archive member differs: '+r['Member_Path'])
                if i%50==0:print('Archive members verified:',i,'/',len(entries),flush=True)
        return {'Status':'PASS','Safe_Unique_Paths':True,'Member_Coverage':True,'Member_Lengths_And_SHA256':True,'Members':len(entries)+1}
    def issue(self):
        self.active_check='MANIFEST_RECEIPT_CONSISTENCY'
        committed=self.out/'Publication_Freeze_Complete.json'
        if committed.exists():return self.final_status()
        pcpath=self.out/'Packaging_Commit.json';need(pcpath.exists(),'Run packaging cell first');pc=json.loads(pcpath.read_bytes())
        need(pc['Configuration']==self.config_pin and pc['Code']==self.module_pin,'Packaging identity differs')
        # A final current-byte audit is necessary: source changes since packaging must block issuance.
        self.audit_copies()
        self.active_check='ARCHIVE_READBACK'
        for label,p in pc['Archives'].items():self.verify_new_archive(p)
        self.statuses['ARCHIVE_READBACK'].update(Status='PASS',Reason='Both finalized archives read back; exact coverage, safe names, lengths and SHA256 verified')
        self.active_check='MANIFEST_RECEIPT_CONSISTENCY'
        need(len(self.rows)==len(self.cat) and {r for a in self.cat.values() for r in a['Roles']}==set(ROLES),'Manifest role/file consistency differs')
        self.statuses['MANIFEST_RECEIPT_CONSISTENCY'].update(Status='PASS',Reason='All unique catalog artifacts and 11 required roles agree with preserved manifest and verified package identities; receipt read-back precedes delivery commit')
        need(all(v['Status']=='PASS' for v in self.statuses.values()),'A mandatory freeze gate is not PASS')
        final=self.report('ALL_MANDATORY_CHECKS_PASS_AWAITING_EXTERNAL_RECEIPT');fr=json.loads(Path(final['Path']).read_bytes())
        issued=datetime.now(timezone.utc);words=[r for r in self.rows if any(x in r['Required_Role'].split(';') for x in ['SUBMITTED_WORD_1','SUBMITTED_WORD_2'])]
        receipt={'Analysis_Label':LABEL,'Freeze_Run_ID':self.run_id,'Publication_Freeze_Complete':True,'Issued_UTC':issued.isoformat(),
            'Issued_Asia_Beirut':issued.astimezone(ZoneInfo('Asia/Beirut')).isoformat(),'Researcher':'Hawraa Slaiman',
            'Authorization_Basis':'Researcher instruction to execute correction 3.1 only; exact two submitted Word files explicitly identified in this conversation on 1 December 2026',
            'Supervisor_Requirement':'Freeze completed nonlinear supplement before Step6; no numerical result silently recalculated/replaced thereafter. No supervisor approval of individual identities is asserted.',
            'Predecessor':self.seed['External_Receipts'],'Reports':fr['Reports'],'Environment':self.env,'Execution_Module':self.module_pin,'Configuration':self.config_pin,
            'Packaging_Verification':pin(pcpath),'Archives':pc['Archives'],'Hash_Lists':pc['Hash_Lists'],'Mandatory_Checks':list(self.statuses.values()),
            'Required_Role_Count':len(ROLES),'Unique_Artifact_Count':len(self.rows),'Submitted_Word_Documents':words,'Atlas':self.atlas_result,
            'Prediction_Coverage':self.prediction_coverage,'Limitations':self.limitations,'Preservation_Rule':RULE,'Scope':'Correction 3.1 only',
            'Corrections_3_2_Through_3_5_Executed_Or_Certified':False,'Step6_Files_Created_Or_Modified':False,'Scientific_Results_Recalculated_Or_Replaced':False,
            'Scientific_Model_Fitting_Or_Explanation_Execution':False,'Original_Completion_Records_Replaced':False}
        issuance=self.out/'external'/'Freeze_Issuance_Plan.json'
        if issuance.exists():
            old=json.loads(issuance.read_bytes())['Receipt']
            need(old['Configuration']==self.config_pin and old['Execution_Module']==self.module_pin and old['Archives']==pc['Archives'],'Interrupted issuance identity differs')
            for p in old['Reports'].values():need(pin(p['Path'])==p,'Interrupted issuance report changed')
            historical_rows=csvrows(old['Reports']['Manifest']['Path'])
            fields=['Artifact_ID','Observed_Original_SHA256','Observed_Copy_SHA256','Frozen_Copy_Path','Bytes']
            normal=lambda rr:sorted(tuple(str(r[k]) for k in fields) for r in rr)
            need(normal(historical_rows)==normal(self.rows),'Interrupted issuance artifact scope differs')
            receipt=old
        else:save(issuance,{'Receipt':receipt,'Purpose':'Stable issuance timestamp/body for recovery between external receipt writes; no completion without delivery commit'})
        rp=save(self.out/'external'/NAMES['Receipt'],receipt);need(json.loads(Path(rp['Path']).read_bytes())==receipt,'Receipt read-back differs')
        delivery={'Analysis_Label':LABEL,'Publication_Freeze_Complete':True,'Receipt':rp,'Final_Verification_Report':receipt['Reports']['Verification_Report'],
            'Archives':pc['Archives'],'Packaging_Verification':pin(pcpath),'Receipt_Readback':'PASS','No_Circular_Self_Hash':True,'UTC':receipt['Issued_UTC']}
        dp=save(self.out/'external'/'Publication_Freeze_External_Delivery_Receipt.json',delivery)
        save(committed,{'Publication_Freeze_Complete':True,'Receipt':rp,'Delivery':dp,'Configuration':self.config_pin,'Code':self.module_pin})
        return self.final_status()
    def final_status(self):
        cp=self.out/'Publication_Freeze_Complete.json'
        if not cp.exists():
            pointer=self.out/'Current_Diagnostic.json';print('Publication_Freeze_Complete: False; no successful delivery commit')
            if pointer.exists():print('Latest diagnostic report:',pointer.read_text())
            return False
        c=json.loads(cp.read_bytes());need(c['Configuration']==self.config_pin and c['Code']==self.module_pin,'Final execution identity differs')
        need(pin(c['Receipt']['Path'])==c['Receipt'] and pin(c['Delivery']['Path'])==c['Delivery'],'Final receipt/delivery identity differs')
        receipt=json.loads(Path(c['Receipt']['Path']).read_bytes());delivery=json.loads(Path(c['Delivery']['Path']).read_bytes())
        need(delivery['Receipt']==c['Receipt'] and receipt['Archives']==delivery['Archives'],'Receipt/delivery archive consistency differs')
        for p in receipt['Archives'].values():need(pin(p['Path'])==p,'Issued archive changed')
        for p in receipt['Reports'].values():need(pin(p['Path'])==p,'Issued report changed')
        for v in receipt['Mandatory_Checks']:print(v['Check_ID'],v['Status'])
        print(json.dumps({'Publication_Freeze_Complete':True,'Required_Role_Count':receipt['Required_Role_Count'],'Unique_Artifact_Count':receipt['Unique_Artifact_Count'],
            'Submitted_Word_Documents':receipt['Submitted_Word_Documents'],'Atlas':receipt['Atlas'],'Remaining_Blockers':[],
            'Documented_Limitations':receipt['Limitations'],'Reports':receipt['Reports'],'Archives':receipt['Archives'],'Receipt':c['Receipt'],'Delivery':c['Delivery']},indent=2))
        print('Correction 3.1 only. Corrections 3.2–3.5 not executed or certified by this run. No Step 6 files created or modified. No scientific model fitting or explanation execution. No scientific results recalculated or replaced. STOP.')
        return True
    def run(self,mode,max_artifacts=None):
        if mode=='status':return self.final_status()
        lock=self.out/'ACTIVE_FREEZE.lock';need(not lock.exists(),'Another freeze operation may be running. Inspect lock; do not delete without proving its exact process exited: '+str(lock))
        lock.write_text(json.dumps({'PID':os.getpid(),'UTC':utc(),'Mode':mode,'Configuration':self.config_pin,'Code':self.module_pin}))
        try:
            need(mode in ['catalog','preserve','audit','package','issue','status'],'Unknown mode')
            if mode=='catalog':return self.commit_catalog()
            if mode=='preserve':return self.preserve(max_artifacts)
            if mode=='audit':return self.audit_copies()
            if mode=='package':return self.packages()
            if mode=='issue':return self.issue()
            return self.final_status()
        except Exception as e:
            self.issues.append({'Reason':str(e),'Mode':mode,'UTC':utc()})
            cid=getattr(self,'active_check',None)
            if cid:self.statuses[cid].update(Status='BLOCKED' if 'Missing' in str(e) or 'Ambiguous' in str(e) else 'FAIL',Reason=str(e))
            for c in self.statuses.values():
                if c['Status']=='NOT RUN':c.update(Status='BLOCKED',Reason='Required preceding operation incomplete; see exact diagnostic')
            # All failures remain diagnostic; no successful receipt is fabricated.
            self.report('BLOCKED_'+mode.upper());print('Publication_Freeze_Complete: False | BLOCKED:',str(e),flush=True);raise
        finally:lock.unlink(missing_ok=True)
