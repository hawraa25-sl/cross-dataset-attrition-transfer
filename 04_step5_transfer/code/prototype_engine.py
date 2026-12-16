"""P01 full-source IBM->HR Primary prototype only; immutable unit checkpoints."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import os,sys,json,csv,io,gzip,hashlib,base64,uuid,traceback,importlib.util,importlib.metadata as md,warnings,copy
import numpy as np
import pandas as pd
import joblib
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import average_precision_score
from sklearn import get_config
from threadpoolctl import threadpool_limits

def need(ok,why):
    if not ok:raise ValueError(why)
def hb(b):return hashlib.sha256(b).hexdigest()
def sha(p):return hb(Path(p).read_bytes())
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()
def digest(x):return hb(jb(x))
def utc():return datetime.now(timezone.utc).isoformat()
def csvrows(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def cb(rows,fields=None):
    rows=list(rows);fields=fields or list(dict.fromkeys(k for r in rows for k in r));s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows);return s.getvalue().encode('utf-8-sig')
def atomic(p,b):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.parent/(uuid.uuid4().hex+'.tmp')
    with tmp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)

TITLES={
'P6_PREREQUISITES':'Exact governing identities, runtime, source inputs and P01 membership release',
'P6_SEARCH':'Executed complete five-C/four-fold source-only AP search',
'P6_THRESHOLD_CALIBRATION':'Nested source sigmoid threshold probabilities and registered MCC cutoff',
'P6_FINAL_FITS':'Full-source calibrated and matched raw pipelines',
'P6_PREDICTION_LOCK':'Source procedure and all HR predictions locked before outcome join',
'P6_EVALUATION':'Eligible HR Primary metrics from locked predictions only',
'P6_MEMBERSHIP':'Actual fitting layers match registered source membership',
'P6_THRESHOLD_EXCLUSION':'Threshold heldouts excluded from preprocessing/base/calibrator fitting',
'P6_EXTERNAL_ISOLATION':'External outcomes absent from fitting/tuning/threshold interfaces',
'P6_SOURCE_PREPROCESSING':'Actual rank/imputer/scaler/encoder states fit source-only',
'P6_COMPENSATION_AUDITS':'Per-fit source states and final external range/saturation invariance',
'P6_PREDICTION_INTEGRITY':'Unique employee alignment, counts, class orientation and finite probabilities',
'P6_THRESHOLD_TRANSFER':'Source cutoff unchanged externally; independent threshold readback',
'P6_METRIC_RECONSTRUCTION':'Independent metrics reconstructed from saved predictions/threshold',
'P6_WARNINGS_CONVERGENCE':'Complete warning/convergence and intended search coverage records',
'P6_RELOAD':'Checkpoint/reload state and prediction agreement',
'P6_PRESERVATION':'Frozen inputs, memberships, released implementation and earlier work preserved',
'P6_ARTIFACT_INTEGRITY':'Complete code/configuration/unit and artifact hash readback'}

class Prototype:
    def __init__(self,project,spec,code,resume='',retry_failed=(),fixture=False):
        self.project=Path(project);self.spec=spec;self.code=code;self.fixture=fixture;self.retry_failed=set(retry_failed);self.originals={};self.sources={};self.rows={};self.public=[]
        need(hb(code)==spec['Engine_SHA256'],'Delivered prototype engine hash differs')
        need(hb(base64.b64decode(spec['Runtime_Base64']))==spec['Runtime_SHA256'] and hb(base64.b64decode(spec['Metrics_Base64']))==spec['Metrics_SHA256'],'Executable runtime/metric module hash differs before fitting')
        need(hb(base64.b64decode(spec['Request_Base64']))==spec['Request_SHA256'],'Explicit user request identity differs')
        self.spec_hash=digest(spec);gov=self.project/'02_transfer_governance';gov.mkdir(exist_ok=True)
        self.pointer=gov/'Step5_P01_Execution_Pointer_v1.json'
        if resume:root=Path(resume)
        elif self.pointer.is_file():root=Path(json.loads(self.pointer.read_bytes())['Run_Folder'])
        else:root=None
        if root is not None:
            need(root.resolve().is_relative_to((self.project/'14_step5_verification').resolve()),'Resume path must be the exact P01 run folder under14_step5_verification')
            started=json.loads((root/'Run_Started.json').read_bytes());need(started['Spec_SHA256']==self.spec_hash,'Existing P01 execution has incompatible code/configuration/evidence identities. Preserve it; no automatic restart or checkpoint substitution.')
            self.out=root;self.id=started['Run_ID'];self.paths={k:Path(v) for k,v in started['Folders'].items()}
        else:
            self.id='P6_P01_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
            folders={'source':'05_source_model_refitting','results':'06_primary_transfer_results','calibration':'10_calibration_and_thresholds','compensation':'04_compensation_transformations','governance':'02_transfer_governance','verification':'14_step5_verification'}
            self.paths={k:self.project/f/self.id for k,f in folders.items()}
            for p in self.paths.values():p.mkdir(parents=True,exist_ok=False)
            self.out=self.paths['verification'];self.write(self.out/'Run_Started.json',{'Run_ID':self.id,'Spec_SHA256':self.spec_hash,'Folders':self.paths,'Scope':'P01 full-source only','Explicit_User_Authorization_SHA256':spec['Request_SHA256'],'Fixture_Only':fixture})
            self.write(self.pointer,{'Run_ID':self.id,'Run_Folder':str(self.out),'Spec_SHA256':self.spec_hash,'Scope':'P01 only; resume this exact registered execution, never latest filename'})
        self.finished=(self.out/'Final_Receipt.json').is_file()
        if not self.finished:
            for name,b in [('prototype_engine.py',code),('prototype_runtime.py',base64.b64decode(spec['Runtime_Base64'])),('prototype_metrics.py',base64.b64decode(spec['Metrics_Base64']))]:self.immutable(self.out/'code'/name,b,public=True)
            self.immutable(self.out/'code/Prototype_Specification.json',jb(spec),public=True)
            self.immutable(self.out/'code/User_Phase6_Request.txt',base64.b64decode(spec['Request_Base64']),public=True)
            self.indexpath=self.paths['source']/'P01_Unit_Checkpoint_Index.json'
            self.unit_index=json.loads(self.indexpath.read_bytes()) if self.indexpath.is_file() else {}
            for cid in TITLES:
                p=self.out/'checks'/(cid+'.json')
                if p.is_file():self.rows[cid]=json.loads(p.read_bytes())
            self.flush()
        print('P01 run:',self.out,'; completed reuse' if self.finished else '; matching completed units will be reused',flush=True)

    def path(self,p):return Path(self.spec.get('Fixture_Path_Map',{}).get(str(p),p)) if self.fixture else Path(p)
    def ref(self,p):return {'Path':str(p),'SHA256':sha(p)}
    def write(self,p,obj):atomic(p,jb(obj));return Path(p)
    def immutable(self,p,b,public=False):
        p=Path(p)
        if p.is_file():need(p.read_bytes()==b,'Existing immutable run evidence changed: '+str(p))
        else:atomic(p,b)
        if public and str(p) not in self.public:self.public.append(str(p))
        return p
    def save(self,rel,obj,folder='verification',public=True):return self.immutable(self.paths[folder]/rel,jb(obj),public)
    def table(self,rel,rows,folder='verification',public=True,fields=None):return self.immutable(self.paths[folder]/rel,cb(rows,fields),public)
    def bound(self,path,expected,role):
        p=self.path(path);need(p.is_file(),'Missing required '+role+': '+str(p)+'; expected SHA256='+expected+'; no fallback or regeneration')
        observed=sha(p);need(observed==expected,'Identity conflict '+role+': '+str(p)+'; expected='+expected+' observed='+observed)
        self.originals[str(p)]=observed;self.sources[role]={'Path':str(p),'Recorded_Path':str(path),'Recorded_SHA256':expected,'Observed_SHA256':observed};return p.read_bytes()
    def control(self,role):
        pin=self.spec['Controls'][role];return self.bound(pin['Path'],pin['SHA256'],role)
    def flush(self):
        rows=[]
        for cid,title in TITLES.items():
            r=self.rows.get(cid,{});rows.append({'Check_ID':cid,'Domain':'PHASE6_P01','Check':title,'Expected':'Observed executed evidence supports every assertion','Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),default=str),'Status':r.get('Status','NOT_RUN'),
                'Evidence_File':r.get('Evidence',{}).get('Path',''),'Comments':r.get('Observed',{}).get('Failure_Reason',''),'Fit_ID':'P01','Procedure_ID':'P01','Check_Scope':'P01_FULL_SOURCE_ONLY','Evidence_SHA256':r.get('Evidence',{}).get('SHA256',''),'Checked_At_UTC':r.get('At','')})
        for key in ['PHASE7_REMAINING_EXPERIMENTS','NESTED_60_REFITS','FAIRNESS_SENSITIVITIES','RPT_P01_RPT_P03','REAL_BOOTSTRAP_AND_FINAL']:
            rows.append({'Check_ID':key,'Domain':'LATER_SEPARATE','Check':key,'Expected':'Separate later authorized execution','Observed':'Not executed by Phase6','Status':'NOT_RUN','Evidence_File':'','Comments':'Excluded from P01 completion decision','Fit_ID':'','Procedure_ID':'','Check_Scope':'LATER','Evidence_SHA256':'','Checked_At_UTC':''})
        atomic(self.out/'Step5_Verification_Report.csv',cb(rows))
    def step(self,cid,fn,depends=()):
        if self.finished:print(cid,'ALREADY_COMPLETED; no rerun',flush=True);return
        need(cid in TITLES,'Unknown P01 check');blocked=[c for c in depends if self.rows.get(c,{}).get('Status')!='PASS'];status='BLOCKED' if blocked else 'FAIL'
        try:need(not blocked,'Prerequisite check not PASS: '+','.join(blocked));observed=fn() or {};status='PASS'
        except Exception as exc:observed={'Failure_Reason':str(exc),'Traceback':traceback.format_exc()}
        result={'Check_ID':cid,'Status':status,'Observed':observed,'At':utc()};p=self.out/'checks'/(cid+'.json');atomic(p,jb(result));result['Evidence']=self.ref(p);self.rows[cid]=result
        self.public.append(str(p));self.flush();print(cid,status,observed.get('Failure_Reason',''),flush=True)
    def module(self,p,key,alias=None):
        s=importlib.util.spec_from_file_location(key,p);m=importlib.util.module_from_spec(s);sys.modules[key]=m
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:s.loader.exec_module(m)
        finally:sys.dont_write_bytecode=old
        if alias:sys.modules[alias]=m
        return m

    def preflight(self):
        need(self.fixture or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Use actual Colab with Drive mounted')
        plan=self.control('FROZEN_PLAN');need(hb(plan)==self.spec['Plan_SHA256'],'Wrong v5')
        receipt=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'))
        need(receipt['Selected_Plan_SHA256']==hb(plan) and commit['Status']=='VERIFIED_RESEARCHER_FREEZE','Freeze receipt/commit conflict')
        need(commit['Receipt']['SHA256']==self.spec['Controls']['FREEZE_RECEIPT']['SHA256'],'Freeze commit/receipt hash link differs')
        self.config=json.loads(self.control('D0_MODEL_CONFIG'));d0spec=json.loads(self.control('D0_SPEC'))
        self.prior_progress=self.control('P5_PROGRESS');progress=csvrows(self.prior_progress);need(len(progress)==13 and all(progress[i]['Status'].startswith('COMPLETE') for i in range(5)),'Phases1–5 not complete')
        p5=json.loads(self.control('P5_SUMMARY'));p5bind=json.loads(self.control('P5_BINDING'));p5report=csvrows(self.control('P5_REPORT'))
        need(p5['Phase5_Status']=='COMPLETE_PRETRAINING_VERIFICATION' and len(p5report)==10 and all(r['Status']=='PASS' for r in p5report),'Phase5 evidence not complete')
        need(p5['Implementation_Binding']['SHA256']==self.spec['Controls']['P5_BINDING']['SHA256'] and p5bind['Status']=='VERIFIED_PHASE5_IMPLEMENTATION','Phase5 binding mismatch')
        for phase,statuskey,statusvalue,count in [('P2','Phase2_Status','COMPLETE_INPUT_VERIFICATION',11),('P3','Phase3_Status','COMPLETE_FEATURE_ALIGNMENT',10),('P4','Phase4_Status','COMPLETE_IMPLEMENTATION_VERIFICATION',14)]:
            summary=json.loads(self.control(phase+'_SUMMARY'));report=csvrows(self.control(phase+'_REPORT'))
            need(summary[statuskey]==statusvalue and len(report)==count and all(r['Status']=='PASS' for r in report),'Completion evidence inconsistent: '+phase)
        for role,pin in json.loads(self.control('P5_CONSUMED')).items():self.bound(pin['Recorded_Path'],pin['Observed_SHA256'],'P5_FRESH_'+role)
        self.bound(p5bind['Uncertainty_Code']['Path'],p5bind['Uncertainty_Code']['SHA256'],'P5_UNCERTAINTY_CODE_UNCHANGED')
        p4=json.loads(self.control('P4_BINDING'));need(p5bind['P4_Released_Binding']==self.spec['Controls']['P4_BINDING'] and p4['Status']=='RELEASED_PHASE4_REPAIR','Released Phase4 binding conflict')
        self.inputs={r['Input_Role']:r for r in csvrows(self.control('INPUT_MANIFEST'))}
        feature=csvrows(self.control('FEATURE_REGISTER'));self.columns=[r['Canonical input'] for r in feature[:4]]
        expected=['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly'];need(self.columns==expected,'Frozen Strict feature contract conflicts with request')
        roles=csvrows(self.control('EXPERIMENT_REGISTER'));p01=[r for r in roles if r['Fit_ID']=='P01'];need(len(p01)==1,'Ambiguous P01 role');self.role=p01[0]
        need(self.role['Cohort']=='IBM' and self.role['Feature_Configuration']=='Strict' and self.role['Representation']=='source_rank' and self.role['Scope']=='FULL_SOURCE' and self.role['C_Rule']=='SOURCE_ONLY_SEARCH','Registered P01 conflicts with request')
        need(json.loads(self.role['Columns'])==self.columns,'P01 columns conflict')
        seeds=csvrows(self.control('SEED_REGISTER'));seedmap={r['Component']:int(r['Seed']) for r in seeds if r['Fit_ID']=='P01'}
        need(seedmap=={'INNER':51100,'LR_INITIALIZATION':53100,'THRESHOLD':54100,'FINAL_CALIBRATION':57100,**{f'THRESHOLD_CALIBRATION_{k}':57000+k for k in range(4)}},'Requested/frozen P01 seed conflict')
        self.lr_seed=seedmap['LR_INITIALIZATION'];self.grid=self.config['C_Grids']['IBM'];self.lrsettings=self.config['LR']
        need(self.grid==[.001,.01,.1,1,10] and self.grid==d0spec['IBM_C_Grid'],'Requested/frozen IBM C grid conflict')
        need(self.lrsettings=={'penalty':'l2','solver':'lbfgs','max_iter':5000,'class_weight':None,'tol':1e-4,'fit_intercept':True},'Requested/frozen LR settings conflict')
        need(self.config['Calibration']=={'method':'sigmoid','ensemble':False,'folds':3} and self.config['Threshold']=={'comparison':'>=','criterion':'MCC','folds':4,'ties':'higher cutoff'},'Requested/frozen calibration or threshold conflict')
        need(self.config['n_jobs']==1 and self.config['threadpool_limit']==1,'Registered compute policy conflict')
        for role,rr in [('INPUT_MANIFEST','GOV_REGISTER_2'),('FEATURE_REGISTER','GOV_REGISTER_3'),('EXPERIMENT_REGISTER','GOV_REGISTER_1'),('SEED_REGISTER','GOV_REGISTER_6'),('TARGET_REGISTER','GOV_REGISTER_5'),('COMPENSATION_REGISTER','GOV_REGISTER_4'),('CHANGE_REGISTER','GOV_REGISTER_7')]:
            pin=self.spec['Controls'][role];need(any(a['Role']==rr and a['Frozen_Snapshot']['Exact_Path']==pin['Path'] and a['Frozen_Snapshot']['SHA256']==pin['SHA256'] for a in receipt['Frozen_Specification_Artifacts']),'Unbound frozen register '+role);self.control(role)
        targetrows=csvrows(self.control('TARGET_REGISTER'));self.targets={r['Cohort']:r for r in targetrows}
        pinned=json.loads(self.control('D0_ENVIRONMENT'));observed={'Python':sys.version,'Platform':__import__('platform').platform(),'Packages':{p:md.version(p) for p in pinned['Pinned_Packages']},'Sklearn_Config':get_config()}
        drift={}
        if observed['Packages']!=pinned['Pinned_Packages']:drift['Packages']={'Expected':pinned['Pinned_Packages'],'Observed':observed['Packages']}
        if sys.version.split()[0]!=pinned['Python'].split()[0]:drift['Python']={'Expected':pinned['Python'],'Observed':sys.version}
        if observed['Platform']!=pinned['Platform']:drift['Platform']={'Expected':pinned['Platform'],'Observed':observed['Platform']}
        if observed['Sklearn_Config']!=pinned['Sklearn_Config']:drift['Sklearn_Config']={'Expected':pinned['Sklearn_Config'],'Observed':observed['Sklearn_Config']}
        self.envpath=self.save('Actual_Prototype_Environment.json',{**observed,'Drift':drift,'Local_Fixture_Exemption':self.fixture,'n_jobs':1,'threadpool_limit':1})
        need(self.fixture or not drift,'Runtime mismatch; see '+str(self.envpath)+'. No packages were changed and fitting is blocked.')
        # Bind all active input bytes first, but do not parse external outcome fields.
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED','FEATURE_DICTIONARY','Marital_Status_Mapping_Table_v1.csv']:
            pin=self.inputs[role];self.bound(pin['Path'],pin['Recorded_SHA256'],role)
        srcpath=self.path(self.inputs['IBM_STRICT']['Path']);hrpath=self.path(self.inputs['HR_EXPANDED']['Path']);self.hrpath=hrpath
        src=pd.read_csv(srcpath,dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID','Attrition']+self.columns)
        hr=pd.read_csv(hrpath,dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID']+self.columns)
        need(src.Row_ID.is_unique and hr.Row_ID.is_unique and src.Row_ID.ne('').all() and hr.Row_ID.ne('').all(),'Duplicate/blank employee IDs')
        self.source_ids=src.Row_ID.tolist();self.external_ids=hr.Row_ID.tolist();need(not set(self.source_ids)&set(self.external_ids),'Source/external employee overlap')
        self.y=pd.Series(pd.to_numeric(src.Attrition,errors='raise').to_numpy(int),index=self.source_ids,name='IBM_Source_Target')
        need(len(src)==int(self.targets['IBM']['Eligible_N']) and int(self.y.sum())==int(self.targets['IBM']['Positive_N']) and set(self.y)=={0,1},'IBM cohort/target count conflict')
        need(digest(sorted(self.source_ids))==self.targets['IBM']['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(self.y.loc[i])) for i in self.source_ids))==self.targets['IBM']['Target_ID_Label_SHA256'],'Registered IBM eligible employee/target identities differ')
        need(len(hr)==311,'Registered complete HR master count conflict')
        mapping=csvrows(self.bound(self.inputs['Marital_Status_Mapping_Table_v1.csv']['Path'],self.inputs['Marital_Status_Mapping_Table_v1.csv']['Recorded_SHA256'],'MARITAL_RULE'))
        def build(frame,domain):
            x=frame.set_index('Row_ID').loc[:,self.columns].copy();m={r['Source category']:r['Mapping B'] for r in mapping if r['Source dataset']==domain}
            need(not(set(x.Marital_Status)-set(m)-{''}),'Unapproved original marital category; no fallback')
            x['Marital_Status']=x.Marital_Status.map(lambda v:m[v] if v else '')
            for c in ['Age','Compensation_Raw_Monthly']:x[c]=pd.to_numeric(x[c].replace('',np.nan),errors='raise').astype(float)
            need(np.isfinite(x.Compensation_Raw_Monthly).all(),'Invalid compensation; no imputation')
            need(not set(x.Sex_Gender)-{'F','M',''},'Unknown sex/gender encoding')
            return x
        self.X=build(src,'IBM');self.E=build(hr,'HR');need(list(self.X)==list(self.E)==self.columns,'Source/external feature order differs')
        self.membership_pin=p5bind['Memberships'];raw=self.bound(self.membership_pin['Path'],self.membership_pin['SHA256'],'REGISTERED_MEMBERSHIPS')
        records=[json.loads(line) for line in gzip.decompress(raw).decode().splitlines()];index=csvrows(self.bound(self.config['Membership_Index']['Path'],self.config['Membership_Index']['SHA256'],'REGISTERED_MEMBERSHIP_INDEX'))
        row=[r for r in index if r['Fit_ID']=='P01'];need(len(row)==1 and row[0]['Membership_Group']==self.role['Membership_Group'],'P01 membership index conflict');group=row[0]['Membership_Group']
        self.members=[r for r in records if r['Membership_Group']==group];need(len(self.members)==23,'P01 requires exactly23 registered split records')
        self.layers={layer:sorted([r for r in self.members if r['Layer']==layer],key=lambda r:r['Fold_Zero_Based']) for layer in set(r['Layer'] for r in self.members)}
        for layer,rows in self.layers.items():
            n=4 if layer in ['INNER','THRESHOLD'] else 3;need(len(rows)==n and [r['Fold_Zero_Based'] for r in rows]==list(range(n)),'P01 split coverage conflict '+layer)
            expectedseed=seedmap[layer];seen=[]
            for r in rows:
                tr,va,pa=map(set,[r['Train_IDs'],r['Validation_IDs'],r['Parent_IDs']]);need(r['Cohort']=='IBM' and r['Seed']==expectedseed and not tr&va and tr|va==pa and pa<=set(self.source_ids) and not r['Source_Held_Out_IDs'],'P01 source membership/nesting/seed conflict')
                need(r['Train_Order_SHA256']==digest(r['Train_IDs']) and r['Validation_Order_SHA256']==digest(r['Validation_IDs']) and r['Parent_Order_SHA256']==digest(r['Parent_IDs']),'Membership content hash conflict')
                need(set(self.y.loc[r['Train_IDs']])==set(self.y.loc[r['Validation_IDs']])=={0,1},'Required fold lacks a class')
                seen+=r['Validation_IDs']
            need(len(seen)==len(set(seen))==len(rows[0]['Parent_IDs']),'Validation coverage not once')
            if layer.startswith('THRESHOLD_CALIBRATION_'):
                k=int(layer.rsplit('_',1)[1]);need(rows[0]['Parent_IDs']==self.layers['THRESHOLD'][k]['Train_IDs'],'Threshold calibration nested parent differs')
            else:need(rows[0]['Parent_IDs']==self.source_ids,'Full-source root ordering differs')
        scopes={digest(r['Train_IDs']):r['Train_IDs'] for r in self.members};scopes[digest(self.source_ids)]=self.source_ids
        for ids in scopes.values():
            subset=self.X.loc[ids]
            need(len(subset)>=2 and subset.Compensation_Raw_Monthly.nunique()>=2,'Invalid/degenerate source compensation in registered fit layer')
            for c in self.columns:
                missing=subset[c].isna()|subset[c].eq('');need(not missing.all(),'Entirely missing required predictor '+c+'; source layer '+digest(ids))
                if c in ['Age','Compensation_Raw_Monthly']:need(not np.isinf(subset[c].to_numpy(float)).any(),'Nonfinite numeric predictor '+c)
                else:need(not subset[c].eq('__MISSING__').any(),'Missing token collision '+c)
        implbytes=self.bound(p4['Implementation']['Path'],p4['Implementation']['SHA256'],'RELEASED_FEATURE_IMPLEMENTATION')
        ipath=self.immutable(self.out/'code/Released_Phase4_Features.py',implbytes,True);impl=self.module(ipath,p4['Import_Module_Key'],'step5_p01_verified_features')
        rankbytes=self.bound(p4['Source_Rank_Code']['Path'],p4['Source_Rank_Code']['SHA256'],'REGISTERED_RANK_CODE');rankpath=self.immutable(self.out/'code/Registered_Source_Rank.py',rankbytes,True)
        impl.configure_verified_source_rank(rankpath,p4['Source_Rank_Code']['SHA256'])
        self.rt=self.module(self.out/'code/prototype_runtime.py','step5_p01_runtime_'+self.spec['Runtime_SHA256'][:16]);self.met=self.module(self.out/'code/prototype_metrics.py','step5_p01_metrics_'+self.spec['Metrics_SHA256'][:16])
        self.execconfig={'Fit_ID':'P01','Direction':'IBM -> HR','Evaluation':'HR_Primary','Features':self.columns,'Compensation':'source_rank','C_Grid':self.grid,'LR':self.lrsettings,'LR_Seed':self.lr_seed,
            'Calibration':self.config['Calibration'],'Threshold':self.config['Threshold'],'Memberships':self.membership_pin,'P4_Binding':self.spec['Controls']['P4_BINDING'],
            'P5_Binding':self.spec['Controls']['P5_BINDING'],'User_Authorization_SHA256':self.spec['Request_SHA256'],'Scope':'One full-source P01 only;26 fitting units;41 base LR fits; no outer refits or technical repeats',
            'External_Outcome_Access':'HR features only before source/procedure and prediction lock; outcomes parsed only in evaluation stage'}
        self.configpath=self.save('P01_Execution_Configuration.json',self.execconfig,folder='governance');self.bindingspath=self.save('P01_Input_And_Code_Identities.json',self.sources)
        self.identity=digest({'Specification':self.spec_hash,'Execution_Config':self.execconfig,'Runtime':observed,'Sources':self.sources,'Fixture_Only':self.fixture})
        self.immutable(self.out/'Execution_Identity.json',jb({'Identity_SHA256':self.identity,'Configuration':self.ref(self.configpath),'Inputs_Code':self.ref(self.bindingspath),'Environment':self.ref(self.envpath)}),True)
        return {'Execution_Identity_SHA256':self.identity,'P01_Private_Split_Records_Verified':23,'Source_N':len(self.X),'External_Master_N':len(self.E),'External_Labels_Parsed':False,'Every_Module_And_Configuration_Saved_Before_Fit':True}

    def cv(self,layer,parent):
        rows=self.layers[layer];need(rows[0]['Parent_IDs']==list(parent),'Calibration parent order mismatch '+layer)
        positions={i:k for k,i in enumerate(parent)}
        return [(np.array([positions[i] for i in r['Train_IDs']],int),np.array([positions[i] for i in r['Validation_IDs']],int)) for r in rows]

    def _read_commit(self,attempt,unit,context):
        commitpath=Path(attempt)/'Commit.json';need(commitpath.is_file(),'Incomplete checkpoint missing Commit.json: '+str(attempt))
        commit=json.loads(commitpath.read_bytes());need(commit['Unit']==unit and commit['Context_SHA256']==context,'Incompatible checkpoint identity: '+unit)
        for pin in commit['Files']:need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Incomplete/changed checkpoint file: '+pin['Path'])
        meta=json.loads((Path(attempt)/'Unit_Metadata.json').read_bytes());need(meta['Context_SHA256']==context,'Unit metadata identity conflict')
        model=joblib.load(Path(attempt)/'Fitted_Unit.joblib')
        need(list(model.classes_)==[0,1],'Reloaded model positive-class orientation differs')
        prep=self.rt.fitted_preprocessor(model);need(self.rt.digest(prep.state())==meta['Final_Preprocessor_State_SHA256'],'Reloaded fitted-state checksum differs')
        return model,meta

    def unit(self,unit,C,parent,eval_ids=(),cal_layer=None,search=False):
        need(self.rows.get('P6_PREREQUISITES',{}).get('Status')=='PASS','Pretraining prerequisites not PASS')
        permitted={f'SEARCH_C{ci:02d}_F{k}' for ci in range(5) for k in range(4)}|{'THRESHOLD_F'+str(k) for k in range(4)}|{'FINAL_CALIBRATED','FINAL_RAW'}
        need(unit in permitted,'Only the26 registered full-source P01 fitting units may execute')
        parent=list(parent);eval_ids=list(eval_ids);need(set(parent)<=set(self.source_ids),'Fitting unit contains non-source employees')
        allowed=[r['Train_IDs'] for r in self.layers[cal_layer]]+[parent] if cal_layer else [parent]
        context=digest({'Execution':self.identity,'Unit':unit,'C':float(C),'Parent':parent,'Evaluation':eval_ids,'Calibration_Layer':cal_layer,'Allowed_Training_IDs':allowed})
        previous=self.unit_index.get(unit)
        if previous:
            attempt=Path(previous['Attempt'])
            need(previous['Context_SHA256']==context,'Checkpoint incompatible with current code/configuration/data/membership: '+unit+'; preserve and stop')
            if previous['Status']=='COMMITTED' or (previous['Status']=='RUNNING' and (attempt/'Commit.json').is_file()):
                if previous['Status']=='COMMITTED':need(sha(attempt/'Commit.json')==previous['Commit_SHA256'],'Checkpoint commit hash differs: '+unit)
                model,meta=self._read_commit(attempt,unit,context)
                if previous['Status']!='COMMITTED':previous.update(Status='COMMITTED',Commit_SHA256=sha(attempt/'Commit.json'));atomic(self.indexpath,jb(self.unit_index))
                print(unit,'REUSED_VALIDATED_CHECKPOINT',flush=True);return model,meta
            need(unit in self.retry_failed,'Incomplete/failed checkpoint '+unit+' at '+str(attempt)+'. Preserved; no automatic overwrite/restart. Inspect failure then explicitly list this unit in P6_RETRY_FAILED_UNITS to create a new attempt under unchanged identities.')
        attempt=self.paths['source']/'checkpoints'/unit/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);attempt.mkdir(parents=True,exist_ok=False)
        entry={'Unit':unit,'Attempt':str(attempt),'Context_SHA256':context,'Status':'RUNNING','Previous_Attempt':previous};self.unit_index[unit]=entry;atomic(self.indexpath,jb(self.unit_index))
        forbidden=set(self.external_ids)|set(eval_ids);self.rt.begin_unit(unit,allowed,forbidden,self.columns)
        model=self.rt.calibrated(self.columns,C,self.lr_seed,self.lrsettings,self.cv(cal_layer,parent)) if cal_layer else self.rt.pipeline(self.columns,C,self.lr_seed,self.lrsettings)
        captured=[]
        try:
            with warnings.catch_warnings(record=True) as caught,threadpool_limits(limits=1):
                warnings.simplefilter('always');model.fit(self.X.loc[parent],self.y.loc[parent]);captured=caught
            trace=copy.deepcopy(self.rt.TRACE);expected=Counter(self.rt.digest(ids) for ids in allowed);actual=Counter(r['Train_Order_SHA256'] for r in trace)
            need(actual==expected,'Actual base preprocessing fit containment/count differs for '+unit)
            for r in trace:need(not set(r['Train_IDs'])&forbidden,'Forbidden evaluation/external employee used by fitted unit')
            warnrows=[{'Category':w.category.__name__,'Message':str(w.message),'Filename':str(w.filename),'Line':int(w.lineno),'Convergence':issubclass(w.category,ConvergenceWarning)} for w in captured]
            eligible=not any(w['Convergence'] for w in warnrows)
            prep=self.rt.fitted_preprocessor(model);state=prep.state();pred=None;score=None
            lrstate=self.rt.base_lr_state(model);need(lrstate['Parameters']=={'C':float(C),'random_state':self.lr_seed,**self.lrsettings},'Actual fitted LR settings differ from frozen execution configuration')
            if eval_ids:
                pred=self.rt.positive_probability(model,self.X.loc[eval_ids]);score=float(average_precision_score(self.y.loc[eval_ids],pred))
                atomic(attempt/'Validation_Predictions.csv',cb([{'Row_ID':i,'IBM_Target':int(self.y.loc[i]),'Probability':float(p),'Role':'INNER_UNCALIBRATED_SELECTION' if search else 'SOURCE_THRESHOLD_OPTIMIZATION_ONLY'} for i,p in zip(eval_ids,pred)]))
            atomic(attempt/'Actual_Fit_Trace.json',jb(trace))
            meta={'Unit':unit,'Context_SHA256':context,'Execution_Identity_SHA256':self.identity,'C':float(C),'Parent_IDs':parent,'Evaluation_IDs':eval_ids,
                'Calibration_Layer':cal_layer,'Calibration_Splits':self.layers[cal_layer] if cal_layer else None,'Allowed_Training_IDs':allowed,'Actual_Base_Fits':len(trace),
                'Final_Preprocessor_State_SHA256':self.rt.digest(state),'Final_Preprocessor_State':state,'Sigmoid_Calibration_State':self.rt.calibration_state(model),
                'Actual_Final_Base_LR_State':lrstate,
                'Warnings':warnrows,'Eligible_Converged':eligible,'Uncalibrated_Inner_AP':score if search else None,'Positive_Class':1,'External_Labels_Available_To_Fit':False,
                'Started_Or_Resumed_UTC':utc(),'Search_Fold':search}
            atomic(attempt/'Unit_Metadata.json',jb(meta));tmp=attempt/'Fitted_Unit.joblib.tmp';joblib.dump(model,tmp,compress=3);os.replace(tmp,attempt/'Fitted_Unit.joblib')
            loaded=joblib.load(attempt/'Fitted_Unit.joblib');need(self.rt.digest(self.rt.fitted_preprocessor(loaded).state())==meta['Final_Preprocessor_State_SHA256'],'Checkpoint state changed on reload')
            sample=eval_ids if eval_ids else parent[:min(20,len(parent))]
            np.testing.assert_allclose(self.rt.positive_probability(loaded,self.X.loc[sample]),self.rt.positive_probability(model,self.X.loc[sample]),rtol=0,atol=1e-12)
            files=[self.ref(p) for p in attempt.iterdir() if p.is_file()];commit={'Unit':unit,'Context_SHA256':context,'Files':files,'Status':'COMMITTED_VALIDATED','Reload_Probability_Atol':1e-12}
            atomic(attempt/'Commit.json',jb(commit));entry.update(Status='COMMITTED',Commit_SHA256=sha(attempt/'Commit.json'));atomic(self.indexpath,jb(self.unit_index))
            print(unit,'COMMITTED',('CONVERGED' if eligible else 'CONVERGENCE_WARNING_REJECTED'),flush=True)
            return model,meta
        except BaseException as exc:
            warnrows=[{'Category':w.category.__name__,'Message':str(w.message)} for w in (captured or locals().get('caught',[]))]
            atomic(attempt/'Failure.json',jb({'Unit':unit,'Context_SHA256':context,'Reason':str(exc),'Traceback':traceback.format_exc(),'Warnings':warnrows,'Actual_Partial_Fit_Trace':self.rt.TRACE}))
            entry.update(Status='FAILED',Failure_SHA256=sha(attempt/'Failure.json'));atomic(self.indexpath,jb(self.unit_index));raise

    def search(self):
        summary=[];candidates=[]
        for ci,C in enumerate(self.grid):
            scores=[];eligible=True
            for k,r in enumerate(self.layers['INNER']):
                unit=f'SEARCH_C{ci:02d}_F{k}';model,meta=self.unit(unit,C,r['Train_IDs'],r['Validation_IDs'],search=True)
                need(meta['Uncalibrated_Inner_AP'] is not None,'Missing intended candidate fold score')
                scores.append(meta['Uncalibrated_Inner_AP']);eligible=eligible and meta['Eligible_Converged']
                summary.append({'Candidate_ID':ci,'C':C,'Fold':k,'AP':scores[-1],'Converged':meta['Eligible_Converged'],'Warning_Count':len(meta['Warnings']),
                    'Rejection_Reason':'' if meta['Eligible_Converged'] else 'ConvergenceWarning makes complete candidate ineligible','Checkpoint':self.unit_index[unit]['Attempt'],'Metadata_SHA256':sha(Path(self.unit_index[unit]['Attempt'])/'Unit_Metadata.json')})
            need(len(scores)==4 and np.isfinite(scores).all(),'Incomplete/invalid intended four-fold search')
            candidates.append({'Candidate_ID':ci,'C':C,'Mean_Inner_Uncalibrated_AP':float(np.mean(scores)),'Eligible':eligible,'Fold_APs':scores,'Rejection_Reason':'' if eligible else 'At least one fold emitted ConvergenceWarning'})
        available=[r for r in candidates if r['Eligible']];need(available,'No eligible C candidate. Stop for a dated optimization amendment; no solver/grid/iteration change.')
        best=max(r['Mean_Inner_Uncalibrated_AP'] for r in available);selected=min((r for r in available if abs(r['Mean_Inner_Uncalibrated_AP']-best)<=1e-12),key=lambda r:(r['C'],r['Candidate_ID']))
        self.C=selected['C'];self.table('P01_Inner_Search_Fold_Results.csv',summary,'source');self.save('P01_Inner_Search_Candidate_Results.json',candidates,'source')
        self.selectionpath=self.save('P01_Selected_C.json',{'Selected_C':self.C,'Candidate':selected,'Rule':'Mean four-fold uncalibrated source AP; within1e-12 smaller C then earlier candidate ID','External_Performance_Used':False},'source')
        return {'Selected_C':self.C,'Candidate_Folds_Completed':20,'Candidates':5,'Selection':self.ref(self.selectionpath),'Rejected_Candidates':[r['C'] for r in candidates if not r['Eligible']]}

    def threshold(self):
        need(hasattr(self,'C'),'Run/reuse source search first');preds=[]
        for k,r in enumerate(self.layers['THRESHOLD']):
            model,meta=self.unit('THRESHOLD_F'+str(k),self.C,r['Train_IDs'],r['Validation_IDs'],'THRESHOLD_CALIBRATION_'+str(k))
            need(meta['Eligible_Converged'],'Threshold calibration/base fit emitted ConvergenceWarning; stop')
            saved=pd.read_csv(Path(self.unit_index['THRESHOLD_F'+str(k)]['Attempt'])/'Validation_Predictions.csv',dtype={'Row_ID':str},float_precision='round_trip').set_index('Row_ID')
            need(saved.index.tolist()==r['Validation_IDs'],'Threshold checkpoint prediction employee ordering differs')
            p=saved.Probability.to_numpy(float);preds.extend({'Row_ID':i,'IBM_Target':int(self.y.loc[i]),'Calibrated_Probability':float(v),'Threshold_Fold':k,'Role':'THRESHOLD_OPTIMIZATION_ONLY_NOT_UNBIASED_INTERNAL_VALIDATION'} for i,v in zip(r['Validation_IDs'],p))
        frame=pd.DataFrame(preds).set_index('Row_ID');need(frame.index.is_unique and set(frame.index)==set(self.source_ids),'Source threshold OOF coverage not once')
        frame=frame.loc[self.source_ids];self.thresholdvalue,curve=self.met.choose_threshold(frame.IBM_Target.to_numpy(int),frame.Calibrated_Probability.to_numpy(float))
        self.oofpath=self.table('P01_Source_Threshold_Optimization_Predictions.csv',frame.reset_index().to_dict('records'),'calibration',False)
        self.table('P01_MCC_Threshold_Candidates.csv',curve,'calibration',False)
        self.thresholdpath=self.save('P01_Source_Selected_Threshold.json',{'Selected_Threshold':self.thresholdvalue,'Comparison':'>=','Criterion':'source OOF MCC','Tie_Tolerance':1e-12,'Tie_Rule':'highest cutoff','All_Negative_Sentinel':float(np.nextafter(1.,np.inf)),
            'OOF_Predictions':self.ref(self.oofpath),'C_Selected_On_Full_Applicable_Source':True,'Interpretation':'Optimization predictions, not an unbiased performance estimate','External_Labels_Used':False},'calibration')
        return {'Selected_Source_Threshold':self.thresholdvalue,'Source_Optimization_N':len(frame),'Threshold_Calibration_Units':4,'Threshold_Record':self.ref(self.thresholdpath)}

    def final_fits(self):
        self.cal,self.calmeta=self.unit('FINAL_CALIBRATED',self.C,self.source_ids,cal_layer='FINAL_CALIBRATION')
        need(self.calmeta['Eligible_Converged'],'Final calibrated source fitting not converged; stop before additional fitting')
        self.raw,self.rawmeta=self.unit('FINAL_RAW',self.C,self.source_ids)
        need(self.calmeta['Eligible_Converged'] and self.rawmeta['Eligible_Converged'],'Final source fitting not converged')
        rawprep=self.rt.fitted_preprocessor(self.raw);calprep=self.rt.fitted_preprocessor(self.cal)
        need(rawprep.state()==calprep.state(),'Matched full-source raw/calibrated base preprocessing states differ')
        self.procedurepath=self.save('P01_Source_Selected_Procedure_Lock.json',{'Fit_ID':'P01','C':self.C,'Threshold':self.thresholdvalue,'Feature_Order':self.columns,'Representation':'source_rank','Source_N':len(self.X),
            'Selected_C':self.ref(self.selectionpath),'Threshold_Record':self.ref(self.thresholdpath),'Raw_Checkpoint':self.unit_index['FINAL_RAW'],'Calibrated_Checkpoint':self.unit_index['FINAL_CALIBRATED'],
            'Execution_Identity_SHA256':self.identity,'Lock_Stage':'BEFORE_EXTERNAL_OUTCOME_JOIN','Raw_Stream':'Matched selected-C full-source probability-only comparator; no separate raw threshold','Calibrated_Stream':'Principal P01 probability and transferred cutoff'},'source')
        return {'Procedure_Lock':self.ref(self.procedurepath),'Final_Raw_Base_Fits':1,'Final_Calibrated_Base_Fits':4,'External_Labels_Parsed':False}

    def prediction_lock(self):
        p=self.paths['results']/'P01_External_Prediction_Lock.json'
        if p.is_file():
            lock=json.loads(p.read_bytes());need(lock['Execution_Identity_SHA256']==self.identity and lock['Procedure_Lock_SHA256']==sha(self.procedurepath),'Existing prediction lock context changed')
            for ref in lock['Files']:need(Path(ref['Path']).is_file() and sha(ref['Path'])==ref['SHA256'],'Locked prediction file changed')
            self.lockpath=p;self.public.append(str(p));self.sourcepredpath=Path(lock['Source_Predictions']['Path']);self.externalpredpath=Path(lock['External_Predictions']['Path']);return {'Prediction_Lock':self.ref(p),'Mode':'REUSED_LOCKED_PREDICTIONS','Source_N':len(self.X),'HR_Master_N':len(self.E),'External_Labels_Joined_By_This_Stage':False}
        raw_source=self.rt.positive_probability(self.raw,self.X);cal_source=self.rt.positive_probability(self.cal,self.X)
        raw_external=self.rt.positive_probability(self.raw,self.E);cal_external=self.rt.positive_probability(self.cal,self.E)
        source=[{'Fit_ID':'P01','Row_ID':i,'IBM_Target':int(self.y.loc[i]),'Raw_Probability':float(r),'Calibrated_Probability':float(c),'Source_Threshold':self.thresholdvalue,'Predicted_Class':int(c>=self.thresholdvalue),'Role':'FULL_SOURCE_APPARENT_POSTFIT_NOT_UNBIASED_INTERNAL_VALIDATION'} for i,r,c in zip(self.source_ids,raw_source,cal_source)]
        external=[{'Fit_ID':'P01','Row_ID':i,'Raw_Probability':float(r),'Calibrated_Probability':float(c),'Transferred_Source_Threshold':self.thresholdvalue,'Predicted_Class':int(c>=self.thresholdvalue),'Role':'LOCKED_HR_MASTER_BEFORE_TARGET_JOIN','Raw_Role':'PROBABILITY_ONLY_NO_RAW_THRESHOLD'} for i,r,c in zip(self.external_ids,raw_external,cal_external)]
        self.sourcepredpath=self.table('P01_Source_Full_Fit_Predictions.csv',source,'source',False)
        self.externalpredpath=self.table('Step5_External_Predictions.csv',external,'results',False)
        lock={'Execution_Identity_SHA256':self.identity,'Procedure_Lock_SHA256':sha(self.procedurepath),'Source_Predictions':self.ref(self.sourcepredpath),'External_Predictions':self.ref(self.externalpredpath),
            'Files':[self.ref(self.sourcepredpath),self.ref(self.externalpredpath)],'Created_UTC':utc(),'External_Target_Columns_Read':False,'Master_Rows':len(external),'Streams':['Raw_Probability','Calibrated_Probability'],'Principal_Classes':'Calibrated probability >= transferred source cutoff'}
        self.lockpath=self.save('P01_External_Prediction_Lock.json',lock,'results')
        return {'Lock':self.ref(self.lockpath),'Source_N':len(source),'HR_Master_N':len(external),'External_Target_Columns_Read':False}

    def evaluate(self):
        need(self.lockpath.is_file(),'Predictions must be locked before external target join');lock=json.loads(self.lockpath.read_bytes())
        need(lock['Procedure_Lock_SHA256']==sha(self.procedurepath) and all(sha(r['Path'])==r['SHA256'] for r in lock['Files']),'Prediction/procedure lock identity changed')
        # First parsing of HR outcomes: only after source procedure AND complete HR predictions saved.
        labels=pd.read_csv(self.hrpath,dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID','Attrition_Primary']).set_index('Row_ID')
        pred=pd.read_csv(self.externalpredpath,dtype={'Row_ID':str},float_precision='round_trip').set_index('Row_ID')
        need(labels.index.is_unique and set(labels.index)==set(pred.index),'HR outcome/prediction employee alignment differs')
        joined=pred.join(labels.loc[pred.index]);eligible=joined.Attrition_Primary.ne('');evaluation=joined.loc[eligible].copy();evaluation['Attrition_Primary']=pd.to_numeric(evaluation.Attrition_Primary,errors='raise').astype(int)
        target=self.targets['HR_Primary'];need(len(evaluation)==int(target['Eligible_N']) and int(evaluation.Attrition_Primary.sum())==int(target['Positive_N']) and set(evaluation.Attrition_Primary)=={0,1},'Registered HR Primary eligibility/target count differs')
        need(digest(sorted(evaluation.index.tolist()))==target['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(evaluation.loc[i,'Attrition_Primary'])) for i in evaluation.index))==target['Target_ID_Label_SHA256'],'Registered HR Primary employee/target identity differs')
        self.evalpath=self.table('P01_HR_Primary_Evaluation_Join.csv',evaluation.reset_index().to_dict('records'),'results',False)
        y=evaluation.Attrition_Primary.to_numpy(int);calp=evaluation.Calibrated_Probability.to_numpy(float);rawp=evaluation.Raw_Probability.to_numpy(float)
        principal=self.met.evaluate(y,calp,self.thresholdvalue);raw=self.met.evaluate(y,rawp)
        self.principal=principal;self.metrics_path=self.table('Step5_Primary_Transfer_Results.csv',[{'Fit_ID':'P01','Direction':'IBM -> HR','Target':'HR_Primary','Configuration':'Strict','Compensation':'source_rank','Selected_C':self.C,**principal}],'results')
        self.table('Step5_External_Calibration_Results.csv',[{'Fit_ID':'P01','Stream':stream,**values} for stream,values in [('CALIBRATED_PRINCIPAL',principal),('RAW_PROBABILITY_COMPARATOR',raw)]],'calibration')
        bins=[{'Fit_ID':'P01','Stream':stream,**r} for stream,p in [('RAW',rawp),('CALIBRATED',calp)] for r in self.met.reliability(y,p)]
        self.table('P01_External_Reliability_Bins.csv',bins,'calibration')
        self.table('Step5_External_Confusion_Matrices.csv',[{'Fit_ID':'P01','Target':'HR_Primary','Stream':'CALIBRATED_PRINCIPAL',**{k:principal[k] for k in ['N','Positive_N','Threshold','TP','FP','TN','FN','Constant_Classification','Zero_Positive_Predictions']}}],'results')
        self.evalrecord=self.save('P01_Outcome_Join_Record.json',{'Prediction_Lock':self.ref(self.lockpath),'Procedure_Lock':self.ref(self.procedurepath),'HR_Master_N':len(pred),'Eligible_Primary_N':len(evaluation),'Ineligible_Primary_N':int((~eligible).sum()),
            'Primary_Positive_N':int(y.sum()),'Evaluation_Join':self.ref(self.evalpath),'Metrics':self.ref(self.metrics_path),'Evaluation_Only_No_Procedure_Changes':True,'Source_And_Threshold_Optimization_Performance_Not_Reported_As_Unbiased':True},'results')
        return {'Primary_Result':self.ref(self.metrics_path),'Evaluation_Record':self.ref(self.evalrecord),'HR_Master_N':len(pred),'HR_Primary_N':len(evaluation),'Primary_Positive_N':int(y.sum())}

    def unit_evidence(self):
        out=[]
        for unit,entry in sorted(self.unit_index.items()):
            need(entry['Status']=='COMMITTED','Noncommitted intended unit: '+unit);attempt=Path(entry['Attempt'])
            need(sha(attempt/'Commit.json')==entry['Commit_SHA256'],'Unit commit identity changed')
            commit=json.loads((attempt/'Commit.json').read_bytes())
            for pin in commit['Files']:need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Checkpoint member changed')
            meta=json.loads((attempt/'Unit_Metadata.json').read_bytes());trace=json.loads((attempt/'Actual_Fit_Trace.json').read_bytes());out.append((unit,entry,meta,trace))
        return out

    def verify_membership(self):
        evidence=self.unit_evidence();need(len(evidence)==26,'P01 must have26 complete fitting units')
        count=0
        for unit,entry,meta,trace in evidence:
            need(Counter(self.rt.digest(ids) for ids in meta['Allowed_Training_IDs'])==Counter(r['Train_Order_SHA256'] for r in trace),'Actual training membership mismatch '+unit)
            for r in trace:need(set(r['Train_IDs'])<=set(meta['Parent_IDs']) and not set(r['Train_IDs'])&set(self.external_ids),'Non-source employee in actual fit');count+=1
            if meta['Calibration_Layer']:
                need(meta['Calibration_Splits']==self.layers[meta['Calibration_Layer']],'Actual calibration CV differs from registered records')
        need(count==41,'P01 requires41 observed base pipeline fits across26 units')
        return {'Completed_Units':26,'Observed_Base_LR_Pipeline_Fits':count,'Registered_Containment':'PASS','Original_Outer_Refits_Executed':0}

    def verify_exclusion(self):
        for k,r in enumerate(self.layers['THRESHOLD']):
            entry=self.unit_index['THRESHOLD_F'+str(k)];meta=json.loads((Path(entry['Attempt'])/'Unit_Metadata.json').read_bytes());held=set(r['Validation_IDs'])
            need(meta['Parent_IDs']==r['Train_IDs'] and not held&set(meta['Parent_IDs']),'Threshold heldout entered calibrated fit/calibrator target parent')
            for ids in meta['Allowed_Training_IDs']:need(not held&set(ids),'Threshold heldout entered preprocessing/base fitting')
            need(meta['Calibration_Layer']=='THRESHOLD_CALIBRATION_'+str(k) and meta['Sigmoid_Calibration_State']['ensemble'] is False,'Wrong nested calibration regime')
        return {'Threshold_Units':4,'Each_Heldout_Excluded_From_Base_Preprocessing_And_Calibrator':True,'C_Selection_Stage':'Full applicable source first; optimization OOF is not unbiased validation'}

    def verify_isolation(self):
        lock=json.loads(self.lockpath.read_bytes());join=json.loads(self.evalrecord.read_bytes());need(not lock['External_Target_Columns_Read'],'External outcomes present before lock')
        need(join['Prediction_Lock']['SHA256']==sha(self.lockpath) and join['Procedure_Lock']['SHA256']==sha(self.procedurepath),'Evaluation does not reference frozen predictions/procedure')
        for unit,entry,meta,trace in self.unit_evidence():need(meta['External_Labels_Available_To_Fit'] is False,'External outcome interface contamination')
        return {'Outcome_Join_After_Procedure_And_Prediction_Lock':True,'Tuning_Calibration_Threshold_Interfaces':'Only self.X and IBM self.y; HR outcomes parsed in evaluation only','External_Covariate_Transform_State':'Unchanged application; perturbation recorded separately'}

    def verify_processing(self):
        count=0
        for unit,entry,meta,trace in self.unit_evidence():
            for r in trace:
                ids=r['Train_IDs'];need(r['N_Train']==len(ids) and r['Source_Only_Rank_Imputer_Scaler_Encoder']=='OBSERVED_PASS','Missing per-fit source-state assertions')
                need(self.rt.digest(r['State'])==r['State_SHA256'],'Actual per-fit source state changed')
                need(not set(ids)&set(self.external_ids) and r['Forbidden_Employee_Overlap']==0,'External employees entered principal transform fitting');count+=1
        return {'Actual_Per_Fit_State_Records':count,'Rank_Medians_Scaler_Vocabulary_Independent_Assertions':'Recorded during every source fit','All_Missing_And_Token_Collision_Stop':'Released implementation checks applied on every fit'}

    def compensation_audits(self):
        pay=self.E.Compensation_Raw_Monthly.to_numpy(float);rows=[]
        for unit,entry,meta,trace in self.unit_evidence():
            for j,r in enumerate(trace):
                state=r['Rank_State'];knots=np.array(state['Value_Knots']);rank=np.interp(pay,knots,state['Rank_Knots'],left=0.,right=1.)
                rows.append({'Fit_ID':'P01','Unit':unit,'Base_Fit_Index':j,'Source_N':r['N_Train'],'Source_Min':r['Source_Min'],'Source_Max':r['Source_Max'],'Unique_Knots':r['Unique_Knots'],'Tied_Observations':r['Tied_Observations'],
                    'Training_ID_Order_SHA256':r['Train_Order_SHA256'],'Fitted_State_SHA256':r['State_SHA256'],'Private_Fit_Trace_Path':str(Path(entry['Attempt'])/'Actual_Fit_Trace.json'),'Private_Fit_Trace_SHA256':sha(Path(entry['Attempt'])/'Actual_Fit_Trace.json'),
                    'Rank_Code_SHA256':self.sources['REGISTERED_RANK_CODE']['Observed_SHA256'],'External_Population':'HR_MASTER_UNLABELED_ALL311','External_N':len(pay),'External_Min':float(pay.min()),'External_Max':float(pay.max()),
                    'Below_Source_Min_N':int(sum(pay<knots[0])),'Exact_Source_Min_N':int(sum(pay==knots[0])),'Above_Source_Max_N':int(sum(pay>knots[-1])),'Exact_Source_Max_N':int(sum(pay==knots[-1])),
                    'External_Rank_Zero_N':int(sum(rank==0)),'External_Rank_One_N':int(sum(rank==1)),'Strict_Clipping_Rate':float(np.mean((pay<knots[0])|(pay>knots[-1]))),'Saturation_Is_Not_Only_Clipping':'Exact endpoint midranks and strict out-of-range counts reported separately'})
        perturb=[]
        for name,model in [('FINAL_RAW',self.raw),('FINAL_CALIBRATED',self.cal)]:
            prep=self.rt.fitted_preprocessor(model);before=prep.state();original=prep.rank_.transform(pay)
            prep.transform(self.E.iloc[::-1]);replacement=self.E.copy();replacement['Compensation_Raw_Monthly']=np.linspace(-1e12,1e12,len(self.E));prep.transform(replacement)
            need(prep.state()==before and np.array_equal(prep.rank_.transform(pay),original),'External shuffle/replacement modified actual source transform')
            perturb.append({'Unit':name,'State_SHA256_Before':self.rt.digest(before),'State_SHA256_After':self.rt.digest(prep.state()),'External_Shuffle_And_Replacement':'PASS','Source_ReFit':False})
        p=self.table('Step5_Source_Fitted_Compensation_Audit.csv',rows,'compensation');q=self.save('P01_Actual_Source_State_Perturbation.json',perturb,'compensation')
        return {'Audit':self.ref(p),'Perturbation':self.ref(q),'Actual_Base_Fit_States':len(rows),'External_Labels_Used':False}

    def verify_predictions(self):
        src=pd.read_csv(self.sourcepredpath,dtype={'Row_ID':str},float_precision='round_trip');ext=pd.read_csv(self.externalpredpath,dtype={'Row_ID':str},float_precision='round_trip');oof=pd.read_csv(self.oofpath,dtype={'Row_ID':str},float_precision='round_trip')
        for frame,ids in [(src,self.source_ids),(ext,self.external_ids),(oof,self.source_ids)]:need(frame.Row_ID.is_unique and frame.Row_ID.tolist()==ids,'Prediction employee keys/count/order differs')
        for frame in [src,ext]:
            for c in ['Raw_Probability','Calibrated_Probability']:need(np.isfinite(frame[c]).all() and frame[c].between(0,1).all(),'Invalid saved probability')
        need(np.isfinite(oof.Calibrated_Probability).all() and oof.Calibrated_Probability.between(0,1).all(),'Invalid source threshold probability')
        evaluation=pd.read_csv(self.evalpath,dtype={'Row_ID':str});need(len(evaluation)==int(self.targets['HR_Primary']['Eligible_N']),'Eligible Primary prediction count differs')
        return {'Source_Full_Fit_N':len(src),'Source_Threshold_Optimization_N':len(oof),'HR_Master_N':len(ext),'HR_Primary_Eligible_N':len(evaluation),'Probability_Streams_Per_Employee':2,'Positive_Class':1,'Unique_Prediction_Keys':True}

    def verify_threshold(self):
        oof=pd.read_csv(self.oofpath,float_precision='round_trip');y=oof.IBM_Target.to_numpy(int);p=oof.Calibrated_Probability.to_numpy(float)
        # Independent vector/count formula, not the selection helper/scorer.
        candidates=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)]);values=[]
        for t in candidates:
            pred=p>=t;tp=int(sum(pred&(y==1)));tn=int(sum(~pred&(y==0)));fp=int(sum(pred&(y==0)));fn=int(sum(~pred&(y==1)));den=(tp+fp)*(tp+fn)*(tn+fp)*(tn+fn);values.append((tp*tn-fp*fn)/np.sqrt(den) if den else 0.)
        best=max(values);threshold=max(t for t,v in zip(candidates,values) if abs(v-best)<=1e-12);need(threshold==self.thresholdvalue,'Independent MCC threshold reconstruction differs')
        ext=pd.read_csv(self.externalpredpath,float_precision='round_trip');need(np.all(ext.Transferred_Source_Threshold==self.thresholdvalue) and np.array_equal(ext.Predicted_Class.to_numpy(int),(ext.Calibrated_Probability>=self.thresholdvalue).to_numpy(int)),'Source threshold was not transferred unchanged')
        return {'Independent_Selected_Threshold':float(threshold),'Candidate_Count':len(candidates),'All_Negative_Sentinel_Included':bool(np.nextafter(1.,np.inf) in candidates),'External_Cutoff_Unchanged':True}

    def verify_metrics(self):
        evaluation=pd.read_csv(self.evalpath,float_precision='round_trip');y=evaluation.Attrition_Primary.to_numpy(int);p=evaluation.Calibrated_Probability.to_numpy(float)
        independent=self.met.independent_core(y,p,self.thresholdvalue);saved=pd.read_csv(self.metrics_path,float_precision='round_trip').iloc[0].to_dict()
        for k,v in independent.items():
            need((v is None and pd.isna(saved[k])) or (v is not None and np.isclose(saved[k],v,rtol=1e-10,atol=1e-12)),'Independent saved metric reconstruction differs '+k)
        fresh=self.met.evaluate(y,p,self.thresholdvalue)
        for k,v in fresh.items():
            if isinstance(v,(float,int,np.floating,np.integer)) and not isinstance(v,bool):need(np.isclose(saved[k],v,rtol=1e-10,atol=1e-12),'Saved metric full readback differs '+k)
        q=self.save('P01_Independent_Metric_Reconstruction.json',{'Independent_Core':independent,'Saved_Metrics':self.ref(self.metrics_path),'Prediction_Join':self.ref(self.evalpath),'Diagnostic_NA_Reason':fresh['Calibration_Diagnostic_Reason'],'Probability_Clipping':'Log-loss/diagnostic calculation only; AP/AUC/Brier/classes use unclipped probabilities'})
        return {'Evidence':self.ref(q),'Independent_Formulas':['AP tied-score groups','ROC_AUC rank sum','Brier','Log_loss','TP_TN_FP_FN','MCC'],'Full_Metric_Readback':True}

    def verify_warnings(self):
        rows=[];evidence=self.unit_evidence();need(len(evidence)==26,'Incomplete intended P01 fitting unit coverage')
        for unit,entry,meta,trace in evidence:
            for i,w in enumerate(meta['Warnings']):rows.append({'Unit':unit,'Warning_Index':i,**w})
            if not meta['Search_Fold']:need(meta['Eligible_Converged'],'Selected calibration/final unit did not converge')
        p=self.table('P01_All_Fit_Warnings.csv',rows,'source',True,fields=['Unit','Warning_Index','Category','Message','Filename','Line','Convergence'])
        candidates=json.loads((self.paths['source']/'P01_Inner_Search_Candidate_Results.json').read_bytes());need(len(candidates)==5 and all(len(r['Fold_APs'])==4 for r in candidates),'Incomplete intended source candidate search')
        need(any(r['C']==self.C and r['Eligible'] for r in candidates),'Selected candidate is ineligible')
        return {'Warning_Report':self.ref(p),'All26_Unit_Warning_Records_Present':True,'Warnings':len(rows),'Convergence_Warnings_Reject_Candidate':True,'Selected_And_Final_Units_Converged':True}

    def verify_reload(self):
        results=[]
        for unit,X in [('FINAL_RAW',self.E),('FINAL_CALIBRATED',self.E)]:
            entry=self.unit_index[unit];meta=json.loads((Path(entry['Attempt'])/'Unit_Metadata.json').read_bytes());model,reloadedmeta=self._read_commit(entry['Attempt'],unit,meta['Context_SHA256'])
            stream='Raw_Probability' if unit=='FINAL_RAW' else 'Calibrated_Probability';saved=pd.read_csv(self.externalpredpath,float_precision='round_trip').set_index('Row_ID').loc[X.index,stream].to_numpy(float)
            observed=self.rt.positive_probability(model,X);np.testing.assert_allclose(observed,saved,rtol=0,atol=1e-12)
            results.append({'Unit':unit,'Checkpoint':entry['Attempt'],'Maximum_Absolute_Probability_Difference':float(np.max(abs(observed-saved))),'State_SHA256':meta['Final_Preprocessor_State_SHA256'],'Status':'PASS'})
        p=self.save('P01_Checkpoint_Reload_Agreement.json',results)
        return {'Evidence':self.ref(p),'Final_Model_And_Prediction_Agreement':True,'Every_Unit_Commit':'Loaded and validated immediately after fitting or on resume','Separate_RPT_P01_Not_Executed':True}

    def preserve(self):
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h];need(not changed,'Original governing evidence changed: '+str(changed))
        return {'Consumed_Original_Files_Unchanged':len(self.originals),'Original_Folds_And_Phase5_Folder_Moved_Or_Rewritten':False,'Other_Experiments_Executed':False}

    def artifact_check(self):
        for name,expected in [('prototype_engine.py',self.spec['Engine_SHA256']),('prototype_runtime.py',self.spec['Runtime_SHA256']),('prototype_metrics.py',self.spec['Metrics_SHA256'])]:need(sha(self.out/'code'/name)==expected,'Executed code identity changed '+name)
        need(json.loads((self.out/'Execution_Identity.json').read_bytes())['Identity_SHA256']==self.identity,'Execution configuration identity changed')
        evidence=self.unit_evidence();need(len(evidence)==26,'Unit checkpoint inventory incomplete')
        summary=[{'Unit':unit,'Checkpoint_Attempt':entry['Attempt'],'Commit_SHA256':entry['Commit_SHA256'],'C':meta['C'],'Base_Fits':len(trace),'Converged':meta['Eligible_Converged'],'Warnings':len(meta['Warnings']),'Final_Preprocessor_State_SHA256':meta['Final_Preprocessor_State_SHA256']} for unit,entry,meta,trace in evidence]
        p=self.table('P01_Fitting_Unit_Execution_Summary.csv',summary,'source');return {'Fitting_Units':self.ref(p),'Completed_Checkpoint_Units':26,'Predictive_Base_Fits':41,'Scope':'Only P01; no 15 outer refits or other procedures'}

    def verify_all(self):
        if self.finished:return
        functions={'P6_MEMBERSHIP':self.verify_membership,'P6_THRESHOLD_EXCLUSION':self.verify_exclusion,'P6_EXTERNAL_ISOLATION':self.verify_isolation,'P6_SOURCE_PREPROCESSING':self.verify_processing,
            'P6_COMPENSATION_AUDITS':self.compensation_audits,'P6_PREDICTION_INTEGRITY':self.verify_predictions,'P6_THRESHOLD_TRANSFER':self.verify_threshold,'P6_METRIC_RECONSTRUCTION':self.verify_metrics,
            'P6_WARNINGS_CONVERGENCE':self.verify_warnings,'P6_RELOAD':self.verify_reload,'P6_PRESERVATION':self.preserve,'P6_ARTIFACT_INTEGRITY':self.artifact_check}
        for cid,fn in functions.items():self.step(cid,fn,('P6_PREREQUISITES',) if cid=='P6_PRESERVATION' else ('P6_EVALUATION',))

    def print_final(self,summary):
        print('\nP01 EXECUTION:',summary['P01_Status'],'\nPHASE6 COMPLETE:',summary['Phase6_Complete'])
        for cid,title in TITLES.items():print(summary['Mandatory_Checks'].get(cid,'NOT_RUN'),cid,title)
        print('Selected C:',summary['Selected_C'],'; source threshold:',summary['Source_Threshold'])
        print('Prediction counts:',json.dumps(summary['Prediction_Counts']))
        print('Unresolved failures:',json.dumps(summary['Unresolved_Failures'],indent=2));print('Limitations:',json.dumps(summary['Limitations'],indent=2))
        for k,p in summary['Output_Locations'].items():print(k+':',p)
        print('Phase7 and all remaining experiments NOT STARTED. Separate RPT and real-bootstrap requirements remain NOT_RUN.')

    def finish(self):
        if self.finished:
            receipt=json.loads((self.out/'Final_Receipt.json').read_bytes());need(sha(receipt['Review_ZIP']['Path'])==receipt['Review_ZIP']['SHA256'],'Completed review ZIP changed')
            summary=json.loads(Path(receipt['Summary']['Path']).read_bytes());need(sha(receipt['Summary']['Path'])==receipt['Summary']['SHA256'],'Completed summary changed')
            self.print_final(summary);return Path(receipt['Review_ZIP']['Path'])
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        if changed:
            result={'Check_ID':'P6_PRESERVATION','Status':'FAIL','Observed':{'Failure_Reason':'Final original-source freshness failure: '+str(changed)},'At':utc()};p=self.out/'checks/P6_PRESERVATION.json';atomic(p,jb(result));result['Evidence']=self.ref(p);self.rows['P6_PRESERVATION']=result
        self.flush();states={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid in TITLES};ok=all(v=='PASS' for v in states.values())
        reviewid='REVIEW_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8];archive=self.out/'reviews'/reviewid;archive.mkdir(parents=True,exist_ok=False)
        report=archive/'Step5_Verification_Report.csv';atomic(report,(self.out/'Step5_Verification_Report.csv').read_bytes());self.public.append(str(report))
        issues=[{'Check':cid,'Reason':self.rows.get(cid,{}).get('Observed',{}).get('Failure_Reason','Not run')} for cid,v in states.items() if v!='PASS']
        completed=sum(1 for r in self.unit_index.values() if r['Status']=='COMMITTED');basefits=0
        for r in self.unit_index.values():
            p=Path(r['Attempt'])/'Unit_Metadata.json'
            if r['Status']=='COMMITTED' and p.is_file():basefits+=json.loads(p.read_bytes())['Actual_Base_Fits']
        counts={'Source_Full_Fit':None,'Source_Threshold_Optimization':None,'HR_Master':None,'HR_Primary':None}
        for key,path in [('Source_Full_Fit',getattr(self,'sourcepredpath',None)),('Source_Threshold_Optimization',getattr(self,'oofpath',None)),('HR_Master',getattr(self,'externalpredpath',None)),('HR_Primary',getattr(self,'evalpath',None))]:
            if path and Path(path).is_file():counts[key]=len(pd.read_csv(path,usecols=['Row_ID']))
        limitations=['Full-source apparent/source-threshold optimization predictions are not unbiased internal performance estimates.','P01 only; remaining primary procedures, outer refits, fairness/sensitivities, technical repeats and real bootstrap intervals are NOT_RUN.']
        if hasattr(self,'principal') and self.principal['Calibration_Diagnostic_Reason']:limitations.append('Calibration diagnostic N/A: '+self.principal['Calibration_Diagnostic_Reason'])
        gov=self.paths['governance']/reviewid;gov.mkdir(exist_ok=True);progresspath=None
        if hasattr(self,'prior_progress'):
            old=csvrows(self.prior_progress);new=copy.deepcopy(old);need(len(new)==13 and new[5]['Phase_Number']=='6','Unexpected progress register structure')
            row=new[5];row.update(Status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_P01_PROTOTYPE' if ok else 'INCOMPLETE_P01_BLOCKED'),Preparation_Status='Observed P01 technical verification complete' if ok else 'P01 incomplete; see observed checks',
                Substantive_Model_Execution_Status='P01_EXECUTED_VERIFIED' if ok else 'PARTIAL_EXECUTION' if completed else 'NOT_RUN',
                Work_Actually_Performed='P01 only: '+str(completed)+' completed checkpoint units and '+str(basefits)+' recorded base fits. Mandatory checks: '+json.dumps(states),
                Missing_Deliverables_Or_Review=json.dumps(issues),Next_Action='Review P01 package; stop here. Phase7 is not automatically authorized.' if ok else 'Resolve the exact reported error. Preserve matching successful checkpoints; retry only explicitly selected failed units under matching identities.',
                Review_Limits='No other procedure, nested refit, technical repeat, fairness or real uncertainty execution.',As_Of_Date=datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Beirut')).date().isoformat())
            refs=json.loads(row['Evidence_References_JSON']);refs.append({'Exact_Path':str(report),'SHA256':sha(report)});row['Evidence_References_JSON']=json.dumps(refs)
            need(new[:5]==old[:5] and new[6:]==old[6:],'Another phase progress row changed');progresspath=gov/'Step5_Phase_Progress_Register_v8_Phase6_P01.csv';atomic(progresspath,cb(new,list(old[0])));self.public.append(str(progresspath))
        changepath=gov/'Step5_Change_and_Deviation_Register_P01_v1.csv';atomic(changepath,cb([{'Change_ID':self.id,'Date_Beirut':datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Beirut')).date().isoformat(),
            'Scope':'Authorized full-source P01 execution only','Methods_Changed':False,'Original_Memberships_Changed':False,'Other_Experiments_Started':False,'Source_Execution_Identity_SHA256':getattr(self,'identity','NOT_RELEASED'),'Mandatory_P01_Status':'PASS' if ok else 'INCOMPLETE','Frozen_Register_Preserved':True}]))
        self.public.append(str(changepath))
        implpath=gov/'Step5_P01_Execution_Implementation_Record.json';atomic(implpath,jb({'Run_ID':self.id,'Execution_Configuration':self.ref(self.configpath) if hasattr(self,'configpath') else None,'P4_Released_Binding':self.spec['Controls']['P4_BINDING'],
            'P5_Binding':self.spec['Controls']['P5_BINDING'],'Executed_Code_Directory':str(self.out/'code'),'User_Request_SHA256':self.spec['Request_SHA256'],'Scope':'P01 only, explicit user authorization supersedes automatic pretraining release flags without changing methods','Phase7_Automatically_Released':False}));self.public.append(str(implpath))
        inventory=[]
        for kind,folder in self.paths.items():
            for p in folder.rglob('*'):
                if not p.is_file() or (kind=='verification' and 'reviews' in p.relative_to(folder).parts):continue
                inventory.append({'Folder_Role':kind,'Exact_Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size,'Private_Employee_Or_Checkpoint':'checkpoints' in p.parts or p.name in ['Step5_External_Predictions.csv','P01_Source_Full_Fit_Predictions.csv','P01_Source_Threshold_Optimization_Predictions.csv','P01_HR_Primary_Evaluation_Join.csv']})
        inventorypath=archive/'P01_Artifact_Inventory.csv';atomic(inventorypath,cb(inventory));self.public.append(str(inventorypath))
        package=archive/(self.id+'_Review.zip')
        summary={'Run_ID':self.id,'P01_Status':('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('EXECUTED_VERIFIED' if ok else 'INCOMPLETE_BLOCKED'),'Phase6_Complete':ok and not self.fixture,
            'Mandatory_Checks':states,'Selected_C':getattr(self,'C',None),'Source_Threshold':getattr(self,'thresholdvalue',None),'Prediction_Counts':counts,'Completed_Checkpoint_Units':completed,'Recorded_Base_Fits':basefits,'Unresolved_Failures':issues,'Limitations':limitations,
            'Output_Locations':{**{k:str(v) for k,v in self.paths.items()},'Checkpoint_Root':str(self.paths['source']/'checkpoints'),'Checkpoint_Index':str(self.indexpath),'Result_File':str(getattr(self,'metrics_path','NOT_CREATED')),'Verification_Report':str(report),'Progress_Register':str(progresspath) if progresspath else 'NOT_CREATED','Artifact_Inventory':str(inventorypath),'Review_ZIP':str(package)},
            'Original_Files_Unchanged':not changed,'Phase7_Executed':False,'Technical_Repeats_Executed':False}
        summarypath=archive/'Phase6_P01_Review_Summary.json';atomic(summarypath,jb(summary));self.public.append(str(summarypath))
        # Explicit public artifacts only; no fitted checkpoints/employee predictions.
        selected=[];seen=set()
        for name in self.public:
            p=Path(name)
            if not p.is_file() or str(p) in seen:continue
            seen.add(str(p));selected.append(p)
        manifest={'Members':[{'Archive_Path':next(k for k,v in self.paths.items() if p.resolve().is_relative_to(v.resolve()))+'/'+p.relative_to(next(v for v in self.paths.values() if p.resolve().is_relative_to(v.resolve()))).as_posix(),'Exact_Path':str(p),'SHA256':sha(p)} for p in selected],
            'Excluded':'Employee predictions/joins, fitted checkpoints, detailed training-ID/state traces, private original memberships; their Drive paths/hashes are in artifact inventory','Final_Self_References':'Review ZIP, member manifest and final receipt excluded from artifact inventory to avoid circular hashes'}
        manifestpath=archive/'Review_Member_Manifest.json';atomic(manifestpath,jb(manifest))
        with __import__('zipfile').ZipFile(package,'x',__import__('zipfile').ZIP_DEFLATED) as z:
            for r in manifest['Members']:z.write(r['Exact_Path'],r['Archive_Path'])
            z.write(manifestpath,'Review_Member_Manifest.json')
        with __import__('zipfile').ZipFile(package) as z:
            need(z.testzip() is None,'Review ZIP integrity failure')
            for r in manifest['Members']:need(hb(z.read(r['Archive_Path']))==r['SHA256'],'Review ZIP member hash conflict')
        receipt={'Review_ZIP':self.ref(package),'Summary':self.ref(summarypath),'Report':self.ref(report),'Phase6_Complete':ok and not self.fixture,'Fixture_Only':self.fixture}
        atomic(archive/'Review_Receipt.json',jb(receipt));atomic(self.out/'Last_Review_Receipt.json',jb(receipt))
        if ok and not self.fixture:atomic(self.out/'Final_Receipt.json',jb(receipt));self.finished=True
        self.print_final(summary);return package
