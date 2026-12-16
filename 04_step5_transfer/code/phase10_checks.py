from phase7_common import *
from phase9_checks import compatibility as compensation_compatibility
import copy,zipfile

def compatibility(o):
 observed=compensation_compatibility(o);columns=tuple(o.canonical[:4]);X=pd.DataFrame({'Age':[25.,30.,35.,40.,45.,50.],'Sex_Gender':['F','M']*3,'Marital_Status':['Single','Married']*3,'Compensation_Raw_Monthly':[10.,10.,20.,30.,40.,50.]},index=['SYN_RANK_'+str(i) for i in range(6)]);p=o.impl.DomainAwarePreparedFeatures(columns,'source_rank','HR').fit(X);state=copy.deepcopy(p.state());held=X.iloc[[0,1,5]].copy();held.Compensation_Raw_Monthly=[-100.,10.,1000.];p.transform(held);need(p.state()==state,'Heldout covariates changed source-rank/preprocessing fit');rank=state['Rank'];knots,c=np.unique(X.Compensation_Raw_Monthly,return_counts=True);mid=np.cumsum(c)-(c-1)/2;need(rank['Value_Knots']==knots.tolist(),'Source rank tie knots differ');np.testing.assert_allclose(rank['Rank_Knots'],(mid-1)/(len(X)-1),rtol=0,atol=1e-12)
 u=o.u;f={'IBM':['i0','i1','i2','i3'],'HR':['h0','h1','h2','h3']};plan=u.draw_plan(f);again=u.draw_plan(f);need(np.array_equal(plan['Indices']['HR'],again['Indices']['HR']),'Bootstrap repeat identity differs');rr={'FULL_SOURCE':{i:(j%2,.1+.6*(j%2),.5) for j,i in enumerate(f['IBM'])}};a=u.SavedPanel('IBM',f['IBM'],('FULL_SOURCE',),rr,'external','same_target');b=u.SavedPanel('IBM',f['IBM'],('FULL_SOURCE',),rr,'external','same_target');draw={'IBM':tuple(f['IBM'][j] for j in plan['Indices']['IBM'][0])};m=lambda y,p,c:float(np.mean((y-p)**2));need(u.paired_difference(a,b,draw,m)['Value']==0,'Paired multiplicities differ');need(u.interval([0.]*1900+[None]*100,0.)['Interval_Status']=='REPORTED' and u.interval([0.]*1899+[None]*101,0.)['Interval_Status']=='N/A_INSUFFICIENT_VALID_DRAWS','Minimum valid rule changed')
 other=u.SavedPanel('IBM',f['IBM'],('FULL_SOURCE',),rr,'external','different_target')
 try:u.matched(a,other)
 except ValueError:pass
 else:raise ValueError('Unregistered cross-target pairing accepted')
 return {**observed,'Source_Rank_Training_State_Ties_Endpoints':'PASS','Cross_Target_Pairing_Refused':True,'Bootstrap_1900_1899_Boundary':'PASS','Predictive_Fits':0}

