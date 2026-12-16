"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
S5: preparation and conditional implementation freeze. Never launches a predictive fit.
"""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from collections import defaultdict,Counter
from decimal import Decimal
import json,csv,io,gzip,hashlib,os,sys,uuid,traceback,zipfile,platform,importlib.util,importlib.metadata as md,ast,copy
LABEL='Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.'
def need(ok,msg):
    if not ok:raise ValueError(msg)
def hb(b):return hashlib.sha256(b).hexdigest()
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n').encode()
def fh(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def rows(b):
    rr=csv.DictReader(io.StringIO(b.decode('utf-8-sig'),newline=''))
    need(rr.fieldnames and len(set(rr.fieldnames))==len(rr.fieldnames),'CSV column identity invalid')
    out=list(rr);need(all(None not in r and all(v is not None for v in r.values()) for r in out),'Malformed CSV width')
    return out
def cb(rr,fields=()):
    columns=list(dict.fromkeys(['Analysis_Label',*fields,*(k for r in rr for k in r)]))
    s=io.StringIO(newline='');w=csv.DictWriter(s,columns,lineterminator='\n');w.writeheader()
    w.writerows({'Analysis_Label':LABEL,**r} for r in rr)
    return ('\ufeff'+s.getvalue()).encode()
def gzlines(rr):
    b=io.BytesIO()
    with gzip.GzipFile(fileobj=b,mode='wb',filename='',mtime=0,compresslevel=6) as g:
        for r in rr:g.write((json.dumps({'Analysis_Label':LABEL,**r},sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
    return b.getvalue()

CHECKS=[
 ('S5_AUTHORITY',()),
 ('S5_ENVIRONMENT',('S5_AUTHORITY',)),
 ('S5_METHODS',('S5_AUTHORITY','S5_ENVIRONMENT')),
 ('S5_CATALOGS',('S5_METHODS',)),
 ('S5_INHERITED_MEMBERSHIPS',('S5_AUTHORITY','S5_ENVIRONMENT')),
 ('S5_STOPPING_MEMBERSHIPS',('S5_METHODS','S5_INHERITED_MEMBERSHIPS')),
 ('S5_SEED_MANIFEST',('S5_CATALOGS','S5_STOPPING_MEMBERSHIPS')),
 ('S5_CONSISTENCY',('S5_METHODS','S5_CATALOGS','S5_SEED_MANIFEST')),
 ('S5_PRESERVATION',('S5_AUTHORITY',))
]
class S5:
    def __init__(self,cfg,sources):
        self.cfg=cfg;self.root=Path(cfg['Root']);self.id=cfg['Run_ID'];self.sources=sources
        need(self.id and '/' not in self.id and '\\' not in self.id,'Explicit simple S5 run ID required')
        self.dirs={role:self.root/folder/self.id for role,folder in [('gov','01_governance'),('bind','02_input_bindings'),('impl','03_preprocessing'),('out','09_verification')]}
        for p in self.dirs.values():need(p.parent.is_dir(),'Missing existing S1 folder '+str(p.parent));p.mkdir(exist_ok=True)
        self.checks={};self.products={};self.private=set();self.consumed={};self.cache={};self.registers={};self.catalogs={};self.counts={};self.failures=[];self.code={}
        self.completed=False;receipt=self.dirs['out']/'S5_External_Delivery_Receipt.json'
        if receipt.is_file():
            self.delivery=json.loads(receipt.read_bytes());need(fh(self.delivery['Review_ZIP']['Path'])==self.delivery['Review_ZIP']['SHA256'],'Finalized S5 ZIP changed')
            self.completed=True;return
        for name,source in sources.items():
            ast.parse(source);self.code[name]=self.put(self.dirs['impl']/'code'/name,source.encode())
        self.config_pin=self.save(self.dirs['impl']/'S5_Run_Configuration.json',cfg)
        self.before=self.save(self.dirs['out']/'Environment_Before_S5.json',self.environment_snapshot())
        print('Exact S5 run:',self.id,flush=True)
        print('No predictive fitting, candidate scoring, calibration, threshold selection or bootstrap calculations are permitted.',flush=True)
    def put(self,path,b,private=False):
        p=Path(path)
        need(any(p.resolve().is_relative_to(d.resolve()) for d in self.dirs.values()),'Write outside exact S5 run')
        p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists():need(p.read_bytes()==b,'Existing immutable S5 output differs: '+str(p)+'; preserve it and use a versioned successor')
        else:
            temp=p.parent/('.tmp_'+uuid.uuid4().hex)
            with temp.open('xb') as f:f.write(b);f.flush();os.fsync(f.fileno())
            need(not p.exists(),'Concurrent S5 writer');os.replace(temp,p)
        need(fh(p)==hb(b),'Saved file read-back differs '+str(p))
        pin={'Path':str(p),'SHA256':hb(b),'Bytes':len(b)}
        self.products[str(p)]=pin
        if private:self.private.add(str(p))
        return pin
    def save(self,p,o,private=False):return self.put(p,jb({'Analysis_Label':LABEL,**o}),private)
    def read(self,pin,role):
        p=Path(pin['Path']);need(p.is_file(),'Missing exact required source '+role+': '+str(p)+' expected SHA256 '+pin['SHA256'])
        need(fh(p)==pin['SHA256'],'Source identity conflict '+role+': '+str(p))
        self.consumed[role]={'Path':str(p),'SHA256':pin['SHA256']}
        key=(str(p),pin['SHA256'])
        if key not in self.cache:self.cache[key]=p.read_bytes()
        return self.cache[key]
    def role(self,name,parse=None):
        rr=[r for r in self.bindings if r['Logical_Role']==name and r['Status']=='PASS']
        unique={(r['Resolved_Current_Path'],r['Observed_SHA256'],r['Recorded_Expected_SHA256']) for r in rr}
        need(len(unique)==1,'Required S3 role missing or ambiguous: '+name)
        p,observed,expected=next(iter(unique));need(observed==expected,'Required role has no agreed recorded identity '+name)
        pin={'Path':p,'SHA256':expected};b=self.read(pin,'S3_ROLE_'+name)
        return (rows(b) if parse=='csv' else json.loads(b) if parse=='json' else b),pin
    def stage(self,cid,fn,deps):
        missing=[d for d in deps if self.checks.get(d,{}).get('Status')!='PASS']
        try:
            need(not missing,'Prerequisites not PASS: '+','.join(missing))
            observed=fn() or {};status='PASS';reason=''
        except Exception as exc:
            status='BLOCKED' if missing else 'FAIL';reason=str(exc)
            observed={'Failure_Reason':reason,'Traceback':traceback.format_exc()}
        ev=self.save(self.dirs['out']/'checks'/(cid+'.json'),{'Check_ID':cid,'Status':status,'Observed':observed,'Code_Identities':self.code,'Failure_Reason':reason})
        self.checks[cid]={'Check_ID':cid,'Mandatory':True,'Status':status,'Failure_Reason':reason,'Evidence_Path':ev['Path'],'Evidence_SHA256':ev['SHA256']}
        print(cid,status,reason,flush=True)
    def authority(self):
        self.s4=json.loads(self.read(self.cfg['S4_Completion'],'S4_COMPLETION'))
        need(self.s4['S4_Complete'] and self.s4['Run_ID']==self.cfg['S4_Run_ID'],'Wrong or incomplete S4')
        s4out=Path(self.cfg['S4_Completion']['Path']).parent
        ext=json.loads((s4out/'S4_External_Delivery_Receipt.json').read_bytes())
        need(ext['Completion_Receipt']['SHA256']==self.cfg['S4_Completion']['SHA256'] and ext['Archive_Verification']=='PASS','S4 external completion binding differs')
        self.read(ext['Review_ZIP'],'S4_REVIEW_ZIP')
        need(ext['Review_ZIP']['SHA256']==self.cfg['S4_Review_SHA256'],'S4 review ZIP differs from reviewed package')
        for r in self.s4['Mandatory_Checks']:
            need(r['Status']=='PASS','Mandatory S4 check not PASS')
            e=json.loads(self.read({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']},'S4_CHECK_'+r['Check_ID']))
            need(e['Status']=='PASS' and e['Code_Identities']==self.s4['Code_Identities'],'S4 evidence contents/code differ')
        need(len(self.s4['Mandatory_Checks'])==58,'S4 mandatory coverage differs')
        binding=json.loads(self.read(ext['Implementation_Binding'],'S4_IMPLEMENTATION_BINDING'))
        need(binding['Status']=='SYNTHETIC_COMPATIBILITY_VERIFIED_PENDING_FREEZE' and binding['Training_Release'] is False,'Unexpected S4 release')
        self.s4binding=binding
        for name,pin in binding['Modules'].items():
            b=self.read(pin,'S4_CODE_'+name);need(hb(b)==self.s4['Code_Identities'][name],'S4 module identity differs')
            self.put(self.dirs['impl']/'s4_reference'/name,b)
        need(binding['Modules']['supplementary_nonlinear_preprocessing_v1.py']['SHA256']==self.cfg['Preprocessing_SHA256'],'Wrong tested preprocessing module')
        self.policy=json.loads(self.read(binding['Policy'],'S4_POLICY'))
        self.s4environment=json.loads(self.read(self.s4['Reports']['Environment_Record'],'S4_ENVIRONMENT'))
        self.rank=self.read(binding['Rank_Dependency'],'S4_RANK_DEPENDENCY')
        self.rank_pin=self.put(self.dirs['impl']/'s4_reference'/'registered_source_rank.py',self.rank)
        references=json.loads(self.read(binding['Source_Evidence'],'S4_SOURCE_BINDINGS'))['Sources']
        self.s3=json.loads(self.read(self.cfg['S3_Receipt'],'S3_COMPLETION'))
        need(references['S3_BINDING_RECEIPT']['SHA256']==self.cfg['S3_Receipt']['SHA256'],'S3/S4 authority disagreement')
        need(self.s3['S3_Complete'] and self.s3['Run_ID']==self.cfg['S3_Run_ID'] and not self.s3['Unresolved_Required_Identities'],'S3 not complete')
        self.s3reports={}
        for name,pin in self.s3['Reports'].items():self.s3reports[name]=rows(self.read(pin,'S3_REPORT_'+name))
        self.bindings=self.s3reports['Supplementary_Nonlinear_Step5_Evidence_Bindings_v1.csv']
        for r in self.s3['Mandatory_Checks']:
            need(r['Status']=='PASS','S3 required check incomplete')
            e=json.loads(self.read({'Path':r['Evidence_Path'],'SHA256':r['Evidence_SHA256']},'S3_CHECK_'+r['Check_ID']))
            need(e['Status']=='PASS','S3 evidence not PASS')
        s2,pin=self.role('S2_FINALIZATION','json');self.s2=s2
        need(self.cfg['S2_Run_ID'] in pin['Path'] and pin['SHA256']==references['S2_FINALIZATION']['SHA256'],'Wrong scientifically finalized S2 run')
        need(s2['Scientific_Choices']=='FINALIZED' and s2['S2_Register_Consistency']=='PASS','S2 not finalized')
        self.plan=self.read(s2['Governing_Plan'],'S2_PLAN');self.plan_pin=s2['Governing_Plan']
        need(self.plan_pin['SHA256']==self.cfg['V3_Plan_SHA256'],'Wrong supplementary plan')
        self.decisions=json.loads(self.read(s2['Decisions'],'S2_DECISIONS'))
        need([d['ID'] for d in self.decisions['Decisions']]==[f'D{i:02d}' for i in range(1,14)],'Scientific decisions differ')
        for name,pin in s2['Registers'].items():self.registers[name]={'Pin':pin,'Rows':rows(self.read(pin,'S2_REGISTER_'+name))}
        self.exp=next(v['Rows'] for k,v in self.registers.items() if 'Experiment_Register' in k)
        self.hyper=next(v['Rows'] for k,v in self.registers.items() if 'Hyperparameter' in k)
        self.seed_rules=next(v['Rows'] for k,v in self.registers.items() if 'Seed_Register' in k)
        self.base=[r for r in self.exp if r['Activation_Rule']=='ALWAYS']
        need(len(self.base)==128 and len({r['Unit_ID'] for r in self.base})==128,'Registered base-unit scope differs')
        need(Counter(r['Fit_Scope'] for r in self.base)=={'OUTER_SOURCE_REFIT':120,'FULL_SOURCE':8},'120+8 scope changed')
        need(all(r['Execution_Status']=='NOT_RUN' for r in self.exp),'Do not reuse a register with unexpected execution statuses')
        self.lr_rows=self.s3reports['Supplementary_Nonlinear_LR_Comparison_Crosswalk_v1.csv']
        self.lr_by_unit={r['Supplementary_Unit_ID']:r for r in self.lr_rows}
        need(len(self.lr_by_unit)==len(self.lr_rows)==len(self.exp),'S3 LR crosswalk unit coverage differs')
        for unit in self.base:
            match=self.lr_by_unit[unit['Unit_ID']]
            need(match['Status']=='PASS','Required principal LR comparator not verified '+unit['Unit_ID'])
            for field in ['Direction','Source_Target','External_Target','Configuration','Compensation','Fit_Scope']:
                need(match[field]==unit[field],'S3 principal comparator mismatch '+unit['Unit_ID']+' '+field)

        feature,feature_pin=self.role('FEATURE_REGISTER','csv')
        expected_columns=[r['Canonical input'] for r in sorted(feature,key=lambda r:int(r['Order']))]
        need(expected_columns==self.policy['EXPANDED']['Columns'] and expected_columns[:4]==self.policy['STRICT']['Columns'],'Feature order/policy conflict')
        for role in ['MAPPING_Marital_Status_Mapping_Table_v1.csv','REGISTERED_SOURCE_RANK_CODE','RELEASED_COMPENSATION_IMPLEMENTATION',
                     'P5_BINDING','UNCERTAINTY_IMPLEMENTATION','ORIGINAL_OUTER_AUTHORITY_Step4_Outer_Fold_Manifest.csv','ORIGINAL_OUTER_AUTHORITY_Step4_Fold_Input_Bindings.csv','ORIGINAL_OUTER_AUTHORITY_Step4_Fold_Validation_Report.csv']:
            self.role(role)
        self.current_decision=self.save(self.dirs['gov']/'Supplementary_Nonlinear_S5_Stopping_RNG_Decision_20261119.json',{
            'Record_Type':'CURRENT_RESEARCHER_IMPLEMENTATION_CLARIFICATION','Decided_By':'Hawraa Slaiman','Decision_Date':'2026-11-19',
            'Decision_Timezone':'Asia/Beirut','Choice':self.cfg['Stopping_RNG_Decision'],
            'Source':'Explicit researcher reply in this chat; not an original v3 decision and not supervisor approval',
            'Historical_D01_D13_Date':'2026-11-16','Recorded_UTC':datetime.now(timezone.utc).isoformat()})
        need(self.cfg['Stopping_RNG_Decision']=='Initialize PCG64 directly from the registered SeedSequence; permute sorted class-0 IDs, then class-1 IDs.','Stopping RNG clarification is absent or differs')
        self.put(self.dirs['gov']/'plan'/Path(self.plan_pin['Path']).name,self.plan)
        return {'S2':pin,'S3':self.cfg['S3_Receipt'],'S4':self.cfg['S4_Completion'],'Base_Units':128,'Observed_S4_Checks':58,'New_RNG_Decision':self.current_decision}
    def environment_snapshot(self):
        packages={}
        for n in ['numpy','pandas','scipy','scikit-learn','catboost','lightgbm','joblib','threadpoolctl','cloudpickle']:
            try:packages[n]=md.version(n)
            except md.PackageNotFoundError:packages[n]='NOT_INSTALLED'
        return {'UTC':datetime.now(timezone.utc).isoformat(),'Python':sys.version,'Platform':platform.platform(),'PID':os.getpid(),'Executable':sys.executable,'Packages':packages}
    def environment(self):
        worker_path=self.dirs['out']/'S5_Actual_Worker_Execution.json'
        need(worker_path.is_file(),'Missing actual fresh-worker execution proof; invoke the S5 worker entry point')
        worker=json.loads(worker_path.read_bytes())
        need(worker['Fresh_Interpreter_PID']==os.getpid() and worker['Parent_PID']==os.getppid() and os.getpid()!=os.getppid(),'Worker process identity differs from observed launch')
        self.worker_proof={'Path':str(worker_path),'SHA256':fh(worker_path)}
        current=self.environment_snapshot();expected=self.s4environment['Packages']
        need(current['Packages']==expected,'S5 environment differs from observed S4: '+json.dumps({'Expected':expected,'Observed':current['Packages']})+'; restore the accepted environment, do not silently substitute')
        import numpy,pandas,scipy,sklearn,catboost,lightgbm,joblib,threadpoolctl,cloudpickle
        actual={'numpy':numpy.__version__,'pandas':pandas.__version__,'scipy':scipy.__version__,'scikit-learn':sklearn.__version__,
                'catboost':catboost.__version__,'lightgbm':lightgbm.__version__,'joblib':joblib.__version__,'threadpoolctl':threadpoolctl.__version__,'cloudpickle':cloudpickle.__version__}
        need(actual==expected,'Imported versions differ from accepted S4 environment')
        self.forbidden_operations=[]
        def deny(name):
            def blocked(*args,**kwargs):
                self.forbidden_operations.append(name)
                raise RuntimeError('S5_FORBIDDEN_PREDICTIVE_OPERATION: '+name)
            return blocked
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.linear_model import LogisticRegression
        for klass in [catboost.CatBoostClassifier,lightgbm.LGBMClassifier,CalibratedClassifierCV,LogisticRegression]:
            for operation in ['fit','predict','predict_proba']:
                if hasattr(klass,operation):setattr(klass,operation,deny(klass.__name__+'.'+operation))
        self.np=numpy
        self.environment_record=self.save(self.dirs['impl']/'Supplementary_Nonlinear_S5_Environment_Record_v1.json',{
            **current,'Imported_Versions':actual,'Source_S4_Environment':self.s4['Reports']['Environment_Record'],
            'Fresh_Worker_Verified':self.worker_proof,'Installation_Performed':False,'Model_Fit_Attempts':0})
        return {'Environment':self.environment_record,'Actual_Versions':actual,'No_Installation':True}
    def methods(self):
        spec=importlib.util.spec_from_file_location('s5_rules_'+self.code['supplementary_s5_rules_v1.py']['SHA256'][:12],self.code['supplementary_s5_rules_v1.py']['Path'])
        R=importlib.util.module_from_spec(spec);sys.modules[spec.name]=R;spec.loader.exec_module(R);self.R=R
        expected={'MODEL_ENTROPY':'SeedSequence([20261116,family,source,target,s,stage,i,k,j,base_candidate]); uint32 mod (2^31-1)',
                  'STOP_ENTROPY':'SeedSequence([20261116,source,target,s,stage,i,k,j,40])'}
        sr={r['Seed_Rule_ID']:r for r in self.seed_rules}
        for k,v in expected.items():need(sr[k]['Entropy_Or_Exact_Seed']==v,'Accepted seed formula differs '+k)
        from xml.etree import ElementTree as E
        with zipfile.ZipFile(io.BytesIO(self.plan)) as z:
            ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'};root=E.fromstring(z.read('word/document.xml'))
            pp=[''.join(t.text or '' for t in p.findall('.//w:t',ns)) for p in root.findall('.//w:p',ns)]
        require=['Draw base parameters in table order','Stop if 10000 base draws','Sort canonical IDs before deterministic class-specific sampling','constant-prediction MCC is 0','Predict positive when p ≥ cutoff','No additional independent retraining repeats are included.']
        for phrase in require:need(any(phrase in p for p in pp),'Exact plan rule missing: '+phrase)
        self.method_rules={'Scientific_Authority':self.plan_pin,'Researcher_Decisions':self.s2['Decisions'],'Stopping_RNG_Decision':self.current_decision,
          'Candidate_Selection':R.selection_protocol(),'Threshold':R.threshold_protocol(),
          'Calibration':{'Method':'sigmoid','Folds':3,'ensemble':False,'Input':'class-1 raw margins','Calibrator_Weights':None,'Memberships':'Exact inherited memberships','Raw_Stream':'calibrated_classifiers_[0].estimator.predict_proba positive class; no duplicate fit'},
          'Stopping':{'Candidate':'Permitted inner-validation set also scores AP; tuning evidence only','Metric':{'CB':'Logloss:use_weights=false','LG':'binary_logloss unweighted'},
            'Patience':50,'Improvement':'strict; LightGBM first_metric_only=True,min_delta=0.0','Pilot':'Internal stratified max(2,ceil(.2*n_class)); at least two pilot-training employees/class',
            'RNG':'Generator(PCG64(SeedSequence(registered stopping entropy)))','Sampling':'Class0 then class1; sort canonical IDs; permutation of indices; take first required count; restore original parent order',
            'Refit':'Discard pilot fitted objects; fresh source preprocessing and fixed-tree refit on complete permitted parent',
            'CB':'Candidate/pilot use_best_model=True; k=best_iteration+1; final iterations=k,use_best_model=False,no eval_set/od',
            'LG':'Pilot positive selected best_iteration_; final n_estimators=k,no callbacks; actual shorter counts require native log/state investigation and consistent explicit prediction count'},
          'Seed_Schema':{k:sr[k]['Entropy_Or_Exact_Seed'] for k in ['MODEL_ENTROPY','STOP_ENTROPY','CODEBOOK','STAGE_CODES','INNER_I','THRESHOLD_K','CALIBRATION_J','CANDIDATE_ORDINAL']},
          'Checkpoint':{'Resume':'Only atomic committed successful units with exact complete identities','Reject_On_Change':['final frozen spec','code and all dependencies','actual environment','inputs/mappings/schema','candidate catalog','all memberships and ordered IDs','seed entropy and role','selected settings and stopping state','raw/calibrated linkage and prediction IDs'],
             'No_Seed_Only_Recovery':True,'No_Metrics_Only_Training_Proof':True,'Planned_Rows_Are_Not_Completed_Checkpoints':True},
          'Primary_Analysis':'Completed LR remains prespecified primary; model-family procedures include preprocessing/weighting differences',
          'Fairness_Selection':'Per family/direction mean of all15 calibrated source-held-out AP; tolerance1e-12 preferStrict thenearlierID; no external selection; HR supplementary attributes counts-only',
          'Conditional_Triggers':'G1/G2/G3 remain NOT_ASSESSED; accepted definitions retained in copied experiment register; no inactive memberships generated',
          'Scientific_Parameter_Source':'Exact S5 catalog; never reuse S4 tiny Synthetic_Parameters for substantive fits',
          'Future_Procedure_Constructor':'supplementary_s5_seed_routing_v1.build_registered_calibrator; construction does not fit',
          'S6_Required_Additional_Compatibility':['Actual seed-routing wrapper across calibration clones','Complete real membership/stop/routing containment','Catalog-to-estimator parameter plumbing','Checkpoint metadata and schemas'],
          'S6_Status':'NOT_RUN','Substantive_Training':'NOT_RUN'}
        self.core_contract=self.save(self.dirs['impl']/'S5_Core_Method_Contract.json',{'Rules':self.method_rules,'Code':self.code,'Environment':self.environment_record,'S4_Tested_Binding':self.s4binding})
        return {'Core_Contract':self.core_contract,'All_Methods_Resolved':True,'New_Seed_Routing_Compatibility':'NOT_RUN; mandatory S6 check, not falsely inherited from S4'}
    def catalogs_stage(self):
        self.catalog_audit=[];self.catalog_metadata={};self.catalog_pins={}
        for f in ['CB','LG']:
            for d in ['IBM','HR']:
                try:first,audit,meta=self.R.draw_catalog(self.hyper,f,d,self.np)
                except self.R.CatalogGenerationError as exc:
                    self.put(self.dirs['out']/('S5_Catalog_Rejected_Draws_'+f+'_'+d+'.csv'),cb(exc.audit))
                    raise
                need(meta['Fixed_Native_Parameters']==self.policy['Fixed_Parameters'][f],'Catalog fixed controls differ from tested S4 policy')
                repeat,repeat_audit,again=self.R.draw_catalog(self.hyper,f,d,self.np)
                need(first==repeat and audit==repeat_audit and meta==again,'Catalog regeneration differs '+f+' '+d)
                self.catalogs[(f,d)]=first;self.catalog_audit+=audit;self.catalog_metadata[f+'_'+d]=meta
                pin=self.put(self.dirs['gov']/'catalogs'/('Supplementary_Nonlinear_S5_Candidate_Catalog_'+f+'_'+d+'_v1.csv'),cb(first))
                self.catalog_pins[f+'_'+d]=pin
                parsed=rows(Path(pin['Path']).read_bytes())
                need([json.loads(r['Parameters_JSON']) for r in parsed]==[json.loads(r['Parameters_JSON']) for r in first],'Catalog float/read-back differs')
                print('Saved deterministic catalog:',f,d,len(first),'candidates; no scores calculated',flush=True)
        self.catalog_audit_pin=self.put(self.dirs['out']/'Supplementary_Nonlinear_S5_Candidate_Generation_Audit_v1.csv',cb(self.catalog_audit))
        return {'Catalogs':self.catalog_pins,'Counts':{k:len(self.catalogs[tuple(k.split('_'))]) for k in self.catalog_pins},
                'Distinct_Base_Counts':{'CB_IBM':16,'CB_HR':16,'LG_IBM':20,'LG_HR':20},
                'Deterministic_Regeneration':'PASS','Candidate_Scores':'NOT_RUN','Draw_Policy':self.catalog_metadata}

    def inherited_stage(self):
        target_rows,target_pin=self.role('TARGET_REGISTER','csv')
        self.targets={r['Cohort']:r for r in target_rows};self.labels={};self.input_pins={}
        for domain in ['IBM','HR']:
            for configuration in ['STRICT','EXPANDED']:
                _,pin=self.role(domain+'_'+configuration)
                self.input_pins[domain+'_'+configuration]=pin
        for co in ['IBM','HR_Primary']:
            t=self.targets[co];raw,pin=self.role(t['Source_Role']);data=rows(raw)
            ids=[r['Row_ID'] for r in data];need(all(ids) and len(ids)==len(set(ids)),'Duplicate/blank source Row_ID')
            label={}
            for row in data:
                v=row[t['Target']]
                if v=='':continue
                d=Decimal(v);need(d.is_finite() and d in [0,1],'Invalid source target token; no imputation')
                label[row['Row_ID']]=int(d)
            need(len(label)==int(t['Eligible_N']) and sum(label.values())==int(t['Positive_N']),'Source class support differs '+co)
            need(self.R.digest(sorted(label))==t['Eligible_ID_Set_SHA256'] and self.R.digest(sorted(label.items()))==t['Target_ID_Label_SHA256'],'Source ID/target identity differs '+co)
            self.labels[co]=label
        raw,self.membership_pin=self.role('REGISTERED_MEMBERSHIPS')
        records=[json.loads(line) for line in gzip.decompress(raw).decode().splitlines() if line.strip()]
        groups=defaultdict(list)
        for r in records:groups[r['Membership_Group']].append(r)
        audit=self.s3reports['Supplementary_Nonlinear_Membership_Binding_Audit_v1.csv']
        byunit={r['Supplementary_Unit_ID']:r for r in audit}
        need(len(byunit)==len(audit)==128,'S3 membership crosswalk does not cover 128 unique units')
        fitindex,self.fitindex_pin=self.role('REGISTERED_FIT_INDEX','json')
        index={r['Fit_ID']:r for r in fitindex}
        self.unit_layers={};self.scopes={};self.layer_crosswalk=[];self.calibrator_crosswalk=[]
        validated={}
        for unit in self.base:
            uid=unit['Unit_ID'];r=byunit[uid];co='IBM' if unit['Source_Domain']=='IBM' else 'HR_Primary'
            need(r['Status']=='PASS' and r['Cohort']==co and r['Membership_SHA256']==self.membership_pin['SHA256'],'S3 source-scope binding differs '+uid)
            group=r['Membership_Group'];key=(group,co)
            if key not in validated:validated[key]=self.R.validate_scope(groups[group],co,self.labels[co])
            root,held,layers=validated[key]
            fit=r['LR_Fit_ID'];idx=index[fit]
            need(idx['Membership_Group']==group and idx['Cohort']==co,'Inherited fit index differs '+uid)
            need(self.R.digest(root)==r['Train_Order_SHA256']==idx['Source_Train_Order_SHA256'] and self.R.digest(held)==r['Heldout_Order_SHA256']==idx['Source_Held_Out_Order_SHA256'],'Ordered root identity differs '+uid)
            s=int(unit['Nested_Scope_s'])
            need((s==100 and not held and unit['Fit_Scope']=='FULL_SOURCE') or (0<=s<15 and s==5*(int(unit['Repetition'])-1)+int(unit['Outer_Fold'])-1 and unit['Fit_Scope']=='OUTER_SOURCE_REFIT'),'Registered scope index differs '+uid)
            for layer,rr in layers.items():
                expected_seed=51000+s if layer=='INNER' else 54000+s if layer=='THRESHOLD' else 57000+s if layer=='FINAL_CALIBRATION' else 56000+10*s+int(layer.rsplit('_',1)[1])
                need(all(int(x['Seed'])==expected_seed for x in rr),'Inherited auxiliary seed differs '+uid+' '+layer)
            self.scopes[uid]=(root,held,layers)
            fits=self.R.fitted_layers(unit,self.scopes[uid]);self.unit_layers[uid]=fits
            for a in fits:
                self.layer_crosswalk.append({'Unit_ID':uid,'Procedure_ID':unit['Procedure_ID'],'Family':unit['Family_Code'],'Source_Domain':unit['Source_Domain'],
                    'Source_Target':unit['Source_Target'],'Configuration':unit['Configuration'],'Fit_Scope':unit['Fit_Scope'],'Scope_s':s,
                    'LR_Fit_ID':fit,'Membership_Group':group,'Inherited_Membership_Path':self.membership_pin['Path'],'Inherited_Membership_SHA256':self.membership_pin['SHA256'],
                    'Stage':a['Stage'],'Role':a['Role'],'i':a['i'],'k':a['k'],'j':a['j'],
                    'Inherited_Split_ID':a['Inherited_Split_ID'],'Parent_Train_N':len(a['Train_IDs']),'Validation_N':len(a['Validation_IDs']),
                    'Train_Order_SHA256':self.R.digest(a['Train_IDs']),'Train_Set_SHA256_S4':self.R.s4digest(sorted(a['Train_IDs'])),
                    'Validation_Order_SHA256':self.R.digest(a['Validation_IDs']),
                    'Outer_Heldout_Order_SHA256':self.R.digest(held),'Calibration_Heldout_Order_SHA256':self.R.digest(a['Calibration_Heldout_IDs']),
                    'Threshold_Heldout_Order_SHA256':self.R.digest(a['Threshold_Heldout_IDs']),
                    'Membership_Verification':'PASS','Predictive_Execution':'NOT_RUN'})
            for k in range(4):
                t=next(t for t in layers['THRESHOLD'] if t['Fold_Zero_Based']==k)
                self.calibrator_crosswalk.append({'Unit_ID':uid,'Role':'THRESHOLD_SIGMOID','Stage':'CALIBRATOR','k':k,'Training_N':len(t['Train_IDs']),
                    'Training_Order_SHA256':self.R.digest(t['Train_IDs']),'Forbidden_Threshold_Order_SHA256':self.R.digest(t['Validation_IDs']),
                    'Model_Seed':'NOT_APPLICABLE_DETERMINISTIC_SIGMOID','Random_State':'NOT_APPLICABLE','Execution_Status':'NOT_RUN'})
            self.calibrator_crosswalk.append({'Unit_ID':uid,'Role':'FINAL_SIGMOID','Stage':'CALIBRATOR','k':9,'Training_N':len(root),'Training_Order_SHA256':self.R.digest(root),
                'Forbidden_Threshold_Order_SHA256':self.R.digest([]),'Model_Seed':'NOT_APPLICABLE_DETERMINISTIC_SIGMOID','Random_State':'NOT_APPLICABLE','Execution_Status':'NOT_RUN'})
        # Original outer holdouts cover each eligible source employee once per repetition and procedure.
        for proc in sorted({r['Procedure_ID'] for r in self.base}):
            selected=[u for u in self.base if u['Procedure_ID']==proc];co='IBM' if selected[0]['Source_Domain']=='IBM' else 'HR_Primary'
            for rep in [1,2,3]:
                held=[i for u in selected if u['Fit_Scope']=='OUTER_SOURCE_REFIT' and int(u['Repetition'])==rep for i in self.scopes[u['Unit_ID']][1]]
                need(Counter(held)==Counter(self.labels[co].keys()),'Inherited outer validation coverage differs '+proc)
        self.crosswalk_pin=self.put(self.dirs['bind']/'Supplementary_Nonlinear_S5_Execution_Membership_Crosswalk_v1.csv',cb(self.layer_crosswalk+self.calibrator_crosswalk))
        self.counts['Base_Units']=len(self.base);self.counts['Outer_Units']=120;self.counts['Full_Source_Units']=8
        self.counts['Base_Model_Layer_Slots']=len(self.layer_crosswalk);self.counts['Calibrator_Slots']=len(self.calibrator_crosswalk)
        self.authority_crosswalk=self.save(self.dirs['gov']/'Supplementary_Nonlinear_S5_Authority_Crosswalk_v1.json',{
            'Original_Plan':self.plan_pin,'Historical_Decisions':self.s2['Decisions'],'Current_Stopping_Clarification':self.current_decision,
            'S2_Register_Sources':{k:v['Pin'] for k,v in self.registers.items()},'S3':self.cfg['S3_Receipt'],'S4':self.cfg['S4_Completion'],
            'S4_Implementation':self.s4binding,'Source_Cohort_Outcomes_Use':'Only existing-cohort identity and class-support/stratified stopping membership construction; no external metrics inspected',
            'Original_Membership_Archive':self.membership_pin,'No_Original_Folds_Regenerated':True})
        return {'Units':128,'Outer_Units':120,'Full_Source_Units':8,'Base_Model_Layers':len(self.layer_crosswalk),'Calibrator_Slots':len(self.calibrator_crosswalk),
                'Source_N':{c:len(y) for c,y in self.labels.items()},'Class_Counts':{c:dict(Counter(y.values())) for c,y in self.labels.items()},'Crosswalk':self.crosswalk_pin,'Inherited_Folds_Regenerated':0}
    def stopping_stage(self):
        self.stops={};self.stop_audits=[];self.stop_for_layer={};self.stop_records=[]
        for unit in self.base:
            uid=unit['Unit_ID'];source=unit['Source_Domain'];co='IBM' if source=='IBM' else 'HR_Primary';labels=self.labels[co]
            for a in self.unit_layers[uid]:
                if a['Stage']==10:continue
                entropy=self.R.stop_entropy(source,unit['Source_Target'],unit['Nested_Scope_s'],a['Stage'],a['i'],a['k'],a['j'])
                parent=a['Train_IDs'];key=self.R.digest({'Entropy':entropy,'Ordered_Parent':parent})
                if key not in self.stops:
                    train,stop,counts=self.R.stopping_split(parent,labels,entropy,self.np)
                    repeat,restop,_=self.R.stopping_split(parent,labels,entropy,self.np)
                    need(train==repeat and stop==restop,'Stopping membership deterministic regeneration differs')
                    rev_train,rev_stop,_=self.R.stopping_split(list(reversed(parent)),labels,entropy,self.np)
                    need(set(train)==set(rev_train) and set(stop)==set(rev_stop),'Sorted-ID class sampler depends on incoming row order')
                    forbidden=set(a['Outer_Heldout_IDs'])|set(a['Calibration_Heldout_IDs'])|set(a['Threshold_Heldout_IDs'])
                    need(not (set(train)|set(stop))&forbidden,'Forbidden stopping row; no split relaxation')
                    record={'Stopping_ID':'STOP_'+key,'Source_Cohort':co,'Source_Domain':source,'Source_Target':unit['Source_Target'],'Scope_s':int(unit['Nested_Scope_s']),
                        'Stage':a['Stage'],'i':a['i'],'k':a['k'],'j':a['j'],'Entropy':entropy,
                        'RNG':'PCG64 initialized directly from SeedSequence; no intermediate uint32 model-seed reduction',
                        'Parent_IDs':parent,'Pilot_Training_IDs':train,'Stopping_Validation_IDs':stop,
                        'Parent_Order_SHA256_D0':self.R.digest(parent),'Parent_Set_SHA256_S4':self.R.s4digest(sorted(parent)),
                        'Pilot_Training_Order_SHA256_D0':self.R.digest(train),'Stopping_Order_SHA256_D0':self.R.digest(stop),
                        'Pilot_Training_Order_SHA256_S4':self.R.s4digest(train),'Stopping_Order_SHA256_S4':self.R.s4digest(stop),
                        'Class_Counts':counts,'Class_Permutation_Order':[0,1],'Initial_ID_Order':'sorted canonical strings within class',
                        'Stored_Output_Order':'original permitted parent order','Forbidden_Overlap_N':0,
                        'Decision':self.current_decision,'Membership_Status':'GENERATED_VERIFIED_NO_PREDICTIVE_FIT'}
                    self.stops[key]=record;self.stop_records.append(record)
                record=self.stops[key]
                forbidden=set(a['Outer_Heldout_IDs'])|set(a['Calibration_Heldout_IDs'])|set(a['Threshold_Heldout_IDs'])
                need(not (set(record['Pilot_Training_IDs'])|set(record['Stopping_Validation_IDs']))&forbidden,'Shared stop plan violates this fit containment')
                layerkey=(uid,a['Stage'],a['i'],a['k'],a['j']);need(layerkey not in self.stop_for_layer,'Duplicate stopping role')
                self.stop_for_layer[layerkey]=record
                self.stop_audits.append({'Unit_ID':uid,'Family':unit['Family_Code'],'Configuration':unit['Configuration'],'Stage':a['Stage'],'i':a['i'],'k':a['k'],'j':a['j'],
                    'Stopping_ID':record['Stopping_ID'],'Parent_N':len(parent),'Pilot_Training_N':len(record['Pilot_Training_IDs']),'Stopping_N':len(record['Stopping_Validation_IDs']),
                    'Class_Counts':json.dumps(record['Class_Counts'],sort_keys=True),'Parent_Order_SHA256':record['Parent_Order_SHA256_D0'],
                    'Pilot_Training_Order_SHA256':record['Pilot_Training_Order_SHA256_D0'],'Stopping_Order_SHA256':record['Stopping_Order_SHA256_D0'],
                    'Entropy':json.dumps(entropy),'Intentional_Sharing':'family/configuration/weight excluded; exact parent+entropy identity required',
                    'Outer_Overlap_N':0,'Calibration_Heldout_Overlap_N':0,'Threshold_Heldout_Overlap_N':0,'Status':'PASS','Execution_Status':'NOT_RUN'})
        need(len(self.stop_audits)==128*20,'Required 2560 stopping-role coverage incomplete')
        # Negative support fixture: no source employees or predictive fitting.
        tiny={f'SYN_SUPPORT_{c}_{j}':c for c in [0,1] for j in range(3)}
        try:self.R.stopping_split(list(tiny),tiny,[20261116,1,1,100,31,9,9,9,40],self.np)
        except ValueError as exc:need('STOPPING_SUPPORT_INFEASIBLE' in str(exc),'Unexpected support-guard exception')
        else:raise ValueError('Infeasible class support was not rejected')
        self.stop_pin=self.put(self.dirs['bind']/'Supplementary_Nonlinear_S5_Stopping_Pilot_Memberships_v1.jsonl.gz',gzlines(self.stop_records),private=True)
        decoded=[json.loads(line) for line in gzip.decompress(Path(self.stop_pin['Path']).read_bytes()).decode().splitlines()]
        need(len(decoded)==len(self.stop_records) and all({k:v for k,v in r.items() if k!='Analysis_Label'}==s for r,s in zip(decoded,self.stop_records)),'Stopping membership saved read-back differs')
        self.stop_audit_pin=self.put(self.dirs['out']/'Supplementary_Nonlinear_S5_Stopping_Pilot_Audit_v1.csv',cb(self.stop_audits))
        self.counts['Stopping_Role_Slots']=len(self.stop_audits);self.counts['Unique_Stopping_Plans']=len(self.stop_records)
        return {'Role_Slots':len(self.stop_audits),'Unique_Memberships':len(self.stop_records),'Mandatory_Role_Coverage':'2560/2560','Memberships':self.stop_pin,'Audit':self.stop_audit_pin,
                'Infeasible_Support_Stops':0,'Synthetic_Infeasibility_Guard':'PASS','Source_Only_Overlap_Count':0,'Inactive_Conditional_Memberships_Generated':False}
    def seeds_stage(self):
        manifest=[];routes={};seen_id=set();integer_entropies=defaultdict(set);share=defaultdict(list)
        for unit in self.base:
            uid=unit['Unit_ID'];f=unit['Family_Code'];domain=unit['Source_Domain'];s=int(unit['Nested_Scope_s']);catalog=self.catalogs[(f,domain)]
            catpin=self.catalog_pins[f+'_'+domain];routes[uid]={'FINAL':[],'THRESHOLD':{str(k):[] for k in range(4)}}
            for a in self.unit_layers[uid]:
                choices=catalog if a['Stage']==10 else [{'Candidate_ID':'PENDING_SOURCE_ONLY_SELECTION','Base_Candidate_Ordinal':0,'Weighting':'PENDING_SOURCE_ONLY_SELECTION'}]
                for candidate in choices:
                    entropy=self.R.model_entropy(f,domain,unit['Source_Target'],s,a['Stage'],a['i'],a['k'],a['j'],candidate['Base_Candidate_Ordinal'])
                    seed=self.R.model_seed(entropy,self.np);entropy_text=json.dumps(entropy,separators=(',',':'));integer_entropies[seed].add(entropy_text)
                    stop=None if a['Stage']==10 else self.stop_for_layer[(uid,a['Stage'],a['i'],a['k'],a['j'])]
                    kinds=['CANDIDATE_MODEL'] if a['Stage']==10 else ['STOPPING_PILOT_MODEL','FIXED_ITERATION_REFIT_MODEL']
                    for kind in kinds:
                        ids=a['Train_IDs'] if kind!='STOPPING_PILOT_MODEL' else stop['Pilot_Training_IDs']
                        validation=a['Validation_IDs'] if a['Stage']==10 else stop['Stopping_Validation_IDs'] if kind=='STOPPING_PILOT_MODEL' else []
                        identity={'Unit_ID':uid,'Procedure_ID':unit['Procedure_ID'],'Family':f,'Direction':unit['Direction'],'Source_Domain':domain,
                            'Source_Target':unit['Source_Target'],'External_Target':unit['External_Target'],'Configuration':unit['Configuration'],
                            'Compensation':unit['Compensation'],'Fit_Scope':unit['Fit_Scope'],'Scope_s':s,
                            'Repetition':unit['Repetition'],'Outer_Fold':unit['Outer_Fold'],
                            'Stage':a['Stage'],'Role':a['Role'],'i':a['i'],'k':a['k'],'j':a['j'],'Fit_Kind':kind,
                            'Candidate_ID':candidate['Candidate_ID'],'Base_Candidate_Ordinal':candidate['Base_Candidate_Ordinal'],'Weighting':candidate['Weighting'],
                            'Model_Seed':seed,'Entropy':entropy_text,'Training_N':len(ids),'Training_Order_SHA256':self.R.digest(ids),
                            'Validation_Order_SHA256':self.R.digest(validation),'Parent_Set_SHA256_S4':self.R.s4digest(sorted(a['Train_IDs'])),
                            'Catalog_SHA256':catpin['SHA256'],'Core_Contract_SHA256':self.core_contract['SHA256'],
                            'Code_Identity_Set_SHA256':self.R.digest(self.code),'Environment_SHA256':self.environment_record['SHA256'],
                            'Input_SHA256':self.input_pins[domain+'_'+unit['Configuration']]['SHA256'],'Inherited_Memberships_SHA256':self.membership_pin['SHA256'],
                            'Stopping_ID':stop['Stopping_ID'] if stop else 'NOT_APPLICABLE_INNER_VALIDATION_IS_STOPPING',
                            'S5_Run_ID':self.id,'Execution_Status':'NOT_RUN',
                            'Final_Fit_Identity_Status':'PLANNED_TEMPLATE; bind final frozen spec and actual selected candidate/state before fitting/commit'}
                        iid=self.R.digest(identity);need(iid not in seen_id,'Planned full identity collision')
                        seen_id.add(iid);identity['Planned_Fit_Identity_SHA256']=iid
                        identity['Intentional_Seed_Sharing_Group']=self.R.digest(entropy)
                        share[identity['Intentional_Seed_Sharing_Group']].append(iid);manifest.append(identity)
                    if a['Stage']!=10:
                        branch=routes[uid]['FINAL'] if a['Stage'] in [30,31] else routes[uid]['THRESHOLD'][str(a['k'])]
                        branch.append({'Parent_Set_SHA256_S4':self.R.s4digest(sorted(a['Train_IDs'])),'Seed':seed,'Stage':a['Stage'],'j':a['j'],'Stopping_ID':stop['Stopping_ID']})
            if len(manifest)%2000<200:print('Prepared seed assignments through:',uid,flush=True)
        conflicts=[{'Model_Seed':seed,'Different_Entropy_Count':len(values),'Entropies':json.dumps(sorted(values)),'Resolution':'UNRESOLVED; do not change registered seeds automatically'} for seed,values in integer_entropies.items() if len(values)>1]
        self.seed_collision_pin=self.put(self.dirs['out']/'S5_Seed_Collision_Audit.csv',cb(conflicts,['Model_Seed','Different_Entropy_Count','Entropies','Resolution']))
        need(not conflicts,'Accidental integer-seed collision across distinct entropy tuples; prospective resolution needed')
        expected=sum(int(u['Candidate_Count'])*4+40 for u in self.base)
        need(len(manifest)==expected==23552,'Planned native-fit seed manifest does not match accepted workload')
        for unit,branch in routes.items():
            for rr in [branch['FINAL'],*branch['THRESHOLD'].values()]:
                need(len(rr)==4 and len({r['Parent_Set_SHA256_S4'] for r in rr})==4,'Missing/ambiguous calibration-fold seed route '+unit)
                need({r['j'] for r in rr}=={0,1,2,9},'Calibrated base-seed routing lacks registered j indices')
        self.seed_manifest=manifest;self.routes=routes
        self.seed_pin=self.put(self.dirs['gov']/'Supplementary_Nonlinear_S5_Seed_Assignment_Manifest_v1.csv',cb(manifest))
        self.routes_pin=self.save(self.dirs['impl']/'Supplementary_Nonlinear_S5_Calibration_Seed_Routes_v1.json',{
            'Routes':routes,'Contract':'Each sklearn clone resolves model seed from the exact actual permitted training ID set; no single shared estimator seed across different j folds',
            'Compatibility_Status':'NOT_RUN_S6_REQUIRED','Training_Release':False})
        self.counts['Planned_Candidate_Native_Fits']=sum(int(u['Candidate_Count'])*4 for u in self.base)
        self.counts['Planned_Postselection_Native_Fits']=128*40;self.counts['Planned_Total_Native_Fits']=len(manifest)
        self.counts['Planned_Sigmoid_Fits']=128*5
        self.identity_template=self.save(self.dirs['impl']/'S5_Final_Checkpoint_Identity_Template.json',{
            'Planned_Manifest':self.seed_pin,'Core_Contract':self.core_contract,
            'Before_Execution_Resolve':['Exact final frozen execution specification Path/SHA256','selected source-only candidate ID and settings hash','actual model/preprocessing/stopping state hashes','actual source/external prediction identities and streams'],
            'Successful_Resume_Only':'Per-unit atomic commit with complete required payload hashes and matching scientific/code/environment/input/fold/catalog/seed identities',
            'No_Checkpoints_Created_By_S5':True,'Source_Heldout_And_External_Must_Remain_Separate':True})
        return {'Seed_Manifest':self.seed_pin,'Calibration_Seed_Routes':self.routes_pin,'Planned_Fits':len(manifest),
                'Unique_Entropy_Keys':sum(len(v) for v in integer_entropies.values()),'Unexpected_Integer_Seed_Collisions':0,
                'Planned_Identity_Collisions':0,'Weights_And_Pilot_Refit_Sharing':'Explicit same entropy; complete fit identities remain distinct',
                'Future_Selection_Scores_And_Candidates':'NOT_RUN'}

    def consistency(self):
        checks=[]
        def test(cid,condition,observed,reason):
            checks.append({'Check_ID':cid,'Status':'PASS' if condition else 'FAIL','Observed':json.dumps(observed,sort_keys=True),'Failure_Reason':'' if condition else reason})
        test('BASE_SCOPE',len(self.base)==128 and len({u['Procedure_ID'] for u in self.base})==8,self.counts,'Eight procedures and128 units required')
        test('OUTER_SCHEDULE',all(sum(u['Procedure_ID']==p and u['Fit_Scope']=='OUTER_SOURCE_REFIT' for u in self.base)==15 for p in {u['Procedure_ID'] for u in self.base}),{'Outer_Units':120,'Repetitions':3,'Folds':5},'Missing15-refit procedure schedule')
        test('FULL_SOURCE_AND_PROTOTYPES',sum(u['Fit_Scope']=='FULL_SOURCE' for u in self.base)==8 and {'CB01','LG01'}<={u['Procedure_ID'] for u in self.base if u['Fit_Scope']=='FULL_SOURCE'},
             {'Full_Source_Units':8,'Prototypes':['CB01','LG01'],'Additional_Prototype_Units':0},'Prototypes must be reused within eight full-source units')
        test('NO_INDEPENDENT_RETRAINING_REPEATS',not any('RPT_' in u['Unit_ID'] for u in self.exp),{'Extra_Independent_Repeat_Units':0},'Rejected independent repeat reintroduced')
        test('INACTIVE_CONDITIONAL_SCOPE',sum(u['Activation_Rule']!='ALWAYS' and u['Fit_Scope']=='FULL_SOURCE' for u in self.exp)==40 and sum(u['Fit_Scope']=='FULL_SOURCE_EXTERNAL_REUSE' for u in self.exp)==24,
             {'Maximum_Additional_Full_Source_Fits':40,'Maximum_Reuse_Evaluations':24,'Additional_Outer_Units':0,'Activation':'NOT_ASSESSED'},'Conditional scope changed')
        test('CATALOG_COVERAGE',sum(map(len,self.catalogs.values()))==144 and all(len(self.catalogs[(u['Family_Code'],u['Source_Domain'])])==int(u['Candidate_Count']) for u in self.base),
             {'Four_Catalogs':4,'Candidates':144,'Base_Parameter_Combinations':72,'Reuse':'Same domain catalog across configurations/scopes'},'Catalog/unit budget mismatch')
        test('INHERITED_AND_STOPPING_COVERAGE',len(self.unit_layers)==128 and len(self.stop_audits)==2560,
             {'Units':128,'Base_Model_Layer_Slots':3072,'Calibrator_Slots':640,'Stopping_Role_Slots':2560,'Unique_Stopping_Plans':len(self.stop_records)},'Membership coverage incomplete')
        test('SEED_AND_WORKLOAD_SCOPE',len(self.seed_manifest)==23552 and all(int(u['Planned_Total_Training_Calls'])==int(u['Candidate_Count'])*4+40 for u in self.base),
             {'Planned_Candidate_Fits':18432,'Planned_Pilot_And_Fixed_Refits':5120,'Planned_Total_Native_Fits':23552,'Planned_Sigmoid_Fits':640,
              'Status':'PLANNED_ESTIMATES_NOT_OBSERVED','Observed_Scientific_Fits':0},'Workload/seed count differs from accepted method')
        test('EXACT_CALIBRATION_ROUTING',all(len(branch['FINAL'])==4 and all(len(rr)==4 for rr in branch['THRESHOLD'].values()) for branch in self.routes.values()),
             {'Required_Adapter':'Per-actual-parent seed lookup across sklearn clones','S6_Compatibility':'NOT_RUN'},'Per-fold seed assignment ambiguous')
        test('EXTERNAL_ISOLATION',all(r['Outer_Overlap_N']==r['Calibration_Heldout_Overlap_N']==r['Threshold_Heldout_Overlap_N']==0 for r in self.stop_audits),
             {'External_Performance_Inspected_For_Design':False,'Outcome_Use':'Source labels for identity and stratified membership support only','New_External_Model_Fits':0},'Prohibited membership overlap')
        test('LATER_EXECUTION_NOT_RUN',all(r['Execution_Status']=='NOT_RUN' for r in self.exp) and not getattr(self,'forbidden_operations',[]),
             {'Search':'NOT_RUN','Calibration':'NOT_RUN','Threshold_Selection':'NOT_RUN','Evaluation':'NOT_RUN','Bootstrap':'NOT_RUN','S6':'NOT_RUN'},'Unexpected scientific execution')
        self.consistency_rows=checks
        self.consistency_pin=self.put(self.dirs['out']/'Supplementary_Nonlinear_S5_Consistency_Report_v1.csv',cb(checks))
        need(all(r['Status']=='PASS' for r in checks),'S5 consistency failure; see '+self.consistency_pin['Path'])
        return {'Checks':len(checks),'All_Pass':True,'Consistency_Report':self.consistency_pin,'Registered_Scope_Unchanged':True,
                'LR_Prespecified_Primary':True,'Later_Compatibility_Checks':'S6 NOT_RUN; includes new per-fold seed-routing wrapper'}
    def preservation(self):
        changed=[]
        for name,pin in self.consumed.items():
            if not Path(pin['Path']).is_file() or fh(pin['Path'])!=pin['SHA256']:changed.append(name)
        for name,pin in self.code.items():
            if fh(pin['Path'])!=pin['SHA256']:changed.append('S5_CODE_'+name)
        need(not changed,'Consumed source identities changed '+str(changed))
        need(not getattr(self,'forbidden_operations',[]),'Forbidden predictive operation attempted in S5')
        return {'Unchanged_Consumed_References':len(self.consumed),'S5_Executable_Modules':self.code,
                'Predictive_Fit_Attempts':len(getattr(self,'forbidden_operations',[])),'Inherited_Fold_Regenerations':0,
                'Step5_Originals_Rewritten':False,'Original_74_Unavailable_Intervals':'Unmodified','Supplementary_HR_Attributes':'Counts-only decision preserved'}
    def successors_and_spec(self,freeze):
        self.successors={};now=datetime.now(timezone.utc).isoformat()
        # Preserve historical scientific dates and original statuses explicitly.
        for name,item in self.registers.items():
            rr=copy.deepcopy(item['Rows'])
            for r in rr:
                r['Historical_Register_Status']=r.get('Register_Status','')
                r['Register_Status']='S5_IMPLEMENTATION_FROZEN_S6_NOT_RUN' if freeze else 'S5_PREPARATION_INCOMPLETE_NOT_FROZEN'
                r['Source_Register_Path']=item['Pin']['Path'];r['Source_Register_SHA256']=item['Pin']['SHA256']
                r['S5_Record_Created_UTC']=now;r['S5_Current_RNG_Decision_Path']=self.current_decision['Path'];r['S5_Current_RNG_Decision_SHA256']=self.current_decision['SHA256']
                if 'Complete_ID_Binding_Status' in r:r['Complete_ID_Binding_Status']='PLANNED_TEMPLATE_COMPLETE; future selected candidate/state/S6 release still required'
                if 'Matched_LR_Comparator_Status' in r:
                    r['Historical_Matched_LR_Comparator_Status']=r['Matched_LR_Comparator_Status']
                    match=self.lr_by_unit[r['Unit_ID']]
                    r['Matched_LR_Comparator_Status']='VERIFIED_PRINCIPAL_S3_BINDING; NONLINEAR_COMPARISON_NOT_RUN' if match['Status']=='PASS' else match['Status']
                    lrpin=self.s3['Reports']['Supplementary_Nonlinear_LR_Comparison_Crosswalk_v1.csv']
                    r['Current_LR_Crosswalk_Path']=lrpin['Path'];r['Current_LR_Crosswalk_SHA256']=lrpin['SHA256']
                if 'ID_Conflict_Scan_Status' in r:
                    r['Historical_ID_Conflict_Scan_Status']=r['ID_Conflict_Scan_Status']
                    r['ID_Conflict_Scan_Status']='REGISTERED_IDS_PRESERVED; S5_PLANNED_FULL_IDENTITIES_UNIQUE'

                if 'Candidate_Catalog_Status' in r:
                    r['Historical_Candidate_Catalog_Status']=r['Candidate_Catalog_Status'];r['Candidate_Catalog_Status']='GENERATED_VERIFIED' if self.catalogs else 'NOT_GENERATED'
                    key=r.get('Family','')+'_'+r.get('Source_Domain','')
                    if key in self.catalog_pins:r['S5_Catalog_Path']=self.catalog_pins[key]['Path'];r['S5_Catalog_SHA256']=self.catalog_pins[key]['SHA256']
                if 'Observed_Status' in r:
                    r['Historical_Observed_Status']=r['Observed_Status']
                    # Different register check IDs are not blanket-promoted.
                    r['Observed_Status']='NOT_RUN'
                    r['Observed_Result']='See exact S3/S4/S5 evidence mapping; later checks remain NOT RUN'
                    if r['Phase']=='S3':
                        r['Observed_Status']='COVERED_BY_VERIFIED_S3_RECEIPT'
                        r['Observed_Evidence_Path']=self.cfg['S3_Receipt']['Path'];r['Observed_Evidence_SHA256']=self.cfg['S3_Receipt']['SHA256']
                    elif r['Phase']=='S5':
                        mapping={'S5_CATALOGS':'S5_CATALOGS','S5_STOP_MEMBERSHIPS':'S5_STOPPING_MEMBERSHIPS','S5_CONSISTENCY':'S5_CONSISTENCY'}
                        if r['Check_ID'] in mapping:
                            check=self.checks[mapping[r['Check_ID']]]
                            r['Observed_Status']=check['Status'];r['Observed_Evidence_Path']=check['Evidence_Path'];r['Observed_Evidence_SHA256']=check['Evidence_SHA256']
                        elif r['Check_ID']=='S5_FREEZE':
                            r['Observed_Status']='FINALIZATION_EVIDENCE_RECORDED_SEPARATELY'
                            r['Observed_Evidence_Path']=str(self.dirs['out']/'checks'/'S5_FREEZE.json')
                            r['Observed_Evidence_SHA256']=''
                            r['Evidence_Binding_Policy']='Actual issuance check/hash is in final consolidated verification and external delivery; excluded from its own prerequisite hashing scope'
                    elif r['Phase']=='S4':
                        r['Observed_Status']='COVERED_BY_VERIFIED_S4_RECEIPT'
                        r['Observed_Evidence_Path']=self.cfg['S4_Completion']['Path'];r['Observed_Evidence_SHA256']=self.cfg['S4_Completion']['SHA256']
                if 'Compatibility_Status' in r:
                    r['Historical_Compatibility_Status']=r['Compatibility_Status']
                    r['Compatibility_Status']='S4_BASE_OBSERVED_PASS; S6_FULL_CONFIGURATION_NOT_RUN'
                    r['S4_Observed_Receipt_Path']=self.cfg['S4_Completion']['Path']
                    r['S4_Observed_Receipt_SHA256']=self.cfg['S4_Completion']['SHA256']
                if 'Membership_Status' in r:
                    r['Historical_Membership_Status']=r['Membership_Status']
                    rule=r.get('Seed_Rule_ID','')
                    if rule.startswith('OUTER_') or rule=='AUX_MEMBERSHIPS':
                        r['Membership_Status']='EXACT_INHERITED_BINDING_VERIFIED; NOT_REGENERATED'
                        current=self.membership_pin
                    elif rule=='STOP_ENTROPY':
                        r['Membership_Status']='NEW_STOPPING_MEMBERSHIPS_GENERATED_VERIFIED; PREDICTIVE_USE_NOT_RUN'
                        current=self.stop_pin
                    elif rule=='BOOTSTRAP':
                        r['Membership_Status']='PRIOR_UNCERTAINTY_CODE_BINDING_VERIFIED; BOOTSTRAP_NOT_RUN'
                        current=self.consumed['S3_ROLE_P5_BINDING']
                    elif rule.startswith('CATALOG_'):
                        r['Membership_Status']='DETERMINISTIC_CATALOG_GENERATED; CANDIDATE_FITTING_NOT_RUN'
                        current=self.catalog_pins[rule.replace('CATALOG_','')]
                    else:
                        r['Membership_Status']='PLANNED_SEED_ASSIGNMENTS_GENERATED; PREDICTIVE_USE_NOT_RUN'
                        current=self.seed_pin
                    r['Current_S5_Binding_Path']=current['Path'];r['Current_S5_Binding_SHA256']=current['SHA256']
                if 'Generation_Status' in r:
                    r['Historical_Generation_Status']=r['Generation_Status']
                    rule=r.get('Seed_Rule_ID','')
                    r['Generation_Status']=('NOT_REGENERATED; INHERITED_BINDING_VERIFIED_ONLY' if rule=='BOOTSTRAP' else
                        'NOT_REGENERATED; INHERITED_MEMBERSHIPS_VERIFIED' if rule.startswith('OUTER_') or rule=='AUX_MEMBERSHIPS' else
                        'CATALOG_GENERATED_VERIFIED; NO_SCORING' if rule.startswith('CATALOG_') else
                        'NEW_STOPPING_SUBSETS_GENERATED_VERIFIED; NO_PREDICTIVE_USE' if rule=='STOP_ENTROPY' else
                        'PLANNED_MODEL_SEED_ASSIGNMENTS_GENERATED_VERIFIED; NO_PREDICTIVE_USE')
                if 'Execution_Use' in r:r['Execution_Use']='BLOCKED_UNTIL_S6_OBSERVED_PASS'
            output=name.replace('_v1.csv','_v2_S5.csv')
            self.successors[name]=self.put(self.dirs['gov']/'registers'/output,cb(rr))
        spec={'Version':'S5_IMPLEMENTATION_1','Status':'FROZEN_IMPLEMENTATION_S6_NOT_RUN' if freeze else 'INCOMPLETE_UNFROZEN',
              'Frozen_Plan_Composite':{'Original_Plan_Unchanged':self.plan_pin,'Scientific_Decisions':self.s2['Decisions'],
                  'Current_Implementation_Clarification':self.current_decision,'Implementation_Addendum':'This execution specification plus S5_Core_Method_Contract.json'},
              'Authority_Crosswalk':self.authority_crosswalk,'Core_Method_Contract':self.core_contract,'Rules':self.method_rules,
              'Catalogs':self.catalog_pins,'Catalog_Generation_Metadata':self.catalog_metadata,
              'Execution_Membership_Crosswalk':self.crosswalk_pin,'Inherited_Memberships':self.membership_pin,'New_Stopping_Memberships':self.stop_pin,
              'Stopping_Membership_Audit':self.stop_audit_pin,'Planned_Seed_Assignments':self.seed_pin,'Per_Parent_Calibration_Seed_Routes':self.routes_pin,
              'Final_Checkpoint_Identity_Template':self.identity_template,'Register_Successors':self.successors,
              'Tested_S4_Implementation':self.s4binding,'S5_Execution_Code':self.code,'S5_Environment':self.environment_record,
              'Planned_Estimated_Workload':self.counts,
              'Scientific_Procedures':sorted({u['Procedure_ID'] for u in self.base}),'Prototype_Reuse':{'CB01':'Full-source prototype counts within8','LG01':'Full-source prototype counts within8'},
              'Conditional_Scope':{'Extra_Full_Source_Maximum':40,'Reuse_Evaluations_Maximum':24,'Extra_Outer_Schedules':0,
                 'Status':'INACTIVE_PENDING_FUTURE_TRIGGER_EVALUATION','Rules_Source':self.plan_pin,
                 'G1':'Any registered full-source HR-Primary role: nonlinear calibrated AP minus matched LR >=0.02',
                 'G2':'Strict/Expanded calibrated AP contrasts have opposite signs between family and LR, both absolute margins >=0.01',
                 'G3':'Any registered full-source role: abs((Brier_raw-Brier_calibrated)_family - same_LR)>=0.01; narrow calibration-benefit screening',
                 'Interpretation':'Practical screening rules; not significance, equivalence or fairness standards'},
              'S6_Status':'NOT_RUN','S6_Must_Test_New_Seed_Routing_And_Full_Configuration':True,
              'Training_Released':False,'Actual_Predictive_Execution':'NOT_RUN','Current_Candidate_Scores':'NOT_RUN','Current_Selected_Thresholds':'NOT_RUN',
              'Primary_LR_Conclusion':'Preserved; supplementary model-family procedures may differ in preprocessing and weighting',
              'Original_74_Intervals':'Preserve original unavailable values and reasons','Supplementary_HR_Fairness':'Counts-only race/Hispanic-Latino/citizenship; no invented references',
              'Independent_Retraining_Repeats':0}
        self.spec_pin=self.save(self.dirs['impl']/'Supplementary_Nonlinear_S5_Execution_Specification_v1.json',spec)
        addendum=(
            '# Supplementary nonlinear S5 implementation-freeze addendum\n\n'+LABEL+'\n\n'
            'Original v3 plan and D01-D13 decisions remain unchanged. Historical NOT RUN text in that draft describes its original creation; '
            'the current implementation state is established by the exact S3/S4 evidence, S5 checks, versioned registers and this addendum.\n\n'
            'Hawraa Slaiman clarified the stopping RNG on 19 November 2026: initialize PCG64 directly from the registered SeedSequence; '
            'permute sorted class-0 IDs, then class-1 IDs. This is a current researcher implementation clarification, not original supervisor approval.\n\n'
            'Candidate identifiers use family/source/base ordinal followed by N/W; this formatting preserves the approved chronological ordinal and unweighted-then-weighted tie order. '
            'The saved generation metadata specifies the exact discrete, log-uniform and dependent-leaf RNG calls.\n\n'
            'The original S4 preprocessing is byte-preserved. The S5 routing adapter resolves each calibration clone seed using its actual permitted training-ID set. '
            'Its integration compatibility remains a mandatory S6 NOT RUN check. Neither model fitting nor a new independent retraining repeat occurs in S5.\n\n'
            'The frozen design uses eight procedures, 120 outer units and eight full-source units; the two prototypes are included in the latter eight. '
            'There are 23,552 planned native tree-fitting calls and 640 planned sigmoid fits under the base design, all estimates. Actual scientific execution is NOT RUN.\n\n'
            'The definitive machine-readable execution specification is '+self.spec_pin['Path']+'; SHA256 '+self.spec_pin['SHA256']+'.\n\n'
            'Implementation freeze does not release training. S6 must pass before any prototype; each later checkpoint must bind the final specification, '
            'actual selected candidate, state, memberships, seeds, code and environment. Do not key recovery by an integer seed alone.\n')
        self.addendum_pin=self.put(self.dirs['gov']/'Supplementary_Nonlinear_S5_Implementation_Freeze_Addendum_v1.md',addendum.encode())
    def finalize(self):
        allpass=all(self.checks.get(cid,{}).get('Status')=='PASS' for cid,_ in CHECKS)
        status={'Run_ID':self.id,'S5_Complete':allpass,'Implementation_Freeze':'ISSUED' if allpass else 'NOT_ISSUED',
                'Mandatory_Checks':list(self.checks.values()),'Blockers':[r for r in self.checks.values() if r['Status']!='PASS'],
                'Counts':self.counts,'Actual_Predictive_Fits':0,'Candidate_Scoring':'NOT_RUN','Calibration':'NOT_RUN','Threshold_Optimization':'NOT_RUN',
                'External_Evaluation':'NOT_RUN','Bootstrap':'NOT_RUN','S6_Pretraining_Release':'NOT_RUN','Substantive_Training':'NOT_RUN',
                'Scientific_Decision_Date':'2026-11-16','New_RNG_Clarification_Date':'2026-11-19',
                'Finalization_Attribution':'Hawraa Slaiman; researcher-authorized finalization, no supervisor signature or approval invented',
                'Issued_UTC':datetime.now(timezone.utc).isoformat(),'Issued_Asia_Beirut':datetime.now(ZoneInfo('Asia/Beirut')).isoformat(),
                'Consumed_Evidence':self.consumed,'Code':self.code,'Environment':getattr(self,'environment_record',self.before),
                'Catalogs':getattr(self,'catalog_pins',{}),'Stopping_Memberships':getattr(self,'stop_pin',None),
                'Seed_Manifest':getattr(self,'seed_pin',None),'Reports':{}}
        if allpass:
            self.successors_and_spec(True)
            status['Execution_Specification']=self.spec_pin;status['Register_Successors']=self.successors;status['Plan_Addendum']=self.addendum_pin
            status['Reports']['Consistency_Report']=self.consistency_pin
            method_freeze=copy.deepcopy(status)
            method_freeze['S5_Preparation_Complete']=True
            method_freeze['S5_Complete']=False
            method_freeze['Completion_Scope']='Methods frozen after actual preparation gates; overall S5 completion is established only by the later archive-verified external completion record'
            self.freeze_pin=self.save(self.dirs['gov']/'Supplementary_Nonlinear_Implementation_Freeze_Receipt_v1.json',method_freeze)
        else:
            self.freeze_pin=None
            self.save(self.dirs['gov']/'Supplementary_Nonlinear_Implementation_Freeze_Status_v1_UNISSUED.json',status)
        def verify_freeze():
            need(self.freeze_pin is not None,'Freeze remains unissued; prerequisite failure')
            data=Path(self.freeze_pin['Path']).read_bytes()
            need(hb(data)==self.freeze_pin['SHA256'],'Actual issued freeze receipt hash differs')
            observed=json.loads(data)
            need(observed['S5_Preparation_Complete'] and observed['Implementation_Freeze']=='ISSUED','Freeze receipt does not issue a consistent implementation freeze')
            return {'Freeze_Receipt':self.freeze_pin,'Researcher':'Hawraa Slaiman','S6_Released':False,'Scientific_Training':'NOT_RUN'}
        self.stage('S5_FREEZE',verify_freeze,tuple(cid for cid,_ in CHECKS))
        allpass=allpass and self.checks['S5_FREEZE']['Status']=='PASS'
        status['S5_Complete']=allpass
        status['Mandatory_Checks']=list(self.checks.values())
        status['Blockers']=[r for r in self.checks.values() if r['Status']!='PASS']
        self.verification_pin=self.put(self.dirs['out']/'Supplementary_Nonlinear_S5_Verification_Report_v1.csv',cb(list(self.checks.values())))
        status['Reports']['Verification_Report']=self.verification_pin
        progress=[{'Phase':'S1','Status':'WORKSPACE_PRESENT','Evidence':'Prior completion not re-adjudicated'},
                  {'Phase':'S2','Status':'COMPLETE_SCIENTIFIC_CHOICES' if self.checks.get('S5_AUTHORITY',{}).get('Status')=='PASS' else 'NOT_VERIFIED','Evidence':'Exact receipt'},
                  {'Phase':'S3','Status':'COMPLETE_VERIFIED' if self.checks.get('S5_AUTHORITY',{}).get('Status')=='PASS' else 'NOT_VERIFIED','Evidence':json.dumps(self.cfg['S3_Receipt'])},
                  {'Phase':'S4','Status':'COMPLETE_VERIFIED' if self.checks.get('S5_AUTHORITY',{}).get('Status')=='PASS' else 'NOT_VERIFIED','Evidence':json.dumps(self.cfg['S4_Completion'])},
                  {'Phase':'S5','Status':'COMPLETE_IMPLEMENTATION_FROZEN' if allpass else 'INCOMPLETE_UNFROZEN','Evidence':json.dumps(self.freeze_pin or self.verification_pin)}]
        progress.extend({'Phase':'S'+str(n),'Status':'NOT_STARTED','Evidence':'No automatic release/execution'} for n in range(6,13))
        self.progress_pin=self.put(self.dirs['gov']/'Supplementary_Nonlinear_Phase_Progress_Register_v1_S5.csv',cb(progress))
        status['Freeze_Receipt']=self.freeze_pin;status['Progress_Register']=self.progress_pin
        prepared=copy.deepcopy(status)
        prepared['S5_Preparation_Complete']=allpass
        prepared['S5_Complete']=False
        prepared['S5_Delivery_Completion']='PENDING_ARCHIVE_VERIFICATION; see later external completion record'
        self.preparation_pin=self.save(self.dirs['out']/'Supplementary_Nonlinear_S5_Preparation_Status_v1.json',prepared)
        # All payload contents are finalized before inventory/hash list; stdout logs remain outside these folders.
        payload=[Path(p) for p in self.products];member=lambda p:next(k for k,d in self.dirs.items() if p.is_relative_to(d))+'/'+p.relative_to(next(d for d in self.dirs.values() if p.is_relative_to(d))).as_posix()
        entries=[{'Member_Path':member(p),'Exact_Path':str(p),'SHA256':fh(p),'Bytes':p.stat().st_size,
            'Review_Inclusion':'REFERENCE_ONLY_EMPLOYEE_MEMBERSHIPS' if str(p) in self.private else 'INCLUDED'} for p in payload]
        inv_path=self.dirs['out']/'Supplementary_Nonlinear_S5_Artifact_Inventory_v1.csv'
        inv=self.put(inv_path,cb(entries))
        compact=[p for p in payload if str(p) not in self.private]+[inv_path]
        hash_path=self.dirs['out']/'S5_Payload_SHA256.json'
        hash_pin=self.save(hash_path,{'Scope':'Compact payload and inventory; excludes this list, archives and external receipt',
            'Members':[{'Member_Path':member(p),'SHA256':fh(p),'Bytes':p.stat().st_size} for p in compact]})
        include=compact+[hash_path];buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
            for p in include:
                need(p.suffix.lower() not in ['.zip','.joblib','.pkl','.gz'],'Private employee archive/model/unrelated ZIP prohibited from compact package')
                z.writestr(member(p),p.read_bytes())
        archive=self.put(self.dirs['out']/'archives'/(self.id+'_Review.zip'),buffer.getvalue())
        with zipfile.ZipFile(archive['Path']) as z:
            names=z.namelist();need(z.testzip() is None and len(names)==len(set(names))==len(include),'ZIP CRC/member count failure')
            need(set(names)=={member(p) for p in include} and all(not PurePosixPath(n).is_absolute() and '..' not in PurePosixPath(n).parts for n in names),'ZIP member/path coverage differs')
            for r in json.loads(z.read(member(hash_path)))['Members']:
                b=z.read(r['Member_Path']);need(hb(b)==r['SHA256'] and len(b)==r['Bytes'],'ZIP member hash differs '+r['Member_Path'])
        for p,r in zip(payload,entries):need(fh(p)==r['SHA256'],'Payload changed after inventory '+str(p))
        # Post-packaging completion records are outside the already-hashed payload.
        status['Archive_Verification']='PASS'
        status['Review_ZIP']=archive
        status['S5_Complete']=allpass
        status['Completed_After_Archive_Verification_UTC']=datetime.now(timezone.utc).isoformat()
        status['Preparation_Status']=self.preparation_pin
        status['Record_Scope']='POST_PACKAGING_COMPLETION; not a member of its own archive/hash scope'
        self.completion_pin=self.save(self.dirs['out']/'Supplementary_Nonlinear_S5_Completion_Status_v1.json',status)
        delivery={'Analysis_Label':LABEL,'Run_ID':self.id,'S5_Complete':allpass,'Implementation_Freeze':'ISSUED' if allpass else 'NOT_ISSUED',
            'Completion_Status':self.completion_pin,'Preparation_Status':self.preparation_pin,'Post_Packaging_Records':[self.completion_pin],'Freeze_Receipt':self.freeze_pin,'Verification_Report':self.verification_pin,
            'Inventory':inv,'Payload_Hash_List':hash_pin,'Review_ZIP':archive,'Archive_Verification':'PASS',
            'Archive_Hash_Outside_Payload':True,'S6_Pretraining_Release':'NOT_RUN','Substantive_Training':'NOT_RUN',
            'Code':self.code,'Private_Membership_References_Only':[r for r in entries if r['Review_Inclusion']!='INCLUDED']}
        self.delivery=self.save(self.dirs['out']/'S5_External_Delivery_Receipt.json',delivery)
        self.delivery_record=delivery
        self.print_status(status,delivery)
        return delivery
    def print_status(self,status,delivery):
        print('\nMANDATORY OBSERVED S5 CHECKS',flush=True)
        for row in status['Mandatory_Checks']:print(row['Check_ID'],row['Status'],row['Failure_Reason'],flush=True)
        print('CANDIDATE COUNTS:',{k:32 if k.startswith('CB') else 40 for k in status['Catalogs']},flush=True)
        print('COVERAGE AND PLANNED ESTIMATES:',json.dumps(status['Counts']),flush=True)
        print('UNRESOLVED:',json.dumps(status['Blockers']),flush=True)
        print('S5 COMPLETE:',status['S5_Complete'],'| IMPLEMENTATION FREEZE:',status['Implementation_Freeze'],flush=True)
        print('S6 PRETRAINING RELEASE: NOT RUN | SUBSTANTIVE TRAINING: NOT RUN',flush=True)
        for k in ['Execution_Specification','Freeze_Receipt','Environment','Seed_Manifest','Stopping_Memberships','Progress_Register']:
            if status.get(k):print(k,json.dumps(status[k]),flush=True)
        for k,v in status['Catalogs'].items():print('CATALOG',k,json.dumps(v),flush=True)
        for k in ['Verification_Report','Inventory','Payload_Hash_List','Review_ZIP']:print(k,json.dumps(delivery[k]),flush=True)
        receipt=self.dirs['out']/'S5_External_Delivery_Receipt.json'
        print('EXTERNAL RECEIPT',json.dumps({'Path':str(receipt),'SHA256':fh(receipt)}),flush=True)
        print('Stop after S5. Save notebook outputs. No S6 or scientific fitting was launched.',flush=True)
    def run(self):
        if self.completed:
            print('Exact finalized S5 run reused; no generation or verification repeated.')
            status=json.loads(Path(self.delivery['Completion_Status']['Path']).read_bytes());self.print_status(status,self.delivery);return self.delivery
        methods={'S5_AUTHORITY':self.authority,'S5_ENVIRONMENT':self.environment,'S5_METHODS':self.methods,'S5_CATALOGS':self.catalogs_stage,
                 'S5_INHERITED_MEMBERSHIPS':self.inherited_stage,'S5_STOPPING_MEMBERSHIPS':self.stopping_stage,'S5_SEED_MANIFEST':self.seeds_stage,
                 'S5_CONSISTENCY':self.consistency,'S5_PRESERVATION':self.preservation}
        for cid,deps in CHECKS:self.stage(cid,methods[cid],deps)
        return self.finalize()
