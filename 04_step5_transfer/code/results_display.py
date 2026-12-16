"""Read-only P01 results presentation. No estimators, checkpoints, fitting or selection."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,io,uuid,csv,zipfile,importlib.metadata as md
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
from sklearn.metrics import precision_recall_curve,roc_curve,average_precision_score,roc_auc_score,confusion_matrix

def need(ok,why):
    if not ok:raise ValueError(why)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def jb(x):return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode()

class ResultsDisplay:
    def __init__(self,project,spec,code,fixture=False):
        self.project=Path(project);self.spec=spec;self.fixture=fixture;self.originals={};self.refs=[];self.artifacts=[]
        need(hashlib.sha256(code).hexdigest()==spec['Code_SHA256'],'Display code hash changed')
        root=self.project/'06_primary_transfer_results'/spec['P01_Run_ID'];need(root.is_dir(),'Exact completed P01 results folder missing: '+str(root))
        self.out=root/('Phase6_Results_Display_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]);self.out.mkdir(exist_ok=False)
        self.put('code/results_display.py',code);self.save('code/Display_Specification.json',spec)
        self.save('Display_Runtime.json',{'Python':__import__('sys').version,'Packages':{k:md.version(k) for k in ['numpy','pandas','matplotlib','scikit-learn']},'Scope':'PRESENTATION_ONLY_FROM_SAVED_P01','Predictive_Fits':0,'Calibration_Or_Threshold_Updates':False,'Local_Fixture_Only':fixture})

    def put(self,rel,b):
        p=self.out/rel;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(b)
        self.artifacts.append(p);return p
    def save(self,rel,x):return self.put(rel,jb(x))
    def table(self,rel,frame):return self.put(rel,frame.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'))
    def bound(self,role):
        pin=self.spec['Sources'][role];p=Path(self.spec.get('Fixture_Path_Map',{}).get(pin['Path'],pin['Path'])) if self.fixture else Path(pin['Path'])
        need(p.is_file(),'Missing saved '+role+': '+str(p)+'; expected SHA256='+pin['SHA256']+'. No training, latest-file search or reconstruction fallback.')
        actual=sha(p);need(actual==pin['SHA256'],'Saved result hash conflict '+role+': expected='+pin['SHA256']+' observed='+actual+' at '+str(p))
        self.originals[str(p)]=actual;self.refs.append({'Role':role,'Exact_Recorded_Path':pin['Path'],'Observed_Path':str(p),'Recorded_SHA256':pin['SHA256'],'Observed_SHA256':actual});return p

    def load(self):
        paths={role:self.bound(role) for role in self.spec['Sources']};self.paths=paths
        self.summary=json.loads(paths['SUMMARY'].read_bytes());need(self.summary['Run_ID']==self.spec['P01_Run_ID'] and self.summary['Phase6_Complete'] is True,'Pinned P01 run is not complete')
        joinrecord=json.loads(paths['OUTCOME_JOIN_RECORD'].read_bytes());lock=json.loads(paths['PREDICTION_LOCK'].read_bytes())
        need(joinrecord['Evaluation_Join']==self.spec['Sources']['EVALUATION_JOIN'] and lock['External_Predictions']==self.spec['Sources']['EXTERNAL_PREDICTIONS'],'Saved private prediction/evaluation reference link changed')
        need(joinrecord['Metrics']==self.spec['Sources']['RESULT'] and joinrecord['Prediction_Lock']==self.spec['Sources']['PREDICTION_LOCK'],'Saved outcome-lock/result hash link changed')
        need(all(v=='PASS' for v in self.summary['Mandatory_Checks'].values()),'P01 technical checks are not all PASS')
        self.result=pd.read_csv(paths['RESULT'],float_precision='round_trip');need(len(self.result)==1 and self.result.iloc[0].Fit_ID=='P01','Expected one saved P01 result')
        self.r=self.result.iloc[0];self.selected=json.loads(paths['SELECTED_C'].read_bytes());self.threshold_record=json.loads(paths['THRESHOLD'].read_bytes())
        self.C=float(self.selected['Selected_C']);self.t=float(self.threshold_record['Selected_Threshold'])
        need(self.C==float(self.r.Selected_C)==float(self.summary['Selected_C']) and self.t==float(self.r.Threshold)==float(self.summary['Source_Threshold']),'Saved C/cutoff identities disagree')
        self.folds=pd.read_csv(paths['SEARCH_FOLDS'],float_precision='round_trip');self.candidates=json.loads(paths['SEARCH_CANDIDATES'].read_bytes())
        need(len(self.folds)==20 and len(self.candidates)==5 and sorted(self.folds.C.unique().tolist())==[.001,.01,.1,1.,10.],'Expected saved five-C/four-fold source comparison')
        self.calibration=pd.read_csv(paths['CALIBRATION_RESULTS'],float_precision='round_trip');self.saved_cm=pd.read_csv(paths['CONFUSION'],float_precision='round_trip')
        self.bins=pd.read_csv(paths['RELIABILITY'],float_precision='round_trip');self.verification=pd.read_csv(paths['VERIFICATION'],keep_default_na=False)
        self.evaluation=pd.read_csv(paths['EVALUATION_JOIN'],dtype={'Row_ID':str},float_precision='round_trip');self.master=pd.read_csv(paths['EXTERNAL_PREDICTIONS'],dtype={'Row_ID':str},float_precision='round_trip')
        e=self.evaluation;m=self.master;need(e.Row_ID.is_unique and m.Row_ID.is_unique and set(e.Row_ID)<=set(m.Row_ID),'Saved employee alignment/uniqueness failed')
        need(len(e)==int(self.r.N)==279 and len(m)==311 and int(e.Attrition_Primary.sum())==int(self.r.Positive_N)==72,'Saved HR counts disagree')
        self.y=e.Attrition_Primary.to_numpy(int);need(set(self.y)=={0,1},'Saved eligible labels invalid')
        self.streams={'CALIBRATED_PRINCIPAL':e.Calibrated_Probability.to_numpy(float)}
        if 'Raw_Probability' in e and e.Raw_Probability.notna().all():self.streams['RAW_PROBABILITY_COMPARATOR']=e.Raw_Probability.to_numpy(float)
        for stream,p in self.streams.items():
            need(np.isfinite(p).all() and np.all((0<=p)&(p<=1)),'Invalid saved probability '+stream)
            saved=self.calibration.loc[self.calibration.Stream.eq(stream)];need(len(saved)==1,'Saved stream metric row missing '+stream)
            need(np.isclose(average_precision_score(self.y,p),saved.iloc[0].AP,rtol=1e-10,atol=1e-12) and np.isclose(roc_auc_score(self.y,p),saved.iloc[0].ROC_AUC,rtol=1e-10,atol=1e-12),'Saved curve inputs disagree with saved AP/AUC')
            need(np.isclose(np.mean((self.y-p)**2),saved.iloc[0].Brier,rtol=1e-10,atol=1e-12),'Saved probability inputs disagree with Brier')
            master=m.set_index('Row_ID').loc[e.Row_ID,'Calibrated_Probability' if stream=='CALIBRATED_PRINCIPAL' else 'Raw_Probability'].to_numpy(float)
            need(np.array_equal(p,master),'Evaluation probabilities differ from locked master predictions')
        self.p=self.streams['CALIBRATED_PRINCIPAL'];pred=e.Predicted_Class.to_numpy(int)
        need(np.array_equal(pred,(self.p>=self.t).astype(int)) and np.all(e.Transferred_Source_Threshold==self.t),'Saved classes/cutoff changed')
        self.cm=confusion_matrix(self.y,pred,labels=[0,1]);expected=np.array([[self.r.TN,self.r.FP],[self.r.FN,self.r.TP]],int)
        need(np.array_equal(self.cm,expected) and np.array_equal(self.cm,np.array([[207,0],[72,0]])),'Saved all-negative P01 confusion matrix disagrees')
        need(np.all(pred==0) and self.p.max()<self.t,'Expected all279 eligible HR employees classified negative at source cutoff')
        for _,row in self.saved_cm.iterrows():need((int(row.TN),int(row.FP),int(row.FN),int(row.TP))==(207,0,72,0),'Saved confusion artifact inconsistent')
        self.prevalence=float(self.y.mean());self.table('Original_Result_Provenance.csv',pd.DataFrame(self.refs))
        return {'Pinned_P01_Run':self.spec['P01_Run_ID'],'HR_Eligible':279,'HR_Master':311,'Source_C':self.C,'Transferred_Threshold':self.t,'All_Eligible_Classified_Negative':True,'Data_Or_Model_Updates':False}

    def show(self,text):
        from IPython.display import display,Markdown
        display(Markdown(text))
    def frame(self,df):
        from IPython.display import display
        display(df)
    def figure(self,fig,name):
        if self.fixture:fig.suptitle('SYNTHETIC QA ONLY — not actual P01 curves',fontsize=10,color='#8c2431',y=1.02)
        for ext in ['png','pdf']:
            p=self.out/'figures'/(name+'.'+ext);p.parent.mkdir(exist_ok=True);fig.savefig(p,dpi=220,bbox_inches='tight',facecolor='white');self.artifacts.append(p)
        plt.show();plt.close(fig)
    def style(self,ax,xlabel,ylabel,title):
        ax.set(xlabel=xlabel,ylabel=ylabel,title=title);ax.spines[['top','right']].set_visible(False);ax.grid(alpha=.18);ax.set_axisbelow(True)
    def percent_axes(self,ax):
        ticks=np.linspace(0,1,6);labels=[str(int(round(v*100)))+'%' for v in ticks]
        ax.set_xticks(ticks,labels);ax.set_yticks(ticks,labels)

    def tables(self):
        self.show('## Phase 6 results display — completed P01\n**IBM → HR Primary · Strict · L2 logistic regression · source-fitted compensation rank**\n\nSaved outputs only. No training, probability changes, recalibration or threshold selection is performed.')
        self.show('### Technical verification — execution correctness\nAll **18 mandatory prototype checks passed** in the completed saved run. This verifies execution and containment; it does not establish strong predictive performance. Later experiments, outer refits, technical repeats and real bootstrap intervals remain separately **NOT RUN**.')
        technical=self.verification.loc[self.verification.Check_ID.isin(self.summary['Mandatory_Checks']),['Check_ID','Check','Status']].copy();self.frame(technical);self.table('Technical_Verification_Display.csv',technical)
        self.show('### Source candidate comparison — tuning scores, not an unbiased validation estimate\nThese are the four uncalibrated IBM inner-fold AP values used to select C. They are source-only tuning results, not external performance or an independent validation estimate for the selected procedure. Source post-fit and threshold-optimization scores are not presented as unbiased validation.')
        rows=[]
        for r in self.candidates:
            folds=self.folds.loc[self.folds.C.eq(r['C'])].sort_values('Fold');need(len(folds)==4,'Missing saved candidate fold')
            rows.append({'C':r['C'],**{'Inner_fold_'+str(k+1)+'_AP':float(v) for k,v in enumerate(folds.AP)},'Mean_inner_AP':r['Mean_Inner_Uncalibrated_AP'],'Eligible_converged':r['Eligible'],'Selected_C':float(r['C'])==self.C,'Rejection_reason':r.get('Rejection_Reason','')})
        self.candidate_display=pd.DataFrame(rows).sort_values('C');self.frame(self.candidate_display);self.table('Source_Candidate_Comparison.csv',self.candidate_display)
        self.show('### Predictive performance — external HR Primary employees\n**279 eligible employees: 72 observed attrition cases and 207 non-attrition cases.** The full HR master has 311 predictions; the remaining 32 employees are outside HR Primary evaluation.\n\n**All 279 eligible employees were classified negative at the unchanged source-selected threshold '+f'`{self.t:.17g}`'+f'. The maximum saved calibrated probability is `{self.p.max():.8f}`, below that threshold. Thus TP=0, FP=0, TN=207 and FN=72: none of the 72 attrition cases was detected. This is a predictive result, separate from the technical PASS status.')
        definitions={
            'AP':'Non-interpolated average precision; compare with eligible HR prevalence, not with0.5.',
            'ROC_AUC':'Ranking discrimination;0.5 is the no-discrimination reference.',
            'Brier':'Mean squared probability error; lower is better; saved probabilities are unclipped.',
            'Log_Loss':'Probability penalty; lower is better; v5 clips only this calculation at1e-6.',
            'MCC':'Class association. Saved0 follows the constant-class convention; denominator degenerates here.',
            'Balanced_Accuracy':'Mean recall and specificity;0.5 here combines recall0 with specificity1.',
            'Recall':'Share of actual attrition cases detected:0/72.',
            'Precision':'Saved0 uses zero_division=0; TP+FP=0, so the underlying precision ratio is undefined.',
            'F1':'Saved0 uses the adopted zero_division=0 convention; no cases were predicted positive.',
            'Specificity':'Share of non-attrition cases classified negative:207/207.',
            'NPV':'Share of negative predictions that are truly non-attrition:207/279.',
            'Selection_Rate':'Share classified positive:0/279.'}
        perf=pd.DataFrame([{'Metric':k,'Saved_value':self.r[k],'HR_prevalence_AP_reference':self.prevalence if k=='AP' else np.nan,'Explanation':v} for k,v in definitions.items()])
        self.frame(perf);self.table('External_Performance_Display.csv',perf)
        flags=pd.DataFrame([{'Flag':k,'Saved_value':('' if k=='Calibration_Diagnostic_Reason' and pd.isna(self.r[k]) else self.r[k])} for k in ['Constant_Classification','Zero_Positive_Predictions','Calibration_Diagnostic_Reason','Calibration_Intercept','Calibration_Slope']]);self.frame(flags);self.table('Original_Undefined_And_Convention_Flags.csv',flags)
        self.show(f'HR prevalence is **{self.prevalence:.2%}**, beside AP **{float(self.r.AP):.4f}**; ROC AUC is **{float(self.r.ROC_AUC):.4f}**. These saved results show limited ranking performance and no detected cases at the transferred cutoff. The all-negative rule gets207/279 classifications correct, matching the majority-class reference; that does not compensate for missing every attrition case. No new uncertainty interval is calculated here.')
        self.show('### Saved raw versus calibrated probability results\nThe raw stream is a probability comparator. Its missing threshold/classification fields are **not applicable**, not zeros: no separate raw decision cutoff was selected. Calibration does not change ranking when it is monotonic; overlapping PR/ROC curves are therefore possible. The saved external Brier and log-loss values are shown without recalibrating anything.')
        cols=[c for c in ['Stream','N','Positive_N','Prevalence','AP','ROC_AUC','Brier','Log_Loss','Calibration_Intercept','Calibration_Slope','Calibration_Diagnostic_Reason','Threshold','Constant_Classification','Zero_Positive_Predictions'] if c in self.calibration]
        comparison=self.calibration[cols].copy()
        if 'Calibration_Diagnostic_Reason' in comparison:comparison['Calibration_Diagnostic_Reason']=comparison['Calibration_Diagnostic_Reason'].fillna('')
        self.frame(comparison);self.table('Raw_Versus_Calibrated_Display.csv',comparison);self.put('Original_Primary_Result_Unmodified_Copy.csv',self.paths['RESULT'].read_bytes())

    def comparison_plots(self):
        self.show('### Source tuning plot and external confusion matrix')
        fig,ax=plt.subplots(figsize=(8,4.2));d=self.candidate_display
        for k in range(4):ax.scatter(d.C,d['Inner_fold_'+str(k+1)+'_AP'],s=28,alpha=.6,color='#7a8999',label='Four source inner-fold AP values' if k==0 else None)
        ax.plot(d.C,d.Mean_inner_AP,color='#176b87',marker='o',lw=2,label='Mean source inner AP');selected=d.loc[d.Selected_C].iloc[0];ax.scatter([self.C],[selected.Mean_inner_AP],marker='*',s=200,color='#b35c00',zorder=5,label='Selected C='+str(self.C))
        ax.set_xscale('log');ax.set_xticks(d.C,[str(v) for v in d.C]);ax.set_ylim(0,1);self.style(ax,'LR C (log scale)','Source inner-fold AP','P01: source-only candidate selection');ax.legend(frameon=False,fontsize=9);fig.tight_layout();self.figure(fig,'Source_Candidate_AP')
        fig,ax=plt.subplots(figsize=(6.4,4.4));ax.imshow(self.cm,cmap='Blues',vmin=0,vmax=max(1,int(self.cm.max())))
        for i in range(2):
            for j in range(2):ax.text(j,i,str(self.cm[i,j]),ha='center',va='center',fontsize=22,color='white' if self.cm[i,j]>self.cm.max()/2 else '#172b3a')
        ax.set_xticks([0,1],['Predicted negative','Predicted positive']);ax.set_yticks([0,1],['Actual non-attrition','Actual attrition']);ax.set_xlabel('Transferred source decision');ax.set_title('HR Primary confusion matrix\nN=279; all predictions negative');fig.tight_layout();self.figure(fig,'HR_Primary_Confusion_Matrix')

    def curves(self):
        self.show('### Precision–recall and ROC — saved external probabilities\nBoth curves use the same279 eligible HR employees. The PR reference is HR prevalence. The ROC diagonal is a discrimination reference, not an alternative fitted model. Raw/calibrated ranking curves may overlap. With no positive classifications at the transferred cutoff, a precision operating point is not plotted as though its denominator were defined.')
        styles={'CALIBRATED_PRINCIPAL':('#176b87','-','Calibrated'),'RAW_PROBABILITY_COMPARATOR':('#c96b19','--','Raw')}
        fig,ax=plt.subplots(figsize=(7.2,4.8))
        for stream,p in self.streams.items():
            color,ls,label=styles[stream];precision,recall,_=precision_recall_curve(self.y,p);ap=float(self.calibration.loc[self.calibration.Stream.eq(stream),'AP'].iloc[0]);ax.step(recall,precision,where='post',color=color,ls=ls,lw=2,label=f'{label}: AP={ap:.4f}')
        ax.axhline(self.prevalence,color='#636b74',ls=':',lw=1.5,label=f'HR prevalence={self.prevalence:.2%}');ax.set(xlim=(0,1),ylim=(0,1));self.style(ax,'Recall','Precision','HR Primary precision–recall (N=279; positives=72)');self.percent_axes(ax);ax.legend(frameon=False,fontsize=9);fig.tight_layout();self.figure(fig,'HR_Primary_Precision_Recall')
        fig,ax=plt.subplots(figsize=(7.2,4.8))
        for stream,p in self.streams.items():
            color,ls,label=styles[stream];fpr,tpr,_=roc_curve(self.y,p);auc=float(self.calibration.loc[self.calibration.Stream.eq(stream),'ROC_AUC'].iloc[0]);ax.plot(fpr,tpr,color=color,ls=ls,lw=2,label=f'{label}: AUC={auc:.4f}')
        ax.plot([0,1],[0,1],color='#6a737d',ls=':',label='No-discrimination reference');ax.scatter([0],[0],color='#8d3b20',s=45,zorder=5,label='Transferred cutoff: FPR=0, TPR=0')
        ax.set(xlim=(-.015,1),ylim=(-.015,1));self.style(ax,'False-positive rate','True-positive rate (recall)','HR Primary ROC (saved predictions only)');self.percent_axes(ax);ax.legend(frameon=False,fontsize=9);fig.tight_layout();self.figure(fig,'HR_Primary_ROC')

    def calibration_and_distribution(self):
        self.show('### Calibration and predicted probabilities\nCalibration points below are the **saved** five equal-frequency reliability bins, with tied boundaries merged; no calibrator is refitted. The accompanying saved-bin table gives employee counts. The probability histogram shows calibrated probabilities by actual outcome, with the unchanged source threshold. It does not select a new cutoff.')
        fig,ax=plt.subplots(figsize=(7.2,4.8));styles={'CALIBRATED':('#176b87','-','Calibrated'),'RAW':('#c96b19','--','Raw')}
        for stream,(color,ls,label) in styles.items():
            d=self.bins.loc[self.bins.Stream.eq(stream)].sort_values('Mean_Probability')
            if len(d):
                need(int(d.N.sum())==279,'Saved reliability-bin population differs')
                ax.plot(d.Mean_Probability,d.Event_Rate,color=color,ls=ls,marker='o',lw=2,label=label)
        ax.plot([0,1],[0,1],color='#69727c',ls=':',label='Ideal calibration');ax.set(xlim=(0,1),ylim=(0,1));self.style(ax,'Mean predicted probability','Observed attrition proportion','HR Primary reliability diagram — saved bins');self.percent_axes(ax);ax.legend(frameon=False,fontsize=9);fig.tight_layout();self.figure(fig,'HR_Primary_Calibration')
        binned=self.bins[['Stream','Bin','N','Mean_Probability','Event_Rate']].copy();self.frame(binned);self.table('Saved_Reliability_Bins_Display.csv',binned)
        fig,ax=plt.subplots(figsize=(8,4.8));upper=min(1,max(.35,self.t*1.12,float(self.p.max())*1.12));bins=np.linspace(0,upper,23)
        ax.hist([self.p[self.y==0],self.p[self.y==1]],bins=bins,stacked=True,color=['#5686a5','#d58a46'],label=['Observed non-attrition (207)','Observed attrition (72)'],edgecolor='white',linewidth=.5)
        ax.axvline(self.t,color='#8c2431',ls='--',lw=2,label=f'Transferred source threshold={self.t:.6f}')
        ax.set_xlim(0,upper);self.style(ax,'Calibrated probability (shown probability range)','Employees','HR Primary: all 279 probabilities below the source cutoff');ax.xaxis.set_major_formatter(PercentFormatter(1));ax.yaxis.set_major_locator(__import__('matplotlib').ticker.MaxNLocator(integer=True));ax.legend(frameon=False,fontsize=9);fig.tight_layout();self.figure(fig,'HR_Primary_Probability_Distribution')

    def finish(self):
        changed=[p for p,h in self.originals.items() if not Path(p).is_file() or sha(p)!=h];need(not changed,'Original P01 saved output changed: '+str(changed))
        summary={'Display_Only':True,'Original_P01_Run':self.spec['P01_Run_ID'],'Selected_C':self.C,'Transferred_Threshold':self.t,'HR_Master_N':311,'HR_Primary_N':279,'Observed_Attrition_N':72,
            'All_Eligible_Classified_Negative':True,'Confusion_Matrix':{'TN':207,'FP':0,'FN':72,'TP':0},'AP':float(self.r.AP),'HR_Prevalence':self.prevalence,'ROC_AUC':float(self.r.ROC_AUC),
            'Technical_Verification':'18 saved mandatory checks PASS, separate from predictive performance','Source_Tuning_Scores':'Not an unbiased selected-model validation estimate','Models_Or_Calibrators_Fitted':0,'Threshold_Or_Predictions_Changed':False,
            'Undefined_Or_Convention_Flags':'Original saved values preserved; precision underlying ratio undefined with saved zero_division0; constant-class MCC0; no raw classification cutoff','Originals_Preserved':True,'Output_Path':str(self.out),'Fixture_Only':self.fixture}
        self.save('Phase6_Results_Display_Summary.json',summary)
        manifest=self.save('Presentation_Artifact_Manifest.json',{'Members':[{'Relative_Path':p.relative_to(self.out).as_posix(),'SHA256':sha(p)} for p in self.artifacts],'Employee_Predictions_Not_Copied':True})
        package=self.out/'Phase6_Results_Display_Review.zip'
        with zipfile.ZipFile(package,'x',zipfile.ZIP_DEFLATED) as z:
            for p in self.artifacts:z.write(p,p.relative_to(self.out).as_posix())
        with zipfile.ZipFile(package) as z:
            need(z.testzip() is None,'Presentation ZIP integrity failure')
            for r in json.loads(manifest.read_bytes())['Members']:need(hashlib.sha256(z.read(r['Relative_Path'])).hexdigest()==r['SHA256'],'Presentation artifact hash mismatch')
        self.show('### Presentation outputs saved\nFolder: `'+str(self.out)+'`\n\nReview ZIP: `'+str(package)+'`\n\nOriginal result paths and recorded/observed SHA-256 values are in **Original_Result_Provenance.csv**. Original predictions, calibration, source threshold, technical report and progress register were preserved. No training ran.')
        return package