def figures(o):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 o.figure_files=[]
 def save(fig,name):
  p=o.paths['result']/'figures'/(name+'.png');p.parent.mkdir(exist_ok=True)
  if not p.is_file():fig.savefig(p,dpi=150,bbox_inches='tight')
  plt.close(fig);o.public.append(str(p));o.figure_files.append(str(p))
 d=o.metrics_df[o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')]
 for direction in ['IBM -> HR','HR -> IBM']:
  g=d[d.Direction.eq(direction)];fig,axes=plt.subplots(2,2,figsize=(14,8))
  for ax,metric in zip(axes.flat,['AP','ROC_AUC','Brier','Selection_Rate']):
   for j,(key,group) in enumerate(g.groupby(['HR_Target','Configuration'],sort=True)):
    reps=['source_rank','raw','transductive'];group=group.set_index('Representation').loc[reps];x=np.arange(3)+j*4;ax.bar(x,group[metric]);ax.set_xticks(list(ax.get_xticks()) if j else []) if False else None
    if metric=='AP':ax.scatter(x,group.Prevalence,color='black',marker='_',s=100)
   labels=[r.Evaluation_Role_ID for _,group in g.groupby(['HR_Target','Configuration'],sort=True) for _,r in group.set_index('Representation').loc[['source_rank','raw','transductive']].iterrows()];positions=[k+j*4 for j in range(4) for k in range(3)];ax.set_xticks(positions,labels,rotation=45);ax.set_title(metric+(' | black mark=eligible prevalence' if metric=='AP' else ''))
   if metric in ['ROC_AUC','Selection_Rate']:ax.set_ylim(0,1)
  fig.suptitle(direction+' | A/B target sensitivities | calibrated principal | full-source\nWithin each target/configuration: source-rank, raw-monthly, transductive. Target and eligibility changes are not pure model effects.');fig.tight_layout();save(fig,'Target_Sensitivities_'+('IBM_to_HR' if direction=='IBM -> HR' else 'HR_to_IBM'))
 fig,axes=plt.subplots(2,2,figsize=(14,8));c=o.contrasts[o.contrasts.Stream.eq('CALIBRATED_PRINCIPAL')]
 for ax,metric in zip(axes.flat,['AP','Brier','ROC_AUC','Selection_Rate']):
  g=c[c.Metric.eq(metric)];ax.bar(g.Evaluation_Role_ID,pd.to_numeric(g.Difference));ax.axhline(0,color='black',lw=1);ax.set_title(metric+': within-target compensation minus source-rank');ax.tick_params(axis='x',rotation=45)
 fig.tight_layout();save(fig,'Sixteen_Within_Target_Compensation_Comparisons')
 fig,axes=plt.subplots(4,6,figsize=(18,12))
 for ax,row in zip(axes.flat,d.itertuples()):
  counts=np.array([[row.TN,row.FP],[row.FN,row.TP]],int);ax.imshow(counts,cmap='Blues')
  for (j,k),v in np.ndenumerate(counts):ax.text(k,j,str(v),ha='center',va='center')
  ax.set_title(row.Evaluation_Role_ID+' | t='+format(row.Selected_Source_Threshold,'.4g'));ax.set_xticks([0,1],['P0','P1']);ax.set_yticks([0,1],['Y0','Y1'])
 fig.suptitle('24 observed external confusion matrices; own source-selected thresholds unchanged');fig.tight_layout();save(fig,'All24_Observed_Confusion_Matrices')
 for p in o.figure_files:need(Path(p).stat().st_size>1000,'Missing/empty figure')
 return {'Figures':len(o.figure_files),'Cells':24,'Compensation_Pairs':16,'Target_Comparisons':'Primary/A/B displayed separately; no principal-target switch and no cross-target inferential pairing'}

def readback(o):
 paths=[o.paths['result']/n for n in ['Step5_HR_Target_Sensitivity_Results.csv','Phase10_Within_Target_Compensation_Comparisons.csv','Phase10_Primary_A_B_Descriptive_Comparison.csv','Step5_Confidence_Intervals.csv']]
 for p in paths:need(p.is_file() and p.stat().st_size>0,'Missing required output '+str(p))
 need(len(o.receipts)==12 and len(o.reuse_receipts)==12 and len(pd.read_csv(paths[0]))==48 and len(pd.read_csv(paths[3]))==800,'Phase10 completion counts differ')
 for r in list(o.receipts.values())+list(o.reuse_receipts.values()):
  for key in ['External_Master','External_Evaluation','Metrics_File','Lock','Component_Index']:
   if r.get(key):pin=r[key];need(sha(pin['Path'])==pin['SHA256'],'Output receipt identity differs '+pin['Path'])
 return {'Required_Outputs':[ref(p) for p in paths],'New_Procedures':12,'Reuse_Evaluations':12,'Evaluation_Cells':24,'Stream_Rows':48,'Intervals':800,'Later_Phases_Executed':False}

def display_final(o,r):
 from IPython.display import display
 print('PHASE10 COMPLETE:',r['Phase10_Complete'],'| new source procedures',r['New_Procedures_Completed'],'/12 | reuse evaluations',r['Reuse_Evaluations_Completed'],'/12 | evaluations',r['Evaluation_Cells_Completed'],'/24');print('Outstanding:',r['Outstanding'])
 p=Path(r['Paths']['result'])/'Step5_HR_Target_Sensitivity_Results.csv'
 if p.is_file():
  frame=pd.read_csv(p);display(frame[frame.Stream.eq('CALIBRATED_PRINCIPAL')][['Evaluation_Role_ID','Procedure_ID','HR_Target','Direction','Configuration','Representation','N','Positive_N','Prevalence','AP','ROC_AUC','Brier','Selected_C','Selected_Source_Threshold','Selection_Rate']])
 print('Interval reporting:',r.get('Interval_Status_Counts',{}));print('Output paths:',r['Paths']);print('Review ZIP:',r['Review_ZIP']['Path']);print('HR Primary remains principal. AP changes across targets combine definition/eligibility/cohort differences. No Phase11, blind fits, ablations, baseline fitting or technical repeats launched.')

def finish(o):
 from phase10_engine import CHECKS
 if (o.out/'Final_Receipt.json').is_file():
  r=json.loads((o.out/'Final_Receipt.json').read_bytes());need(sha(r['Review_ZIP']['Path'])==r['Review_ZIP']['SHA256'],'Completed ZIP changed');pin=r['Artifact_Inventory'];need(sha(pin['Path'])==pin['SHA256'],'Inventory changed')
  for v in readcsv(Path(pin['Path']).read_bytes()):need(Path(v['Exact_Path']).is_file() and sha(v['Exact_Path'])==v['SHA256'],'Completed artifact changed '+v['Exact_Path'])
  for p,h in json.loads((o.out/'Preservation_Readback.json').read_bytes())['Files'].items():need(Path(p).is_file() and sha(p)==h,'Previous input identity changed '+p)
  display_final(o,r);return r
 missing={k:o.rows.get(k,{}).get('Status','NOT_RUN') for k in CHECKS if o.rows.get(k,{}).get('Status')!='PASS'};complete=not missing;o.flush();tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6];review=o.out/'reviews'/tag;review.mkdir(parents=True,exist_ok=False);gov=o.paths['governance']/tag;gov.mkdir(parents=True,exist_ok=False)
 if hasattr(o,'prior_progress'):
  rows=readcsv(o.prior_progress);before=copy.deepcopy(rows);r=rows[9];r.update(Status='COMPLETE_HR_TARGET_SENSITIVITIES' if complete else 'INCOMPLETE_PHASE10_REVIEW_REQUIRED',Work_Actually_Performed=str(len(o.receipts))+'/12 new full-source procedures; '+str(len(o.reuse_receipts))+'/12 reuse evaluations; currentActivationStatusTRIGGERED',Evidence_Paths=str(o.out/'Step5_Verification_Report.csv'),Evidence_Hashes=sha(o.out/'Step5_Verification_Report.csv'),Next_Action='Review Phase10; later Phase11 requires separate execution' if complete else 'Resolve reported gaps and reuse matching checkpoints');need(all(rows[i]==before[i] for i in range(13) if i!=9),'Other phase progress changed');p=immutable(gov/'Step5_Phase_Progress_Register_v12_Phase10.csv',csvbytes(rows));o.public.append(str(p))
  roles=copy.deepcopy(getattr(o,'prior_experiment_rows',o.allroles))
  for role in roles:
   fit=role['Fit_ID'];r=o.receipts.get(fit) or o.reuse_receipts.get(fit)
   if r:role.update(Status='EXECUTED_VERIFIED' if fit in o.receipts else 'REUSED_EVALUATED_VERIFIED',Phase10_Run=o.id,Evidence_Path=str(o.receipt_path(fit)) if fit in o.receipts else str(o.out/'reuse'/(fit+'.json')),Activation_Status='TRIGGERED' if fit.startswith('I') or fit in {f'E{i:02d}' for i in range(5,13)} else 'UNCONDITIONAL_REGISTERED_SCOPE')
  p=immutable(gov/'Step5_Experiment_Register_Phase10_Observed.csv',csvbytes(roles));o.public.append(str(p));p=immutable(gov/'Step5_Change_and_Deviation_Register_Phase10.csv',csvbytes([{'Run_ID':o.id,'At_UTC':utc(),'Change':'Observed Phase10 target sensitivities;12new+12reuse; clarified current activation controls conditional scope','Methods_Changed':False,'Frozen_Files_Changed':False,'Phase11_Executed':False,'Report':str(o.out/'Step5_Verification_Report.csv'),'Report_SHA256':sha(o.out/'Step5_Verification_Report.csv')} ]));o.public.append(str(p))
 public=set(o.public)|{str(o.out/'Run_Started.json'),str(o.out/'Step5_Verification_Report.csv')};allfiles=set(public)
 for root in o.paths.values():allfiles.update(str(p) for p in root.rglob('*') if p.is_file() and 'reviews' not in p.parts and p.suffix!='.tmp')
 inventory=[{'Exact_Path':p,'SHA256':sha(p),'Bytes':Path(p).stat().st_size,'Included_In_Review':p in public} for p in sorted(allfiles)];ip=immutable(review/'Phase10_Artifact_Inventory.csv',csvbytes(inventory));summary={'Run_ID':o.id,'Phase10_Complete':complete,'New_Procedures_Completed':len(o.receipts),'Reuse_Evaluations_Completed':len(o.reuse_receipts),'Evaluation_Cells_Completed':len(o.receipts)+len(o.reuse_receipts),'Mandatory_Checks':{k:o.rows.get(k,{}).get('Status','NOT_RUN') for k in CHECKS},'Outstanding':missing,'Interval_Status_Counts':o.intervals.Interval_Status.value_counts().to_dict() if hasattr(o,'intervals') else {'NOT_RUN':True},'Unavailable_Intervals':'Retained with exact invalid-draw/undefined-metric reasons; no redraw','Paths':{k:str(v) for k,v in o.paths.items()},'Artifact_Inventory':ref(ip),'Verification_Report':ref(o.out/'Step5_Verification_Report.csv'),'Activation_Status':getattr(o,'current_activation','NOT_VERIFIED'),'Phase11_Executed':False};sp=immutable(review/'Phase10_Review_Summary.json',jb(summary));public.update([str(ip),str(sp)]);zp=review/(o.id+'_Review.zip');members=[]
 with zipfile.ZipFile(zp,'x',zipfile.ZIP_DEFLATED) as z:
  for n,p in enumerate(sorted(public)):
   arc='artifacts/'+str(n).zfill(4)+'_'+Path(p).name;z.write(p,arc);members.append({'Member':arc,'Original_Path':p,'SHA256':sha(p)})
  z.writestr('Review_Member_Manifest.json',jb({'Members':members,'Excluded':'Employee predictions, labels, draw details and fitted checkpoints remain in Drive; exact paths/hashes in inventory'}))
 with zipfile.ZipFile(zp) as z:
  for v in members:need(hb(z.read(v['Member']))==v['SHA256'],'ZIP member hash conflict')
 r={**summary,'Review_ZIP':ref(zp)}
 if complete:immutable(o.out/'Final_Receipt.json',jb(r))
 display_final(o,r);return r
