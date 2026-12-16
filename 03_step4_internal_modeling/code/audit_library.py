"""Saved-artifact audit. Never import or execute historical model code."""
from pathlib import Path, PurePosixPath
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import Counter
from html import escape
import argparse, ast, csv, hashlib, importlib.metadata, io, json, math, os
import platform, random, re, shutil, sys, time, traceback, uuid, zipfile
import numpy as np
import pandas as pd

FIELDS=['Check_ID','Scope','Criticality','Status','Evidence_Type','Evidence_Path','Evidence_SHA256','Observed_Result','Expected_Result','Details','Required_Action']
PRINCIPALS={'IBM':'IBM_Extended_LR_PRIMARY','HR_Primary':'HR_Primary_Core_LR_PRIMARY'}
STAGES=['integrity','inputs','folds','predictions','training','baselines','fairness','governance','history_transfer','report']
PROJECT='/content/drive/MyDrive/Step4_Project'
REQUIRED={
 'integrity':['PHASE15_IDENTITY','PACKAGE_INTEGRITY','SOURCE_PROVENANCE','AUTHORITIES_AND_LINEAGE'],
 'inputs':['APPROVED_INPUT_IDENTITIES','PRINCIPAL_FEATURES'],
 'folds':['OUTER_PARTITIONS','NESTED_PARTITIONS'],
 'predictions':[prefix+label for label in ['P9','P12.1','P12.2','P12.3','P12.6','P12.7'] for prefix in ['PREDICTIONS_','METRICS_']]+['STABILITY_SEPARATION','CALCULATION_BRANCH_IDENTITIES','COST_AND_STREAM_FULL_RECONCILIATION','CALIBRATION_DIAGNOSTIC_SCOPE'],
 'training':['PRIMARY_INNER_AP_AND_TIES','PRIMARY_MCC_THRESHOLDS','SOURCE_CALIBRATION_IMPLEMENTATION','HISTORICAL_FIT_MEMBERSHIP_AUDIT','SENSITIVITY_SEARCH_AND_THRESHOLDS','ALL_REGISTERED_PARAMETER_LISTS_AND_SEEDS'],
 'baselines':['BASELINE_RECONSTRUCTION'],
 'fairness':['FAIRNESS_JOIN_COUNTS_METRICS','FAIRNESS_SUPPRESSION_AND_REFERENCES','FAIRNESS_DISPARITY_RECONCILIATION','FAIRNESS_INTERVAL_AND_BLIND_FEATURE_AUDIT'],
 'governance':['FINAL_PRINCIPAL_DECISIONS','FAIRNESS_SELECTION_LINEAGE','HIERARCHY_RATIONALE_RECONCILIATION','DEVIATIONS_AND_EXECUTION_ENVIRONMENTS'],
 'history_transfer':['HISTORICAL_STEP3_DOCUMENTATION','STEP3_APPROVED_INPUT_LINEAGE','STEP5_STRICT','STEP5_EXPANDED','STEP5_SOURCE_TRAINING_TRANSFORM'],
 'report':['REPORT_LINKS','REPORT_NUMERIC_AND_SCIENTIFIC_RECONCILIATION','FINAL_REPORT_VISUAL_REVIEW','HISTORICAL_END_TO_END_REQUIREMENT'],
}
def classification(key):
    return ('STEP5','CRITICAL') if key.startswith('STEP5_') else ('HISTORY','NONBLOCKING') if key=='HISTORICAL_STEP3_DOCUMENTATION' else ('STEP4','NONBLOCKING') if key=='CALIBRATION_DIAGNOSTIC_SCOPE' else ('STEP4','CRITICAL')

class Gap(Exception): pass
def need(condition,message):
    if not condition: raise AssertionError(message)
def available(condition,message):
    if not condition: raise Gap(message)
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()
def jbytes(x): return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False,default=str)+'\n').encode()
def table(path): return pd.read_csv(path,dtype=str,keep_default_na=False,encoding='utf-8-sig')
def number(x):
    # Python float parsing preserves the saved round-trip decimal; pandas.to_numeric
    # can choose a slightly different decimal conversion for long probability strings.
    if isinstance(x,pd.Series):return x.map(lambda v:float(v) if str(v) not in ['', 'nan', 'None'] else np.nan)
    return pd.to_numeric(x,errors='coerce')
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.parent/('.partial_'+uuid.uuid4().hex[:10])
    with tmp.open('xb') as f: f.write(data);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)
def frame_write(path,rows,columns=None):
    frame=rows if isinstance(rows,pd.DataFrame) else pd.DataFrame(rows,columns=columns)
    write(path,frame.to_csv(index=False,lineterminator='\n').encode('utf-8-sig'))
def idhash(ids):
    return hashlib.sha256(jbytes(sorted(map(str,ids)))).hexdigest()
def binary(y):
    y=np.asarray(y,float);need(np.isfinite(y).all() and np.isin(y,[0,1]).all(),'Targets/classes must be finite binary');return y.astype(int)
def scores(y,p,c=None):
    # Metric-only dependency. No estimator construction or training is permitted.
    from sklearn.metrics import average_precision_score,roc_auc_score
    y=binary(y);p=np.asarray(p,float);need(np.isfinite(p).all() and ((0<=p)&(p<=1)).all(),'Invalid probability')
    q=np.clip(p,1e-6,1-1e-6)
    d={'Average_Precision':float(average_precision_score(y,p)) if y.sum() else None,'ROC_AUC':float(roc_auc_score(y,p)) if len(set(y))==2 else None,'Brier_Score':float(np.mean((p-y)**2)),'Log_Loss':float(-np.mean(y*np.log(q)+(1-y)*np.log(1-q))),'Outcome_Prevalence':float(y.mean())}
    if c is not None:
        c=binary(c);tn=int(((y==0)&(c==0)).sum());fp=int(((y==0)&(c==1)).sum());fn=int(((y==1)&(c==0)).sum());tp=int(((y==1)&(c==1)).sum());den=math.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
        rec=tp/(tp+fn) if tp+fn else None;spec=tn/(tn+fp) if tn+fp else None
        d.update(TN=tn,FP=fp,FN=fn,TP=tp,Accuracy=(tp+tn)/len(y),Balanced_Accuracy=(rec+spec)/2 if rec is not None and spec is not None else None,MCC=(tp*tn-fp*fn)/den if den else 0.,Recall=rec,Specificity=spec,Precision=tp/(tp+fp) if tp+fp else 0.,F1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.,Selection_Rate=float(c.mean()),False_Positive_Rate=fp/(tn+fp) if tn+fp else None)
    return d
def cutoff(y,p):
    y=binary(y);p=np.asarray(p,float);need(len(set(y))==2 and np.isfinite(p).all(),'Invalid threshold-side scores')
    cuts=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)])
    order=np.argsort(p,kind='stable');before=np.searchsorted(p[order],cuts,side='left');pos=np.r_[0,np.cumsum(y[order])][before]
    fn=pos;tn=before-pos;tp=y.sum()-fn;fp=(y==0).sum()-tn;den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn));mcc=np.divide(tp*tn-fp*fn,den,out=np.zeros(len(cuts)),where=den!=0)
    return float(cuts[np.abs(mcc-mcc.max())<=1e-12].max())
def cost_cutoff(y,p,fn_cost,fp_cost=1):
    y=binary(y);p=np.asarray(p,float);cuts=np.unique(np.r_[p,0.,1.,np.nextafter(1.,np.inf)])
    order=np.argsort(p,kind='stable');before=np.searchsorted(p[order],cuts,side='left');fn=np.r_[0,np.cumsum(y[order])][before];tn=before-fn;fp=(y==0).sum()-tn;cost=fn_cost*fn+fp_cost*fp
    return float(cuts[np.abs(cost-cost.min())<=1e-12].max())
def diagnostic(y,p):
    # Evaluation-only joint unpenalized logistic diagnostic. Never transforms predictions.
    y=np.asarray(y,float);p=np.asarray(p,float);q=np.clip(p,1e-6,1-1e-6);z=np.log(q/(1-q))
    if np.ptp(z)<=1e-12:return None,None
    X=np.column_stack([np.ones(len(y)),z]);beta=np.array([0.,1.])
    def loss(b):eta=X@b;return float(np.sum(np.logaddexp(0,eta)-y*eta))
    try:
        for _ in range(100):
            pr=1/(1+np.exp(-np.clip(X@beta,-700,700)));info=X.T@((pr*(1-pr))[:,None]*X)
            if np.linalg.cond(info)>1e12:return None,None
            delta=np.linalg.solve(info,X.T@(y-pr));scale=1.
            for __ in range(25):
                proposal=beta+scale*delta
                if loss(proposal)<=loss(beta)+1e-12:break
                scale*=.5
            beta=proposal
            if not np.isfinite(beta).all() or np.max(np.abs(beta))>100:return None,None
            if np.max(np.abs(scale*delta))<1e-8:return float(beta[1]),float(beta[0])
    except np.linalg.LinAlgError:return None,None
    return None,None
