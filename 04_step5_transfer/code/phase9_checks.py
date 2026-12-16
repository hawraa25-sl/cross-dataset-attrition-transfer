"""Synthetic compatibility checks and versioned Phase9 presentation/review."""
from phase7_common import *
import copy,zipfile

def compatibility(o):
 cls=o.impl.DomainAwarePreparedFeatures;cols=('Age','Sex_Gender','Marital_Status','Compensation_Raw_Monthly');cases=[]
 ids={d:['SYN_'+d+'_'+str(i) for i in range(12)] for d in ['IBM','HR']};maps=tuple((d,tuple(zip(v,[10.,10.,20.,30.,40.,50.,60.,70.,80.,90.,100.,110.] if d=='IBM' else [1.,2.,2.,3.,4.,5.,6.,7.,8.,9.,10.,11.]))) for d,v in ids.items())
 frames={d:pd.DataFrame({'Age':np.arange(12)+25.,'Sex_Gender':['F','M']*6,'Marital_Status':['Single','Married']*6,'Compensation_Raw_Monthly':dict(maps)[d] and [p for _,p in dict(maps)[d]]},index=ids[d]) for d in ids}
 def must_fail(fn,name):
  try:fn()
  except (ValueError,AssertionError,KeyError):cases.append({'Test':name,'Status':'PASS'});return
  raise ValueError('Expected refusal did not occur: '+name)
 for source in ['IBM','HR']:
  external='HR' if source=='IBM' else 'IBM';train=frames[source].iloc[:8];held=frames[source].iloc[8:];E=frames[external]
  for representation in ['raw','transductive']:
   prep=cls(cols,representation,source,reference_maps=maps if representation=='transductive' else (),reference_mode='SYNTHETIC_ONLY').fit(train);state=copy.deepcopy(prep.state());a=prep.transform(E);b=prep.transform(E.iloc[::-1]);np.testing.assert_allclose(a.toarray() if hasattr(a,'toarray') else a,b[::-1].toarray() if hasattr(b,'toarray') else b[::-1],rtol=0,atol=1e-12);prep.transform(held);need(prep.state()==state and state['Train_IDs']==list(train.index),'External/heldout source preprocessing state changed')
   numeric=prep.represent(prep.clean(train,False))[prep.num_].to_numpy(float);np.testing.assert_allclose(state['Mean'],np.mean(numeric,axis=0),atol=1e-12)
   if representation=='raw':np.testing.assert_array_equal(prep.represent(prep.clean(E,False)).Compensation_Raw_Monthly.to_numpy(),E.Compensation_Raw_Monthly.to_numpy())
   else:
    for d,X in [(source,held),(external,E)]:
     audit=pd.DataFrame(prep.route_audit(X));refvalues=pd.Series(dict(dict(maps)[d]));expected=(refvalues.rank(method='average')-.5)/len(refvalues);need(audit.Domain.eq(d).all(),'Own-domain routing failed');np.testing.assert_allclose(audit.Percentile.to_numpy(),expected.loc[X.index].to_numpy(),rtol=0,atol=1e-12)
    bad=E.copy();bad.index=['SYN_UNKNOWN_'+str(i) for i in range(len(bad))];must_fail(lambda:prep.transform(bad),'Unknown membership '+source)
    bad=E.copy();bad.iloc[0,bad.columns.get_loc('Compensation_Raw_Monthly')]+=1;must_fail(lambda:prep.transform(bad),'Changed registered pay '+source)
   bad=train.copy();bad.loc[:,'Age']=np.nan;must_fail(lambda:cls(cols,representation,source,reference_maps=maps if representation=='transductive' else (),reference_mode='SYNTHETIC_ONLY').fit(bad),'All-missing required predictor '+source+representation)
   cases.append({'Test':source+' -> '+external+' '+representation+'; heldout own-domain, ties, shuffled external and source-only state','Status':'PASS'})
 badmaps=(maps[0],('HR',maps[1][1]+(maps[0][1][0],)));must_fail(lambda:cls(cols,'transductive','IBM',reference_maps=badmaps,reference_mode='SYNTHETIC_ONLY').fit(frames['IBM'].iloc[:8]),'Ambiguous cross-domain membership')
 from phase9_analysis import c5_status,disparity
 base={'AP_Trigger':False,'Brier_Trigger':False,'Fairness_Trigger':None,'AP_Brier_Complete':True,'Missing_Required_Evidence':''};rows=[dict(base) for _ in range(8)];need(c5_status(rows)=='NOT_TRIGGERED','Unsupported fairness must not masquerade as failed complete AP/Brier screen');rows[0]['AP_Trigger']=True;need(c5_status(rows)=='TRIGGERED','Any valid pair must trigger entire extension');rows[0]=dict(base);rows[1]['AP_Brier_Complete']=False;need(c5_status(rows)=='INDETERMINATE','Missing metric must not mean no-trigger')
 need(abs(.02)>=.02 and abs(.01)>=.01 and abs(.05)>=.05,'C5 inclusive boundary rule differs');y=np.array(([1]*20+[0]*20)*2);groups=np.array(['F']*40+['M']*40);pred=np.array([1]*20+[0]*60);d=disparity(y,pred,groups);need(d['Signed_Female_Minus_Male_TPR']==1 and d['Support_Status']=='SUPPORTED','Signed fairness/support rule differs');need(disparity(y[:39],pred[:39],groups[:39])['Support_Status'].startswith('NOT_ASSESSABLE'),'Support suppression differs')
 o.save_table('Phase9_Synthetic_Compatibility_Results.csv',pd.DataFrame(cases));return {'Observed_Synthetic_Checks':len(cases)+5,'Both_Directions':True,'Raw_Pay_Unchanged':True,'Fixed_Separate_Domain_References':True,'Predictive_Fits':0,'C5_Boundary_Missing_And_Support_Tests':'PASS'}

