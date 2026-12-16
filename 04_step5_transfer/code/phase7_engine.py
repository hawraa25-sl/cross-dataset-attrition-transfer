"""Four main transfer procedures only;60 outer scopes plus4 separate full scopes."""
from phase7_common import *
import sys,base64,importlib.util,importlib.metadata as md,platform,copy,traceback,zipfile
from sklearn import get_config

CHECKS={
'P7_PREREQUISITES':'Frozen methods, completed Phases1–6, runtime, inputs and exact64-scope matrix',
'P7_P01_REUSE':'Verified full-source P01 reused without predictive fitting',
'P7_FULL_SOURCE':'Separate full-source P01–P04 completion',
'P7_OUTER_EXECUTION':'Exactly15 outer scopes per procedure and60 overall',
'P7_CONTAINMENT':'Observed registered source/inner/calibration/threshold containment',
'P7_EXTERNAL_ISOLATION':'Per-scope source procedure and label-free prediction locks before external outcome join',
'P7_PREDICTION_COVERAGE':'Employee alignment, counts, unique keys and one source-heldout prediction per repetition',
'P7_METRICS':'Saved metrics reconstructed and descriptive15-refit aggregation without pooling',
'P7_COMPENSATION':'Actual per-fit source state, range/saturation and immutable external application',
'P7_WARNINGS_RECOVERY':'Complete current-unit warnings/convergence and validated checkpoint recovery',
'P7_PRESERVATION':'Frozen inputs, memberships, earlier work and P01 preserved',
'P7_ARTIFACT_INTEGRITY':'Observed execution, report, inventory and exact artifact hash readback'}