def tie_key(family,p,cid,order=0,elastic=False):
    if elastic:return (p['C'],-p['l1_ratio'],int(order))
    if family=='LR':return (p['C'],cid)
    if family=='RF':return (p['max_depth'],-p['min_samples_leaf'],['sqrt',.5,1.].index(p['max_features']),cid)
    if family=='XGBoost':return (p['max_depth'],-p['min_child_weight'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    if family=='LightGBM':return (p['max_depth'],p['num_leaves'],-p['min_child_samples'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    if family=='CatBoost':return (p['depth'],-p['l2_leaf_reg'],p['iterations'],p['learning_rate'],cid)
    raise Gap('Unrecognized registered model family; no tie rule guessed')

class Audit:
    def __init__(self,config,run):
        self.c=config;self.run=Path(run).resolve();self.package=Path(config['PACKAGE_DIR']).resolve();self.control=self.package/'08_Final_Verification';self.rows=[];self.cache={};self.used={}
        self.e=json.loads((self.control/'Step4_Phase15_Run_Evidence.json').read_text(encoding='utf-8-sig'))
        self.cfg=json.loads((self.package/'07_Code_and_Execution_Evidence/Phase15_Configuration.json').read_text(encoding='utf-8-sig'))
        self.mapping=table(self.package/'07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv')
        self.verified=set();self.registry={}
    def safe(self,rel):
        p=(self.package/str(rel)).resolve();need(p.is_relative_to(self.package),'Package path traversal: '+str(rel));return p
    def ref(self,path):
        p=Path(path)
        try:return p.resolve().relative_to(self.package).as_posix()
        except ValueError:return str(p)
    def logical(self,path):
        s=str(path);m=self.mapping[self.mapping.Original_Source_Path.eq(s)]
        available(len(m)>0,'Exact source absent from package map: '+s)
        refs=set(m.Packaged_Relative_Path);available(len(refs)==1 and '' not in refs,'Missing/ambiguous packaged source version: '+s)
        p=self.safe(next(iter(refs)));need(p.is_file(),'Missing mapped artifact: '+str(p))
        expected=set(m.Source_SHA256);need(len(expected)==1 and digest(p)==next(iter(expected)),'Mapped bytes differ: '+s)
        self.used[self.ref(p)]=digest(p);return p
    def json(self,p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
    def root(self,label):return self.json(self.logical(self.cfg['EVIDENCE'][label]['Path']))
    def output(self,label,name):
        e=self.root(label);parent=str(PurePosixPath(self.cfg['EVIDENCE'][label]['Path']).parent);paths=[]
        for k,v in e.get('Outputs',e.get('Output_Files',{})).items():
            p=v.get('Path',v.get('path')) if isinstance(v,dict) else parent+'/'+k
            if p and PurePosixPath(p).name==name:paths.append(p)
        if name in e.get('Output_Paths',{}):paths.append(e['Output_Paths'][name])
        if label=='P14' and e.get('Report_Directory'):
            paths=[p for p in paths if str(PurePosixPath(p).parent)==e['Report_Directory']]
        available(len(set(paths))==1,'Need one exact evidence-bound output: '+label+'/'+name)
        return self.logical(paths[0])
    def read(self,label,name):return table(self.output(label,name))
    def by_name(self,name,phase=None):
        m=self.mapping[self.mapping.Original_Source_Path.str.endswith('/'+name)]
        if phase:m=m[m.Source_Phase.str.split(';').map(lambda x:phase in x)]
        paths=set(m.Packaged_Relative_Path);available(len(paths)==1,'Need unambiguous packaged '+name+'; found '+str(len(paths)))
        return self.logical(m.iloc[0].Original_Source_Path)
    def check(self,key,scope,fn,expected,paths=(),kind='INDEPENDENT_RECALCULATION',critical='CRITICAL',action='Resolve the evidence gap or defect and rerun this stage before finalizing.'):
        self.registry[key]=(scope,critical)
        try:
            observed=fn();status='PASS';details='Requirement supported within the stated scope.'
        except Gap as ex:status='NOT_VERIFIED';observed=str(ex);details='Missing or inadequate evidence; no PASS inferred.'
        except (AssertionError,ValueError) as ex:status='FAIL';observed=str(ex);details='Demonstrated inconsistency; inspect evidence and calculation.'
        except Exception as ex:status='NOT_VERIFIED';observed=type(ex).__name__+': '+str(ex);details='Verification could not be completed; no analytical failure inferred.'
        ep=[];hs=[]
        for p in paths:
            try:
                p=Path(p);ep.append(self.ref(p));hs.append(digest(p) if p.is_file() else 'UNAVAILABLE')
            except Exception:ep.append(str(p));hs.append('UNAVAILABLE')
        self.rows.append(dict(zip(FIELDS,[key,scope,critical,status,kind,';'.join(ep),';'.join(hs),str(observed),expected,details,'' if status=='PASS' else action])))
        print(key,status,str(observed)[:160],flush=True)
        return status=='PASS'
    def gap(self,key,scope,text,critical='CRITICAL',paths=()):
        # Human/semantic evidence can be added only through an explicitly selected,
        # hash-bound existing review record. This is never called an independent recalculation.
        spec=self.c.get('REVIEW_RECORDS',{}).get(key)
        if not spec:return self.check(key,scope,lambda:(_ for _ in ()).throw(Gap(text)),text,paths,'UNVERIFIED_CLAIM',critical)
        return self.check(key,scope,lambda:self.review_record(key,scope),text,[spec['Path']],'SAVED_ATTRIBUTED_REVIEW',critical)
    def review_record(self,key,scope):
        spec=self.c.get('REVIEW_RECORDS',{}).get(key);available(spec,'Existing attributed review record is required for '+key)
        p=self.external(spec,'Review '+key);r=self.json(p)
        available(r.get('Check_ID')==key and r.get('Scope')==scope,'Review scope/check identity differs')
        available(r.get('Reviewer') and r.get('Reviewed_At') and r.get('Method') and r.get('Findings') and r.get('Evidence'),'Review attribution/method/findings/evidence missing')
        need(r.get('Status')=='PASS','Existing reviewer record does not support PASS')
        available(r.get('Required_Coverage_Met') is True,'Reviewer has not documented complete required coverage')
        for e in r['Evidence']:
            path=self.safe(e['Package_Relative_Path']);need(path.is_file() and digest(path)==e['SHA256'],'Reviewed artifact changed')
        return 'Saved attributed review: '+r['Reviewer']+' | '+r['Reviewed_At']+' | '+r['Findings']+' | Limitations: '+str(r.get('Limitations',''))
    def detail(self,name,rows):frame_write(self.run/'Details'/name,rows)

    def integrity(self):
        def evidence_identity():
            expected=self.c['PHASE15_EVIDENCE_SHA256'];need(bool(re.fullmatch('[0-9a-f]{64}',expected)),'A full Phase15 evidence SHA256 must be pinned')
            need(digest(self.control/'Step4_Phase15_Run_Evidence.json')==expected,'Phase15 evidence differs from locally reviewed upload');need(self.e['Status']=='READY_FOR_PHASE16','Phase15 not ready')
            return 'Exact supplied Phase15 evidence identity and READY_FOR_PHASE16 verified'
        self.check('PHASE15_IDENTITY','STEP4',evidence_identity,'Pinned complete Phase15 evidence', [self.control/'Step4_Phase15_Run_Evidence.json'],'FRESH_VERIFICATION')
        def content():
            items=list(self.e['Stable_Content_Hashes'].items())+[(('08_Final_Verification/'+p),h) for p,h in self.e['Final_Control_Hashes_Excluding_This_Evidence'].items()]
            rows=[]
            for i,(rel,h) in enumerate(items,1):
                p=self.safe(rel);exists=p.is_file();actual=digest(p) if exists else '';rows.append({'Path':rel,'Expected_SHA256':h,'Observed_SHA256':actual,'Status':'PASS' if actual==h else 'FAIL'})
                if actual==h:self.verified.add(rel)
                if i%250==0:print('PACKAGE HASH',i,'/',len(items),flush=True)
            self.detail('Phase15_Hash_Readback.csv',rows);bad=[x for x in rows if x['Status']!='PASS'];need(not bad,'Hash/missing defects: '+repr(bad[:8]));return str(len(rows))+' artifacts independently hash-checked'
        self.check('PACKAGE_INTEGRITY','STEP4',content,'All Phase15 recorded artifact bytes match', [self.control/'Step4_Phase15_Run_Evidence.json'])
        def provenance():
            need(self.mapping.Packaging_Status.eq('COPIED_VERIFIED').all(),'Uncopied source identity')
            for rel,g in self.mapping.groupby('Packaged_Relative_Path'):
                need(set(g.Source_SHA256)=={self.e['Stable_Content_Hashes'].get(rel)},'Source mapping/hash mismatch: '+rel)
            return str(len(self.mapping))+' mapped identities trace to matching sealed physical artifacts; hash identity is not methodology proof'
        self.check('SOURCE_PROVENANCE','STEP4',provenance,'Full source provenance and physical deduplication',[self.package/'07_Code_and_Execution_Evidence/Step4_Source_Artifact_Map.csv'])
        def authorities():
            for name,spec in self.cfg['EVIDENCE'].items():
                p=self.logical(spec['Path'])
                if spec.get('SHA256'):need(digest(p)==spec['SHA256'],'Root evidence hash mismatch: '+name)
            for spec in self.cfg['AUTHORITIES']:need(digest(self.logical(spec['Path']))==spec['SHA256'],'Authority mismatch')
            plans={s['SHA256'] for s in self.cfg['AUTHORITIES'] if 'PLAN' in s['Role']}
            need({'757a7ab76c246a3365ed40a86fdecb2cbef9086b83b336d9a7d2b6f5df0eb2de','86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33'}<=plans,'Source/frozen plan lineage missing')
            return 'Explicit baseline/prototype/primary/shortlist/stability/sensitivity/fairness/selection roots and distinct plan identities match recorded hashes'
        self.check('AUTHORITIES_AND_LINEAGE','STEP4',authorities,'All configured governance/evidence full hashes retained',kind='SAVED_RECORDS_AND_IDENTITY')

    def load_inputs(self):
        if 'inputs' in self.cache:return self.cache['inputs']
        manifest=table(self.by_name('Step4_Input_Manifest.csv'));data={}
        for r in manifest.to_dict('records'):
            logical=r['Relative_Path'] if r['Relative_Path'].startswith('/') else PROJECT+'/'+r['Relative_Path']
            p=self.logical(logical);need(digest(p)==r['SHA256'],'Approved input hash mismatch: '+r['Input_ID']);data[r['Input_ID']]=(r,table(p),p)
        self.cache['inputs']=data;return data
    def inputs(self):
        def population():
            data=self.load_inputs();rows=[]
            for key,(r,t,p) in data.items():
                need(t.Row_ID.is_unique and t.Row_ID.ne('').all(),'Duplicate/blank employee ID: '+key)
                need(t.Row_ID.str.fullmatch(r'(IBM|HR)_ROW_[0-9A-F]{12}').all(),'Nonanonymous Row_ID: '+key)
                if 'Rows' in r:need(len(t)==int(r['Rows']) and len(t.columns)==int(r['Columns']),'Input dimensions differ: '+key)
                if 'Attrition' in t:binary(t.Attrition)
                rows.append({'Input_ID':key,'Rows':len(t),'Predictors':' ; '.join(c for c in t if c not in ['Row_ID','Attrition']),'SHA256':digest(p)})
            self.detail('Input_Predictors_and_Populations.csv',rows);return str(len(data))+' manifest-bound employee input files verified'
        self.check('APPROVED_INPUT_IDENTITIES','STEP4',population,'Approved manifest bytes, unique anonymous IDs and binary targets')
        def features():
            data=self.load_inputs()
            p=self.output('P9','Step4_Primary_Preprocessing_Specifications.json');profiles=self.json(p)
            if isinstance(profiles,dict):profiles=profiles.get('Profiles',profiles.get('Specifications',[]))
            available(isinstance(profiles,list) and profiles,'Exact preprocessing profile list required')
            details=[]
            for x in profiles:
                key=x.get('Input_ID',x.get('Configuration'));available(key in data,'Profile Input_ID unavailable: '+str(key));t=data[key][1]
                cols=x.get('Predictors',x.get('Features',x.get('Predictor_List')))
                if cols is None and 'Numerical' in x and 'Categorical' in x:cols=[s.strip() for name in ['Numerical','Categorical'] for s in x[name].split(',') if s.strip()]
                available(isinstance(cols,list),'Exact predictor list not recognized in '+key)
                need(set(cols)==set(t)-{'Row_ID','Attrition'},'Declared predictors differ from approved model-ready input')
                forbidden={'Row_ID','Attrition','EmployeeNumber','EmpID','Employee_Name','DOB','DateofHire','DateofTermination','RaceDesc','HispanicLatino','CitizenDesc','EngagementSurvey'}
                need(not set(cols)&forbidden,'Forbidden identifier/target/evaluation predictor in X')
                need(not any(re.search(r'fold|split_id|rank|percentile|compensation_quantile',c,re.I) for c in cols),'Fold or transfer compensation feature in principal X')
                compensation='MonthlyIncome' if key.startswith('IBM') else 'Salary';need(compensation in cols,'Natural compensation predictor absent')
                details.append({'Input_ID':key,'Predictors':json.dumps(cols),'Count':len(cols),'Profile':json.dumps(x)})
            self.detail('Principal_Predictor_Profiles.csv',details);return 'Exact profile/input columns agree; natural MonthlyIncome/Salary retained; no forbidden columns'
        self.check('PRINCIPAL_FEATURES','STEP4',features,'Actual declared X excludes IDs/target/fold/evaluation fields and transfer compensation',kind='SAVED_RECORDS_AND_SOURCE_SPECIFICATION')

    def outer(self):
        if 'outer' not in self.cache:self.cache['outer']=table(self.by_name('Step4_Outer_Fold_Manifest.csv'))
        return self.cache['outer']
    def partitions(self):
        if 'partitions' in self.cache:return self.cache['partitions']
        outer=self.outer();out={}
        for sid,g in outer.groupby('Split_ID',sort=False):
            need(not g.Row_ID.duplicated().any(),'Duplicate outer membership: '+sid);train=set(g.loc[g.Assignment_Role.eq('TRAIN'),'Row_ID']);test=set(g.loc[g.Assignment_Role.eq('TEST'),'Row_ID'])
            need(train and test and not train&test and set(g.Assignment_Role)=={'TRAIN','TEST'},'Outer membership/overlap defect: '+sid);out[sid]=(train,test)
        self.cache['partitions']=out;return out
    def folds(self):
        self.check('OUTER_PARTITIONS','STEP4',lambda:str(len(self.partitions()))+' disjoint saved outer contexts checked','Disjoint complete outer memberships')
        def nested():
            parents=self.partitions();results=[];inner=table(self.by_name('Step4_Inner_Fold_Manifest.csv'));aux=table(self.by_name('Step4_Auxiliary_Fold_Manifest.csv'))
            for layer,t,key in [('INNER',inner,'inner_split_id'),('AUXILIARY',aux,'context_id')]:
                need(key in t and 'Assignment_Role' in t,'Unrecognized nested fold schema')
                for sid,g in t.groupby(key,sort=False):
                    match=[p for p in parents if sid.startswith(p+'__')];available(len(match)==1,'Ambiguous outer parent: '+sid);outer_train,outer_test=parents[match[0]]
                    train=set(g.loc[g.Assignment_Role.eq('TRAIN'),'Row_ID']);valid=set(g.loc[g.Assignment_Role.eq('VALIDATION'),'Row_ID'])
                    need(len(g)==g.Row_ID.nunique() and train and valid and not train&valid and not (train|valid)&outer_test and (train|valid)<=outer_train,'Nested overlap/containment defect: '+sid)
                    nested_threshold='Threshold_Fold_Index' in g and g.Threshold_Fold_Index.ne('').any()
                    if not nested_threshold:need(train|valid==outer_train,'Incomplete nested parent population: '+sid)
                    if 'parent_training_id' in g and 'Threshold_Fold_Index' in g and g.Threshold_Fold_Index.ne('').any():
                        parent_id=g.parent_training_id.iloc[0];parent_aux=aux[(aux.Context_Type.eq('THRESHOLD')) & aux.context_id.eq(parent_id)]
                        available(len(parent_aux)>0,'Threshold calibration parent not found: '+sid)
                        parent_ids=set(parent_aux.loc[parent_aux.Assignment_Role.eq('TRAIN'),'Row_ID']);need(train|valid==parent_ids,'Threshold calibration includes held-out threshold observation')
                    results.append({'Context':sid,'Layer':layer,'N_Train':len(train),'N_Validation':len(valid),'Status':'PASS'})
            self.detail('Nested_Partition_Checks.csv',results);return str(len(results))+' inner/calibration/threshold contexts checked without regenerating folds'
        self.check('NESTED_PARTITIONS','STEP4',nested,'Nested subsets exclude outer test and threshold-held-out employees')

    def prediction_table(self,label):
        names={'P9':'Step4_Primary_Experiment_Predictions.csv','P11':'Step4_Shortlist_Stability_Predictions.csv'}
        if label in names:return self.read(label,names[label])
        e=self.root(label);entries=e.get('Outputs',e.get('Output_Files',{}));names=[]
        for k,v in entries.items():
            p=v.get('Path',v.get('path','')) if isinstance(v,dict) else k
            if PurePosixPath(p).name.lower()=='step4_phase12_predictions.csv':names.append(PurePosixPath(p).name)
        available(len(set(names))==1,'One saved prediction output required: '+label);return self.read(label,names[0])
    def validate_predictions(self,label,t,expected_units,reps):
        need({'Experiment_ID','Row_ID','Observed_Target','Repetition','Outer_Fold','Calibrated_Probability','Selected_Threshold','Predicted_Class'}<=set(t),'Prediction columns missing')
        need(not t.duplicated(['Experiment_ID','Repetition','Row_ID']).any(),'Duplicate OOF key '+label)
        need(set(t.Repetition)==set(map(str,reps)),'Repetition scope conflict '+label)
        units=t[['Experiment_ID','Repetition','Outer_Fold']].drop_duplicates();need(len(units)==expected_units,'Outer unit count mismatch '+label)
        data=self.load_inputs();baseparts=self.partitions();details=[]
        for exp,g in t.groupby('Experiment_ID',sort=False):
            cohort=('IBM' if exp.startswith('IBM') else 'HR_Sensitivity_A' if exp.startswith('HR_Sensitivity_A') else 'HR_Sensitivity_B' if exp.startswith('HR_Sensitivity_B') else 'HR_Primary');kind='Extended' if '_Extended_' in exp else 'Core';key=cohort+'_'+kind
            available(key in data,'Exact input not mapped '+key);source=data[key][1];target=source.set_index('Row_ID').Attrition
            for rep,part in g.groupby('Repetition'):
                need(set(part.Row_ID)==set(source.Row_ID),'Missing/extra employees '+exp+'/'+rep)
                need(np.array_equal(number(part.Observed_Target).to_numpy(),number(target.loc[part.Row_ID]).to_numpy()),'Target alignment mismatch '+exp)
            for sid,part in g.groupby('Split_ID'):
                if sid in baseparts:need(set(part.Row_ID)==baseparts[sid][1],'Frozen held-out membership mismatch '+sid)
                elif set(g.Repetition)<=set(['1','2','3']):raise Gap('Unknown main split '+sid)
            y=binary(g.Observed_Target);c=binary(g.Predicted_Class);p=number(g.Calibrated_Probability).to_numpy();raw=number(g.Uncalibrated_Probability).to_numpy();thr=number(g.Selected_Threshold).to_numpy()
            need(np.isfinite(p).all() and np.isfinite(raw).all() and ((p>=0)&(p<=1)&(raw>=0)&(raw<=1)).all(),'Invalid raw/calibrated probability')
            need(np.isfinite(thr).all() and np.array_equal(c,(p>=thr).astype(int)),'Saved class disagrees with >= cutoff')
            if 'Outer_Seed' in g:
                expected=g.Repetition.map({'1':42,'2':142,'3':242,'4':342,'5':442});need(np.array_equal(number(g.Outer_Seed).to_numpy(),expected.to_numpy()),'Outer seed mismatch')
            details.append({'Analysis':label,'Experiment_ID':exp,'Rows':len(g),'Employees':g.Row_ID.nunique(),'Units':g.Split_ID.nunique()})
        self.detail(label.replace('.','_')+'_Prediction_Scope.csv',details)
        return str(len(t))+' rows; '+str(len(units))+' outer evaluations; matched targets and valid raw/calibrated probabilities/classes'
    def reconcile_metrics(self,label,p):
        name={'P9':'Step4_Primary_Outer_Fold_Results.csv','P12.1':'Step4_HR_Target_Sensitivity_Results.csv','P12.2':'Step4_Elastic_Net_Sensitivity_Results.csv','P12.3':'Step4_Robustness_Results.csv','P12.6':'Step4_Feature_Block_Ablation_Results.csv','P12.7':'Step4_Ordinal_Categorical_Encoding_Sensitivity_Results.csv'}[label]
        saved=self.read(label,name);available({'Summary_Level','Metric','Value','Probability_Stream'}<=set(saved),'Metric schema unavailable')
        if 'Experiment_ID' not in saved and 'Procedure_ID' in saved:saved=saved.rename(columns={'Procedure_ID':'Experiment_ID'})
        rows=[];recalcs={}
        for keys,g in p.groupby(['Experiment_ID','Repetition','Outer_Fold'],sort=False):
            for stream,col in [('UNCALIBRATED','Uncalibrated_Probability'),('CALIBRATED','Calibrated_Probability')]:
                d=scores(g.Observed_Target,number(g[col]),g.Predicted_Class if stream=='CALIBRATED' else None)
                slope,intercept=diagnostic(number(g.Observed_Target),number(g[col]));d.update(Calibration_Slope=slope,Calibration_Intercept=intercept);recalcs[(*keys,stream)]=d
        for keys,g in p.groupby(['Experiment_ID','Repetition'],sort=False):
            for stream,col in [('UNCALIBRATED','Uncalibrated_Probability'),('CALIBRATED','Calibrated_Probability')]:
                d=scores(g.Observed_Target,number(g[col]),g.Predicted_Class if stream=='CALIBRATED' else None)
                slope,intercept=diagnostic(number(g.Observed_Target),number(g[col]));d.update(Calibration_Slope=slope,Calibration_Intercept=intercept);recalcs[(*keys,'',stream)]=d
        required=saved[saved.Summary_Level.isin(['OUTER_SPLIT','REPETITION_POOLED'])];available(len(required)>0,'No saved outer/pooled metrics')
        supported=set(next(iter(recalcs.values())))|set(scores([0,1],[.2,.8],[0,1]))
        for r in required.to_dict('records'):
            if r['Metric'] not in supported:continue
            d=recalcs.get((r['Experiment_ID'],r['Repetition'],r['Outer_Fold'],r['Probability_Stream']));need(d is not None,'Saved metric key absent from predictions')
            actual=d.get(r['Metric']);value=r['Value']
            if actual is None:need(value=='','Undefined metric must retain N/A')
            else:need(value!='' and np.isclose(float(value),actual,atol=self.c['METRIC_ATOL'],rtol=self.c['METRIC_RTOL']),'Metric mismatch '+repr({**r,'Recalculated':actual}))
            rows.append({'Analysis':label,'Experiment_ID':r['Experiment_ID'],'Repetition':r['Repetition'],'Outer_Fold':r['Outer_Fold'],'Stream':r['Probability_Stream'],'Metric':r['Metric'],'Saved':value,'Recalculated':actual,'Status':'PASS'})
        need(len(rows)>0,'No numeric metrics compared');self.detail(label.replace('.','_')+'_Metric_Reconciliation.csv',rows)
        return str(len(rows))+' AP/ROC-AUC/Brier/logloss/confusion metrics recalculated; calibration diagnostic regressions audited separately; AP is not trapezoidal PR-AUC'
    def predictions(self):
        for label,count,nexp in [('P9',300,20),('P12.1',300,20),('P12.2',60,4),('P12.3',300,20),('P12.6',210,14),('P12.7',30,2)]:
            def check(l=label,n=count,e=nexp):
                p=self.prediction_table(l);need(p.Experiment_ID.nunique()==e,'Procedure count conflict');return self.validate_predictions(l,p,n,[1,2,3])
            self.check('PREDICTIONS_'+label,'STEP4',check,'Exact registered procedure/population/repetition/fold scope')
            self.check('METRICS_'+label,'STEP4',lambda l=label:self.reconcile_metrics(l,self.prediction_table(l)),'Saved outer metrics agree with independent prediction-based calculations')
        def stability():
            p=self.prediction_table('P9');s=self.prediction_table('P11');keys=['Experiment_ID','Repetition','Row_ID'];over=s[number(s.Repetition)<=3]
            if len(over):
                j=over.merge(p,on=keys,validate='one_to_one',suffixes=('_S','_P'));need(len(j)==len(over),'Stability original overlap incomplete')
                for col in ['Observed_Target','Outer_Fold','Calibrated_Probability','Predicted_Class']:need(np.allclose(number(j[col+'_S']),number(j[col+'_P']),atol=1e-12,rtol=1e-12),'Overlapping stability values differ')
            extra=s[number(s.Repetition)>3];need(len(extra)==6438 and set(extra.Repetition)=={'4','5'} and extra.Experiment_ID.nunique()==3 and extra.Split_ID.nunique()==20,'Registered additional stability scope differs')
            need(not extra.duplicated(keys).any(),'Additional stability duplicated')
            self.validate_predictions('P11',extra,30,[4,5]);return 'Original three repetitions reconciled where present; 6438 extra rows/30 evaluations kept separately; no five-vs-three contest'
        self.check('STABILITY_SEPARATION','STEP4',stability,'Three shortlisted procedures add registered repetitions4/5 only')
        def calcbranches():
            for label,n in [('P12.4',300),('P12.5',300)]:
                e=self.root(label);need(e.get('Status') in ['COMPLETE_VALIDATED','COMPLETE_VALIDATED_OUTER_RESULTS','COMPLETE_VALID_SUPPORT'],'Calculation evidence not complete '+label)
            return 'Saved calculation roots identified; dedicated stream/scenario reconciliation required below'
        self.check('CALCULATION_BRANCH_IDENTITIES','STEP4',calcbranches,'No fitting or changed primary reference',kind='SAVED_RECORDS_AND_IDENTITY')
        self.check('COST_AND_STREAM_FULL_RECONCILIATION','STEP4',self.calculation_branches,'600 raw/calibrated streams and1200 registered cost scenario evaluations independently reconciled')
        # Diagnostic matches are included in per-analysis metric checks, including N/A availability.
        self.check('CALIBRATION_DIAGNOSTIC_SCOPE','STEP4',lambda:'Evaluation-only diagnostic regression uses clipped logits, joint intercept/slope,100 iterations and separation/conditioning N/A rules; no probabilities or procedures altered.','Metric checks include slope/intercept and undefined diagnostics',kind='FRESH_DIAGNOSTIC_VERIFICATION',critical='NONBLOCKING')

    def calculation_branches(self):
        base=self.prediction_table('P9');train=self.read('P9','Step4_Primary_Calibration_Evidence.csv');rows=[]
        bg={k:g for k,g in base.groupby(['Experiment_ID','Repetition','Outer_Fold'],sort=False)};tg={k:g for k,g in train.groupby(['Experiment_ID','Repetition','Outer_Fold'],sort=False)}
        for label,expected in [('P12.4',600),('P12.5',1200)]:
            pred=self.read(label,'Step4_Phase12_Predictions.csv');res=self.read(label,'Step4_Robustness_Results.csv');keys=['Procedure_ID','Variant','Probability_Stream','Repetition','Outer_Fold'];need(not pred.duplicated(keys+['Row_ID']).any(),'Duplicate calculation prediction key');groups=pred.groupby(keys,sort=False);need(len(groups)==expected,'Calculation evaluation count differs')
            need(pred.Primary_Stream_Changed.eq('False').all(),'Primary probability stream changed')
            for key,g in groups:
                proc,variant,stream,rep,fold=key;b=bg[(proc,rep,fold)];tr=tg[(proc,rep,fold)];col='Calibrated_Probability' if stream=='CALIBRATED' else 'Uncalibrated_Probability';traincol='Calibrated_OOF_Probability' if stream=='CALIBRATED' else 'Uncalibrated_OOF_Probability'
                need(g.Row_ID.tolist()==b.Row_ID.tolist() and np.array_equal(number(g.Observed_Target),number(b.Observed_Target)) and np.allclose(number(g.Probability),number(b[col]),atol=1e-12,rtol=1e-12),'Reference prediction stream differs')
                if label=='P12.5':
                    fn=int(g.C_FN.iloc[0]);fp=int(g.C_FP.iloc[0]);need(fn in [1,2,3,5] and fp==1,'Unregistered cost ratio');cut=cost_cutoff(tr.Observed_Target,number(tr[traincol]),fn,fp)
                else:cut=cutoff(tr.Observed_Target,number(tr[traincol]))
                need(np.allclose(number(g.Selected_Threshold),cut,atol=1e-12,rtol=1e-12) and np.array_equal(number(g.Predicted_Class),(number(g.Probability)>=cut).astype(int)),'Training-side threshold/classes differ')
                d=scores(g.Observed_Target,number(g.Probability),g.Predicted_Class)
                if label=='P12.5':d.update(Hypothetical_Cost=fn*d['FN']+d['FP'],Hypothetical_Cost_Per_Employee=(fn*d['FN']+d['FP'])/len(g))
                rr=res[(res.Procedure_ID==proc)&(res.Variant==variant)&(res.Probability_Stream==stream)&(res.Repetition==rep)&(res.Outer_Fold==fold)&res.Summary_Level.eq('OUTER_SPLIT')]
                for metric,val in d.items():
                    row=rr[rr.Metric.eq(metric)]
                    if len(row)==0 and metric in ['Outcome_Prevalence','Selection_Rate','False_Positive_Rate']:continue
                    need(len(row)==1 and val is not None and np.isclose(float(row.Value.iloc[0]),val,atol=1e-10,rtol=1e-10),'Calculation result mismatch '+label+'/'+metric);rows.append({'Branch':label,'Procedure':proc,'Variant':variant,'Stream':stream,'Repetition':rep,'Outer_Fold':fold,'Metric':metric,'Value':val})
        self.detail('Cost_and_Stream_Reconciliation.csv',rows);return str(len(rows))+' metric checks across600 probability stream and1200 cost scenarios; hypothetical costs, no organizational approval inferred'

    def training(self):
        def selected():
            inner=self.read('P9','Step4_Primary_Inner_Candidate_Scores.csv');chosen=self.read('P9','Step4_Primary_Selected_Candidates.csv');catalog=self.read('P9','Step4_Primary_Candidate_Lists.csv');rows=[]
            for (exp,sid),g in inner.groupby(['Experiment_ID','Split_ID'],sort=False):
                family=next((x for x in ['LR','RF','XGBoost','LightGBM','CatBoost'] if '_'+x+'_' in exp),None);eligible=[]
                for cid,a in g.groupby('Candidate_ID',sort=False):
                    need(set(a.Inner_Fold)=={'1','2','3','4'} and len(a)==4,'Incomplete candidate inner folds')
                    ok=a.Status.eq('PASS').all();need(a.Candidate_Eligible.eq(str(ok)).all(),'Convergence eligibility differs')
                    if ok:
                        vals=number(a.Inner_AP);need(np.isfinite(vals).all(),'Invalid eligible inner AP');params=json.loads(a.Parameters_JSON.iloc[0]);eligible.append((float(vals.mean()),cid,params))
                    else:need(a.loc[~a.Status.eq('PASS'),'Failure_Reason'].eq('NONCONVERGED_INELIGIBLE').all(),'Unexplained candidate failure')
                need(eligible,'No eligible candidate');best=max(v[0] for v in eligible);pick=min([v for v in eligible if abs(v[0]-best)<=1e-12],key=lambda v:tie_key(family,v[2],v[1]))
                c=chosen[(chosen.Experiment_ID==exp)&(chosen.Split_ID==sid)];need(len(c)==1 and c.Candidate_ID.iloc[0]==pick[1],'Selected candidate violates inner AP/tie rule')
                need(np.isclose(float(c.Mean_Inner_AP.iloc[0]),pick[0],atol=1e-12,rtol=1e-12),'Saved selected mean AP differs')
                cat=catalog[catalog.Split_ID.eq(sid)&catalog.Model.eq(g.Experiment_ID.iloc[0].split('_PRIMARY')[0].split('_')[-1])] if False else catalog[catalog.Split_ID.eq(sid)&catalog.Candidate_ID.isin(g.Candidate_ID)]
                need(set(cat.Candidate_ID)==set(g.Candidate_ID),'Executed candidate catalog mismatch');rows.append({'Experiment':exp,'Split':sid,'Selected':pick[1],'Mean_Inner_AP':pick[0]})
            need(len(rows)==300,'Expected300 primary selections');self.detail('Primary_Inner_AP_Selections.csv',rows);return '300 selections independently checked against all candidate inner scores and frozen family ties'
        self.check('PRIMARY_INNER_AP_AND_TIES','STEP4',selected,'Four uncalibrated inner scores, convergence eligibility, family tie rule')
        def thresholds():
            train=self.read('P9','Step4_Primary_Calibration_Evidence.csv');pred=self.prediction_table('P9');parts=self.partitions();rows=[]
            for (exp,sid),g in train.groupby(['Experiment_ID','Split_ID'],sort=False):
                need(sid in parts and set(g.Row_ID)==parts[sid][0] and g.Row_ID.is_unique,'Threshold OOF not exactly outer train')
                cut=cutoff(g.Observed_Target,number(g.Calibrated_OOF_Probability));p=pred[(pred.Experiment_ID==exp)&(pred.Split_ID==sid)];need(len(p)>0 and np.allclose(number(p.Selected_Threshold),cut,atol=1e-12,rtol=1e-12),'MCC higher-tie threshold differs');rows.append({'Experiment':exp,'Split':sid,'Recalculated_Threshold':cut})
            need(len(rows)==300,'Expected300 threshold selections');self.detail('Primary_MCC_Threshold_Checks.csv',rows);return '300 training-side cutoff selections reproduced; held-out-test classes checked separately'
        self.check('PRIMARY_MCC_THRESHOLDS','STEP4',thresholds,'Training OOF MCC maximized; higher threshold tie tolerance1e-12')
        # Source text establishes implementation, not the historical fit memberships.
        def source():
            p=self.logical(self.cfg['EVIDENCE']['P9']['Path']);e=self.root('P9');entries=self.mapping[self.mapping.Original_Source_Path.str.endswith('/Step4_Phase9_Executed_Source.py')];available(len(set(entries.Packaged_Relative_Path))==1,'Exact executed primary source missing');src=self.logical(entries.iloc[0].Original_Source_Path);s=src.read_text(encoding='utf-8-sig');ast.parse(s)
            need("ensemble=False" in s and "method='sigmoid'" in s and 'CalibratedClassifierCV(estimator=base' in s,'Complete-pipeline sigmoid configuration absent')
            need("steps" in s or 'Pipeline(' in s,'Pipeline construction absent');need('Training_ID_Hash' in s and 'Excluded_ID_Hash' in s,'Fit partition guard absent')
            return 'Hash-bound executed source contains full-pipeline sigmoid ensemble=False and fit-membership guards; source inspection alone does not prove execution'
        self.check('SOURCE_CALIBRATION_IMPLEMENTATION','STEP4',source,'Executed-source identity with full-pipeline post-selection calibration',kind='SAVED_RECORDS_AND_STATIC_SOURCE')
        self.check('HISTORICAL_FIT_MEMBERSHIP_AUDIT','STEP4',self.fit_memberships,'Every completed main primary/target/sensitivity/blind fit signature matches frozen nested training/exclusion sets',kind='SAVED_EXECUTION_RECORDS_AND_INDEPENDENT_PARTITION_RECONSTRUCTION')
        self.check('SENSITIVITY_SEARCH_AND_THRESHOLDS','STEP4',self.sensitivity_training,'Registered candidate budgets, selected inner AP ties and training-only MCC cutoffs on all sensitivity units')
        self.gap('ALL_REGISTERED_PARAMETER_LISTS_AND_SEEDS','STEP4','Independently reconcile full registered parameter spaces, candidate sampling seeds and branch-specific optimization amendments against exact catalogs/seed records. Candidate-count and chosen-AP checks alone do not establish this.')

    def sensitivity_training(self):
        rows=[]
        for label,count in [('P12.2',60),('P12.3',300),('P12.6',210),('P12.7',30)]:
            inner=self.read(label,'Step4_Phase12_inner.csv');chosen=self.read(label,'Step4_Phase12_selected.csv');train=self.read(label,'Step4_Phase12_calibration.csv');pred=self.prediction_table(label);parts=self.partitions()
            for (exp,sid),g in inner.groupby(['Procedure_ID','Split_ID'],sort=False):
                family=next((x for x in ['LR','RF','XGBoost','LightGBM','CatBoost'] if '_'+x+'_' in exp),None);budget=12 if label=='P12.2' else {'LR':5 if exp.startswith('IBM') else 4,'RF':27,'XGBoost':50,'LightGBM':50,'CatBoost':40}[family];need(g.Candidate_ID.nunique()==budget and len(g)==4*budget,'Registered search budget differs '+exp);eligible=[]
                for cid,a in g.groupby('Candidate_ID',sort=False):
                    need(len(a)==4 and set(a.Inner_Fold)=={'1','2','3','4'} and a.Parameters_JSON.nunique()==1,'Candidate inner coverage/parameters differ');ok=a.Status.eq('PASS').all();need(a.Candidate_Eligible.eq(str(ok)).all(),'Candidate eligibility conflict')
                    if ok:eligible.append((float(number(a.Inner_AP).mean()),cid,json.loads(a.Parameters_JSON.iloc[0])))
                    else:need(a.loc[~a.Status.eq('PASS'),'Failure_Reason'].eq('NONCONVERGED_INELIGIBLE').all(),'Unexplained candidate fitting failure')
                need(eligible,'No eligible candidates');top=max(a[0] for a in eligible);pick=min([a for a in eligible if abs(a[0]-top)<=1e-12],key=lambda a:tie_key(family,a[2],a[1],int(a[1].split('_')[-1]) if label=='P12.2' else 0,label=='P12.2'))
                ch=chosen[(chosen.Procedure_ID==exp)&(chosen.Split_ID==sid)];need(len(ch)==1 and ch.Candidate_ID.iloc[0]==pick[1] and np.isclose(float(ch.Mean_Inner_AP.iloc[0]),pick[0],atol=1e-12,rtol=1e-12),'Sensitivity selected candidate differs')
                tr=train[(train.Procedure_ID==exp)&(train.Split_ID==sid)];p=pred[(pred.Procedure_ID==exp)&(pred.Split_ID==sid)];need(sid in parts and tr.Row_ID.is_unique and set(tr.Row_ID)==parts[sid][0] and not set(tr.Row_ID)&set(p.Row_ID),'Threshold-side parent coverage differs');cut=cutoff(tr.Observed_Target,number(tr.Calibrated_OOF_Probability));need(np.allclose(number(p.Selected_Threshold),cut,atol=1e-12,rtol=1e-12),'Sensitivity cutoff differs');rows.append({'Branch':label,'Procedure':exp,'Split':sid,'Budget':budget,'Selected_Candidate':pick[1],'Threshold':cut})
            need(sum(r['Branch']==label for r in rows)==count,'Sensitivity training-unit count differs')
        self.detail('Sensitivity_Search_and_Thresholds.csv',rows);return str(len(rows))+' sensitivity unit search/budget/tie/threshold checks; Elastic-Net smallerC/largerl1_ratio/earlier order'

    def fit_memberships(self):
        outer=self.partitions();inner=table(self.by_name('Step4_Inner_Fold_Manifest.csv'));aux=table(self.by_name('Step4_Auxiliary_Fold_Manifest.csv'));expected_per_parent={};rows=[]
        def expected(sid,cids):
            cachekey=(sid,tuple(cids))
            if cachekey in expected_per_parent:return expected_per_parent[cachekey]
            available(sid in outer,'Frozen parent missing '+sid);train,test=outer[sid];answer=[]
            def add(context,ids,excluded):answer.append((context,len(ids),idhash(ids),idhash(excluded)))
            for cid in cids:
                for k in range(1,5):
                    g=inner[inner.inner_split_id.eq(sid+'__INNER_f'+str(k))];available(len(g)>0,'Missing inner partition');ids=set(g.loc[g.Assignment_Role.eq('TRAIN'),'Row_ID']);valid=set(g.loc[g.Assignment_Role.eq('VALIDATION'),'Row_ID']);add(cid+'/INNER_'+str(k),ids,test|valid)
            for k in range(1,5):
                parent=sid+'__THRESHOLD_f'+str(k);g=aux[aux.context_id.eq(parent)];available(len(g)>0,'Threshold parent missing');ids=set(g.loc[g.Assignment_Role.eq('TRAIN'),'Row_ID']);valid=set(g.loc[g.Assignment_Role.eq('VALIDATION'),'Row_ID']);excluded=test|valid;add('THRESHOLD_'+str(k)+'/RAW',ids,excluded);add('THRESHOLD_'+str(k)+'/CALIBRATED',ids,excluded)
                for cf in range(1,4):
                    q=aux[aux.context_id.eq(parent+'__THRESHOLD_FIT_CALIBRATION_f'+str(cf))];available(len(q)>0,'Nested threshold-fit calibration missing');add('THRESHOLD_'+str(k)+'/CALIBRATED',set(q.loc[q.Assignment_Role.eq('TRAIN'),'Row_ID']),excluded)
            add('FINAL_RAW',train,test);add('FINAL_CALIBRATED',train,test)
            for cf in range(1,4):
                q=aux[aux.context_id.eq(sid+'__FINAL_CALIBRATION_f'+str(cf))];available(len(q)>0,'Final calibration partition missing');add('FINAL_CALIBRATED',set(q.loc[q.Assignment_Role.eq('TRAIN'),'Row_ID']),test)
            expected_per_parent[cachekey]=Counter(answer);return expected_per_parent[cachekey]
        for label,n in [('P9',300),('P12.1',300),('P12.2',60),('P12.3',300),('P12.6',210),('P12.7',30),('P13',30)]:
            available(label in self.cfg['EXECUTION_RUNS'],'Exact execution run not configured '+label);prefix=self.cfg['EXECUTION_RUNS'][label]+'/'
            selected=self.mapping[self.mapping.Original_Source_Path.str.startswith(prefix)&self.mapping.Original_Source_Path.str.endswith('/Complete.json')]
            selected=selected[selected.Original_Source_Path.str.contains('/Blind_Units/' if label=='P13' else '/Units/',regex=False)]
            selected=selected.drop_duplicates('Original_Source_Path');available(len(selected)==n,'Expected '+str(n)+' exact completed-unit receipts for '+label+'; found '+str(len(selected)))
            for entry in selected.to_dict('records'):
                receipt=self.json(self.logical(entry['Original_Source_Path']));need(receipt['Status']=='VALIDATED_COMPLETE','Completed unit status conflict');outs=receipt.get('Outputs',{})
                available(all(k in outs for k in ['predictions','audit','inner']),'Per-unit predictions/audit/inner outputs unavailable')
                def get(k):
                    spec=outs[k];p=self.logical(spec['Path']);need(digest(p)==spec['SHA256'],'Unit output hash differs');return table(p)
                p=get('predictions');a=get('audit');i=get('inner');available(len(p)>0 and p.Split_ID.nunique()==1 and p.Experiment_ID.nunique()==1,'Per-unit identity ambiguous');sid=p.Split_ID.iloc[0];exp=p.Experiment_ID.iloc[0];cids=sorted(i.Candidate_ID.unique());wanted=expected(sid,cids)
                need(a.Status.eq('PASS').all(),'Guarded audit contains failure');actual=Counter((r['Context'],int(r['N_Train']),r['Training_ID_Hash'],r['Excluded_ID_Hash']) for r in a.to_dict('records'));need(actual==wanted,'Guarded-fit signatures/counts differ '+label+'/'+exp+'/'+sid)
                rows.append({'Branch':label,'Experiment':exp,'Split':sid,'Recorded_Base_Fits':len(a),'Receipt':entry['Packaged_Relative_Path'],'Evidence_Type':'Historical guarded-fit records checked against independently reconstructed frozen memberships'})
                if len(rows)%50==0:print('FIT MEMBERSHIP AUDIT',len(rows),'units',flush=True)
        self.detail('Historical_Guarded_Fit_Memberships.csv',rows);return str(len(rows))+' completed unit guarded-fit signatures independently matched; source hashes and saved runtime evidence, not a fresh training execution'

    def baselines(self):
        def reconstruct():
            data=self.load_inputs();outer=self.outer();rows=[]
            for label,cohort,name in [('BASELINE_IBM','IBM','Step4_Baseline_Predictions.csv'),('BASELINE_HR','HR_Primary','Step4_HR_Primary_Baseline_Predictions.csv')]:
                t=self.read(label,name);source=data[cohort+'_Core'][1];y=source.set_index('Row_ID').Attrition.astype(int)
                for (rep,fold),g in t.groupby(['Repetition','Outer_Fold'],sort=False):
                    sid=cohort+'__MAIN_r'+rep+'__OUTER_f'+fold;parts=outer[outer.Split_ID.eq(sid)];available(len(parts)>0,'Missing baseline fold '+sid)
                    train=parts.loc[parts.Assignment_Role.eq('TRAIN'),'Row_ID'].tolist();test=parts.loc[parts.Assignment_Role.eq('TEST'),'Row_ID'].tolist();p=float(y.loc[train].mean());need(p!=.5,'Undocumented majority tie')
                    seed=8000+5*(int(rep)-1)+int(fold)-1;random_classes=random.Random(seed).choices([0,1],weights=[1-p,p],k=len(test))
                    for base,a in g.groupby('Baseline_Type',sort=False):
                        need(a.Row_ID.tolist()==test,'Baseline test ordering differs');need(np.array_equal(number(a.Observed_Target),y.loc[test]),'Baseline target mismatch');need(np.allclose(number(a.Training_Prevalence),p,atol=1e-12,rtol=1e-12),'Training prevalence differs')
                        if base=='Majority_Class':need(a.Predicted_Probability.eq('').all() and number(a.Predicted_Class).eq(int(p>.5)).all(),'Majority baseline mismatch')
                        elif base=='Stratified_Random':need(a.Predicted_Probability.eq('').all() and number(a.Baseline_Seed).eq(seed).all() and np.array_equal(number(a.Predicted_Class),random_classes),'Random baseline mismatch')
                        elif base in ['Prevalence_Probability','Prevalence_Only','Training_Prevalence']:need(a.Predicted_Class.eq('').all() and np.allclose(number(a.Predicted_Probability),p,atol=1e-12,rtol=1e-12),'Prevalence stream mismatch')
                        else:raise Gap('Unrecognized baseline label '+base)
                        rows.append({'Cohort':cohort,'Split':sid,'Baseline':base,'Seed':seed if base=='Stratified_Random' else '', 'Status':'PASS'})
            need(len(rows)==90,'Expected2 cohorts*15 folds*3 baselines');self.detail('Baseline_Reconstruction.csv',rows);return 'All90 baseline split procedures reconstructed from training labels and random.Random(seed).choices; intentional N/As preserved'
        self.check('BASELINE_RECONSTRUCTION','STEP4',reconstruct,'Saved majority/random/prevalence outputs reproducible without predictive fitting')

    def fairness(self):
        def joined():
            a=self.read('P13','Step4_Fairness_Aware_Predictions.csv');b=self.read('P13','Step4_Fairness_Blind_Predictions.csv');counts=self.read('P13','Step4_Fairness_Subgroup_Counts.csv');reps=self.read('P13','Step4_Fairness_By_Repetition.csv');out=[]
            for cohort,proc in PRINCIPALS.items():
                protected=table(self.by_name(cohort+'_Protected_Attributes.csv'));need(protected.Row_ID.is_unique,'Protected employee duplicates')
                for branch,t in [('AWARE',a),('BLIND',b)]:
                    p=t[t.Reference_Procedure_ID.eq(proc)];need(len(p)==3*len(protected) and set(p.Repetition)=={'1','2','3'} and not p.duplicated(['Repetition','Row_ID']).any(),'Fairness scope mismatch')
                    j=p.merge(protected,on='Row_ID',how='left',validate='many_to_one',indicator=True);need(j._merge.eq('both').all() and len(j)==len(p),'Protected join missing/multiplied');need(np.array_equal(number(j.Observed_Target),number(j.Attrition)),'Joined target disagreement')
                    need(np.array_equal(number(p.Predicted_Class),(number(p.Calibrated_Probability)>=number(p.Selected_Threshold)).astype(int)),'Fairness class mismatch')
                    for r in counts[counts.Cohort.eq(cohort)].to_dict('records'):
                        s=protected if r['Attribute']=='OVERALL' else protected[protected[r['Attribute']].eq(r['Group'])];pos=int(number(s.Attrition).sum());neg=len(s)-pos;tier='COUNTS_ONLY' if min(pos,neg)<10 else 'STRONG_INSTABILITY_WARNING' if min(pos,neg)<20 else 'EXPLORATORY_WITH_UNCERTAINTY'
                        need(int(r['Unique_Employees'])==len(s) and int(r['Positive_Employees'])==pos and int(r['Negative_Employees'])==neg and r['Sufficiency_Tier']==tier,'Unique subgroup counts/suppression tier differs')
                        if tier=='COUNTS_ONLY':continue
                        subgroup=j if r['Attribute']=='OVERALL' else j[j[r['Attribute']].eq(r['Group'])]
                        for rep,g in subgroup.groupby('Repetition'):
                            d=scores(g.Observed_Target,number(g.Calibrated_Probability),g.Predicted_Class)
                            for metric in ['Outcome_Prevalence','Selection_Rate','Recall','False_Positive_Rate','Precision','Specificity','Balanced_Accuracy','Average_Precision','Brier_Score']:
                                saved=reps[(reps.Cohort==cohort)&(reps.Fairness_Branch==branch)&(reps.Attribute==r['Attribute'])&(reps.Group==r['Group'])&(reps.Repetition==rep)&(reps.Metric==metric)];need(len(saved)==1,'Fairness metric key absent/duplicate');value=d[metric];need(value is not None and np.isclose(float(saved.Value.iloc[0]),value,atol=1e-12,rtol=1e-12),'Fairness metric mismatch');out.append({'Cohort':cohort,'Branch':branch,'Attribute':r['Attribute'],'Group':r['Group'],'Repetition':rep,'Metric':metric,'Value':value})
                aa=a[a.Reference_Procedure_ID.eq(proc)].sort_values(['Repetition','Row_ID']);bb=b[b.Reference_Procedure_ID.eq(proc)].sort_values(['Repetition','Row_ID']);need(aa[['Repetition','Row_ID','Outer_Fold','Split_ID','Observed_Target']].reset_index(drop=True).equals(bb[['Repetition','Row_ID','Outer_Fold','Split_ID','Observed_Target']].reset_index(drop=True)),'Aware/blind split alignment differs')
            self.detail('Fairness_Independent_Subgroup_Metrics.csv',out);return str(len(out))+' subgroup metrics recalculated; many-to-one joins, unique counts and matched aware/blind scopes checked'
        self.check('FAIRNESS_JOIN_COUNTS_METRICS','STEP4',joined,'Matched principal procedures; unique counts and sufficiency tiers')
        def suppressed():
            results=self.read('P13','Step4_Fairness_Results.csv');counts=self.read('P13','Step4_Fairness_Subgroup_Counts.csv');scope=self.read('P13','Step4_Fairness_Scope_Register.csv')
            need(set(scope.loc[scope.Attribute.eq('Sex_Gender_Category'),'Reference_Group'])=={'M'} and set(scope.loc[scope.Attribute.eq('Age_Group'),'Reference_Group'])=={'30-39'},'Approved reference groups changed')
            for r in counts[counts.Sufficiency_Tier.eq('COUNTS_ONLY')].to_dict('records'):
                g=results[(results.Cohort==r['Cohort'])&(results.Attribute==r['Attribute'])&(results.Group==r['Group'])];need(len(g)>0 and g.Point_Estimate.eq('').all() and g.CI_Status.eq('SUPPRESSED_COUNTS_ONLY').all(),'Counts-only group not suppressed')
            return 'References M/30–39 preserved; sparse subgroups suppressed; intervals do not certify fairness; HR-only exploratory references remain separately limited'
        self.check('FAIRNESS_SUPPRESSION_AND_REFERENCES','STEP4',suppressed,'Count-based limitations and configured disparity directions retained')
        self.check('FAIRNESS_DISPARITY_RECONCILIATION','STEP4',self.fairness_disparities,'Paired disparity directions/ratios and mean-of-repetition results independently reproduced')
        self.gap('FAIRNESS_INTERVAL_AND_BLIND_FEATURE_AUDIT','STEP4','Verify saved conditional interval/invalid-resample records and actual blind predictor lists against their exact executed source/Before_Fitting receipts. Do not regenerate valid bootstrap samples solely to audit them.')

    def fairness_disparities(self):
        reps=self.read('P13','Step4_Fairness_By_Repetition.csv');disp=self.read('P13','Step4_Fairness_Disparities.csv');comp=self.read('P13','Step4_Fairness_Aware_Blind_Comparison.csv');result=self.read('P13','Step4_Fairness_Results.csv');means={};out=[]
        for k,g in reps.groupby(['Cohort','Fairness_Branch','Attribute','Group','Metric'],sort=False):
            g=g.sort_values('Repetition');available(set(g.Repetition)=={'1','2','3'},'Incomplete subgroup repetition metric')
            if g.Value.eq('').all():
                need(g.Status.isin(['SUPPRESSED','N/A']).all() and g.Reason.ne('').all(),'Blank subgroup values lack explicit suppression/N/A reason');continue
            available(g.Value.ne('').all(),'Partially available subgroup repetition estimand needs explicit availability reconciliation')
            v=number(g.Value).to_numpy();need(np.isfinite(v).all(),'Nonfinite reported subgroup metric');means[k]=v
            rr=result[(result.Cohort==k[0])&(result.Fairness_Branch==k[1])&(result.Attribute==k[2])&(result.Group==k[3])&(result.Metric==k[4])];need(len(rr)==1 and np.isclose(float(rr.Point_Estimate.iloc[0]),v.mean(),atol=1e-12,rtol=1e-12),'Fairness mean estimand differs')
        mapping={'Selection_Rate_Difference':'Selection_Rate','Selection_Rate_Ratio':'Selection_Rate','True_Positive_Rate_Difference':'Recall','False_Positive_Rate_Difference':'False_Positive_Rate','Precision_Difference':'Precision'};disps={}
        for r in disp.to_dict('records'):
            metric=mapping[r['Metric']];k=(r['Cohort'],r['Fairness_Branch'],r['Attribute'],r['Group']);reference=(r['Cohort'],r['Fairness_Branch'],r['Attribute'],r['Reference_Group']);available((*k,metric) in means and (*reference,metric) in means,'Disparity source metrics unavailable');a=means[(*k,metric)];b=means[(*reference,metric)]
            if r['Metric'].endswith('Ratio'):available(np.all(b!=0),'Undefined selection-rate ratio requires explicit saved N/A');v=a/b
            else:v=a-b
            need(np.isclose(float(r['Point_Estimate']),v.mean(),atol=1e-12,rtol=1e-12),'Disparity direction or ratio estimand differs');disps[(*k,r['Metric'])]=v;out.append({'Cohort':r['Cohort'],'Branch':r['Fairness_Branch'],'Metric':r['Metric'],'Value':v.mean()})
        for r in comp.to_dict('records'):
            if r['Point_Estimate']=='':continue
            k=(r['Cohort'],r['Attribute'],r['Group'],r['Metric'])
            if r['Metric'] in mapping:
                a=disps[(k[0],'BLIND',*k[1:])];b=disps[(k[0],'AWARE',*k[1:])];v=np.abs(a)-np.abs(b) if r['Fairness_Branch']=='ABS_DISPARITY_BLIND_MINUS_AWARE' else a-b
            else:
                available((k[0],'BLIND',*k[1:]) in means and (k[0],'AWARE',*k[1:]) in means,'Unknown aware-blind comparison estimand');v=means[(k[0],'BLIND',*k[1:])]-means[(k[0],'AWARE',*k[1:])]
            need(np.isclose(float(r['Point_Estimate']),v.mean(),atol=1e-12,rtol=1e-12),'Aware-blind paired difference differs')
        self.detail('Fairness_Disparity_Reconciliation.csv',out);return str(len(out))+' directional disparity point estimates and all available paired changes reconciled; conditional bootstrap not repeated'

    def governance(self):
        def principal():
            reg=self.read('P14','Step4_Final_Model_Selection_Register.csv');available({'Cohort','Hierarchy_Selected_Procedure','First_Decisive_Criterion'}<=set(reg),'Final selection schema absent')
            for cohort,proc in PRINCIPALS.items():
                r=reg[reg.Cohort.eq(cohort)];need(len(r)==1 and r.Hierarchy_Selected_Procedure.iloc[0]==proc and r.Status.iloc[0]=='FINAL_RECORDED','Principal selection changed');need(r.Decision_Maker.iloc[0]=='Hawraa Slaiman' and r.Actual_Decision_Date.iloc[0]=='2026-11-01','Researcher decision identity/date mismatch');need(r.First_Decisive_Criterion.iloc[0]==('UNCERTAINTY_STABILITY' if cohort=='IBM' else 'OUTER_AP'),'Decisive criterion changed')
            return 'IBM Extended LR and HR Primary Core LR; Hawraa Slaiman2026-11-01; IBM stability/HR AP; no joint XGBoost winner'
        self.check('FINAL_PRINCIPAL_DECISIONS','STEP4',principal,'Actual confirmed principal procedures and hierarchy first decisive criteria',kind='SAVED_DECISION_RECORDS')
        def supplement():
            e=self.root('P14_FAIRNESS_SUPPLEMENT');need(e.get('Principal_Selections_Unchanged') is True,'Fairness supplement changes selections');need(e['Phase14_Original_Evidence_SHA256']==self.cfg['EVIDENCE']['P14']['SHA256'] and e['Fairness_Evidence_SHA256']==self.cfg['EVIDENCE']['P13']['SHA256'],'Fairness/selection lineage mismatch');return 'Versioned supplement binds original selection and completed fairness without rewriting historical status'
        self.check('FAIRNESS_SELECTION_LINEAGE','STEP4',supplement,'Historical selection preserved and completed fairness linked',kind='SAVED_RECORDS_AND_IDENTITY')
        self.gap('HIERARCHY_RATIONALE_RECONCILIATION','STEP4','Verify AP-best, actual paired uncertainty, five-repetition stability, mixed calibration, parsimony and the report rationale against full numerical evidence; researcher decision identity alone does not prove the hierarchy assessment.')
        self.gap('DEVIATIONS_AND_EXECUTION_ENVIRONMENTS','STEP4','Review all branch-specific environment receipts, Python patch change, Elastic-Net20000 selected-refit amendment and ablation scope amendments against exact execution identities. Phase9 requirements.txt alone is insufficient.')

    def external(self,spec,label):
        available(spec and spec.get('Path') and spec.get('SHA256'),label+' needs exact chosen path and existing recorded full SHA256; discovery candidates are not approval')
        p=Path(spec['Path']);available(p.is_file(),label+' exact file unavailable');need(re.fullmatch('[0-9a-fA-F]{64}',spec['SHA256']) is not None,'Full SHA256 required');need(digest(p)==spec['SHA256'].lower(),label+' historical recorded SHA256 mismatch')
        self.used[str(p)]=spec['SHA256'].lower()
        # Preserve selected external approval/review evidence for portable review.
        destination=self.run/'Selected_External_Evidence'/spec['SHA256'][:16]/p.name
        if destination.exists():need(digest(destination)==spec['SHA256'].lower(),'Selected external evidence copy changed')
        else:write(destination,p.read_bytes())
        return p
    def history_transfer(self):
        inspection=self.json(self.control/'Historical_Notebook_Inspection.json');self.detail('Historical_Notebook_State.csv',inspection)
        def historical():
            entries=[x for x in inspection if x['Source'].endswith('/Step3_Development_Notebook.ipynb')];available(len(entries)==1,'Historical Step3 source absent');p=self.logical(entries[0]['Source']);nb=self.json(p);errors=[]
            for i,c in enumerate(nb['cells'],1):
                for o in c.get('outputs',[]):
                    if o.get('output_type')=='error':errors.append({'Cell':i,'Code':''.join(c.get('source',[])),'Error':o.get('ename'),'Message':o.get('evalue')})
            self.detail('Historical_Step3_Stored_Error.csv',errors);need(len(errors)==1 and errors[0]['Error']=='AssertionError' and '09_step3_final_documentation' in errors[0]['Message'],'Historical error differs; review context')
            spec=self.c['STEP3_APPROVED'];proof=self.external(spec.get('Verification_Evidence'),'Step3 final verification');hashlist=self.external(spec.get('Recorded_Hash_List'),'Step3 approved recorded hash list')
            available(spec.get('Completed_Document_Entries'),'Choose exact paper/report entries from approved Step3 hash list')
            manifest=table(hashlist);available({'Path','SHA256'}<=set(manifest),'Configure hash-list column mapping; no guessed schema')
            for rel in spec['Completed_Document_Entries']:
                rr=manifest[manifest.Path.eq(rel)];need(len(rr)==1,'Ambiguous approved document entry');doc=(Path(self.c['STEP3_PACKAGE_DIR'])/rel).resolve();need(doc.is_relative_to(Path(self.c['STEP3_PACKAGE_DIR']).resolve()) and doc.is_file() and digest(doc)==rr.SHA256.iloc[0],'Final Step3 document identity mismatch');need(zipfile.is_zipfile(doc),'Not a DOCX package')
            available(spec.get('Resolution_Record'),'A dated existing completion/approval record explicitly resolving the required documents is required; filenames and valid DOCX alone are insufficient')
            resolution=self.json(self.external(spec['Resolution_Record'],'Step3 documentation resolution'))
            available(resolution.get('Documents_Completed') is True and resolution.get('Approved_Package_Verified') is True,'Existing resolution record does not establish completed approved documents')
            need(resolution.get('Verification_Evidence_SHA256')==digest(proof) and resolution.get('Recorded_Hash_List_SHA256')==digest(hashlist),'Historical resolution cites different verification/hash records')
            available(resolution.get('Reviewer') and resolution.get('Reviewed_At') and set(resolution.get('Completed_Document_Entries',[]))==set(spec['Completed_Document_Entries']),'Historical resolution attribution or exact completed-document scope missing')
            return 'Historical documentation-path issue supported as resolved by exact later verification/hash/document/resolution identities; no historical edit or modeling rerun'
        self.check('HISTORICAL_STEP3_DOCUMENTATION','HISTORY',historical,'Original error preserved; later approved document completion supported',kind='SAVED_RECORDS_AND_INDEPENDENT_IDENTITY',critical='NONBLOCKING')
        self.gap('STEP3_APPROVED_INPUT_LINEAGE','STEP4','After candidate inventory, configure exact approved Step3 verification/hash list and a recorded link identifying the Step4 source inputs. Matching current hashes alone does not establish earlier approval.')
        for variant in ['Strict','Expanded']:
            def transfer(v=variant):
                spec=self.c['TRANSFER'][v];ip=self.external(spec.get('Input'),v+' transfer input');mp=self.external(spec.get('Mapping'),v+' mapping');approval=self.external(spec.get('Approval_Evidence'),v+' transfer approval');d=table(ip)
                need('Row_ID' in d and d.Row_ID.is_unique and d.Row_ID.ne('').all(),'Transfer employee IDs missing/duplicate');need('Attrition' in d,'Transfer target absent');binary(d.Attrition)
                available(spec.get('Schema_Record'),'Exact approved construct/target/compensation-unit schema not configured');schema=self.json(self.external(spec['Schema_Record'],v+' approved schema'))
                available({'Predictors','Target_Version','Compensation_Source','Compensation_Units','Transform_Fit_Scope'}<=set(schema),'Approved transfer schema missing required scientific fields')
                need(set(schema['Predictors'])<=set(d),'Approved transfer constructs missing');need(schema['Transform_Fit_Scope']=='SOURCE_TRAINING_ONLY_APPLY_UNCHANGED_EXTERNALLY','Transfer compensation fit-scope conflicts');need(not any('rank' in c.lower() for c in schema['Predictors']),'Precomputed full-data rank cannot be the primary transfer feature')
                reviewed=self.review_record('STEP5_'+v.upper(),'STEP5')
                return v+' identities/schema checked; substantive source/target population, target and compensation-unit mapping reviewed: '+reviewed+'. No transfer experiments launched.'
            self.check('STEP5_'+variant.upper(),'STEP5',transfer,'Approved input/mapping identities, matched targets, units and source-training-only transform',kind='SAVED_APPROVAL_AND_INDEPENDENT_CHECKS')
        self.gap('STEP5_SOURCE_TRAINING_TRANSFORM','STEP5','Step5 must fit its primary compensation transformation on source-training data only and apply unchanged externally; approval/implementation record must be identity-bound before transfer experiments.')

    def report(self):
        def links():
            p=self.package/'06_Reports/Step4_Final_Internal_Modeling_Report.html';available(p.is_file(),'Final HTML absent');s=p.read_text(encoding='utf-8-sig');bad=[]
            for link in re.findall(r'(?:href|src)=[\"\']([^\"\']+)',s):
                if link.startswith(('http:','https:','data:','#','mailto:')):continue
                target=(p.parent/link.split('#')[0].split('?')[0]).resolve()
                if not target.is_relative_to(self.package) or not target.exists():bad.append(link)
            need(not bad,'Broken/escaping report links: '+repr(bad[:10]));return 'HTML package-relative links resolve; no claim of visual inspection'
        self.check('REPORT_LINKS','STEP4',links,'Portable package links resolve')
        self.gap('REPORT_NUMERIC_AND_SCIENTIFIC_RECONCILIATION','STEP4','Full report/README/table claim bindings, cohort/feature counts, ablation block memberships, fairness caveats and methodological limitations need component-level reconciliation. Keyword matches are not sufficient.')
        self.gap('FINAL_REPORT_VISUAL_REVIEW','STEP4','Open/render the actual final HTML (or generated versioned DOCX), inspect every section/table at readable scale and bind the review to its full SHA256. No local/Drive visual review has been performed by this notebook.')
        self.gap('HISTORICAL_END_TO_END_REQUIREMENT','STEP4','Read exact governing requirement on clean modeling execution. Historical zero stored errors is insufficient; verification-only execution is not a fresh training run. Resolve documented requirement with saved execution evidence or a recorded governing clarification; no automatic retraining.')

    def save_stage(self,stage):
        frame_write(self.run/(stage+'_Checks.csv'),self.rows,FIELDS);write(self.run/(stage+'_Sources.json'),jbytes(self.used))

def load_all(run):
    frames=[]
    for stage in STAGES:
        p=Path(run)/(stage+'_Checks.csv')
        if p.is_file():frames.append(table(p))
        else:frames.append(pd.DataFrame([dict(zip(FIELDS,[stage.upper()+'_STAGE_NOT_RUN','STEP4','CRITICAL','NOT_VERIFIED','UNVERIFIED_CLAIM','','','Stage not completed','All ordered stages complete','No stage result','Run the missing stage before finalizing.']))]))
    checks=pd.concat(frames,ignore_index=True)
    for keys in REQUIRED.values():
        for key in keys:
            scope,criticality=classification(key);row=checks[checks.Check_ID.eq(key)]
            if len(row)==0:
                checks=pd.concat([checks,pd.DataFrame([dict(zip(FIELDS,[key,scope,criticality,'NOT_VERIFIED','UNVERIFIED_CLAIM','','','Required check not produced','Every predefined required check evaluated','Criticality fixed before evaluation','Run the incomplete stage; do not drop this requirement.']))])],ignore_index=True)
            else:need(len(row)==1 and row.Scope.iloc[0]==scope and row.Criticality.iloc[0]==criticality,'Predefined check scope/criticality changed: '+key)
    need(checks.Status.isin(['PASS','FAIL','NOT_VERIFIED','NOT_APPLICABLE']).all(),'Unknown check status')
    return checks

def discover_step3(config,run):
    root=Path(config['STEP3_PACKAGE_DIR']);rows=[]
    print('Step3 approved package folder exists:',root.is_dir(),flush=True)
    if root.is_dir():
        for p in sorted(root.rglob('*')):
            if not p.is_file():continue
            name=p.name.lower();tags=[]
            for tag,pattern in [('VERIFICATION',r'verif|audit|completion|approved'),('RECORDED_HASH_LIST',r'sha256|hash|receipt'),('STRICT_INPUT',r'strict'),('EXPANDED_INPUT',r'expanded'),('MAPPING_SPECIFICATION',r'map|harmon|construct|compensation')]:
                if re.search(pattern,name):tags.append(tag)
            rows.append({'Package_Relative_Path':p.relative_to(root).as_posix(),'Exact_Path':str(p),'Candidate_Categories':';'.join(tags),'Bytes':p.stat().st_size,'Observed_SHA256':digest(p),'Identity_Basis':'NEW_OBSERVED_HASH_NOT_HISTORICAL_APPROVAL'})
    frame_write(Path(run)/'Step3_Candidate_Inventory.csv',rows,['Package_Relative_Path','Exact_Path','Candidate_Categories','Bytes','Observed_SHA256','Identity_Basis'])
    candidates=[x for x in rows if x['Candidate_Categories']];print('Candidate files (no selection):',len(candidates),flush=True)
    for x in candidates:print(x['Candidate_Categories'],x['Package_Relative_Path'],x['Observed_SHA256'],flush=True)
    return rows

def finalize(config,run,source):
    run=Path(run);package=Path(config['PACKAGE_DIR']);control=package/'08_Final_Verification';target=control/'Step4_Final_Hashes.csv'
    need(not target.exists(),'Final hashes already exist: read back only. For corrections create an explicitly named new package version and re-audit; do not mutate the hashed version.')
    checks=load_all(run);receipts=[]
    for stage in STAGES:
        receipt=run/(stage+'_Execution.json')
        if receipt.is_file():receipts.append(json.loads(receipt.read_text()))
    ordered=len(receipts)==len(STAGES) and all(x['Stage']==y and x['Exit']=='COMPLETED' for x,y in zip(receipts,STAGES)) and all(receipts[i]['Ended_UTC']<=receipts[i+1]['Started_UTC'] for i in range(len(receipts)-1))
    def extra(key,status,observed,expected):
        nonlocal checks
        checks=pd.concat([checks,pd.DataFrame([dict(zip(FIELDS,[key,'STEP4','CRITICAL',status,'FRESH_VERIFICATION','07_Code_and_Execution_Evidence/Step4_Phase16_Verification_Source.py',digest(source),observed,expected,'Fresh subprocess script stages only; not a modeling rerun.','' if status=='PASS' else 'Run every stage in order from a fresh notebook runtime.']))])],ignore_index=True)
    extra('FINAL_VERIFICATION_SCRIPT_EXECUTION','PASS' if ordered else 'NOT_VERIFIED','Ordered completed audit stages='+str(len(receipts)),'All verification-only script stages genuinely executed and logged')
    need(not checks.Check_ID.duplicated().any(),'Duplicate verification Check_ID')
    critical=checks[(checks.Criticality=='CRITICAL')&(checks.Scope=='STEP4')];step4='STEP4_TECHNICALLY_VERIFIED' if len(critical)>0 and critical.Status.eq('PASS').all() else 'STEP4_NOT_VERIFIED';transfer=checks[(checks.Criticality=='CRITICAL')&(checks.Scope=='STEP5')];step5='STEP5_HANDOFF_READY' if len(transfer)>0 and transfer.Status.eq('PASS').all() else 'STEP5_HANDOFF_NOT_READY'
    lock=control/'.Phase16_Finalization_Lock';control.mkdir(parents=True,exist_ok=True)
    with lock.open('x') as f:f.write(str(run))
    try:
        # Preserve original Phase15 controls, including the provisional inventory, under exact bytes.
        history=control/'Phase15_Historical_Controls';history.mkdir(exist_ok=True)
        e=json.loads((control/'Step4_Phase15_Run_Evidence.json').read_text())
        for name,h in e['Final_Control_Hashes_Excluding_This_Evidence'].items():
            p=control/name;need(p.is_file() and digest(p)==h,'Original Phase15 control changed before archival: '+name);dest=history/name
            if dest.exists():need(digest(dest)==h,'Historical control archive differs')
            else:shutil.copyfile(p,dest)
        for p in [control/'Step4_Phase15_Run_Evidence.json']:
            dest=history/p.name
            if dest.exists():need(digest(dest)==digest(p),'Historical evidence archive differs')
            else:shutil.copyfile(p,dest)
        code=package/'07_Code_and_Execution_Evidence/Step4_Phase16_Verification_Source.py';write(code,Path(source).read_bytes())
        logs=control/'Phase16_Execution_Evidence';logs.mkdir(exist_ok=True)
        for p in run.rglob('*'):
            if p.is_file() and p.name not in ['Finalization_Readback.json','finalize_Console.log','readback_Console.log'] :write(logs/p.relative_to(run),p.read_bytes())
        frame_write(control/'Step4_Verification_Report.csv',checks)
        historychecks=checks[checks.Scope.eq('HISTORY')];frame_write(control/'Step4_Historical_Issue_Resolution_Register.csv',historychecks)
        frame_write(control/'Step4_Step5_Gate_Report.csv',checks[checks.Scope.eq('STEP5')])
        status_counts={s:int((critical.Status==s).sum()) for s in ['PASS','FAIL','NOT_VERIFIED','NOT_APPLICABLE']}
        evidence={'Phase':'16_SAVED_ARTIFACT_VERIFICATION','Package':str(package),'Step4_Technical_Status':step4,'Step5_Handoff_Status':step5,'Critical_STEP4_Counts':status_counts,'Principal_Procedures':PRINCIPALS,'Evidence_Limits':'Explicit NOT_VERIFIED checks are requirements still lacking sufficient evidence; hash identity is not methodology proof. No supervisor/deployment/fairness approval.','Source_SHA256':digest(source),'Configuration_SHA256':digest(run/'Configuration.json'),'Historical_Step3_Outcome':historychecks[['Status','Observed_Result']].to_dict('records'),'Execution_Scope':'Ordered verification-only Python subprocess stages; not fresh model training; no claim of complete historical development notebook execution.','Model_Fits':0,'New_Predictions':0,'Fold_Regeneration':False,'Bootstrap_Recalculation':False,'Ready_For_Final_Supervisor_Completion_Review':step4=='STEP4_TECHNICALLY_VERIFIED','Ready_For_Supervisor_Review_With_Open_Items':True,'Final_Hash_Exclusion':'08_Final_Verification/Step4_Final_Hashes.csv excludes itself. Inventory lists its own presence without self-hash and omits the future hash-list identity.','Finalization_Log':'Finalization and readback logs remain outside package because they are open during final hashing. Completed audit-stage logs are inside package.','Phase15_Controls_Archive':'08_Final_Verification/Phase15_Historical_Controls','Phase15_Seal_Readback_After_Phase16':'The old Phase15 inventory path is now Phase16 inventory; validate original Phase15 controls using their archived paths. Historical evidence bytes remain unchanged.'}
        write(control/'Step4_Final_Verification_Run_Evidence.json',jbytes(evidence))
        text=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Step4 Phase16 verification</title><style>body{font:16px/1.6 system-ui;max-width:1200px;margin:40px auto;padding:20px;color:#173044}table{border-collapse:collapse;font-size:13px;display:block;overflow:auto}td,th{padding:9px;border:1px solid #ccd6dc;text-align:left}th{background:#eaf1f5}pre{white-space:pre-wrap}</style><h1>Step4 — Final verification</h1>', '<p>'+escape(step4)+' | '+escape(step5)+'</p>','<p>Internal cross-validation results remain subject to selection uncertainty. Technical review is not supervisor approval, deployment approval or proof of fairness.</p>']
        for title,part in [('Critical failures',checks[(checks.Criticality=='CRITICAL')&checks.Status.eq('FAIL')]),('Required checks not verified',checks[(checks.Criticality=='CRITICAL')&checks.Status.eq('NOT_VERIFIED')]),('Historical issues and limitations',checks[checks.Criticality.ne('CRITICAL')]),('Independent recalculations and saved-record checks',checks)]:text.extend(['<h2>'+title+'</h2>',part.to_html(index=False,escape=True)])
        text.append('<p>Read Step4_Verification_Report.csv for evidence bindings and required actions. Phase15 inventory and controls are preserved under Phase15_Historical_Controls. No scientific report conclusions were silently rewritten.</p></html>');write(control/'Step4_Final_Verification_Summary.html','\n'.join(text).encode())
    finally:lock.unlink(missing_ok=True)
    # No package mutation after this point except the inventory and hash list in that order.
    invpath=control/'Step4_Final_Artifact_Inventory.csv';rows=[]
    for i,p in enumerate(sorted(package.rglob('*')),1):
        if p.is_file() and p!=invpath and p!=target:
            need('.partial_' not in p.name,'Unfinished write in package: '+str(p));rows.append({'Package_Relative_Path':p.relative_to(package).as_posix(),'Bytes':p.stat().st_size,'SHA256':digest(p),'Coverage':'FINALIZED_FILE'})
            if len(rows)%500==0:print('FINAL INVENTORY',len(rows),'files',flush=True)
    rows.append({'Package_Relative_Path':invpath.relative_to(package).as_posix(),'Bytes':'SELF_EXCLUDED','SHA256':'SELF_EXCLUDED','Coverage':'Inventory self-hash and future hash list excluded to avoid circularity'})
    frame_write(invpath,rows)
    hashes=[{k:r[k] for k in ['Package_Relative_Path','Bytes','SHA256']} for r in rows if r['Coverage']=='FINALIZED_FILE'];hashes.append({'Package_Relative_Path':invpath.relative_to(package).as_posix(),'Bytes':invpath.stat().st_size,'SHA256':digest(invpath)})
    frame_write(target,hashes)
    # Hash list is excluded from itself; its digest/readback receipt lives outside the package.
    readback(package,target);write(run.parent/(run.name+'_Finalization_Readback.json'),jbytes({'Package':str(package),'Final_Hash_List_SHA256':digest(target),'Status':'FINAL_HASH_READBACK_PASS','Step4_Status':step4,'Step5_Status':step5}))
    print(json.dumps(evidence,indent=2),flush=True)
    return evidence

def readback(package,hashpath):
    package=Path(package);h=table(hashpath);need(h.Package_Relative_Path.is_unique,'Duplicate hash list key');expected=set(h.Package_Relative_Path);actual={p.relative_to(package).as_posix() for p in package.rglob('*') if p.is_file() and p!=Path(hashpath)};need(expected==actual,'Final hash coverage missing/extra files')
    for i,r in enumerate(h.to_dict('records'),1):
        p=(package/r['Package_Relative_Path']).resolve();need(p.is_relative_to(package.resolve()) and p.is_file() and digest(p)==r['SHA256'] and p.stat().st_size==int(r['Bytes']),'Final hash readback failure: '+str(p))
        if i%500==0:print('FINAL READBACK',i,'/',len(h),flush=True)
    print('PASS final hashes covering',len(h),'files; hash list excluded from itself',flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--run',required=True);parser.add_argument('--stage',required=True);args=parser.parse_args();c=json.loads(Path(args.config).read_text());run=Path(args.run);run.mkdir(parents=True,exist_ok=True);source=Path(__file__).resolve()
    need(digest(source)==c['EXECUTED_SOURCE_SHA256'],'Verification source hash changed')
    if args.stage=='discover_step3':discover_step3(c,run);return
    if args.stage=='finalize':finalize(c,run,source);return
    if args.stage=='readback':readback(Path(c['PACKAGE_DIR']),Path(c['PACKAGE_DIR'])/'08_Final_Verification/Step4_Final_Hashes.csv');return
    need(args.stage in STAGES,'Unknown stage');need(not (Path(c['PACKAGE_DIR'])/'08_Final_Verification/Step4_Final_Hashes.csv').exists(),'Package finalized; readback only')
    started=datetime.now(ZoneInfo('UTC')).isoformat();job=Audit(c,run)
    try:getattr(job,args.stage)()
    except Exception as ex:job.gap(args.stage.upper()+'_UNFINISHED','STEP4',repr(ex));traceback.print_exc()
    job.save_stage(args.stage);ended=datetime.now(ZoneInfo('UTC')).isoformat();write(run/(args.stage+'_Execution.json'),jbytes({'Stage':args.stage,'Started_UTC':started,'Ended_UTC':ended,'Source_SHA256':digest(source),'PID':os.getpid(),'Fresh_Python_Subprocess':True,'Exit':'COMPLETED','Checks':len(job.rows)}))

if __name__=='__main__':main()