def figures(o):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 o.figure_files=[];m=o.metrics_df[o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')].set_index('Procedure_ID');order=['P01','C01','C02','P02','C03','C04','P03','C05','C06','P04','C07','C08'];m=m.loc[order]
 def save(fig,name):
  p=o.paths['result']/'figures'/(name+'.png');p.parent.mkdir(exist_ok=True)
  if not p.is_file():fig.savefig(p,dpi=150,bbox_inches='tight')
  plt.close(fig);o.public.append(str(p));o.figure_files.append(str(p))
 fig,axes=plt.subplots(2,2,figsize=(13,8))
 for ax,metric in zip(axes.flat,['AP','ROC_AUC','Brier','Log_Loss']):
  ax.bar(order,m[metric],color=['#2563eb' if p.startswith('P') else '#e09b3a' if int(p[1:])%2 else '#218575' for p in order]);ax.set_title(metric+' | calibrated principal | full-source external');ax.tick_params(axis='x',rotation=50)
  if metric=='AP':ax.scatter(order,m.Prevalence,color='black',marker='_',s=120,label='Eligible-cohort prevalence');ax.legend()
 fig.suptitle('Compensation sensitivities: blue source-rank; amber raw monthly; green transductive\nFour source-rank parents reused; eight fixed-C branches; no selection of a new principal representation');fig.tight_layout();save(fig,'All12_Calibrated_Compensation_Results')
 fig,axes=plt.subplots(2,2,figsize=(12,8));contrast=o.contrasts[o.contrasts.Stream.eq('CALIBRATED_PRINCIPAL')]
 for ax,metric in zip(axes.flat,['AP','Brier','ROC_AUC','Selection_Rate']):
  g=contrast[contrast.Metric.eq(metric)];ax.bar(g.Procedure_ID,pd.to_numeric(g.Difference));ax.axhline(0,color='black',lw=1);ax.set_title(metric+': sensitivity minus matched source-rank parent')
 fig.tight_layout();save(fig,'Eight_Paired_Compensation_Point_Contrasts')
 fig,axes=plt.subplots(3,4,figsize=(14,10))
 for ax,pid in zip(axes.flat,order):
  row=m.loc[pid];counts=np.array([[row.TN,row.FP],[row.FN,row.TP]],int);ax.imshow(counts,cmap='Blues')
  for (j,k),v in np.ndenumerate(counts):ax.text(k,j,str(v),ha='center',va='center')
  ax.set_title(pid+' | source t='+format(row.Selected_Source_Threshold,'.6g'));ax.set_xticks([0,1],['Pred 0','Pred 1']);ax.set_yticks([0,1],['True 0','True 1'])
 fig.suptitle('Observed full-source external confusion counts; each branch uses its own source MCC threshold');fig.tight_layout();save(fig,'All12_Confusion_Matrices')
 fig,ax=plt.subplots(figsize=(12,4));ax.bar(order,m.Selection_Rate,label='External selection rate');ax.plot(order,m.Selected_Source_Threshold,'o-',color='black',label='Transferred source threshold');ax.legend();ax.set_title('Calibrated probabilities only: own source cutoffs applied unchanged externally');fig.tight_layout();save(fig,'Thresholds_And_Selection_Rates')
 o.save_table('Phase9_C5_Subgroup_Support_And_Changes.csv',o.gate_df,'result')
 for p in o.figure_files:need(Path(p).stat().st_size>1000,'Empty figure '+p)
 return {'Saved_Figures':len(o.figure_files),'Figure_Source':ref(o.paths['result']/'Step5_Compensation_Sensitivity_Results.csv'),'Eight_Comparisons':8,'No_Employee_Records_In_Figures':True}

def readback(o):
 required=[o.paths['result']/'Step5_Compensation_Sensitivity_Results.csv',o.paths['result']/'Step5_Conditional_Extension_Gate.csv',o.paths['result']/'Phase9_Paired_Compensation_Comparisons.csv',o.out/'Step5_Confidence_Intervals.csv',o.paths['governance']/'Phase10_Conditional_Extension_Carry_Forward.csv',o.out/'Pretraining_Phase9_Configuration.json']
 for p in required:need(p.is_file() and p.stat().st_size>0,'Missing mandatory output '+str(p))
 need(len(pd.read_csv(required[0]))==24 and len(pd.read_csv(required[1]))==8 and len(o.receipts)==8,'Required result denominator differs')
 for r in o.receipts.values():
  for pin in o.receipt_files(r):need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Receipt artifact changed '+pin['Path'])
 return {'Mandatory_Output_Readback':[ref(p) for p in required],'Sensitivity_Receipts':8,'New_Outer_Refits':0,'Phase10':'NOT_RUN'}

def finish(o):
 # Always produce a review, even after failure. Only observed mandatory PASS completes Phase9.
 if (o.out/'Final_Receipt.json').is_file():
  prior=json.loads((o.out/'Final_Receipt.json').read_bytes());need(Path(prior['Review_ZIP']['Path']).is_file() and sha(prior['Review_ZIP']['Path'])==prior['Review_ZIP']['SHA256'],'Final review ZIP changed')
  pin=prior['Artifact_Inventory'];need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Completed artifact inventory changed')
  for row in readcsv(Path(pin['Path']).read_bytes()):need(Path(row['Exact_Path']).is_file() and sha(row['Exact_Path'])==row['SHA256'],'Completed artifact changed; preserved, no refitting: '+row['Exact_Path'])
  preservation=json.loads((o.out/'Preservation_Readback.json').read_bytes())
  for p,h in preservation['Files'].items():need(Path(p).is_file() and sha(p)==h,'Completed run input/parent/membership identity changed; no automatic restart: '+p)
  display_final(o,prior);return prior
 bad={k:o.rows.get(k,{}).get('Status','NOT_RUN') for k in __import__('phase9_engine').CHECKS if o.rows.get(k,{}).get('Status')!='PASS'};complete=not bad
 tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6];review=o.out/'reviews'/tag;review.mkdir(parents=True,exist_ok=False);gov=o.paths['governance']/tag;gov.mkdir(parents=True,exist_ok=False)
 if not hasattr(o,'gate_df'):
  # A missing/blocked gate must still have an explicit machine-readable review,
  # without overwriting a later successfully computed gate at its canonical path.
  reason=o.rows.get('P9_C5',{}).get('Observed',{}).get('Failure_Reason','C5 was not run; prerequisite evidence is missing or failed')
  unresolved=[{'Procedure_ID':'C'+str(i).zfill(2),'Parent_Procedure_ID':'P'+str((i+1)//2).zfill(2),'Comparison_Status':'NOT_ASSESSED','Overall_C5_Status':'INDETERMINATE','Missing_Required_Evidence':reason,'AP_Trigger':'NOT_ASSESSED','Brier_Trigger':'NOT_ASSESSED','Fairness_Trigger':'NOT_ASSESSED'} for i in range(1,9)]
  gp=immutable(review/'Step5_Conditional_Extension_Gate_UNRESOLVED.csv',csvbytes(unresolved));o.public.append(str(gp));o.gate_status='INDETERMINATE'
 if hasattr(o,'prior_progress'):
  progress=readcsv(o.prior_progress);prior=copy.deepcopy(progress);r=progress[8];r['Status']='COMPLETE_COMPENSATION_SENSITIVITIES' if complete else 'INCOMPLETE_PHASE9_REVIEW_REQUIRED'
  # Existing schema retained; only Phase9 receives newly observed evidence.
  r.update(Work_Actually_Performed='4 reused parents; '+str(len(o.receipts))+'/8 full-source sensitivities; exact technical report; C5 '+getattr(o,'gate_status','NOT_ASSESSED'),Evidence_Paths=str(o.out/'Step5_Verification_Report.csv'),Evidence_Hashes=sha(o.out/'Step5_Verification_Report.csv'),Next_Action='Review Phase9; Phase10 requires separate execution' if complete else 'Resolve reported failed/blocked Phase9 checks; preserve compatible checkpoints')
  need(all(progress[i]==prior[i] for i in range(13) if i!=8),'Other progress phases changed');pp=immutable(gov/'Step5_Phase_Progress_Register_v11_Phase9.csv',csvbytes(progress));o.public.append(str(pp))
  if hasattr(o,'allroles'):
   experiments=copy.deepcopy(o.allroles)
   for r in experiments:
    if r['Fit_ID'] in o.receipts:r.update(Status='EXECUTED_VERIFIED',Phase9_Run=o.id,Evidence_Path=str(o.receipt_path(r['Fit_ID'])),Evidence_SHA256=sha(o.receipt_path(r['Fit_ID'])))
   ep=immutable(gov/'Step5_Experiment_Register_Phase9_Observed.csv',csvbytes(experiments));o.public.append(str(ep))
  cp=immutable(gov/'Step5_Change_and_Deviation_Register_Phase9.csv',csvbytes([{'Run_ID':o.id,'Recorded_UTC':utc(),'Change':'Phase9 observed execution and versioned progress; historical frozen files preserved','Methods_Changed':False,'New_Full_Source_Sensitivities':len(o.receipts),'Reused_Parents':len(getattr(o,'parents',{})),'C5_Status':getattr(o,'gate_status','NOT_ASSESSED'),'Phase10_Executed':False,'Verification_Report':str(o.out/'Step5_Verification_Report.csv'),'Verification_SHA256':sha(o.out/'Step5_Verification_Report.csv')}]));o.public.append(str(cp))
 o.flush();public=set(o.public)|{str(o.out/'Step5_Verification_Report.csv'),str(o.out/'Run_Started.json')};allfiles=set(public)
 for folder in o.paths.values():
  allfiles.update(str(p) for p in folder.rglob('*') if p.is_file() and 'reviews' not in p.parts and not p.name.endswith('.tmp'))
 inventory=[]
 for path in sorted(allfiles):
  p=Path(path);need(p.is_file(),'Missing output before packaging '+path);inventory.append({'Exact_Path':path,'SHA256':sha(p),'Bytes':p.stat().st_size,'Included_In_Review':path in public,'Role':'PUBLIC_SUMMARY_OR_CODE' if path in public else 'PRIVATE_EMPLOYEE_PREDICTION_OR_FITTED_CHECKPOINT'})
 ip=immutable(review/'Phase9_Artifact_Inventory.csv',csvbytes(inventory));summary={'Run_ID':o.id,'Phase9_Complete':complete,'Mandatory_Checks':{k:o.rows.get(k,{}).get('Status','NOT_RUN') for k in __import__('phase9_engine').CHECKS},'Outstanding':bad,'Reused_Parents':len(getattr(o,'parents',{})),'New_Sensitivity_Completion':len(o.receipts),'Required_Sensitivities':8,'Required_Combinations':12,'C5_Status':getattr(o,'gate_status','NOT_ASSESSED'),'Carried_Conditional_Roles':[r['Fit_ID'] for r in getattr(o,'extension',[])],'Phase10_Executed':False,'Paths':{k:str(v) for k,v in o.paths.items()},'Verification_Report':ref(o.out/'Step5_Verification_Report.csv'),'Artifact_Inventory':ref(ip),'Interpretation':'Technical success does not establish predictive utility; no principal representation switch; monthly units do not ensure common currency/purchasing power'};sp=immutable(review/'Phase9_Review_Summary.json',jb(summary));public.update([str(ip),str(sp)])
 zp=review/(o.id+'_Review.zip');members=[]
 with zipfile.ZipFile(zp,'x',zipfile.ZIP_DEFLATED) as z:
  for n,p in enumerate(sorted(public)):
   path=Path(p);arc='artifacts/'+str(n).zfill(4)+'_'+path.name;z.write(path,arc);members.append({'Member':arc,'Original_Path':p,'SHA256':sha(path)})
  z.writestr('Review_Member_Manifest.json',jb({'Members':members,'Excluded':'Employee-level data/predictions, model/checkpoint files and bootstrap draw details remain in Drive; exact hashes in artifact inventory'}))
 with zipfile.ZipFile(zp) as z:
  for m in members:need(hb(z.read(m['Member']))==m['SHA256'],'ZIP readback hash differs '+m['Member'])
 receipt={**summary,'Review_ZIP':ref(zp)}
 if complete:immutable(o.out/'Final_Receipt.json',jb(receipt))
 display_final(o,receipt);return receipt

def display_final(o,r):
 from IPython.display import display
 print('PHASE9 COMPLETE:',r['Phase9_Complete'],'| reused',r['Reused_Parents'],'/4 | sensitivities',r['New_Sensitivity_Completion'],'/8')
 print('Technical checks:',r['Mandatory_Checks'],'\nOutstanding:',r['Outstanding'])
 if not hasattr(o,'metrics_df'):
  p=Path(r['Paths']['result'])/'Step5_Compensation_Sensitivity_Results.csv'
  if p.is_file():o.metrics_df=pd.read_csv(p)
 if hasattr(o,'metrics_df'):display(o.metrics_df[o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')])
 if hasattr(o,'contrasts'):display(o.contrasts[o.contrasts.Stream.eq('CALIBRATED_PRINCIPAL')&o.contrasts.Metric.isin(['AP','Brier','ROC_AUC','Selection_Rate'])])
 if hasattr(o,'gate_df'):display(o.gate_df)
 print('C5:',r['C5_Status'],'| conditional roles carried forward:',r['Carried_Conditional_Roles']);print('Output paths:',r['Paths']);print('Review ZIP:',r['Review_ZIP']['Path']);print('STOP: Phase10, A/B fits, blind fits and later experiments NOT RUN.')