class MainTransfer:
    def __init__(self,project,spec,code,resume='',retry=(),continue_after_failure=False,fixture=False):
        self.project=Path(project);self.spec=spec;self.fixture=fixture;self.retry=set(retry);self.continue_after_failure=continue_after_failure
        self.originals={};self.sources={};self.rows={};self.public=[];self.session_base_fits=0;self.session_reused_scopes=0;self.session_new_scopes=0;self.receipts={};self.failed={};self.spec_hash=digest(spec)
        need(hb(code)==spec['Engine_SHA256'],'Phase7 engine hash mismatch')
        for k in ['Common','Scope','Runtime','Metrics']:need(hb(base64.b64decode(spec[k+'_Base64']))==spec[k+'_SHA256'],'Executing module hash mismatch '+k)
        gov=self.project/'02_transfer_governance';gov.mkdir(exist_ok=True);self.pointer=gov/'Step5_Phase7_Execution_Pointer_v1.json'
        root=Path(resume) if resume else Path(json.loads(self.pointer.read_bytes())['Run_Folder']) if self.pointer.is_file() else None
        if root:
            need(root.resolve().is_relative_to((self.project/'14_step5_verification').resolve()),'Exact Phase7 resume path must be under14_step5_verification')
            started=json.loads((root/'Run_Started.json').read_bytes());need(started['Spec_SHA256']==self.spec_hash,'Existing Phase7 run has incompatible code/evidence/configuration; preserved, no latest fallback/restart')
            self.id=started['Run_ID'];self.out=root;self.paths={k:Path(v) for k,v in started['Folders'].items()}
        else:
            self.id='P7_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
            folders={'source':'05_source_model_refitting','strict':'06_primary_transfer_results','expanded':'07_expanded_transfer_results','compensation':'04_compensation_transformations','calibration':'10_calibration_and_thresholds','governance':'02_transfer_governance','verification':'14_step5_verification'}
            self.paths={k:self.project/v/self.id for k,v in folders.items()}
            for p in self.paths.values():p.mkdir(parents=True,exist_ok=False)
            self.out=self.paths['verification'];atomic(self.out/'Run_Started.json',jb({'Run_ID':self.id,'Spec_SHA256':self.spec_hash,'Folders':self.paths,'Scope':'P01–P04,60 outer +4 full-source; full-sourceP01 reuse','Fixture_Only':fixture}))
            atomic(self.pointer,jb({'Run_Folder':str(self.out),'Spec_SHA256':self.spec_hash,'Run_ID':self.id}))
        self.finished=(self.out/'Final_Receipt.json').is_file()
        if not self.finished:
            for k,name in [('Common','phase7_common.py'),('Scope','phase7_scope.py'),('Runtime','phase7_runtime.py'),('Metrics','phase7_metrics.py')]:self.put('code/'+name,base64.b64decode(spec[k+'_Base64']),public=True)
            self.put('code/phase7_engine.py',code,public=True);self.put('code/Phase7_Specification.json',jb(spec),public=True);self.put('code/User_Phase7_Request.txt',base64.b64decode(spec['Request_Base64']),public=True)
            need(hb(base64.b64decode(spec['Request_Base64']))==spec['Request_SHA256'],'Explicit request hash differs')
            fp=self.out/'Active_Scope_Failures.json';self.failed=json.loads(fp.read_bytes()) if fp.is_file() else {}
            self.flush()
        print('Phase7 execution:',self.out,'; exact registered pointer, no latest search',flush=True)

    def path(self,p):return Path(self.spec.get('Fixture_Path_Map',{}).get(str(p),p)) if self.fixture else Path(p)
    def bound(self,p,h,role):
        path=self.path(p);need(path.is_file(),'Missing required '+role+': '+str(path)+' expectedSHA256='+h+'; no regeneration/substitution')
        actual=sha(path);need(actual==h,'Identity conflict '+role+' at '+str(path)+' expected='+h+' observed='+actual)
        self.originals[str(path)]=actual;self.sources[role]={'Path':str(path),'Recorded_Path':str(p),'Recorded_SHA256':h,'Observed_SHA256':actual};return path.read_bytes()
    def control(self,role):pin=self.spec['Controls'][role];return self.bound(pin['Path'],pin['SHA256'],role)
    def put(self,rel,b,folder='verification',public=False):
        p=immutable(self.paths[folder]/rel,b)
        if public and str(p) not in self.public:self.public.append(str(p))
        return p
    def module(self,p,key,alias=None):
        s=importlib.util.spec_from_file_location(key,p);m=importlib.util.module_from_spec(s);sys.modules[key]=m
        old=sys.dont_write_bytecode;sys.dont_write_bytecode=True
        try:s.loader.exec_module(m)
        finally:sys.dont_write_bytecode=old
        if alias:sys.modules[alias]=m
        return m
    def stage(self,cid,fn,depends=()):
        if self.finished:print(cid,'ALREADY_COMPLETE; no execution',flush=True);return
        blocked=[k for k in depends if self.rows.get(k,{}).get('Status')!='PASS'];status='BLOCKED' if blocked else 'FAIL'
        try:need(not blocked,'Prerequisites not PASS: '+','.join(blocked));observed=fn() or {};status='PASS'
        except Exception as exc:observed={'Failure_Reason':str(exc),'Traceback':traceback.format_exc()}
        p=self.out/'checks'/(cid+'.json');obj={'Check_ID':cid,'Status':status,'Observed':observed,'At':utc()};atomic(p,jb(obj));obj['Evidence']=ref(p);self.rows[cid]=obj;self.public.append(str(p));self.flush();print(cid,status,observed.get('Failure_Reason',''),flush=True)
    def flush(self):
        rows=[]
        for cid,title in CHECKS.items():
            r=self.rows.get(cid,{});rows.append({'Check_ID':cid,'Domain':'PHASE7_MAIN_TRANSFER','Check':title,'Expected':'Observed required evidence passes; no missing units omitted','Observed':json.dumps(r.get('Observed',{'Reason':'Not run'}),default=str),'Status':r.get('Status','NOT_RUN'),'Evidence_File':r.get('Evidence',{}).get('Path',''),'Comments':r.get('Observed',{}).get('Failure_Reason',''),'Evidence_SHA256':r.get('Evidence',{}).get('SHA256',''),'Checked_At_UTC':r.get('At','')})
        for name in ['PHASE8_DEGRADATION_UNCERTAINTY','COMPENSATION_AND_TARGET_SENSITIVITIES','FAIRNESS_ABLATIONS_OTHER_FAMILIES','TECHNICAL_REPEATS','FINAL_VERIFICATION']:
            rows.append({'Check_ID':name,'Domain':'LATER_SEPARATE','Check':name,'Expected':'Separately authorized later execution','Observed':'Not executed in Phase7','Status':'NOT_RUN','Evidence_File':'','Comments':'Excluded from Phase7 completion','Evidence_SHA256':'','Checked_At_UTC':''})
        atomic(self.out/'Step5_Verification_Report.csv',csvbytes(rows))

    def preflight(self):
        need(self.fixture or ('google.colab' in sys.modules and Path('/content/drive/MyDrive').is_dir()),'Actual mounted Colab required')
        self.plan=self.control('FROZEN_PLAN');receipt=json.loads(self.control('FREEZE_RECEIPT'));commit=json.loads(self.control('FREEZE_COMMIT'))
        need(hb(self.plan)==self.spec['Plan_SHA256']==receipt['Selected_Plan_SHA256'] and commit['Status']=='VERIFIED_RESEARCHER_FREEZE','Frozen plan/receipt conflict')
        need(commit['Receipt']['SHA256']==self.spec['Controls']['FREEZE_RECEIPT']['SHA256'],'Freeze commit receipt link differs')
        self.prior_progress=self.control('P6_PROGRESS');progress=readcsv(self.prior_progress);need(len(progress)==13 and all(progress[i]['Status'].startswith('COMPLETE') for i in range(6)),'Phases1–6 not complete')
        p6=json.loads(self.control('P6_SUMMARY'));p6report=readcsv(self.control('P6_REPORT'));need(p6['Phase6_Complete'] and p6['P01_Status']=='EXECUTED_VERIFIED' and len([r for r in p6report if r['Domain']=='PHASE6_P01' and r['Status']=='PASS'])==18,'Verified P01 evidence not complete');self.p6summary=p6
        for phase,key,expected,n in [('P2','Phase2_Status','COMPLETE_INPUT_VERIFICATION',11),('P3','Phase3_Status','COMPLETE_FEATURE_ALIGNMENT',10),('P4','Phase4_Status','COMPLETE_IMPLEMENTATION_VERIFICATION',14),('P5','Phase5_Status','COMPLETE_PRETRAINING_VERIFICATION',10)]:
            summary=json.loads(self.control(phase+'_SUMMARY'));report=readcsv(self.control(phase+'_REPORT'));need(summary[key]==expected and len(report)==n and all(r['Status']=='PASS' for r in report),'Prior completion conflict '+phase)
        for role,pin in json.loads(self.control('P5_CONSUMED')).items():self.bound(pin['Recorded_Path'],pin['Observed_SHA256'],'P5_FRESH_'+role)
        for role,rr in [('INPUT_MANIFEST','GOV_REGISTER_2'),('FEATURE_REGISTER','GOV_REGISTER_3'),('EXPERIMENT_REGISTER','GOV_REGISTER_1'),('SEED_REGISTER','GOV_REGISTER_6'),('TARGET_REGISTER','GOV_REGISTER_5'),('COMPENSATION_REGISTER','GOV_REGISTER_4'),('CHANGE_REGISTER','GOV_REGISTER_7')]:
            pin=self.spec['Controls'][role];need(any(a['Role']==rr and a['Frozen_Snapshot']['Exact_Path']==pin['Path'] and a['Frozen_Snapshot']['SHA256']==pin['SHA256'] for a in receipt['Frozen_Specification_Artifacts']),'Unbound frozen register '+role);self.control(role)
        self.inputs={r['Input_Role']:r for r in readcsv(self.control('INPUT_MANIFEST'))};self.target={r['Cohort']:r for r in readcsv(self.control('TARGET_REGISTER'))};allroles=readcsv(self.control('EXPERIMENT_REGISTER'));self.seeds=readcsv(self.control('SEED_REGISTER'))
        self.roles=[r for r in allroles if r.get('Procedure_ID') in ['P01','P02','P03','P04'] and r['Scope'] in ['FULL_SOURCE','NESTED']]
        need(len(self.roles)==64 and sum(r['Scope']=='NESTED' for r in self.roles)==60 and sum(r['Scope']=='FULL_SOURCE' for r in self.roles)==4,'Frozen required main matrix differs; no scope reduction/extension')
        cfg=json.loads(self.control('D0_MODEL_CONFIG'));self.lrsettings=cfg['LR'];self.grids=cfg['C_Grids']
        need(self.lrsettings=={'penalty':'l2','solver':'lbfgs','max_iter':5000,'class_weight':None,'tol':1e-4,'fit_intercept':True} and self.grids=={'IBM':[.001,.01,.1,1,10],'HR':[.001,.01,.1,1]},'Requested/frozen LR/grid conflict')
        need(cfg['Calibration']=={'method':'sigmoid','ensemble':False,'folds':3} and cfg['Threshold']=={'comparison':'>=','criterion':'MCC','folds':4,'ties':'higher cutoff'} and cfg['n_jobs']==cfg['threadpool_limit']==1,'Calibration/threshold/compute setting conflict')
        env=json.loads(self.control('D0_ENVIRONMENT'));actual={'Python':sys.version,'Platform':platform.platform(),'Packages':{k:md.version(k) for k in env['Pinned_Packages']},'Sklearn_Config':get_config()}
        drift={k:{'Expected':v,'Observed':actual[{'Pinned_Packages':'Packages'}.get(k,k)]} for k,v in [('Pinned_Packages',env['Pinned_Packages']),('Platform',env['Platform']),('Sklearn_Config',env['Sklearn_Config'])] if actual[{'Pinned_Packages':'Packages'}.get(k,k)]!=v}
        if sys.version.split()[0]!=env['Python'].split()[0]:drift['Python']={'Expected':env['Python'],'Observed':sys.version}
        self.put('Actual_Phase7_Environment.json',jb({**actual,'Drift':drift,'Local_Fixture_Exemption':self.fixture}),public=True);need(self.fixture or not drift,'Pinned runtime conflict; fitting blocked, no package changes')
        self.p4=json.loads(self.control('P4_BINDING'));p5=json.loads(self.control('P5_BINDING'));need(self.p4['Status']=='RELEASED_PHASE4_REPAIR' and p5['Status']=='VERIFIED_PHASE5_IMPLEMENTATION' and p5['P4_Released_Binding']==self.spec['Controls']['P4_BINDING'],'Released implementation binding conflict')
        self.memberpin=p5['Memberships'];raw=self.bound(self.memberpin['Path'],self.memberpin['SHA256'],'REGISTERED_MEMBERSHIPS');records=[json.loads(line) for line in gzip.decompress(raw).decode().splitlines()];self.members={}
        for r in records:self.members.setdefault(r['Membership_Group'],[]).append(r)
        index=readcsv(self.bound(cfg['Membership_Index']['Path'],cfg['Membership_Index']['SHA256'],'REGISTERED_FIT_INDEX'));byfit={r['Fit_ID']:r for r in index};self.layer_names={'INNER','THRESHOLD','FINAL_CALIBRATION'}|{'THRESHOLD_CALIBRATION_'+str(k) for k in range(4)}
        feature=readcsv(self.control('FEATURE_REGISTER'));self.canonical=[r['Canonical input'] for r in feature]
        need(self.canonical==['Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly','Department_Common','Job_Role_Position_Common','Satisfaction_Common','Performance_Common'],'Frozen feature names/order conflict')
        self.data_paths={}
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED','Marital_Status_Mapping_Table_v1.csv','FEATURE_DICTIONARY','Scale_Harmonization_Table_v1.csv','CORRECTION_REGISTRATION']:
            pin=self.inputs[role];self.bound(pin['Path'],pin['Recorded_SHA256'],role);self.data_paths[role]=self.path(pin['Path'])
        self.marital=readcsv(self.bound(self.inputs['Marital_Status_Mapping_Table_v1.csv']['Path'],self.inputs['Marital_Status_Mapping_Table_v1.csv']['Recorded_SHA256'],'MARITAL_MAP'))
        self._features={};self._source={};self.scopes=[]
        self.cohort_ids={}
        for co,proc in [('IBM','P01'),('HR_Primary','P03')]:
            full=next(r for r in self.roles if r['Procedure_ID']==proc and r['Scope']=='FULL_SOURCE');rr=next(r for r in self.members[full['Membership_Group']] if r['Layer']=='INNER')
            ids=rr['Parent_IDs'];need(digest(sorted(ids))==self.target[co]['Eligible_ID_Set_SHA256'],'Registered full-source eligible ID identity conflict')
            self.cohort_ids[co]=ids
        outer_rows=readcsv(self.control('OUTER_VALIDATION'));self.outer_validation={(r['Cohort'],int(r['Repetition']),int(r['Fold'])):r for r in outer_rows}
        for role in self.roles:
            proc=role['Procedure_ID'];co=role['Cohort'];cfgname=role['Feature_Configuration'];domain='IBM' if co=='IBM' else 'HR';expectedco='IBM' if proc in ['P01','P02'] else 'HR_Primary';expectedcfg='Strict' if proc in ['P01','P03'] else 'Expanded'
            need(co==expectedco and cfgname==expectedcfg and role['Representation']=='source_rank' and role['C_Rule']=='SOURCE_ONLY_SEARCH','Requested/frozen primary role conflict '+role['Fit_ID'])
            idx=byfit[role['Fit_ID']];group=role['Membership_Group'];rows=self.members[group];need(idx['Membership_Group']==group and len(rows)==23,'Membership role identity/count conflict')
            root=next(r for r in rows if r['Layer']=='INNER')['Parent_IDs'];held=rows[0]['Source_Held_Out_IDs'];need(digest(root)==idx['Source_Train_Order_SHA256'] and digest(held)==idx['Source_Held_Out_Order_SHA256'] and not set(root)&set(held),'Scope membership identity/disjointness conflict')
            s=int(role['s']);offset=int(role['Alternative_Offset']);need(offset==0,'No alternate seed roles allowed')
            scope={'Fit_Unit_ID':role['Fit_ID'],'Procedure_ID':proc,'Fit_Scope':'FULL_SOURCE' if role['Scope']=='FULL_SOURCE' else 'OUTER_SOURCE_REFIT','Source_Cohort':co,'External_Cohort':'HR_Primary' if domain=='IBM' else 'IBM','Source_Domain':domain,'External_Domain':'HR' if domain=='IBM' else 'IBM',
                'Direction':'IBM -> HR' if domain=='IBM' else 'HR -> IBM','Configuration':cfgname,'Membership_Group':group,'Membership_Path':self.memberpin['Path'],'Membership_SHA256':self.memberpin['SHA256'],'Train_IDs':root,'Heldout_IDs':held,'Train_N':len(root),'Heldout_N':len(held),
                'Source_Repetition':'NOT_APPLICABLE' if role['Scope']=='FULL_SOURCE' else int(role['Repetition']),'Source_Outer_Fold':'NOT_APPLICABLE' if role['Scope']=='FULL_SOURCE' else int(role['Outer_Fold']),'LR_Seed':53000+s,'Outer_Seed':'NOT_APPLICABLE' if role['Scope']=='FULL_SOURCE' else 42+100*(int(role['Repetition'])-1),'s':s}
            if scope['Fit_Scope']=='OUTER_SOURCE_REFIT':
                need(s==5*(scope['Source_Repetition']-1)+scope['Source_Outer_Fold']-1,'Nested source seed index conflict');ov=self.outer_validation[(co,scope['Source_Repetition'],scope['Source_Outer_Fold'])]
                need(ov['Train_SHA256']==digest(root) and ov['Test_SHA256']==digest(held),'Original outer partition applicability conflict')
            else:need(s==100 and not held,'Full-source scope conflict')
            expectedseeds={'INNER':51000+s,'THRESHOLD':54000+s,'FINAL_CALIBRATION':57000+s,**{'THRESHOLD_CALIBRATION_'+str(k):56000+10*s+k for k in range(4)},'LR_INITIALIZATION':53000+s}
            declared={r['Component']:int(r['Seed']) for r in self.seeds if r['Fit_ID']==role['Fit_ID']};need(declared==expectedseeds,'Frozen per-scope seed register conflict '+role['Fit_ID'])
            need(set(root)|set(held)==set(self.cohort_ids[co]),'Source cohort applicability conflict')
            cols=self.canonical[:4] if cfgname=='Strict' else self.canonical;need(json.loads(role['Columns'])==cols,'Role feature schema/order mismatch')
            for r in rows:
                need(r['Seed']==expectedseeds[r['Layer']] and r['Cohort']==co and r['Source_Held_Out_IDs']==held,'Saved source membership seed/heldout conflict')
                tr,va,pa=map(set,[r['Train_IDs'],r['Validation_IDs'],r['Parent_IDs']]);need(not tr&va and tr|va==pa and pa<=set(root),'Source membership containment/coverage conflict')
                # Class support was already validated in the hash-bound D0/P5
                # evidence. Read this cohort's labels only as its authorized
                # source target when executing that direction, not for setup.
            self.scopes.append(scope)
        self.scopes.sort(key=lambda r:(r['Fit_Scope']!='FULL_SOURCE',r['Procedure_ID'],str(r['Source_Repetition']),str(r['Source_Outer_Fold'])))
        for proc in ['P01','P02','P03','P04']:need(sum(s['Procedure_ID']==proc and s['Fit_Scope']=='OUTER_SOURCE_REFIT' for s in self.scopes)==15,'Required15 outer scopes missing')
        ib=self.bound(self.p4['Implementation']['Path'],self.p4['Implementation']['SHA256'],'RELEASED_PREPROCESSOR');ip=self.put('code/Released_Phase4_Features.py',ib,public=True);impl=self.module(ip,self.p4['Import_Module_Key'],'step5_p7_verified_features')
        rb=self.bound(self.p4['Source_Rank_Code']['Path'],self.p4['Source_Rank_Code']['SHA256'],'REGISTERED_SOURCE_RANK');rp=self.put('code/Registered_Source_Rank.py',rb,public=True);impl.configure_verified_source_rank(rp,self.p4['Source_Rank_Code']['SHA256'])
        self.rt=self.module(self.out/'code/phase7_runtime.py','step5_p7_runtime_'+self.spec['Runtime_SHA256'][:16]);self.met=self.module(self.out/'code/phase7_metrics.py','step5_p7_metrics_'+self.spec['Metrics_SHA256'][:16])
        self.scope_module=self.module(self.out/'code/phase7_scope.py','step5_p7_scope_'+self.spec['Scope_SHA256'][:16])
        self.execconfig={'Scope':'Four main procedures only','Full_Source_Scopes':4,'Outer_Source_Scopes':60,'P01_Full_Source':'REUSE_VERIFIED_PHASE6_ONLY','LR':self.lrsettings,'Grids':self.grids,'Calibration':cfg['Calibration'],'Threshold':cfg['Threshold'],'Phase8_AutoStart':False,'Request_SHA256':self.spec['Request_SHA256']}
        self.identity=digest({'Specification':self.spec_hash,'Config':self.execconfig,'Inputs':self.sources,'Environment':actual,'Fixture_Only':self.fixture})
        self.put('Phase7_Execution_Configuration.json',jb(self.execconfig),'governance',True);self.put('Execution_Identity.json',jb({'Identity':self.identity,'Inputs':self.sources}),public=True)
        self.matrixpath=self.put('Phase7_Required_Execution_Matrix.csv',csvbytes([self.public_scope(s) for s in self.scopes]),public=True)
        for s in self.scopes:self.load_receipt(s)
        from IPython.display import display
        print('REQUIRED EXECUTION MATRIX —60 outer scopes plus4 separate full-source scopes; no new fit has started.',flush=True);display(pd.DataFrame([self.public_scope(s) for s in self.scopes]))
        return {'Matrix':ref(self.matrixpath),'Outer_Scopes':60,'Full_Source_Scopes':4,'Memberships_Regenerated':0,'Input_Corrections_Rebuilt':False,'All_Executed_Code_Saved_Before_First_New_Fit':True}

    def features(self,domain,config):
        key=(domain,config)
        if key in self._features:return self._features[key]
        role=domain+('_STRICT' if config=='Strict' else '_EXPANDED');cols=self.canonical[:4] if config=='Strict' else self.canonical
        # External outcome columns are not parsed into feature objects.
        frame=pd.read_csv(self.data_paths[role],dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID']+cols).set_index('Row_ID');need(frame.index.is_unique and frame.index.to_series().ne('').all(),'Invalid feature employee IDs')
        frame=frame.loc[:,cols];m={r['Source category']:r['Mapping B'] for r in self.marital if r['Source dataset']==domain};need(not (set(frame.Marital_Status)-set(m)-{''}),'Unapproved marital category');frame.Marital_Status=frame.Marital_Status.map(lambda v:m[v] if v else '')
        for c in ['Age','Compensation_Raw_Monthly','Satisfaction_Common','Performance_Common']:
            if c in frame:frame[c]=pd.to_numeric(frame[c].replace('',np.nan),errors='raise').astype(float);need(not np.isinf(frame[c]).any(),'Nonfinite predictor '+c)
        need(np.isfinite(frame.Compensation_Raw_Monthly).all(),'Invalid compensation');self._features[key]=frame;return frame

    def source_data(self,cohort,config):
        key=(cohort,config)
        if key in self._source:return self._source[key]
        domain='IBM' if cohort=='IBM' else 'HR';target=self.target[cohort];column=target['Target'];role=domain+'_EXPANDED'
        labels=pd.read_csv(self.data_paths[role],dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID',column]).set_index('Row_ID')[column];eligible=labels.ne('');y=pd.to_numeric(labels.loc[eligible],errors='raise').astype(int)
        need(len(y)==int(target['Eligible_N']) and int(y.sum())==int(target['Positive_N']) and set(y)=={0,1},'Registered source target counts conflict')
        need(digest(sorted(y.index.tolist()))==target['Eligible_ID_Set_SHA256'] and digest(sorted((i,int(v)) for i,v in y.items()))==target['Target_ID_Label_SHA256'],'Source target identity conflict')
        X=self.features(domain,config).loc[y.index];self._source[key]=(X,y);return X,y
    def external_features(self,scope):return self.features(scope['External_Domain'],scope['Configuration'])
    def external_labels(self,scope,lockpath):
        need(Path(lockpath).is_file(),'External outcomes cannot be joined before source/procedure and prediction lock')
        lock=json.loads(Path(lockpath).read_bytes());need(sha(lock['Procedure']['Path'])==lock['Procedure']['SHA256'] and sha(lock['External_Master']['Path'])==lock['External_Master']['SHA256'],'Prediction lock changed before outcome join')
        domain=scope['External_Domain'];column=self.target[scope['External_Cohort']]['Target'];p=self.data_paths[domain+'_EXPANDED']
        labels=pd.read_csv(p,dtype=str,keep_default_na=False,encoding='utf-8-sig',usecols=['Row_ID',column]).set_index('Row_ID')[column]
        need(labels.index.is_unique,'Duplicate external outcome employee IDs')
        return pd.to_numeric(labels.replace('',np.nan),errors='raise')

    def public_scope(self,s):return {k:v for k,v in s.items() if k not in ['Train_IDs','Heldout_IDs']}
    def result_role(self,s):return 'strict' if s['Configuration']=='Strict' else 'expanded'
    def save_scope(self,s,name,b,kind='source',public=False):return self.put(s['Fit_Unit_ID']+'/'+name,b,self.result_role(s) if kind=='result' else kind,public)
    def stable_time(self,fit):
        p=self.paths['source']/fit/'Start_Record.json'
        if p.is_file():return json.loads(p.read_bytes())['Started_UTC']
        t=utc();atomic(p,jb({'Fit_Unit_ID':fit,'Started_UTC':t}));return t
    def prediction_records(self,s,ids,raw,cal,C,candidate,t,source_heldout=False,observed=None,origin=None):
        sv=self.target[s['Source_Cohort']]['Target'];ev=self.target[s['External_Cohort']]['Target'];thash=self.spec['Controls']['TARGET_REGISTER']['SHA256'];rows=[]
        for i,r,c in zip(ids,raw,cal):
            row={'Run_ID':self.id,'Origin_Run_ID':origin or self.id,'Procedure_ID':s['Procedure_ID'],'Fit_Unit_ID':s['Fit_Unit_ID'],'Fit_Scope':s['Fit_Scope'],'Direction':s['Direction'],
                'Source_Target_Version':s['Source_Cohort']+'::'+sv+'::'+thash,'External_Target_Version':s['External_Cohort']+'::'+ev+'::'+thash,'Configuration':s['Configuration'],'Compensation_Representation':'source_rank','Fairness_Branch':'AWARE',
                'Source_Repetition':s['Source_Repetition'],'Source_Outer_Fold':s['Source_Outer_Fold'],'Source_Row_ID' if source_heldout else 'External_Row_ID':i,
                'Uncalibrated_Probability':float(r),'Calibrated_Probability':float(c),'Selected_Source_Threshold':float(t),'Predicted_Class':int(c>=t),'Selected_Candidate_ID':candidate,'Selected_C':C,
                'Evaluation_Scope':'SOURCE_OUTER_HELD_OUT' if source_heldout else 'EXTERNAL_MASTER_LABEL_FREE','Prediction_Comparison':'>=','Raw_Role':'PROBABILITY_COMPARATOR_NO_RAW_CUTOFF'}
            row['Evaluation_Target_Version']=row['Source_Target_Version'] if source_heldout else row['External_Target_Version']
            if observed is not None:row['Observed_Target']=int(observed.loc[i])
            rows.append(row)
        return rows

    def metric_records(self,s,frame,evaluation):
        out=[];need(frame.Observed_Target.notna().all(),'Evaluation labels missing')
        for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
            t=float(frame.Selected_Source_Threshold.iloc[0]);m=self.met.evaluate(frame.Observed_Target.to_numpy(int),frame[col].to_numpy(float),t if stream=='CALIBRATED_PRINCIPAL' else None)
            reasons={k:'Undefined required metric denominator' for k,v in m.items() if v is None};out.append({**self.public_scope(s),'Evaluation_Scope':evaluation,'Stream':stream,'Selected_C':float(frame.Selected_C.iloc[0]),'Selected_Source_Threshold':t,**m,'Undefined_Metric_Reasons':json.dumps(reasons)})
        return out

    def progress(self,s,stage):
        counts={p:sum(r['Procedure_ID']==p and r['Scope']['Fit_Scope']=='OUTER_SOURCE_REFIT' for r in self.receipts.values()) for p in ['P01','P02','P03','P04']}
        message={'Procedure':s['Procedure_ID'],'Fit_Unit_ID':s['Fit_Unit_ID'],'Scope':s['Fit_Scope'],'Repetition':s['Source_Repetition'],'Outer_Fold':s['Source_Outer_Fold'],'Current_Stage':stage,'Completed_Outer':sum(counts.values()),'Required_Outer':60,'Per_Procedure':counts}
        atomic(self.out/'Live_Progress.json',jb(message));print(s['Fit_Unit_ID'],s['Fit_Scope'],'r=',s['Source_Repetition'],'f=',s['Source_Outer_Fold'],stage,'| outer',sum(counts.values()),'/60',flush=True)

    def receipt_path(self,fit):return self.out/'scopes'/(fit+'.json')
    def receipt_files(self,r):
        keys=['Procedure','External_Master','External_Evaluation','Source_Heldout','Metrics_File','Component_Index','Audit','Warnings','Lock']
        return [r[k] for k in keys if r.get(k)]
    def load_receipt(self,s):
        if s['Fit_Unit_ID'] in self.receipts:return self.receipts[s['Fit_Unit_ID']]
        p=self.receipt_path(s['Fit_Unit_ID'])
        if not p.is_file():return None
        r=json.loads(p.read_bytes());need(r['Status']=='VERIFIED_COMPLETE' and r['Execution_Identity']==self.identity and r['Scope']==self.public_scope(s),'Prior scope receipt incompatible '+s['Fit_Unit_ID'])
        for pin in self.receipt_files(r):need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Completed scope artifact changed '+pin['Path'])
        need(r['Technical_Checks'] and all(r['Technical_Checks'].values()),'Prior scope checks not all passed');self.receipts[s['Fit_Unit_ID']]=r;self.session_reused_scopes+=1
        for key in ['Procedure','Metrics_File','Audit','Warnings','Lock']:
            if r.get(key):self.public.append(r[key]['Path'])
        for name in ['Source_Search_Folds.csv','Source_Candidate_Summary.json']:
            p=self.paths['source']/s['Fit_Unit_ID']/name
            if p.is_file():self.public.append(str(p))
        return r
    def commit_scope(self,s,r):
        r.update(Status='VERIFIED_COMPLETE',Execution_Identity=self.identity);p=self.receipt_path(s['Fit_Unit_ID']);immutable(p,jb(r));self.receipts[s['Fit_Unit_ID']]=r
        self.failed.pop(s['Fit_Unit_ID'],None);atomic(self.out/'Active_Scope_Failures.json',jb(self.failed))
        atomic(self.out/'Scope_Completion_Status.csv',csvbytes(self.status_rows()));return r
    def status_rows(self):
        rows=[]
        for s in getattr(self,'scopes',[]):
            fit=s['Fit_Unit_ID'];r=self.receipts.get(fit);rows.append({**self.public_scope(s),'Status':'VERIFIED_COMPLETE' if r else 'FAILED' if fit in self.failed else 'PENDING',
                'Origin':r['Origin'] if r else '', 'Selected_C':r.get('Selected_C','') if r else '', 'Source_Threshold':r.get('Source_Threshold','') if r else '',
                'Base_Fits':r.get('Base_Fits',0) if r else 0,'Warning_Count':r.get('Warning_Count',0) if r else 0,'Failure':self.failed.get(fit,'')})
        return rows

    def reuse_p01(self):
        s=next(s for s in self.scopes if s['Fit_Unit_ID']=='P01');cached=self.load_receipt(s)
        config=json.loads(self.control('P6_CONFIG'));procedure=json.loads(self.control('P6_PROCEDURE'));selection=json.loads(self.control('P6_SELECTED_C'));threshold=json.loads(self.control('P6_THRESHOLD'))
        need(config['Features']==self.canonical[:4] and config['LR']==self.lrsettings and config['C_Grid']==self.grids['IBM'] and config['LR_Seed']==s['LR_Seed'] and config['Compensation']=='source_rank' and config['Memberships']==self.memberpin,'P6 full-source P01 method/schema/seed/membership differs; no silent retraining')
        need(config['P4_Binding']==self.spec['Controls']['P4_BINDING'] and config['P5_Binding']==self.spec['Controls']['P5_BINDING'],'P6 released implementation evidence differs')
        priorinputs=json.loads(self.control('P6_INPUT_IDENTITIES'))
        for role in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
            need(priorinputs[role]['Recorded_Path']==self.inputs[role]['Path'] and priorinputs[role]['Observed_SHA256']==self.inputs[role]['Recorded_SHA256'],'P6 input no longer matches current main procedure '+role)
        index=json.loads(self.control('P6_CHECKPOINT_INDEX'));need(len(index)==26 and all(r['Status']=='COMMITTED' for r in index.values()),'P6 complete component checkpoints missing')
        base_count=0
        for unit,entry in index.items():
            commitbytes=self.bound(str(Path(entry['Attempt'])/'Commit.json'),entry['Commit_SHA256'],'P6_COMMIT_'+unit);commit=json.loads(commitbytes)
            need(commit['Context_SHA256']==entry['Context_SHA256'],'P6 checkpoint context differs')
            metadata=None
            for pin in commit['Files']:
                b=self.bound(pin['Path'],pin['SHA256'],'P6_COMPONENT_'+unit+'_'+Path(pin['Path']).name)
                if Path(pin['Path']).name=='Unit_Metadata.json':metadata=json.loads(b)
            need(metadata and metadata['Context_SHA256']==entry['Context_SHA256'] and metadata['External_Labels_Available_To_Fit'] is False,'P6 required metadata unavailable')
            base_count+=metadata['Actual_Base_Fits']
            if unit in ['FINAL_RAW','FINAL_CALIBRATED']:
                need(metadata['Parent_IDs']==s['Train_IDs'] and metadata['Eligible_Converged'] and float(metadata['C'])==float(selection['Selected_C']),'P6 full-source scope/C mismatch')
                need(metadata['Actual_Final_Base_LR_State']['Parameters']=={'C':float(selection['Selected_C']),'random_state':s['LR_Seed'],**self.lrsettings},'P6 actual fitted LR settings differ')
        need(base_count==41,'P6 source fitting coverage differs')
        # Bound original locked predictions/joins are reused, not re-predicted.
        master=pd.read_csv(io.BytesIO(self.control('P6_EXTERNAL_PREDICTIONS')),float_precision='round_trip').set_index('Row_ID')
        evaluation=pd.read_csv(io.BytesIO(self.control('P6_EVALUATION_JOIN')),float_precision='round_trip').set_index('Row_ID')
        lock=json.loads(self.control('P6_PREDICTION_LOCK'));join=json.loads(self.control('P6_OUTCOME_JOIN'))
        need(lock['External_Predictions']==self.spec['Controls']['P6_EXTERNAL_PREDICTIONS'] and join['Evaluation_Join']==self.spec['Controls']['P6_EVALUATION_JOIN'],'P6 prediction/evaluation hash link differs')
        need(set(evaluation.index)<=set(master.index) and len(master)==len(self.features('HR','Strict')),'P6 prediction applicability differs')
        C=float(selection['Selected_C']);candidate=int(selection['Candidate']['Candidate_ID']);t=float(threshold['Selected_Threshold'])
        need(C==float(self.p6summary['Selected_C']) and t==float(self.p6summary['Source_Threshold']) and procedure['C']==C and procedure['Threshold']==t,'P6 choices differ across saved records')
        need(np.array_equal(master.Predicted_Class.to_numpy(int),(master.Calibrated_Probability>=t).to_numpy(int)),'P6 source threshold/classes disagree')
        if cached:return {'Full_Source_P01':'REUSED_VALIDATED_PHASE7_RECEIPT_AND_FRESH_P6_CHECKPOINT_IDENTITIES','New_Predictive_Fits':0,'Receipt':ref(self.receipt_path('P01'))}
        records=self.prediction_records(s,master.index.tolist(),master.Raw_Probability,master.Calibrated_Probability,C,candidate,t,origin=self.p6summary['Run_ID']);normalized=pd.DataFrame(records).set_index('External_Row_ID')
        normalized=normalized.loc[evaluation.index].copy();normalized.index.name='External_Row_ID';normalized['Observed_Target']=evaluation.Attrition_Primary.astype(int)
        expected=self.target['HR_Primary'];need(len(normalized)==int(expected['Eligible_N']) and digest(sorted((i,int(v)) for i,v in normalized.Observed_Target.items()))==expected['Target_ID_Label_SHA256'],'P6 eligible target identity differs')
        mp=self.save_scope(s,'External_Master_Predictions.csv',csvbytes(records),'result',False);ep=self.save_scope(s,'External_Evaluation_Predictions.csv',normalized.reset_index().to_csv(index=False,lineterminator='\n').encode('utf-8-sig'),'result',False)
        metrics=self.metric_records(s,normalized.reset_index(),'EXTERNAL');saved=readcsv(self.control('P6_RESULT'))[0]
        principal=next(r for r in metrics if r['Stream']=='CALIBRATED_PRINCIPAL')
        for k in ['AP','ROC_AUC','Brier','Log_Loss','MCC','TP','FP','TN','FN']:need(np.isclose(principal[k],float(saved[k]),rtol=1e-10,atol=1e-12),'Reused P01 metric identity differs '+k)
        metricpath=self.save_scope(s,'Scope_Metrics.csv',csvbytes(metrics),'result',True)
        proof=self.save_scope(s,'Verified_P6_Reuse_Record.json',jb({'Prior_Run':self.p6summary['Run_ID'],'P6_Procedure':self.spec['Controls']['P6_PROCEDURE'],'P6_Original_Predictions':self.spec['Controls']['P6_EXTERNAL_PREDICTIONS'],'P6_Original_Join':self.spec['Controls']['P6_EVALUATION_JOIN'],'Current_Memberships':self.memberpin,'Scope_IDs_Match':True,'All26_Checkpoint_Files_Rebound':True,'New_Predictive_Fits':0}),'source',True)
        r={'Fit_Unit_ID':'P01','Procedure_ID':'P01','Scope':self.public_scope(s),'Scope_Identity':'VERIFIED_P6_FULL_SOURCE_REUSE','Origin':'VERIFIED_PHASE6_REUSE','Origin_Run_ID':self.p6summary['Run_ID'],
            'Selected_C':C,'Selected_Candidate_ID':candidate,'Source_Threshold':t,'Components':26,'Base_Fits':41,'External_Master_N':len(master),'External_Eligible_N':len(normalized),'Source_Heldout_N':0,
            'Technical_Checks':{k:True for k in ['Verified_P6_Report','Same_Frozen_Methods_Inputs_And_Memberships','All_Required_Checkpoint_Hashes','Original_Prediction_Lock','Metric_Readback']},
            'Metrics':metrics,'Procedure':ref(proof),'External_Master':ref(mp),'External_Evaluation':ref(ep),'Source_Heldout':None,'Metrics_File':ref(metricpath),'Original_P6_Checkpoint_Index':self.spec['Controls']['P6_CHECKPOINT_INDEX'],
            'Warning_Count':sum(int(r['Warnings']) for r in readcsv(self.control('P6_UNIT_SUMMARY'))),'New_Base_Fits_This_Invocation':0,'Reused_Components_This_Invocation':26}
        self.commit_scope(s,r);return {'Full_Source_P01':'REUSED_VERIFIED_PHASE6','Original_Base_Fits':41,'New_Predictive_Fits':0,'Reuse_Proof':ref(proof)}

    def execute(self,scope_kind):
        need(self.rows.get('P7_PREREQUISITES',{}).get('Status')=='PASS' and self.rows.get('P7_P01_REUSE',{}).get('Status')=='PASS','Prerequisites/P01 reuse must pass before fitting')
        expected=[s for s in self.scopes if s['Fit_Scope']==scope_kind]
        for s in expected:
            fit=s['Fit_Unit_ID']
            if fit=='P01':continue
            try:
                if self.load_receipt(s):self.progress(s,'REUSED_COMPLETE_SCOPE');continue
                runner=self.scope_module.SourceScope(self,s);r=runner.run();self.commit_scope(s,r);self.session_new_scopes+=1;self.progress(s,'VERIFIED_SCOPE_COMPLETE')
            except Exception as exc:
                self.failed[fit]=str(exc);atomic(self.out/'Active_Scope_Failures.json',jb(self.failed));atomic(self.out/'failures'/(fit+'_'+uuid.uuid4().hex[:6]+'.json'),jb({'Fit_Unit_ID':fit,'Reason':str(exc),'Traceback':traceback.format_exc(),'All_Required_Scopes_Retained':True}));atomic(self.out/'Scope_Completion_Status.csv',csvbytes(self.status_rows()));print('FAILED',fit,str(exc),flush=True)
                if not self.continue_after_failure:raise
        missing=[s['Fit_Unit_ID'] for s in expected if s['Fit_Unit_ID'] not in self.receipts];need(not missing,'Required '+scope_kind+' units incomplete: '+','.join(missing))
        return {'Required':len(expected),'Completed':len(expected),'Fit_Scope':scope_kind,'Session_New_Base_Fits':self.session_base_fits,'Required_Denominator_Unchanged':True}

    def all_loaded(self):
        for s in self.scopes:
            if s['Fit_Unit_ID'] not in self.receipts:self.load_receipt(s)
        need(len(self.receipts)==64,'Required64 full/outer scopes are not all verified')
    def aggregate(self):
        self.all_loaded();metrics=[row for s in self.scopes for row in self.receipts[s['Fit_Unit_ID']]['Metrics']];df=pd.DataFrame(metrics)
        # Receipt JSON sorts object keys. Canonicalize columns and row order for
        # byte-identical readback on fresh runs and zero-fit resumed runs alike.
        df=df.reindex(sorted(df.columns),axis=1).sort_values(['Fit_Unit_ID','Evaluation_Scope','Stream'],kind='stable').reset_index(drop=True)
        for config,folder in [('Strict','strict'),('Expanded','expanded')]:
            d=df.loc[df.Configuration.eq(config) & df.Evaluation_Scope.eq('EXTERNAL')];name='Step5_Primary_Transfer_Results.csv' if config=='Strict' else 'Step5_Expanded_Transfer_Results.csv'
            self.put(name,d.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),folder,True)
        self.full_results=df.loc[df.Fit_Scope.eq('FULL_SOURCE')&df.Evaluation_Scope.eq('EXTERNAL')].copy();self.outer_results=df.loc[df.Fit_Scope.eq('OUTER_SOURCE_REFIT')&df.Evaluation_Scope.eq('EXTERNAL')].copy()
        self.heldout_results=df.loc[df.Evaluation_Scope.eq('SOURCE_OUTER_HELD_OUT')].copy()
        self.put('Main_Full_Source_Results.csv',self.full_results.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),public=True)
        self.put('Main_Individual_Outer_Results.csv',self.outer_results.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),public=True)
        self.put('Main_Source_Heldout_Results.csv',self.heldout_results.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),public=True)
        summary=[];metricnames=['AP','ROC_AUC','Brier','Log_Loss','MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate']
        for (proc,stream),group in self.outer_results.groupby(['Procedure_ID','Stream']):
            need(len(group)==15 and group.Fit_Unit_ID.nunique()==15,'Descriptive refit denominator is not15')
            for metric in metricnames:
                if stream=='RAW_PROBABILITY_COMPARATOR' and metric not in ['AP','ROC_AUC','Brier','Log_Loss']:continue
                v=pd.to_numeric(group[metric],errors='coerce');valid=int(v.notna().sum());defined=valid==15
                summary.append({'Procedure_ID':proc,'Stream':stream,'Metric':metric,'Required_Refits':15,'Defined_Refits':valid,'Missing_Refits':15-valid,'Mean':float(v.mean()) if defined else None,
                    'SD':float(v.std(ddof=1)) if defined else None,'Minimum':float(v.min()) if defined else None,'Maximum':float(v.max()) if defined else None,'External_Prevalence':float(group.Prevalence.iloc[0]),
                    'Interpretation':'Descriptive metrics across15 overlapping source refits; not independent observations or confidence intervals','Undefined_Reason':'' if defined else 'At least one required refit metric undefined; no partial-denominator summary'})
        self.descriptive=pd.DataFrame(summary);self.put('Main_15_Refit_Descriptive_Summary.csv',self.descriptive.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'),public=True)
        self.put('Main_Completion_And_Warnings.csv',csvbytes(self.status_rows()),public=True)
        return {'Full_Source_Result_Rows':len(self.full_results),'Outer_Result_Rows':len(self.outer_results),'Descriptive_Refit_Count':15,'Aggregation':'Arithmetic metric mean per15 fixed refits, SD/range descriptive; no pooled predictions or averaged probability metrics','Phase8_Degradation_Or_Uncertainty_Calculated':False}

    def verify_coverage(self):
        self.all_loaded();outer=[s for s in self.scopes if s['Fit_Scope']=='OUTER_SOURCE_REFIT'];counts={p:sum(s['Procedure_ID']==p for s in outer if s['Fit_Unit_ID'] in self.receipts) for p in ['P01','P02','P03','P04']}
        need(counts=={'P01':15,'P02':15,'P03':15,'P04':15},'Required outer count not60/15each');coverage=[];allkeys=set();totalexternal=totalheld=totalmaster=0
        for s in self.scopes:
            r=self.receipts[s['Fit_Unit_ID']];ev=pd.read_csv(r['External_Evaluation']['Path'],float_precision='round_trip');master=pd.read_csv(r['External_Master']['Path'],float_precision='round_trip')
            target=self.target[s['External_Cohort']];need(len(ev)==int(target['Eligible_N']) and len(master)==len(self.external_features(s)),'Expected external employee counts differ')
            need(ev.External_Row_ID.is_unique and master.External_Row_ID.is_unique and set(ev.External_Row_ID)<=set(master.External_Row_ID),'External employee keys/alignment differ')
            for i in ev.External_Row_ID:
                key=(r['Fit_Unit_ID'],i);need(key not in allkeys,'Duplicate external prediction key');allkeys.add(key)
            for c in ['Uncalibrated_Probability','Calibrated_Probability']:need(np.isfinite(ev[c]).all() and ev[c].between(0,1).all(),'Invalid saved probabilities')
            need(np.all(ev.Selected_Source_Threshold==r['Source_Threshold']) and np.array_equal(ev.Predicted_Class.to_numpy(int),(ev.Calibrated_Probability>=r['Source_Threshold']).to_numpy(int)),'Source cutoff/class mismatch')
            if s['Fit_Scope']=='OUTER_SOURCE_REFIT':totalexternal+=len(ev);totalmaster+=len(master);held=pd.read_csv(r['Source_Heldout']['Path']);need(held.Source_Row_ID.is_unique and set(held.Source_Row_ID)==set(s['Heldout_IDs']),'Source heldout employee coverage differs');totalheld+=len(held)
        for proc in ['P01','P02','P03','P04']:
            co='IBM' if proc in ['P01','P02'] else 'HR_Primary';ids=set(self.cohort_ids[co])
            for repetition in [1,2,3]:
                subset=[s for s in outer if s['Procedure_ID']==proc and s['Source_Repetition']==repetition];employees=[]
                for s in subset:employees.extend(pd.read_csv(self.receipts[s['Fit_Unit_ID']]['Source_Heldout']['Path'],usecols=['Source_Row_ID']).Source_Row_ID.tolist())
                need(len(employees)==len(set(employees))==len(ids) and set(employees)==ids,'Each source employee must have exactlyone heldout prediction per repetition/procedure')
                coverage.append({'Procedure_ID':proc,'Repetition':repetition,'Source_Employees':len(ids),'Observed_Heldout_Rows':len(employees),'Status':'PASS'})
        p=self.put('Employee_Prediction_Coverage.csv',csvbytes(coverage),public=True)
        self.prediction_counts={'Outer_External_Eligible':totalexternal,'Outer_External_Master':totalmaster,'Outer_Source_Heldout':totalheld,
            'Full_Source_External_Eligible':sum(r['External_Eligible_N'] for r in self.receipts.values() if r['Scope']['Fit_Scope']=='FULL_SOURCE')}
        return {'Outer_Completed':counts,'Coverage':ref(p),'Prediction_Counts':self.prediction_counts,'Repeated_External_Employees_Not_Treated_As_Independent':True}

    def verify_scope_checks(self,kind):
        self.all_loaded()
        for r in self.receipts.values():need(all(r['Technical_Checks'].values()),'Actual scope verification failed '+r['Fit_Unit_ID'])
        return {'Required_Scopes_Verified':64,'Outer_Scopes':60,'Kind':kind,'Reuse':'P01 full-source checks/evidence rebound; new scopes use observed per-fit traces/locks/metric readback/reload'}
    def preserve(self):
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h];need(not changed,'Original evidence changed: '+str(changed));return {'Originals_Unchanged':len(self.originals),'Membership_Regenerations':0,'P01_Retrained':False,'Other_Branches_Executed':False}
    def artifact_check(self):
        self.all_loaded()
        for s in self.scopes:
            r=self.receipts[s['Fit_Unit_ID']]
            for p in self.receipt_files(r):need(sha(p['Path'])==p['SHA256'],'Scope result hash changed')
        for k,name in [('Common','phase7_common.py'),('Scope','phase7_scope.py'),('Runtime','phase7_runtime.py'),('Metrics','phase7_metrics.py')]:need(sha(self.out/'code'/name)==self.spec[k+'_SHA256'],'Executed module changed')
        return {'Verified_Completed_Scopes':64,'Global_Code_Identity':self.identity,'Review_Inventory':'Generated after final observed checks; private checkpoints/predictions stay in Drive'}
    def verify_all(self):
        if self.finished:return
        self.stage('P7_PREDICTION_COVERAGE',self.verify_coverage,('P7_FULL_SOURCE','P7_OUTER_EXECUTION'))
        for cid in ['P7_CONTAINMENT','P7_EXTERNAL_ISOLATION','P7_COMPENSATION','P7_WARNINGS_RECOVERY']:self.stage(cid,lambda cid=cid:self.verify_scope_checks(cid),('P7_FULL_SOURCE','P7_OUTER_EXECUTION'))
        self.stage('P7_METRICS',self.aggregate,('P7_PREDICTION_COVERAGE',));self.stage('P7_PRESERVATION',self.preserve,('P7_PREREQUISITES',));self.stage('P7_ARTIFACT_INTEGRITY',self.artifact_check,('P7_METRICS','P7_WARNINGS_RECOVERY'))

    def display_results(self):
        from IPython.display import display,Markdown
        if self.finished:
            print('Previously completed Phase7; no execution repeated. See final receipt/result paths.');return
        display(Markdown('## Phase 7 results — technical completion and predictive performance are separate\nFull-source results and outer source-refit results have different scopes. AP is shown beside external prevalence. Constant-class and undefined flags are retained. Source threshold-optimization scores are tuning outputs, not unbiased validation. No Phase8 degradation or uncertainty calculations are performed.'))
        if not hasattr(self,'full_results'):
            values=[row for r in self.receipts.values() for row in r.get('Metrics',[])];df=pd.DataFrame(values)
            if len(df):
                self.full_results=df.loc[df.Fit_Scope.eq('FULL_SOURCE')&df.Evaluation_Scope.eq('EXTERNAL')];self.outer_results=df.loc[df.Fit_Scope.eq('OUTER_SOURCE_REFIT')&df.Evaluation_Scope.eq('EXTERNAL')]
                self.descriptive=pd.DataFrame([{'Procedure_ID':p,'Completed_Outer_Refits':sum(s['Procedure_ID']==p and s['Fit_Scope']=='OUTER_SOURCE_REFIT' and s['Fit_Unit_ID'] in self.receipts for s in self.scopes),'Required_Refits':15,'Mean_SD_Range':'NOT_REPORTED_UNTIL_REQUIRED_METRIC_COMPONENTS_COMPLETE'} for p in ['P01','P02','P03','P04']])
        if hasattr(self,'full_results'):
            columns=['Procedure_ID','Fit_Unit_ID','Fit_Scope','Source_Repetition','Source_Outer_Fold','Stream','N','Prevalence','AP','ROC_AUC','Brier','Log_Loss','MCC','Balanced_Accuracy','Recall','Precision','F1','Specificity','NPV','Selection_Rate','Selected_C','Selected_Source_Threshold','Constant_Classification','Zero_Positive_Predictions','Undefined_Metric_Reasons']
            display(Markdown('### Full-source results — P01 reused, P02–P04 separate completed source fits'));display(self.full_results[[c for c in columns if c in self.full_results]])
            display(Markdown('### Individual outer source-refit results —15 per procedure'));display(self.outer_results[[c for c in columns if c in self.outer_results]].sort_values(['Procedure_ID','Source_Repetition','Source_Outer_Fold','Stream']))
            display(Markdown('### Descriptive variability across15 overlapping source refits\nMean/SD/range summarize metric values across refits; they are not confidence intervals. Any undefined required component suppresses that metric summary. No pooling or metric-on-averaged-probabilities substitution.'));display(self.descriptive)
        display(Markdown('### Completion and warnings — all required64 scopes retained'));display(pd.DataFrame(self.status_rows()));display(pd.DataFrame([{'Check_ID':cid,'Status':self.rows.get(cid,{}).get('Status','NOT_RUN')} for cid in CHECKS]))

    def print_summary(self,summary):
        print('\nPHASE7:',summary['Phase7_Status'],'COMPLETE:',summary['Phase7_Complete'])
        print('Outer units:',json.dumps(summary['Outer_Completion']),'overall:',summary['Completed_Outer'],'/60')
        print('Separate full-source completion:',json.dumps(summary['Full_Source_Completion']))
        print('Reuse and execution:',json.dumps(summary['Reuse_And_Execution'],indent=2));print('Prediction counts:',json.dumps(summary['Prediction_Counts']))
        for cid in CHECKS:print(summary['Mandatory_Checks'].get(cid,'NOT_RUN'),cid,CHECKS[cid])
        print('Remaining failures/missing evidence:',json.dumps(summary['Remaining_Issues'],indent=2))
        for name,value in summary['Output_Locations'].items():print(name+':',value)
        print('No Phase8/degradation/uncertainty, sensitivities, fairness, ablation or other model family executed.')

    def finish(self):
        if self.finished:
            receipt=json.loads((self.out/'Final_Receipt.json').read_bytes());need(sha(receipt['ZIP']['Path'])==receipt['ZIP']['SHA256'] and sha(receipt['Summary']['Path'])==receipt['Summary']['SHA256'],'Completed Phase7 review evidence changed')
            summary=json.loads(Path(receipt['Summary']['Path']).read_bytes());self.print_summary(summary);return Path(receipt['ZIP']['Path'])
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h]
        if changed:
            obj={'Check_ID':'P7_PRESERVATION','Status':'FAIL','Observed':{'Failure_Reason':'Final source identity drift: '+str(changed)},'At':utc()};p=self.out/'checks/P7_PRESERVATION.json';atomic(p,jb(obj));obj['Evidence']=ref(p);self.rows['P7_PRESERVATION']=obj
        self.flush();states={cid:self.rows.get(cid,{}).get('Status','NOT_RUN') for cid in CHECKS}
        outer={p:sum(r['Procedure_ID']==p and r['Scope']['Fit_Scope']=='OUTER_SOURCE_REFIT' for r in self.receipts.values()) for p in ['P01','P02','P03','P04']}
        full={p:p in self.receipts and self.receipts[p]['Scope']['Fit_Scope']=='FULL_SOURCE' for p in ['P01','P02','P03','P04']}
        ok=all(s=='PASS' for s in states.values()) and sum(outer.values())==60 and all(full.values())
        reviewid='R_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6];review=self.out/'reviews'/reviewid;review.mkdir(parents=True,exist_ok=False)
        report=review/'Step5_Verification_Report.csv';atomic(report,(self.out/'Step5_Verification_Report.csv').read_bytes());self.public.append(str(report))
        statuspath=review/'Required_Scope_Completion_And_Warnings.csv';atomic(statuspath,csvbytes(self.status_rows()));self.public.append(str(statuspath))
        # Even on interruption, include all required scopes in completion status;
        # available result rows stay explicitly partial, never denominator-reduced.
        available=[row for r in self.receipts.values() for row in r.get('Metrics',[])]
        if available:
            partial=review/'Observed_Scope_Results.csv';atomic(partial,csvbytes(available));self.public.append(str(partial))
        issues=[{'Check':cid,'Reason':self.rows.get(cid,{}).get('Observed',{}).get('Failure_Reason','Not run')} for cid,s in states.items() if s!='PASS']
        for s in getattr(self,'scopes',[]):
            if s['Fit_Unit_ID'] not in self.receipts:issues.append({'Fit_Unit_ID':s['Fit_Unit_ID'],'Status':'FAILED' if s['Fit_Unit_ID'] in self.failed else 'PENDING','Reason':self.failed.get(s['Fit_Unit_ID'],'Required scope not yet completed')})
        gov=self.paths['governance']/reviewid;gov.mkdir(exist_ok=True);progress=None
        if hasattr(self,'prior_progress'):
            old=readcsv(self.prior_progress);new=copy.deepcopy(old);need(len(new)==13 and new[6]['Phase_Number']=='7','Wrong phase progress structure');row=new[6]
            row.update(Status=('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('COMPLETE_MAIN_TRANSFER' if ok else 'INCOMPLETE_MAIN_TRANSFER'),Preparation_Status='Observed main-procedure execution verified' if ok else 'Required scope/evidence incomplete',
                Substantive_Model_Execution_Status='MAIN_PROCEDURES_EXECUTED_VERIFIED' if ok else 'PARTIAL_OR_NOT_RUN_SEE_STATUS_MATRIX',Work_Actually_Performed='Outer completed: '+json.dumps(outer)+'. Full source: '+json.dumps(full)+'. Verified full-sourceP01 reused; new and cached Phase7 units recorded separately.',
                Missing_Deliverables_Or_Review=json.dumps(issues),Next_Action='Review Phase7 package; Phase8 not automatically released.' if ok else 'Resolve exact failure; reuse matching successful checkpoints, preserve pending required denominator60.',Review_Limits='No Phase8 degradation, real bootstrap, sensitivities, fairness/ablation, other families or separate repeats executed.',As_Of_Date=datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Beirut')).date().isoformat())
            refs=json.loads(row['Evidence_References_JSON']);refs.append({'Exact_Path':str(report),'SHA256':sha(report)});row['Evidence_References_JSON']=json.dumps(refs);need(new[:6]==old[:6] and new[7:]==old[7:],'Another phase progress row changed')
            progress=gov/'Step5_Phase_Progress_Register_v9_Phase7.csv';atomic(progress,csvbytes(new,list(old[0])));self.public.append(str(progress))
        change=gov/'Step5_Change_and_Deviation_Register_Phase7.csv';atomic(change,csvbytes([{'Run_ID':self.id,'Scope':'Four primary procedures;60 outer +4 separate full source','Methods_Changed':False,'Memberships_Regenerated':0,'Full_Source_P01_Retrained':False,'Phase8_Executed':False,'Request_SHA256':self.spec['Request_SHA256'],'Status':'VERIFIED' if ok else 'INCOMPLETE'}]));self.public.append(str(change))
        inventory=[]
        for kind,folder in self.paths.items():
            for p in folder.rglob('*'):
                if not p.is_file() or (kind=='verification' and 'reviews' in p.relative_to(folder).parts):continue
                inventory.append({'Folder_Role':kind,'Exact_Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size,'Private_Model_Or_Prediction':'cp' in p.parts or 'Predictions' in p.name or p.name in ['Component_Index.json']})
        inv=review/'Phase7_Artifact_Inventory.csv';atomic(inv,csvbytes(inventory));self.public.append(str(inv))
        package=review/(self.id+'_Review.zip');summary={'Run_ID':self.id,'Phase7_Status':('LOCAL_FIXTURE_ONLY_' if self.fixture else '')+('EXECUTED_VERIFIED' if ok else 'INCOMPLETE_BLOCKED'),'Phase7_Complete':ok and not self.fixture,
            'Mandatory_Checks':states,'Outer_Completion':outer,'Completed_Outer':sum(outer.values()),'Required_Outer':60,'Full_Source_Completion':full,
            'Reuse_And_Execution':{'Verified_P6_Full_Source_P01_Reused':full['P01'],'Newly_Completed_Phase7_Scopes_This_Invocation':self.session_new_scopes,'Cached_Completed_Phase7_Scopes_This_Invocation':self.session_reused_scopes,'New_Base_LR_Fits_This_Invocation':self.session_base_fits,
                'Total_P7_Completed_New_Scope_Components':sum(r['Components'] for r in self.receipts.values() if r['Origin']=='NEW_PHASE7_EXECUTION'),'Total_P7_Completed_Base_LR_Fits_Excluding_P6':sum(r['Base_Fits'] for r in self.receipts.values() if r['Origin']=='NEW_PHASE7_EXECUTION')},
            'Prediction_Counts':getattr(self,'prediction_counts',{}),'Remaining_Issues':issues,'Output_Locations':{**{k:str(v) for k,v in self.paths.items()},'Checkpoint_Root':str(self.paths['source']),'Required_Matrix':str(getattr(self,'matrixpath','NOT_CREATED')),'Verification_Report':str(report),'Artifact_Inventory':str(inv),'Progress_Register':str(progress),'Review_ZIP':str(package)},
            'Phase8_Executed':False,'Memberships_Regenerated':0,'Methods_Changed':False,'Aggregation':'Metrics per fixed refit then arithmetic mean/SD/range across exactly15; descriptive overlapping-source variation, no CIs or pooled employee sample'}
        sp=review/'Phase7_Review_Summary.json';atomic(sp,jb(summary));self.public.append(str(sp));files=[];seen=set()
        for name in self.public:
            p=Path(name)
            if p.is_file() and str(p) not in seen:files.append(p);seen.add(str(p))
        manifest=[]
        for p in files:
            kind=next(k for k,v in self.paths.items() if p.resolve().is_relative_to(v.resolve()));manifest.append({'Archive_Path':kind+'/'+p.relative_to(self.paths[kind]).as_posix(),'Exact_Path':str(p),'SHA256':sha(p)})
        mp=review/'Review_Member_Manifest.json';atomic(mp,jb({'Members':manifest,'Excluded':'Employee predictions, original private memberships, fitted models and full fitting-ID/state traces; exact paths/hashes retained in Drive inventory','Self_References_Excluded_From_Inventory':['ZIP','Final receipt','Member manifest']}))
        with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
            for pin in manifest:z.write(pin['Exact_Path'],pin['Archive_Path'])
            z.write(mp,'Review_Member_Manifest.json')
        with zipfile.ZipFile(package) as z:
            need(z.testzip() is None,'Review ZIP CRC failure')
            for pin in manifest:need(hb(z.read(pin['Archive_Path']))==pin['SHA256'],'Review ZIP member hash mismatch')
        receipt={'ZIP':ref(package),'Summary':ref(sp),'Report':ref(report),'Phase7_Complete':ok and not self.fixture,'Fixture_Only':self.fixture};atomic(review/'Review_Receipt.json',jb(receipt));atomic(self.out/'Last_Review_Receipt.json',jb(receipt))
        if ok and not self.fixture:atomic(self.out/'Final_Receipt.json',jb(receipt));self.finished=True
        self.print_summary(summary);return package
