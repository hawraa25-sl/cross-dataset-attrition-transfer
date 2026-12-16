"""Read-only evaluation of the explicitly identified completed Phase 9 suite.
No predictive estimator or calibrator is imported, executed or fitted.
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from collections import Counter
import ast,hashlib,importlib.metadata,io,json,math,os,platform,re,uuid,zipfile
import xml.etree.ElementTree as ET
from html import escape
import numpy as np
import pandas as pd

PLAN_SHA='86891509c85b1cdd9d334b7e39e5e6cac3eb444f633d00d9adcb8e399e26be33'
EXPECTED_P9_EVIDENCE_SHA='6561d5d770876fe97c79ffa5b4c10ae011b13a1fd7cac335f6aaf3fd0d522116'
EXPECTED_P9_SOURCE_SHA='b6994b2322ce62b5c00d2c5a591d270feeb1d9b0fb2f8e034085fdd30ad46013'
FAMILIES={'LR':'Standard L2 Logistic Regression','RF':'Random Forest','XGBoost':'XGBoost','LightGBM':'LightGBM','CatBoost':'CatBoost'}
REPS=[1,2,3];BOOTSTRAP_N=2000;BOOTSTRAP_SEED=9000
EPS=1e-6;ATOL=1e-10;RTOL=1e-8;MARGIN=.01
TZ=ZoneInfo('Asia/Beirut')
class IntegrityError(RuntimeError):pass
class Pending(RuntimeError):pass
def require(ok,message):
    if not ok:raise IntegrityError(message)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def digest(p):return sha(Path(p).read_bytes())
def jb(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def csvbytes(x):return x.to_csv(index=False,lineterminator='\n',float_format='%.17g').encode()
def readcsv(p):return pd.read_csv(p,float_precision='round_trip',keep_default_na=False)
def inner_tie_key(family,p,cid):
    if family=='LR':return (p['C'],cid)
    if family=='RF':return (p['max_depth'],-p['min_samples_leaf'],['sqrt',.5,1.].index(p['max_features']),cid)
    if family=='XGBoost':return (p['max_depth'],-p['min_child_weight'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    if family=='LightGBM':return (p['max_depth'],p['num_leaves'],-p['min_child_samples'],-p['reg_lambda'],p['n_estimators'],p['learning_rate'],cid)
    return (p['depth'],-p['l2_leaf_reg'],p['iterations'],p['learning_rate'],cid)
def plain_docx(p):
    with zipfile.ZipFile(p) as z:
        root=ET.fromstring(z.read('word/document.xml'))
    return '\n'.join(''.join(x.itertext()) for x in root.iter('{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t'))

def diagnostic(y,p,w=None):
    """Joint unpenalized intercept and logit slope, evaluation only.
    Newton algorithm and failure boundaries match the executed Phase 9 definition.
    """
    y=np.asarray(y,float);p=np.asarray(p,float);w=np.ones(len(y)) if w is None else np.asarray(w,float)
    keep=w>0;y=y[keep];p=p[keep];w=w[keep]
    if len(np.unique(y))<2:return np.nan,np.nan,'single observed class'
    q=np.clip(p,EPS,1-EPS);z=np.log(q/(1-q))
    if np.ptp(z)<=1e-12:return np.nan,np.nan,'constant logit score'
    design=np.column_stack([np.ones(len(y)),z]);beta=np.array([0.,1.])
    def loss(b):
        eta=design@b;return np.sum(w*(np.logaddexp(0,eta)-y*eta))
    try:
        for _ in range(100):
            eta=design@beta;fitted=1/(1+np.exp(-np.clip(eta,-700,700)))
            ww=w*fitted*(1-fitted);info=design.T@(ww[:,None]*design)
            if np.linalg.cond(info)>1e12:return np.nan,np.nan,'ill-conditioned diagnostic'
            delta=np.linalg.solve(info,design.T@(w*(y-fitted)));scale=1.
            for _ in range(25):
                proposal=beta+scale*delta
                if loss(proposal)<=loss(beta)+1e-12:break
                scale*=.5
            beta=proposal
            if not np.isfinite(beta).all() or np.max(np.abs(beta))>100:return np.nan,np.nan,'separation or unstable diagnostic'
            if np.max(np.abs(scale*delta))<1e-8:return float(beta[1]),float(beta[0]),'OK'
    except np.linalg.LinAlgError:return np.nan,np.nan,'singular diagnostic'
    return np.nan,np.nan,'diagnostic did not converge'

def weighted_metrics(y,p,weights,classes=None,diagnostics=True):
    """Frequency-weighted empirical metrics equal literal employee resampling.
    AP uses precision at tied-score endpoints weighted by recall increments.
    """
    y=np.asarray(y,int);p=np.asarray(p,float);W=np.atleast_2d(np.asarray(weights,float))
    n=W.sum(axis=1);pos=W@y;neg=n-pos;valid=(pos>0)&(neg>0)
    order=np.argsort(-p,kind='stable');ps=p[order];ys=y[order];wo=W[:,order]
    end=np.r_[np.flatnonzero(np.diff(ps)),len(p)-1]
    tp=np.cumsum(wo*ys,axis=1)[:,end];total=np.cumsum(wo,axis=1)[:,end];fp=total-tp
    increments=np.diff(np.c_[np.zeros(len(W)),tp],axis=1)
    precision=np.divide(tp,total,out=np.zeros_like(tp),where=total!=0)
    ap=np.divide((increments*precision).sum(axis=1),pos,out=np.full(len(W),np.nan),where=valid)
    # AUC integrates empirical ROC at tied-score boundaries; AP is never trapezoidal.
    lasttp=np.c_[np.zeros(len(W)),tp[:,:-1]]
    auc=np.divide(((tp+lasttp)*np.diff(np.c_[np.zeros(len(W)),fp],axis=1)/2).sum(axis=1),pos*neg,out=np.full(len(W),np.nan),where=valid)
    q=np.clip(p,EPS,1-EPS)
    result={'Average_Precision':ap,'ROC_AUC':auc,'Brier_Score':(W@((p-y)**2))/n,'Log_Loss':-(W@(y*np.log(q)+(1-y)*np.log1p(-q)))/n}
    if classes is not None:
        c=np.asarray(classes,int);tn=W@((y==0)&(c==0));fp=W@((y==0)&(c==1));fn=W@((y==1)&(c==0));tp=W@((y==1)&(c==1))
        recall=np.divide(tp,pos,out=np.full(len(W),np.nan),where=valid);spec=np.divide(tn,neg,out=np.full(len(W),np.nan),where=valid)
        den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
        result.update(Accuracy=(tp+tn)/n,Balanced_Accuracy=(recall+spec)/2,Recall=recall,Specificity=spec,
            Precision=np.divide(tp,tp+fp,out=np.zeros(len(W)),where=tp+fp!=0),F1=np.divide(2*tp,2*tp+fp+fn,out=np.zeros(len(W)),where=2*tp+fp+fn!=0),
            MCC=np.divide(tp*tn-fp*fn,den,out=np.zeros(len(W)),where=den!=0),TN=tn,FP=fp,FN=fn,TP=tp)
    reasons=[]
    if diagnostics:
        fits=[diagnostic(y,p,w) for w in W];result['Calibration_Slope']=np.array([x[0] for x in fits]);result['Calibration_Intercept']=np.array([x[1] for x in fits]);reasons=[x[2] for x in fits]
    for a in result.values():a[~valid]=np.nan
    return result,valid,reasons

def bootstrap_diagnostics(y,p,W):
    """Batched two-parameter Newton diagnostics; no predictive-model fitting.
    Equivalent weighted likelihood and convergence/failure boundaries to diagnostic().
    """
    y=np.asarray(y,float);p=np.asarray(p,float);W=np.asarray(W,float);q=np.clip(p,EPS,1-EPS);z=np.log(q/(1-q));B=len(W)
    beta=np.tile([0.,1.],(B,1));active=np.ones(B,bool);done=np.zeros(B,bool);reason=np.full(B,'diagnostic did not converge',object)
    if np.ptp(z)<=1e-12:return np.full(B,np.nan),np.full(B,np.nan),np.full(B,'constant logit score',object)
    for _ in range(100):
        ix=np.flatnonzero(active)
        if not len(ix):break
        b=beta[ix];w=W[ix];eta=b[:,0,None]+b[:,1,None]*z;f=1/(1+np.exp(-np.clip(eta,-700,700)));vv=w*f*(1-f)
        a=vv.sum(1);c=(vv*z).sum(1);dd=(vv*z*z).sum(1);det=a*dd-c*c
        trace=a+dd;disc=np.sqrt(np.maximum((a-dd)**2+4*c*c,0));lo=(trace-disc)/2;hi=(trace+disc)/2
        good=(det>0)&(lo>0)&(hi/np.maximum(lo,1e-300)<=1e12)
        bad=ix[~good];active[bad]=False;reason[bad]='ill-conditioned diagnostic'
        ix=ix[good]
        if not len(ix):continue
        b=b[good];w=w[good];eta=eta[good];f=f[good];a=a[good];c=c[good];dd=dd[good];det=det[good]
        g0=(w*(y-f)).sum(1);g1=(w*(y-f)*z).sum(1)
        delta=np.c_[(dd*g0-c*g1)/det,(a*g1-c*g0)/det];scale=np.ones(len(ix))
        old=(w*(np.logaddexp(0,eta)-y*eta)).sum(1)
        for line in range(25):
            proposal=b+scale[:,None]*delta;neweta=proposal[:,0,None]+proposal[:,1,None]*z
            newloss=(w*(np.logaddexp(0,neweta)-y*neweta)).sum(1)
            ok=newloss<=old+1e-12
            if ok.all() or line==24:break
            scale[~ok]*=.5
        beta[ix]=proposal
        unstable=(~np.isfinite(proposal).all(1))|(np.max(np.abs(proposal),axis=1)>100)
        active[ix[unstable]]=False;reason[ix[unstable]]='separation or unstable diagnostic'
        converged=(np.max(np.abs(scale[:,None]*delta),axis=1)<1e-8)&~unstable
        done[ix[converged]]=True;active[ix[converged]]=False;reason[ix[converged]]='OK'
    beta[~done]=np.nan
    return beta[:,1],beta[:,0],reason

class Phase10:
    def __init__(self,config,source_path,source_sha):
        self.config=dict(config);self.root=Path(config['PROJECT_DIR']).resolve();self.source_path=Path(source_path).resolve();self.source_sha=source_sha
        require(digest(self.source_path)==source_sha,'Phase 10 source mismatch before execution.')
        self.run=self.root/'12_results'/('PHASE10_'+datetime.now(TZ).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex[:8]);self.run.mkdir(parents=True,exist_ok=False)
        self.sources={str(self.source_path):source_sha};self.outputs={};self.checks=[];self.ready=False;self.tables={};self.diagnostic_count=0
        self.write('Source_Identity_Before_Calculation.json',jb(dict(SHA256=source_sha,Source_Path=str(self.source_path),Recorded_At=datetime.now(TZ).isoformat(),Configuration=self.config,No_Predictive_Fitting=True)))
        self.write('Step4_Phase10_Executed_Source.py',self.source_path.read_bytes())
    def write(self,name,raw):
        p=(self.run/name).resolve();require(p.is_relative_to(self.run),'Output outside fresh Phase 10 folder.');p.parent.mkdir(parents=True,exist_ok=True)
        require(not p.exists(),'Refusing to overwrite output: '+str(p))
        with p.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        self.outputs[name]=dict(Path=str(p),SHA256=digest(p));return p
    def output_csv(self,name,frame):return self.write(name,csvbytes(frame))
    def path(self,p):
        if p is None or str(p)=='':raise Pending('Exact required path has not been configured.')
        p=Path(p).resolve();require(p.is_relative_to(self.root),'Input outside configured project: '+str(p))
        if not p.is_file():raise Pending('Missing exact input: '+str(p))
        return p
    def checked(self,p,h=None):
        p=self.path(p)
        if h is None:raise Pending('Missing evidence-bound SHA256: '+str(p))
        require(digest(p)==h,'Input SHA256 differs: '+str(p));self.sources[str(p)]=h;return p
    def recheck(self):
        for p,h in self.sources.items():require(Path(p).is_file() and digest(p)==h,'Input changed during review: '+p)
    def check(self,key,fn):
        try:details=fn();status='PASS'
        except Pending as error:status='PENDING';details=str(error)
        except Exception as error:status='FAIL';details=str(error)
        self.checks.append(dict(Check_ID=key,Status=status,Critical=True,Details=details));print(key,status,details)
        return status=='PASS'
    def stage(self,key,fn):
        try:return fn()
        except Exception as error:
            status='PENDING' if isinstance(error,Pending) else 'FAIL'
            self.checks.append(dict(Check_ID=key,Status=status,Critical=True,Details=str(error)))
            self.write('Step4_Phase10_Stop_'+uuid.uuid4().hex[:8]+'.json',jb(dict(Status='NOT_READY',Stage=key,Error=str(error),No_Predictive_Fitting=True,Stopped_At=datetime.now(TZ).isoformat())))
            self.finalize(early=True)
            raise RuntimeError('PHASE 10 NOT READY: '+key+': '+str(error)) from error
    def authority(self):
        self.evidence_path=self.checked(self.config['PHASE9_EVIDENCE_PATH'],EXPECTED_P9_EVIDENCE_SHA)
        self.e=json.loads(self.evidence_path.read_text());self.report=self.path(self.config['PHASE9_EVIDENCE_PATH']).parent
        require(self.e['Status']=='COMPLETE_VALIDATED_PRIMARY_SUITE' and self.e['All_Phase9_Validation_Passed'] is True,'Phase 9 is not complete and validated.')
        require(self.e['Completed_Outer_Evaluations']==self.e['Required_Outer_Evaluations']==300,'Phase 9 round count differs.')
        self.p9run=Path(self.config['PHASE9_RUN_DIR']).resolve();require(str(self.p9run)==self.e['Run_Directory'] and str(self.report)==self.e['Report_Directory'],'Mixed Phase 9 run/report identities.')
        require(self.report.is_relative_to(self.p9run) and self.evidence_path.parent==self.report,'Report does not belong to explicit Phase 9 run.')
        self.p4p=self.checked(self.config['PHASE4_RECEIPT_PATH'],self.e['Source_Paths_And_Hashes'].get(self.config['PHASE4_RECEIPT_PATH']))
        self.p4=json.loads(self.p4p.read_text());self.p5p=self.checked(self.config['PHASE5_RECEIPT_PATH'],self.e['Source_Paths_And_Hashes'].get(self.config['PHASE5_RECEIPT_PATH']));self.p5=json.loads(self.p5p.read_text())
        require(self.p4['Frozen_Plan_SHA256']==self.p5['Frozen_Plan_SHA256']==PLAN_SHA,'Frozen plan receipt identity differs.')
        require(self.p5['Source_Hashes'].get(str(self.p4p))==digest(self.p4p),'Fold receipt binds a different Phase 4 receipt.')
        self.plan=self.checked(self.config['FROZEN_PLAN_PATH'],PLAN_SHA)
        require(self.p4['Frozen_Plan_Path']==str(self.plan),'Plan path conflicts with frozen receipt.')
        for key in ['CLARIFICATION01_PATH','CLARIFICATION02_PATH','CLARIFICATION02_CONFIRMATION_PATH']:
            self.checked(self.config[key],self.e['Source_Paths_And_Hashes'].get(self.config[key]))
        confirm=json.loads(self.path(self.config['CLARIFICATION02_CONFIRMATION_PATH']).read_text())
        require(confirm['Status']=='Confirmed' and confirm['Confirmation_Date']=='2026-10-25','Clarification 02 is not confirmed as recorded.')
        self.frozen={}
        for key in ['experiments','seeds','search']:
            entry=self.p4['Artifacts'][key];p=self.root/'04_environment/Phase4_Audit'/self.p4['Execution_ID']/'Frozen_Artifact_Snapshot'/Path(entry['path']).name
            self.frozen[key]=self.checked(p,entry['sha256']);require(self.e['Source_Paths_And_Hashes'].get(str(p))==entry['sha256'],'Phase 9 frozen register differs: '+key)
            if self.config.get('FROZEN_REGISTER_PATHS',{}).get(key):require(Path(self.config['FROZEN_REGISTER_PATHS'][key]).resolve()==p.resolve(),'Configured register not the receipt-bound frozen snapshot.')
        seeds=readcsv(self.frozen['seeds']);boot=seeds[seeds.seed_id.eq('BOOTSTRAP')]
        require(len(boot)==1 and int(boot.iloc[0].seed)==BOOTSTRAP_SEED and boot.iloc[0].stochastic_component=='EMPLOYEE_CLUSTER_BOOTSTRAP','Frozen bootstrap seed/component differs.')
        plantext=plain_docx(self.plan)
        required=['2,000 employee-level bootstrap','bootstrap = 9000','0.01 absolute mean outer-fold AP','uncertainty and stability','calibration quality','parsimony']
        require(all(x in plantext for x in required),'Reviewed frozen bootstrap/selection definitions not found.')
        self.write('Frozen_Method_Extract.txt',('\n\n'.join(x for x in plantext.splitlines() if any(k in x for k in ['2,000 employee','interval','0.01 absolute','parsimony','statistical indistinguishability']))+'\n').encode())
        return 'Exact completed Phase 9, frozen v3, confirmed clarifications and receipt-bound experiment/seed/search registers agree.'
    def load_outputs(self):
        for key,value in self.config.get('PHASE9_FILES',{}).items():
            name='Step4_Primary_'+key+'.csv'
            require(name in self.e['Output_Files'] and str(Path(value).resolve())==self.e['Output_Files'][name]['Path'],'Explicit Phase 9 input path conflicts with evidence: '+key)
        for name,entry in self.e['Output_Files'].items():
            require(Path(name).name==name and Path(entry['Path']).resolve()==self.report/name,'Output path/run conflict: '+name)
            p=self.checked(entry['Path'],entry['SHA256'])
            if name.endswith('.csv'):self.tables[name.removeprefix('Step4_Primary_').removesuffix('.csv')]=readcsv(p)
            elif name.endswith('Preprocessing_Specifications.json'):self.preprocessing=json.loads(p.read_text())
        needed={'Experiment_Status','Verification','Experiment_Predictions','Outer_Fold_Results','Candidate_Lists','Inner_Candidate_Scores','Selected_Candidates','Calibration_Evidence','Threshold_Register','Warnings_and_Failures','Runtime'}
        require(needed<=set(self.tables),'Required Phase 9 files absent.')
        verification=self.tables['Verification'];require(verification.Check_ID.is_unique and len(verification)>=310 and verification.Status.eq('PASS').all(),'Phase 9 verification contains missing, pending or failed checks.')
        require(all(c['Status']=='PASS' for c in self.e['Readiness_Checks'] if c['Critical']),'Critical Phase 9 readiness not passed.')
        return f'All {len(self.e["Output_Files"])} report output hashes match; saved critical verification checks pass.'
    def assignments(self):
        p=self.tables['Experiment_Predictions'];s=self.tables['Experiment_Status'];self.registry=readcsv(self.frozen['experiments'])
        require(len(s)==20 and s.Experiment_ID.is_unique and s.Status.eq('COMPLETE').all() and pd.to_numeric(s.Validated_Outer_Evaluations).eq(15).all(),'Experiment status is incomplete.')
        require(set(p.Experiment_ID)==set(s.Experiment_ID) and len(p)==52470,'Prediction experiment/count mismatch.')
        require(not p.duplicated(['Experiment_ID','Repetition','Row_ID']).any(),'Duplicate held-out employee predictions.')
        for col in ['Repetition','Outer_Fold','Observed_Target','Predicted_Class','Outer_Seed']:p[col]=pd.to_numeric(p[col],errors='raise').astype(int)
        for col in ['Uncalibrated_Probability','Calibrated_Probability','Selected_Threshold']:
            p[col]=pd.to_numeric(p[col],errors='raise');require(np.isfinite(p[col]).all(),'Nonfinite '+col)
        require(p[['Uncalibrated_Probability','Calibrated_Probability']].ge(0).all().all() and p[['Uncalibrated_Probability','Calibrated_Probability']].le(1).all().all(),'Probability outside [0,1].')
        require(set(p.Repetition)==set(REPS) and set(p.Outer_Seed)=={42,142,242} and set(p.Observed_Target)=={0,1},'Extra repetitions, wrong seeds or target orientation.')
        require(np.array_equal(p.Predicted_Class,(p.Calibrated_Probability>=p.Selected_Threshold).astype(int)),'Saved classes do not match saved cutoff.')
        require(p.Analysis_Role.eq('PRIMARY').all() and p.Weighting_Branch.eq('UNWEIGHTED').all() and p.Fairness_Branch.eq('AWARE_WHERE_APPROVED').all() and p.Calibration_Branch.eq('SIGMOID_PRIMARY; RAW_RETAINED').all(),'Wrong primary branch.')
        entry=self.p5['Outputs']['Step4_Outer_Fold_Manifest.csv'];fp=self.checked(self.config['OUTER_MANIFEST_PATH'],entry['sha256'])
        require(str(fp)==entry['path'] and self.e['Source_Paths_And_Hashes'].get(str(fp))==entry['sha256'],'Frozen outer manifest identity differs.')
        parts=[]
        for chunk in pd.read_csv(fp,dtype=str,keep_default_na=False,chunksize=100000):
            part=chunk[((chunk.Dataset=='IBM')&(chunk.Target_Version=='IBM'))|((chunk.Dataset=='HR')&(chunk.Target_Version=='Primary'))]
            if len(part):parts.append(part)
        manifest=pd.concat(parts,ignore_index=True);self.groups={};cohort_reference={}
        for exp,g in p.groupby('Experiment_ID',sort=True):
            require(len(g[['Dataset','Target_Version','Configuration','Model']].drop_duplicates())==1,'Mixed metadata within procedure.')
            meta=g.iloc[0];reg=self.registry[self.registry.Experiment_ID.eq(exp)];require(len(reg)==1,'Procedure not uniquely registered: '+exp);r=reg.iloc[0]
            require(r.Dataset==meta.Dataset and r.Target_Version==meta.Target_Version and r.Feature_Configuration==meta.Configuration and r.Model_Family==meta.Model,'Procedure metadata differs from experiment register.')
            require(r.Analysis_Role=='PRIMARY' and r.Weighting_Branch=='UNWEIGHTED' and r.Fairness_Branch=='AWARE_WHERE_APPROVED' and r.Calibration_Stream=='SIGMOID_PRIMARY; RAW_RETAINED','Registry branch mismatch.')
            require(int(r.Planned_Outer_Rounds)==15 and set(zip(g.Repetition,g.Outer_Fold))=={(rr,ff) for rr in REPS for ff in range(1,6)},'Incomplete main outer evaluations.')
            cohort='IBM' if meta.Dataset=='IBM' else 'HR_Primary';n=1470 if cohort=='IBM' else 279;positives=237 if cohort=='IBM' else 72
            require(len(g)==3*n and g.Row_ID.nunique()==n,'Wrong cohort size.')
            for rr,gg in g.groupby('Repetition'):require(len(gg)==n and gg.Observed_Target.sum()==positives,'Pooled target/count differs.')
            require(g.groupby('Row_ID').Observed_Target.nunique().eq(1).all(),'Target changes between repetitions.')
            m=manifest[(manifest.Dataset==meta.Dataset)&(manifest.Target_Version==meta.Target_Version)]
            test=m[m.Assignment_Role=='TEST'].copy();test.Repetition=test.Repetition.astype(int);test.Outer_Fold=test.Outer_Fold.astype(int);test.Outer_Seed=test.Outer_Seed.astype(int)
            keys=['Row_ID','Repetition','Outer_Fold','Split_ID','Outer_Seed']
            require(set(map(tuple,g[keys].to_numpy()))==set(map(tuple,test[keys].to_numpy())),'Held-out rows/folds differ from frozen assignments: '+exp)
            labelkeys=['Row_ID','Repetition','Observed_Target','Outer_Fold','Split_ID']
            records=set(map(tuple,g[labelkeys].to_numpy()))
            if cohort in cohort_reference:require(records==cohort_reference[cohort],'Procedures are not matched by employee, labels and folds.')
            else:cohort_reference[cohort]=records
            self.groups[exp]=g.copy()
        self.predictions=p
        return '20 complete procedures and 300 outer units; 52,470 unique held-out records; all matched to frozen outer folds within IBM or HR Primary, repetitions 1 to 3 only.'
    def source_and_warnings(self):
        binding=self.e['Executed_Source'];source=self.checked(self.config['PHASE9_EXECUTED_SOURCE_PATH'],binding['SHA256'])
        require(str(source)==binding['Path'] and binding['SHA256']==EXPECTED_P9_SOURCE_SHA and binding['Recorded_Before_Fitting'] is True,'Executed Phase 9 source binding differs.')
        text=source.read_text();tree=ast.parse(text)
        functions={node.name:node for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        pipeline=ast.get_source_segment(text,functions['pipeline']);run=ast.get_source_segment(text,functions['run_unit']);x=ast.get_source_segment(text,functions['X']);guards=ast.get_source_segment(text,functions['_training_classes'])
        required={
            'ordered_input':"data['frame'][data['features']].copy()" in x,
            'same_prediction_selection':"Xt=X.loc[train]" in run and "self.probability(final_raw,X.loc[test]" in run and "self.probability(final_cal,X.loc[test]" in run,
            'fixed_numeric_then_categorical':"('numeric',Pipeline(numeric),profile['Numeric'])" in pipeline and "('categorical',cat,profile['Categorical'])" in pipeline and "remainder='drop'" in pipeline,
            'ignore_unknown':"OneHotEncoder(handle_unknown='ignore',sparse_output=True)" in pipeline,
            'pipeline_contains_preprocessor':"('preprocessor',prep),('estimator',estimator)" in pipeline,
            'column_order_guard':"tuple(X.columns)==self.features" in guards,
            'calibrated_base_alignment':"OUTER_CALIBRATED_BASE" in run and 'np.allclose(raw_p' in run,
        }
        require(all(required.values()),'Cannot establish LightGBM feature order from exact reviewed executed code: '+str(required))
        # AST is inspected as data. No source module, class, function or model is executed.
        w=self.tables['Warnings_and_Failures'];known={
            'X does not have valid feature names, but LGBMClassifier was fitted with feature names',
            'scipy.optimize: The `disp` and `iprint` options of the L-BFGS-B solver are deprecated and will be removed in SciPy 1.18.0.',
            'datetime.datetime.utcnow() is deprecated and scheduled for removal in a future version. Use timezone-aware objects to represent datetimes in UTC: datetime.datetime.now(datetime.UTC).'}
        unknown=sorted(set(w.Message)-known)
        report=dict(Executed_Source=str(source),SHA256=digest(source),Checks=required,LightGBM_Conclusion='Fixed input columns and the same fitted ColumnTransformer preserve numeric-then-one-hot order for train and held-out prediction. Warning concerns input feature-name metadata; the exact reviewed code supplies no order-changing prediction path. This is code-based assurance, not a refit or inspection of persisted fitted objects.',Warning_Counts=w.groupby(['Category','Message']).size().reset_index(name='Count').to_dict('records'),Unreviewed_Warnings=unknown)
        self.write('Step4_Phase10_LightGBM_Warning_Review.json',jb(report));self.warning_review=report
        if unknown:raise Pending('Unreviewed warning messages need documented assessment: '+str(unknown))
        require(self.tables['Runtime'].Status.eq('PASS').all(),'Phase 9 logged failed fit operations.')
        return 'Exact fingerprinted source parsed only; ordered predictors and shared fitted preprocessing verified. All three known warning messages documented; no models executed.'
    def candidate_and_threshold_evidence(self):
        inner=self.tables['Inner_Candidate_Scores'];selected=self.tables['Selected_Candidates'];oof=self.tables['Calibration_Evidence'];curves=self.tables['Threshold_Register']
        require(len(selected)==300 and not selected.duplicated(['Experiment_ID','Split_ID']).any(),'Selected candidate record count/key conflict.')
        require(inner.Status.eq('PASS').all() and not inner.duplicated(['Experiment_ID','Split_ID','Candidate_ID','Inner_Fold']).any(),'Incomplete or failed intended inner search.')
        means=inner.groupby(['Experiment_ID','Split_ID','Candidate_ID']).agg(N=('Inner_AP','size'),Mean=('Inner_AP','mean'));require(means.N.eq(4).all(),'Candidate missing four-fold scores.')
        for row in selected.itertuples():
            a=means.loc[(row.Experiment_ID,row.Split_ID,row.Candidate_ID),'Mean'];best=means.loc[(row.Experiment_ID,row.Split_ID),'Mean'].max()
            require(abs(a-row.Mean_Inner_AP)<=1e-12 and best-a<=1e-12+1e-15,'Selected inner AP mismatch.')
            choices=inner[(inner.Experiment_ID==row.Experiment_ID)&(inner.Split_ID==row.Split_ID)].groupby('Candidate_ID').agg(Score=('Inner_AP','mean'),Params=('Parameters_JSON','first'))
            tied=choices[(choices.Score-best).abs()<=1e-12];family=next(k for k in FAMILIES if row.Experiment_ID.endswith('_'+k+'_PRIMARY'))
            winner=min(tied.index,key=lambda cid:inner_tie_key(family,json.loads(tied.loc[cid,'Params']),cid))
            require(winner==row.Candidate_ID,'Prespecified inner simplicity tie rule mismatch.')
            pred=self.groups[row.Experiment_ID];g=pred[pred.Split_ID.eq(row.Split_ID)]
            require(g.Candidate_ID.eq(row.Candidate_ID).all() and g.Selected_Threshold.eq(row.Selected_Threshold).all(),'Prediction candidate or threshold binding differs.')
            training=oof[(oof.Experiment_ID==row.Experiment_ID)&(oof.Split_ID==row.Split_ID)]
            require(training.Row_ID.is_unique and set(training.Row_ID).isdisjoint(g.Row_ID),'Training OOF/outer-test overlap.')
            cohort='IBM' if row.Experiment_ID.startswith('IBM_') else 'HR_Primary';total=self.groups[row.Experiment_ID]
            allids=set(total.Row_ID);require(set(training.Row_ID)==allids-set(g.Row_ID),'Training OOF coverage differs.')
            target=total.drop_duplicates('Row_ID').set_index('Row_ID').Observed_Target
            require(np.array_equal(target.loc[training.Row_ID].to_numpy(),training.Observed_Target.to_numpy(int)),'Training OOF target orientation mismatch.')
            y=training.Observed_Target.to_numpy(int);prob=training.Calibrated_OOF_Probability.to_numpy(float)
            cc=curves[(curves.Experiment_ID==row.Experiment_ID)&(curves.Split_ID==row.Split_ID)];cut=cc.Cutoff.to_numpy(float)
            require(np.array_equal(cut,np.unique(np.r_[prob,0.,1.,np.nextafter(1.,np.inf)])),'Threshold grid differs.')
            order=np.argsort(prob);yy=y[order];prefix=np.r_[0,np.cumsum(yy)];where=np.searchsorted(prob[order],cut,side='left')
            fn=prefix[where];tn=where-fn;tp=y.sum()-fn;fp=len(y)-where-tp;den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn));values=np.divide(tp*tn-fp*fn,den,out=np.zeros(len(cut)),where=den!=0)
            require(np.allclose(values,cc.MCC,atol=ATOL,rtol=RTOL),'Training threshold MCC mismatch.')
            require(row.Selected_Threshold==cut[values>=values.max()-1e-12].max(),'Higher-cutoff MCC tie rule mismatch.')
        return 'All 300 candidate choices and saved training-side calibrated MCC cutoffs agree with inner/OOF evidence; outer predictions use the saved settings without retuning.'
    def readiness(self):
        self.checks=[]
        for key,fn in [('AUTHORITIES',self.authority),('PHASE9_OUTPUT_IDENTITIES',self.load_outputs),('MATCHED_COHORTS_AND_FROZEN_FOLDS',self.assignments),('LIGHTGBM_CODE_AND_WARNINGS',self.source_and_warnings),('SAVED_CANDIDATES_AND_THRESHOLDS',self.candidate_and_threshold_evidence)]:
            if not self.check(key,fn):break
        self.ready=len(self.checks)==5 and all(x['Status']=='PASS' for x in self.checks)
        if not self.ready:self.finalize(early=True)
        return pd.DataFrame(self.checks)
    def recalculate(self):
        require(self.ready,'Readiness must pass before summaries.');self.recheck();rows=[];diagnostic_log=[];m=self.tables['Outer_Fold_Results'];count=0
        for exp,g in self.groups.items():
            groups=[('OUTER_SPLIT',r,f,part) for (r,f),part in g.groupby(['Repetition','Outer_Fold'])]+[('REPETITION_POOLED',r,None,part) for r,part in g.groupby('Repetition')]
            for level,r,f,part in groups:
                for stream,col in [('CALIBRATED','Calibrated_Probability'),('UNCALIBRATED','Uncalibrated_Probability')]:
                    vals,valid,reasons=weighted_metrics(part.Observed_Target,part[col],np.ones((1,len(part))),part.Predicted_Class if stream=='CALIBRATED' else None)
                    self.diagnostic_count+=1
                    diagnostic_log.append(dict(Procedure_ID=exp,Level=level,Repetition=r,Outer_Fold=f,Stream=stream,Status=reasons[0],Purpose='Evaluation-only slope and intercept; predictions unchanged'))
                    saved=m[(m.Experiment_ID==exp)&(m.Summary_Level==level)&(pd.to_numeric(m.Repetition,errors='coerce')==r)&(m.Probability_Stream==stream)]
                    if f is not None:saved=saved[pd.to_numeric(saved.Outer_Fold,errors='coerce')==f]
                    for metric,a in vals.items():
                        row=saved[saved.Metric==metric];require(len(row)==1,'Missing/duplicate saved metric '+str((exp,level,r,f,stream,metric)))
                        value=float(a[0]);stored=pd.to_numeric(row.Value,errors='coerce').iloc[0]
                        require((np.isnan(value) and np.isnan(stored)) or np.isclose(value,stored,atol=ATOL,rtol=RTOL),'Metric differs from saved predictions '+str((exp,level,r,f,stream,metric,value,stored)))
                        rows.append(dict(Procedure_ID=exp,Dataset=part.Dataset.iloc[0],Target_Version=part.Target_Version.iloc[0],Configuration=part.Configuration.iloc[0],Model_Family=part.Model.iloc[0],Summary_Level=level,Repetition=r,Outer_Fold=f,Probability_Stream=stream,Metric=metric,Value=value,Status='OK' if np.isfinite(value) else 'N/A',NA_Reason='' if np.isfinite(value) else reasons[0],N_Test=len(part),N_Positive=int(part.Observed_Target.sum()),Evaluation_Prevalence=float(part.Observed_Target.mean()),No_Skill_AP_Reference=float(part.Observed_Target.mean())))
                        count+=1
        self.recomputed=pd.DataFrame(rows);self.output_csv('Step4_Recalculated_Performance.csv',self.recomputed)
        self.output_csv('Step4_Phase10_Diagnostic_Regressions.csv',pd.DataFrame(diagnostic_log))
        self.checks.append(dict(Check_ID='STORED_METRIC_RECALCULATION',Status='PASS',Critical=True,Details=f'{count} outer and repetition-pooled metric records agree within atol={ATOL}, rtol={RTOL}; AP non-interpolated; joint diagnostic regressions never change predictions.'))
        print(self.checks[-1]['Details']);return self.recomputed.head(12)
    def summaries(self):
        require(hasattr(self,'recomputed'),'Recalculate saved metrics first.');rows=[]
        for key,g in self.recomputed[self.recomputed.Summary_Level=='OUTER_SPLIT'].groupby(['Procedure_ID','Probability_Stream','Metric']):
            exp,stream,metric=key;a=g.Value.to_numpy(float);finite=np.isfinite(a);meta=g.iloc[0];pooled=self.recomputed[(self.recomputed.Procedure_ID==exp)&(self.recomputed.Probability_Stream==stream)&(self.recomputed.Metric==metric)&(self.recomputed.Summary_Level=='REPETITION_POOLED')].sort_values('Repetition')
            higher=metric not in ['Brier_Score','Log_Loss','Calibration_Slope','Calibration_Intercept','TN','FP','FN','TP'];ideal=1. if metric=='Calibration_Slope' else 0. if metric=='Calibration_Intercept' else None
            worst=None;worstdev=None
            if finite.all():
                if ideal is not None:worst=a[np.argmax(np.abs(a-ideal))];worstdev=float(abs(worst-ideal))
                elif metric not in ['TN','FP','FN','TP']:worst=float(a.min() if higher else a.max())
            row={c:meta[c] for c in ['Dataset','Target_Version','Configuration','Model_Family']}
            row.update(Procedure_ID=exp,Probability_Stream=stream,Metric=metric,Outer_Evaluation_Count=len(g),Common_Repetitions='1;2;3',Mean=float(a.mean()) if finite.all() else None,SD=float(a.std(ddof=1)) if finite.all() else None,Median=float(np.median(a)) if finite.all() else None,Worst_Fold_Value=worst,Worst_Direction='farthest from '+str(ideal) if ideal is not None else 'not monotonic' if metric in ['TN','FP','FN','TP'] else 'minimum' if higher else 'maximum',Worst_Absolute_Deviation_From_Ideal=worstdev,Valid_Fold_Count=int(finite.sum()),Summary_Status='OK' if finite.all() else 'N/A',NA_Reason='' if finite.all() else 'One or more fold metrics not estimable; do not silently average fewer folds.',Per_Repetition_Pooled=json.dumps(dict(zip(pooled.Repetition.astype(int).astype(str),[None if not np.isfinite(v) else float(v) for v in pooled.Value])),sort_keys=True),Mean_Repetition_Pooled=float(pooled.Value.mean()) if np.isfinite(pooled.Value).all() else None,Unique_Employee_Count=1470 if meta.Dataset=='IBM' else 279,Evaluation_Prevalence=237/1470 if meta.Dataset=='IBM' else 72/279,No_Skill_AP_Reference=237/1470 if meta.Dataset=='IBM' else 72/279,Conditional_CI_Estimand='Mean of repetition-pooled metrics, not mean of 15 folds')
            rows.append(row)
        self.aggregated=pd.DataFrame(rows)
        rawclass=[]
        for exp,g in self.groups.items():
            rawclass.append(dict(Procedure_ID=exp,Stream='UNCALIBRATED',Status='N/A',Reason='Phase 9 did not save raw-stream class predictions or a raw-stream cutoff in these outputs. No 0.5 cutoff or new threshold is invented in Phase 10.'))
        self.output_csv('Step4_Raw_Classification_Not_Applicable.csv',pd.DataFrame(rawclass))
        return self.aggregated.head(12)
    def bootstrap(self):
        require(hasattr(self,'aggregated'),'Compute summaries first.');self.recheck();samples=[];invalid=[];weightsmeta=[]
        for cohort in ['IBM','HR_Primary']:
            experiments=[exp for exp in self.groups if ('IBM' if exp.startswith('IBM_') else 'HR_Primary')==cohort]
            ids=sorted(self.groups[experiments[0]].Row_ID.unique());n=len(ids);rng=np.random.default_rng(BOOTSTRAP_SEED)
            W=rng.multinomial(n,np.full(n,1/n),size=BOOTSTRAP_N)
            weights_path=self.write('Bootstrap/'+cohort+'_Employee_Frequencies.npz',self.npzbytes(Frequencies=W.astype(np.int32),Row_ID=np.asarray(ids),Seed=np.array([BOOTSTRAP_SEED])))
            weightsmeta.append(dict(Cohort=cohort,N_Employees=n,N_Resamples=BOOTSTRAP_N,Seed=BOOTSTRAP_SEED,Path=str(weights_path),SHA256=digest(weights_path),Method='Uniform employee-level frequency resampling; same counts for all three repetitions and all matched procedures; numpy.default_rng.multinomial'))
            for exp in experiments:
                g=self.groups[exp]
                for stream,col in [('CALIBRATED','Calibrated_Probability'),('UNCALIBRATED','Uncalibrated_Probability')]:
                    repvalues=[]
                    for r in REPS:
                        part=g[g.Repetition==r].set_index('Row_ID').loc[ids];y=part.Observed_Target.to_numpy(int);p=part[col].to_numpy(float)
                        chunks=[]
                        for start in range(0,BOOTSTRAP_N,50):
                            block=W[start:start+50];v,valid,_=weighted_metrics(y,p,block,part.Predicted_Class if stream=='CALIBRATED' else None,diagnostics=False)
                            slope,intercept,reasons=bootstrap_diagnostics(y,p,block);v['Calibration_Slope']=slope;v['Calibration_Intercept']=intercept
                            for a in v.values():a[~valid]=np.nan
                            self.diagnostic_count+=len(block)
                            for j in np.flatnonzero(~valid):invalid.append(dict(Procedure_ID=exp,Stream=stream,Repetition=r,Replicate=start+int(j)+1,Metric='ALL',Reason='Resampled employees contain one outcome class'))
                            for j,reason in enumerate(reasons):
                                if reason!='OK':invalid.append(dict(Procedure_ID=exp,Stream=stream,Repetition=r,Replicate=start+j+1,Metric='Calibration_Slope;Calibration_Intercept',Reason=str(reason)))
                            chunks.append(pd.DataFrame(v))
                        repvalues.append(pd.concat(chunks,ignore_index=True))
                    for metric in repvalues[0]:
                        matrix=np.stack([a[metric].to_numpy(float) for a in repvalues]);count=np.isfinite(matrix).sum(0);total=np.nansum(matrix,axis=0);mean=np.divide(total,count,out=np.full(BOOTSTRAP_N,np.nan),where=count>0)
                        samples.extend(dict(Procedure_ID=exp,Cohort=cohort,Probability_Stream=stream,Metric=metric,Replicate=i+1,Value=float(mean[i]) if np.isfinite(mean[i]) else None,Available_Planned_Repetitions=int(count[i])) for i in range(BOOTSTRAP_N))
                    print('BOOTSTRAP',exp,stream,'2000 employee resamples complete',flush=True)
        self.bootstrap_samples=pd.DataFrame(samples);self.invalid_bootstrap=pd.DataFrame(invalid,columns=['Procedure_ID','Stream','Repetition','Replicate','Metric','Reason'])
        self.output_csv('Step4_Conditional_Bootstrap_Samples.csv',self.bootstrap_samples);self.output_csv('Step4_Conditional_Bootstrap_Invalid_Records.csv',self.invalid_bootstrap);self.write('Step4_Bootstrap_Design.json',jb(weightsmeta))
        intervals=[]
        for key,g in self.bootstrap_samples.groupby(['Procedure_ID','Probability_Stream','Metric']):
            a=pd.to_numeric(g.Value,errors='coerce').to_numpy();valid=np.isfinite(a);count=int(valid.sum());lo,hi=np.quantile(a[valid],[.025,.975],method='linear') if count>=2 else (None,None)
            intervals.append(dict(Procedure_ID=key[0],Probability_Stream=key[1],Metric=key[2],Conditional_95_Lower=lo,Conditional_95_Upper=hi,CI_Status='OK' if count==BOOTSTRAP_N and g.Available_Planned_Repetitions.eq(3).all() else 'PENDING_SUPPORT_REVIEW' if count>=2 else 'NOT_ESTIMABLE',Valid_Resamples=count,Invalid_Resamples=BOOTSTRAP_N-count,Replicates_With_All_Three_Repetitions=int(g.Available_Planned_Repetitions.eq(3).sum()),CI_Reason='' if count==BOOTSTRAP_N and g.Available_Planned_Repetitions.eq(3).all() else 'Effective support and any missing repetition diagnostics require review; no unapproved adequacy threshold is invented.',CI_Estimand='Average available planned repetition-pooled metrics of saved OOF predictions',CI_Method='2000 employee-cluster percentile resamples; seed 9000; no model retraining or model-selection uncertainty'))
        self.intervals=pd.DataFrame(intervals);self.aggregated=self.aggregated.merge(self.intervals,on=['Procedure_ID','Probability_Stream','Metric'],validate='one_to_one');self.output_csv('Step4_Aggregated_Performance.csv',self.aggregated)
        self.checks.append(dict(Check_ID='CONDITIONAL_INTERVALS',Status='PASS' if self.intervals.CI_Status.eq('OK').all() else 'PENDING',Critical=True,Details='Frozen 2000 employee-level percentile bootstrap, seed 9000; IDs paired across repetitions and procedures; effective counts and invalid diagnostics logged. Intervals estimate mean pooled repetitions, not mean fold scores.'))
        return self.intervals.head(12)
    @staticmethod
    def npzbytes(**items):
        stream=io.BytesIO();np.savez_compressed(stream,**items);return stream.getvalue()
    def plots(self):
        require(hasattr(self,'recomputed'),'Recalculate metrics before plots.')
        bins=[]
        def svg_start(width,height,title):
            return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img"><title>{escape(title)}</title><rect width="100%" height="100%" fill="white"/><g font-family="Arial,sans-serif" font-size="13" fill="#222">']
        def text(x,y,value,extra=''):
            return f'<text x="{x}" y="{y}" {extra}>{escape(str(value))}</text>'
        for exp,g in self.groups.items():
            for r,part in g.groupby('Repetition'):
                title=exp.replace('_PRIMARY','').replace('_',' ')+' repetition '+str(r)
                svg=svg_start(650,565,title);svg+=[text(325,28,title,'text-anchor="middle" font-size="16"'),text(325,50,'Held-out predictions  |  five quantile bins  |  tied scores merged','text-anchor="middle" font-size="11"')]
                x0,y0,size=90,95,400
                for tick in np.linspace(0,1,6):
                    x=x0+size*tick;y=y0+size*(1-tick)
                    svg+=[f'<path d="M {x} {y0} V {y0+size} M {x0} {y} H {x0+size}" stroke="#e1e1e1" fill="none"/>',text(x,y0+size+20,f'{tick:.1f}','text-anchor="middle"'),text(x0-10,y+4,f'{tick:.1f}','text-anchor="end"')]
                svg+=[f'<path d="M {x0} {y0} V {y0+size} H {x0+size}" stroke="#333" fill="none"/>',f'<path d="M {x0} {y0+size} L {x0+size} {y0}" stroke="#777" stroke-dasharray="7 5" fill="none"/>',text(290,545,'Mean predicted attrition probability','text-anchor="middle"'),text(22,300,'Observed attrition fraction','text-anchor="middle" transform="rotate(-90 22 300)"')]
                svg+=[f'<path d="M 440 72 H 460" stroke="#777" stroke-dasharray="5 3"/>',text(468,77,'Perfect calibration','font-size="11"')]
                for stream,col,color in [('UNCALIBRATED','Uncalibrated_Probability','#2878A5'),('CALIBRATED','Calibrated_Probability','#C46B20')]:
                    data=pd.DataFrame({'y':part.Observed_Target.to_numpy(int),'p':part[col].to_numpy(float)})
                    data['Bin']=0 if data.p.nunique()==1 else pd.qcut(data.p,5,labels=False,duplicates='drop')
                    if data.Bin.isna().all():data['Bin']=0
                    b=data.groupby('Bin').agg(Count=('p','size'),Mean_Probability=('p','mean'),Observed_Fraction=('y','mean'),Min_Probability=('p','min'),Max_Probability=('p','max')).reset_index()
                    require(b.Count.sum()==len(part),'Reliability bin coverage differs.')
                    bins.extend(b.assign(Procedure_ID=exp,Repetition=int(r),Probability_Stream=stream).to_dict('records'))
                    points=[(x0+size*x,y0+size*(1-y)) for x,y in zip(b.Mean_Probability,b.Observed_Fraction)]
                    svg.append(f'<polyline points="'+ ' '.join(f'{x:.3f},{y:.3f}' for x,y in points)+f'" fill="none" stroke="{color}" stroke-width="2.5"/>')
                    for x,y in points:svg.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="4" fill="{color}"/>' if stream=='CALIBRATED' else f'<rect x="{x-4:.3f}" y="{y-4:.3f}" width="8" height="8" fill="{color}"/>')
                    lx=110 if stream=='UNCALIBRATED' else 300
                    svg+=[f'<rect x="{lx}" y="69" width="13" height="6" fill="{color}"/>',text(lx+20,77,stream.title())]
                svg+=['</g></svg>'];self.write(f'Reliability/{exp}_Rep{r}.svg',''.join(svg).encode())
        self.output_csv('Step4_Reliability_Bins.csv',pd.DataFrame(bins))
        for cohort in ['IBM','HR_Primary']:
            a=self.aggregated[(self.aggregated.Probability_Stream=='CALIBRATED')&(self.aggregated.Metric=='Average_Precision')&self.aggregated.Procedure_ID.str.startswith(cohort+'_')].sort_values('Mean')
            labels=(a.Configuration+' '+a.Model_Family.str.replace('Standard L2 Logistic Regression','LR',regex=False)).to_list();x0,y0,width,dy=225,95,510,36
            maxx=min(1,float(a.Mean.max())+.12);title=cohort.replace('_',' ')+' calibrated AP screening';svg=svg_start(840,550,title)
            svg+=[text(420,28,title,'text-anchor="middle" font-size="19"'),text(420,52,'Common repetitions 1 to 3  |  15 matched outer folds','text-anchor="middle"')]
            for i,(label,row) in enumerate(zip(labels,a.itertuples())):
                y=y0+i*dy;value=width*row.Mean/maxx;color='#2878A5' if row.Configuration=='Core' else '#4F8A64'
                svg+=[text(x0-12,y+16,label,'text-anchor="end"'),f'<rect x="{x0}" y="{y}" width="{value:.2f}" height="23" fill="{color}"/>',text(x0+value+7,y+16,f'{row.Mean:.4f}')]
            cut=x0+width*(a.Mean.max()-.01)/maxx
            svg+=[f'<path d="M {cut} 85 V 457" stroke="#333" stroke-dasharray="7 5"/>',text(420,485,'Dashed line = best mean fold AP minus 0.01','text-anchor="middle"'),text(420,510,'Higher is better  |  practical screen is not a recorded shortlist','text-anchor="middle"'),'</g></svg>']
            self.write('Comparisons/'+cohort+'_Mean_Fold_AP.svg',''.join(svg).encode())
        self.checks.append(dict(Check_ID='RELIABILITY_PLOTS',Status='PASS',Critical=True,Details='60 per-repetition reliability plots, paired raw/calibrated streams, five quantile bins with ties merged; bins do not retrain or recalibrate.'))
        print('Saved 60 reliability plots and two AP comparison figures.')
    def screen_and_register(self):
        require(hasattr(self,'intervals'),'Complete frozen conditional intervals before screening.');self.recheck()
        a=self.aggregated[(self.aggregated.Probability_Stream=='CALIBRATED')&(self.aggregated.Metric=='Average_Precision')].copy()
        require(len(a)==20 and a.Outer_Evaluation_Count.eq(15).all() and np.isfinite(a.Mean).all(),'Cannot screen incomplete procedures.')
        a['Comparison_Group']=np.where(a.Dataset.eq('IBM'),'IBM','HR_Primary')
        a['Best_Mean_Fold_AP']=a.groupby('Comparison_Group').Mean.transform('max');a['AP_Gap']=a.Best_Mean_Fold_AP-a.Mean
        a['AP_Best_Status']=np.where(a.AP_Gap.abs()<=1e-12,'AP_BEST','NOT_AP_BEST');a['AP_Screening_Candidate_Status']=np.where(a.AP_Gap<=MARGIN+1e-12,'CANDIDATE','OUTSIDE_MARGIN')
        self.screen=a
        # Paired AP contrasts reuse exactly the same sampled employee IDs.
        contrasts=[];samples=self.bootstrap_samples
        for cohort,g in a.groupby('Comparison_Group'):
            best=g.sort_values(['Mean','Procedure_ID'],ascending=[False,True]).iloc[0].Procedure_ID
            ref=samples[(samples.Procedure_ID==best)&(samples.Probability_Stream=='CALIBRATED')&(samples.Metric=='Average_Precision')].set_index('Replicate').Value
            for exp in g.Procedure_ID:
                v=samples[(samples.Procedure_ID==exp)&(samples.Probability_Stream=='CALIBRATED')&(samples.Metric=='Average_Precision')].set_index('Replicate').Value
                diff=pd.to_numeric(v,errors='coerce')-pd.to_numeric(ref,errors='coerce');valid=np.isfinite(diff);limits=np.quantile(diff[valid],[.025,.975]) if valid.sum()>=2 else [np.nan,np.nan]
                contrasts.append(dict(Comparison_Group=cohort,Procedure_ID=exp,Reference_AP_Best=best,Contrast='procedure minus descriptive AP-best; not a hypothesis test or equivalence decision',Mean_Pooled_AP_Difference=float(diff.mean()),Conditional_95_Lower=float(limits[0]),Conditional_95_Upper=float(limits[1]),Valid_Paired_Resamples=int(valid.sum()),Selection_Optimism='Reference chosen from these outer results; intervals exclude model-selection uncertainty'))
        self.output_csv('Step4_Paired_AP_Contrasts.csv',pd.DataFrame(contrasts))
        decision=None;decisionpath=self.config.get('SHORTLIST_DECISION_PATH')
        if decisionpath:
            dp=self.checked(decisionpath,self.config.get('SHORTLIST_DECISION_SHA256'));decision=json.loads(dp.read_text());self.validate_decision(decision)
        rows=[];selected=self.tables['Selected_Candidates'];runtime=self.tables['Runtime']
        for row in a.itertuples():
            exp=row.Procedure_ID;g=self.groups[exp];pools=self.recomputed[(self.recomputed.Procedure_ID==exp)&(self.recomputed.Probability_Stream=='CALIBRATED')&(self.recomputed.Metric=='Average_Precision')&(self.recomputed.Summary_Level=='REPETITION_POOLED')]
            calibration=self.aggregated[(self.aggregated.Procedure_ID==exp)&(self.aggregated.Probability_Stream=='CALIBRATED')&self.aggregated.Metric.isin(['Brier_Score','Log_Loss','Calibration_Slope','Calibration_Intercept'])]
            cal={r.Metric:dict(Mean_Fold=None if pd.isna(r.Mean) else r.Mean,Mean_Pooled=None if pd.isna(r.Mean_Repetition_Pooled) else r.Mean_Repetition_Pooled,CI_Status=r.CI_Status) for r in calibration.itertuples()}
            iscandidate=row.AP_Screening_Candidate_Status=='CANDIDATE';item=next((x for x in decision['Procedures'] if x['Procedure_ID']==exp),None) if decision else None
            status='SHORTLISTED' if item and item['Disposition']=='INCLUDE' else 'NOT_SHORTLISTED_REVIEWED' if item else 'PENDING_REVIEW' if iscandidate else 'NOT_SHORTLISTED_OUTSIDE_AP_MARGIN'
            assessment=item['Hierarchy_Assessment'] if item else dict(Outer_AP=f'Mean outer-fold AP {row.Mean:.8f}; gap {row.AP_Gap:.8f}; 0.01 practical screening only',Uncertainty_Stability='Intervals describe pooled estimand; compare SD, repetition range, worst fold and matched contrasts. No statistical indistinguishability cutoff is invented.',Calibration='See separate Brier/log loss and slope/intercept relative to 1/0 and reliability plots.',Parsimony='Review source/encoded predictor count, complexity, interpretability, runtime and parameter stability; no new numeric score or total ordering invented.')
            choice=selected[selected.Experiment_ID.eq(exp)]
            rr=dict(Procedure_ID=exp,Dataset=row.Dataset,Target_Version=row.Target_Version,Configuration=row.Configuration,Model_Family=row.Model_Family,Analysis_Role='PRIMARY',Weighting_Branch='UNWEIGHTED',Calibration_Branch='SIGMOID_PRIMARY; RAW_RETAINED',Fairness_Branch='AWARE_WHERE_APPROVED',Outer_Evaluation_Count=15,Common_Repetitions='1;2;3',Mean_AP=row.Mean,AP_SD=row.SD,Median_AP=row.Median_AP if hasattr(row,'Median_AP') else row.Median,Worst_Fold_AP=row.Worst_Fold_Value,Per_Repetition_Pooled_AP=json.dumps(dict(zip(pools.Repetition.astype(int).astype(str),pools.Value)),sort_keys=True),Conditional_95_Interval=json.dumps(dict(Lower=row.Conditional_95_Lower,Upper=row.Conditional_95_Upper,Status=row.CI_Status,Estimand='Mean repetition-pooled AP, not mean outer-fold AP')),Calibration_Summary=json.dumps(cal,sort_keys=True),Hierarchy_Assessment=json.dumps(assessment,sort_keys=True),AP_Best_Status=row.AP_Best_Status,AP_Screening_Candidate_Status=row.AP_Screening_Candidate_Status,AP_Gap=row.AP_Gap,Shortlist_Status=status,Shortlist_Rationale=item['Rationale'] if item else 'Documented hierarchy review required before initial shortlist; screen is not the shortlist.' if iscandidate else 'Mean calibrated outer-fold AP more than 0.01 below cohort best.',Comparison_Group=row.Comparison_Group,Evidence_Path=str(self.evidence_path),Evidence_SHA256=digest(self.evidence_path),Decision_Date=decision['Decision_Date'] if item else '',Phase10_Run_ID=self.run.name,Shortlist_Decision_ID=decision['Decision_ID'] if item else '',First_Decisive_Criterion=item['First_Decisive_Criterion'] if item else 'PENDING' if iscandidate else 'OUTER_AP',Per_Round_Candidate_IDs=json.dumps(dict(zip(choice.Split_ID,choice.Candidate_ID)),sort_keys=True),Hyperparameter_Stability=json.dumps(choice.Parameters_JSON.value_counts().to_dict(),sort_keys=True),Encoded_Predictor_Counts=json.dumps(sorted(pd.to_numeric(choice.Encoded_Predictor_Count).unique().astype(int).tolist())),Source_Predictor_Count=12 if row.Dataset=='IBM' and row.Configuration=='Core' else 30 if row.Dataset=='IBM' else 6 if row.Configuration=='Core' else 11,Logged_Fit_Seconds=float(runtime.loc[runtime.Experiment_ID.eq(exp),'Seconds'].sum()),Planned_Additional_Repetitions='4;5 seeds 342;442 only after recorded shortlist',Final_Model_Winner='NOT_SELECTED_IN_PHASE10')
            rows.append(rr)
        new=pd.DataFrame(rows);existing_path=self.config.get('EXISTING_SELECTION_REGISTER_PATH')
        if existing_path:
            ep=self.checked(existing_path,self.config.get('EXISTING_SELECTION_REGISTER_SHA256'));old=pd.read_csv(ep,dtype=str,keep_default_na=False)
            self.write('Preserved_Existing_Register/'+ep.name,ep.read_bytes());cols=list(old.columns)+[c for c in new if c not in old]
            output=pd.concat([old.reindex(columns=cols,fill_value=''),new.reindex(columns=cols,fill_value='')],ignore_index=True)
            require(output.iloc[:len(old)][old.columns].astype(str).equals(old.astype(str)),'Existing register content changed during versioned append.')
        else:output=new
        self.selection=new;self.output_csv('Step4_Model_Selection_Register.csv',output);self.output_csv('Step4_AP_Screening_Candidates.csv',a)
        self.checks.append(dict(Check_ID='AP_SCREENING',Status='PASS',Critical=True,Details='Calibrated mean outer-fold AP over 15 matched main folds; margin 0.01 within IBM and HR Primary separately; pooled AP separate; no extra seed 342/442 results.'))
        pending=new.Shortlist_Status.eq('PENDING_REVIEW').any();self.checks.append(dict(Check_ID='RECORDED_SHORTLIST',Status='PENDING' if pending else 'PASS',Critical=True,Details='AP candidates await a dated documented hierarchy assessment. Frozen plan supplies no automatic statistical-indistinguishability rule; no invented exclusions or automatic candidate-to-shortlist promotion.' if pending else 'Dated source-bound hierarchy decision recorded for each AP candidate before additional repetitions; no final winner.'))
        return new[['Procedure_ID','Mean_AP','AP_Gap','AP_Screening_Candidate_Status','Shortlist_Status']]
    def validate_decision(self,e):
        require(e['Phase9_Evidence_SHA256']==digest(self.evidence_path) and e['Common_Repetitions']==REPS,'Shortlist decision refers to different Phase 9 evidence/repetitions.')
        require(e['Additional_Repetition_Results_Examined'] is False and e['Uses_No_New_Statistical_Rule'] is True and e['Final_Winner_Selected'] is False,'Decision introduces extra-result screening, new tie rule or final selection.')
        require(bool(e['Decided_By']) and bool(e['Decision_ID']),'Decision must name actual reviewer/analyst and decision ID.')
        date=datetime.fromisoformat(e['Decision_Date']);require(date.tzinfo is not None and date<=datetime.now(TZ),'Actual decision timestamp must include timezone and cannot be in future.')
        require(date>=datetime.fromisoformat(self.e['Execution_Date']),'Decision predates evidence used for this review.')
        candidates=set(self.screen.loc[self.screen.AP_Screening_Candidate_Status.eq('CANDIDATE'),'Procedure_ID']);items=e['Procedures'];require(len(items)==len(candidates) and {x['Procedure_ID'] for x in items}==candidates,'Decision must account for every AP candidate exactly once.')
        for x in items:
            require(x['Disposition'] in ['INCLUDE','EXCLUDE'] and bool(x['Rationale']),'Disposition/rationale missing.')
            require(x['First_Decisive_Criterion'] in ['OUTER_AP','UNCERTAINTY_STABILITY','CALIBRATION','PARSIMONY'],'Nonhierarchy selection criterion.')
            require(set(x['Hierarchy_Assessment'])=={'Outer_AP','Uncertainty_Stability','Calibration','Parsimony'} and all(str(v).strip() for v in x['Hierarchy_Assessment'].values()),'All four ordered hierarchy assessments required.')
        for cohort,g in self.screen.groupby('Comparison_Group'):
            require(any(x['Disposition']=='INCLUDE' and x['Procedure_ID'] in set(g.Procedure_ID) for x in items),'No procedure retained for '+cohort)
    def finalize(self,early=False):
        self.recheck()
        required_checks={'AUTHORITIES','PHASE9_OUTPUT_IDENTITIES','MATCHED_COHORTS_AND_FROZEN_FOLDS','LIGHTGBM_CODE_AND_WARNINGS','SAVED_CANDIDATES_AND_THRESHOLDS','STORED_METRIC_RECALCULATION','CONDITIONAL_INTERVALS','RELIABILITY_PLOTS','AP_SCREENING','RECORDED_SHORTLIST'}
        missing=sorted(required_checks-{r['Check_ID'] for r in self.checks})
        if missing:self.checks.append(dict(Check_ID='ALL_REQUIRED_STAGES_COMPLETED',Status='PENDING',Critical=True,Details='Required checks/stages not completed: '+', '.join(missing)))
        complete=hasattr(self,'selection') and len(self.selection)==20 and not self.selection.Shortlist_Status.eq('PENDING_REVIEW').any()
        self.status='READY_RECORDED_SHORTLIST' if not early and complete and not missing and all(r['Status']=='PASS' for r in self.checks if r['Critical']) else 'NOT_READY'
        self.output_csv('Step4_Phase10_Verification.csv',pd.DataFrame(self.checks))
        report=['# Step 4 Phase 10 Model Evaluation and Shortlist Report','',f'Status: {self.status}',f'Created: {datetime.now(TZ).isoformat()}','',
            'This phase reads, calculates and documents existing Phase 9 outputs. It does not fit predictive models or calibrators, generate new predictions, change thresholds, run sensitivities, start Phase 11 or choose a final Phase 14 winner.','',
            'Screening uses the mean of 15 calibrated outer-fold AP values from the common three repetitions. Conditional intervals concern the average of repetition-pooled saved-prediction metrics, a different estimand. AP is non-interpolated, not trapezoidal precision recall AUC.','',
            'The hierarchy is outer AP, uncertainty and stability, calibration, then parsimony. Secondary classification metrics are reported and are not extra selection levels. AP candidates are within 0.01 absolute mean AP of the cohort best. This is practical screening, not statistical equivalence.','',
            'No mechanical interval-width preference, overlap test, new equivalence rule or retrospective metric switch is used. An unresolved hierarchy judgment leaves the shortlist PENDING and Phase 10 NOT READY. Additional seeds 342 and 442 must not be run before a dated initial shortlist exists.','',
            'Uncertainty uses 2000 uniform employee-level bootstrap samples with seed 9000, all three repetition records kept together and identical sample IDs reused across matched procedures. These intervals exclude retraining and model-selection uncertainty. Invalid replicates and effective repetition counts are explicit.','',
            'Calibration slope and intercept are evaluation-only joint unpenalized logistic diagnostics of the observed target on the saved clipped logit score. Their ideal values are 1 and 0. Worst diagnostics mean greatest absolute deviation from the ideal, not numerical minimum. No diagnostic changes probabilities.','',
            'The raw stream reports ranking/probability metrics separately. Raw yes/no metrics are unavailable without saved raw class cutoffs; Phase 10 does not invent a 0.5 threshold.','']
        if hasattr(self,'selection'):
            for cohort,g in self.selection.groupby('Comparison_Group'):
                report+=['## '+cohort,'','AP screening candidates: '+', '.join(g.loc[g.AP_Screening_Candidate_Status.eq('CANDIDATE'),'Procedure_ID']),
                    'Recorded shortlist: '+(', '.join(g.loc[g.Shortlist_Status.eq('SHORTLISTED'),'Procedure_ID']) or 'PENDING hierarchy review'),'', '| Procedure | Mean fold AP | Fold SD | Mean pooled AP | Shortlist status |','|---|---:|---:|---:|---|']
                for row in g.sort_values('Mean_AP',ascending=False).itertuples():
                    pooled=self.aggregated[(self.aggregated.Procedure_ID==row.Procedure_ID)&(self.aggregated.Probability_Stream=='CALIBRATED')&(self.aggregated.Metric=='Average_Precision')].iloc[0].Mean_Repetition_Pooled
                    report.append(f'| {row.Procedure_ID} | {row.Mean_AP:.6f} | {row.AP_SD:.6f} | {pooled:.6f} | {row.Shortlist_Status} |')
                report+=['']
        if hasattr(self,'warning_review'):report+=['## LightGBM warning assessment','',self.warning_review['LightGBM_Conclusion'],'']
        report+=['## Verification and pending issues','']+[f"- {r['Check_ID']}: {r['Status']} — {r['Details']}" for r in self.checks]
        report+=['','## Interpretation limits','','Folds overlap and repeated rows are not independent people. No final winner, statistical equivalence, deployment readiness, causal inference or fairness conclusion follows from AP screening. Original fold and source identities are checked against saved receipts; no predictive procedure is rerun.','',f'Evaluation diagnostic regression attempts: {self.diagnostic_count}. No predictive-model or calibrator fitting occurred.','',f'Output folder: {self.run}']
        self.write('Step4_Model_Selection_Report.md',('\n'.join(report)+'\n').encode())
        if not early and hasattr(self,'selection'):
            template=dict(Decision_ID='',Decision_Date='',Decided_By='',Phase9_Evidence_SHA256=digest(self.evidence_path),Common_Repetitions=REPS,Additional_Repetition_Results_Examined=False,Uses_No_New_Statistical_Rule=True,Final_Winner_Selected=False,Procedures=[dict(Procedure_ID=x,Disposition='',First_Decisive_Criterion='',Rationale='',Hierarchy_Assessment=dict(Outer_AP='',Uncertainty_Stability='',Calibration='',Parsimony='')) for x in self.selection.loc[self.selection.AP_Screening_Candidate_Status.eq('CANDIDATE'),'Procedure_ID']])
            self.write('Shortlist_Decision_UNFILLED_Template.json',jb(template))
        record=dict(Status=self.status,Created_At=datetime.now(TZ).isoformat(),Phase9_Readiness=self.ready,Verified_Procedures=len(self.groups) if hasattr(self,'groups') else 0,Verified_Outer_Evaluations=300 if self.ready else None,Common_Repetitions=REPS,Additional_Seeds_Used=False,Primary_Screening_Stream='CALIBRATED',Screening_Estimand='Mean of 15 outer-fold AP values',Bootstrap_Replicates=BOOTSTRAP_N,Bootstrap_Seed=BOOTSTRAP_SEED,Diagnostic_Regressions_Attempted=self.diagnostic_count,Predictive_Model_Fits=0,Calibrator_Fits=0,New_Predictions=0,Final_Winner_Selected=False,Source_Paths_And_Hashes=self.sources,Output_Files=dict(self.outputs),Checks=self.checks,Code_SHA256=self.source_sha,Software={'Python':platform.python_version(),'numpy':np.__version__,'pandas':pd.__version__},Phase11_Allowed=self.status=='READY_RECORDED_SHORTLIST')
        self.write('Step4_Phase10_Run_Evidence.json',jb(record))
        print('PHASE 10:',self.status,'; report:',self.run)
        if hasattr(self,'selection'):
            print(self.selection[['Procedure_ID','Mean_AP','AP_Screening_Candidate_Status','Shortlist_Status']].to_string(index=False))
        print('No predictive model/calibrator trained; no new predictions; diagnostic regressions only. No final winner. Phase 11 allowed:',record['Phase11_Allowed'])
        return record
