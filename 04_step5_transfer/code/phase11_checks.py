from phase7_common import *
from phase10_checks import compatibility
import copy,zipfile

def fairness_checks(o):
 f=o.fair;need(len(f.frames)==14 and len(f.rows)==52,'Required fairness prediction/group scope differs');need(len(o.new_intervals)==1264 and len(o.intervals)==1344,'Required conditional uncertainty coverage differs')
 for key,s in f.support.items():
  if min(s['Positive_N'],s['Negative_N'])<10:
   row=next(r for r in f.rows if (r['Procedure_ID'],r['Attribute'],r['Group'])==key);need(all(row[m] is None for m in __import__('phase11_fairness').GM),'Counts-only group released metrics')
 need(all(r['Reference_Group_Decision']=='MISSING_NOT_INVENTED' and r['Reporting']=='COUNTS_ONLY_NO_RATE_OR_REFERENCE_CONTRAST' for r in f.supplementary),'Supplementary reference scope expanded')
 need(not set(f.frames)&{f'T{i:02d}' for i in range(1,5)} and not any(pid.startswith(('I','E')) for pid in f.frames),'Unregistered A/B fairness extension')
 return {'Audited_Procedures':14,'Primary_And_Blind_Age_Sex_Groups':36,'Aware_Compensation_Sex_Groups':16,'Unique_Employee_Counting':True,'Suppression_And_Instability_Tiers':'Verified','Supplementary_Reference_Decisions':'Explicitly missing; counts-only outputs','Fairness_Intervals_And_Contrasts':704,'New_Blind':2,'Expanded_Blind':0}

def figures(o):
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 from IPython.display import display,Image
 files=[]
 def save(fig,name,folder='result'):
  p=o.paths[folder]/'figures'/(name+'.png');p.parent.mkdir(exist_ok=True)
  if not p.exists():fig.savefig(p,dpi=150,bbox_inches='tight')
  plt.close(fig);o.public.append(str(p));files.append(str(p));display(Image(filename=str(p)))
 frame=o.metrics_df[o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')]
 for domain in ['IBM','HR']:
  g=frame[frame.Source_Domain.eq(domain)];labels=[r.Procedure_ID+' | '+r.Configuration for r in g.itertuples()];fig,axes=plt.subplots(1,3,figsize=(17,7))
  for ax,metric in zip(axes,['AP','Brier','Selection_Rate']):
   ax.barh(np.arange(len(g)),g[metric]);ax.set_yticks(np.arange(len(g)),labels,fontsize=8);ax.invert_yaxis();ax.set_title(metric)
   if metric=='AP':ax.scatter(g.Prevalence,np.arange(len(g)),color='black',marker='|',s=60)
   if metric in ['AP','Selection_Rate']:ax.set_xlim(0,1)
  fig.suptitle(domain+' source | HR Primary | source-rank | full-source calibrated principal\nP01-P04 reused; F blind,A block-ablation,B fixed-C1,Z alternate source seeds. Black marks=prevalence.');fig.tight_layout();save(fig,'Phase11_'+domain+'_Robustness')
 for attr in ['Sex_Gender_Category','Age_Group']:
  g=o.fair.group_df[o.fair.group_df.Attribute.eq(attr)];fig,axes=plt.subplots(1,2,figsize=(17,13));labels=[r.Procedure_ID+' | '+r.Group+' | '+r.Support_Tier for r in g.itertuples()]
  for ax,metric in zip(axes,['Selection_Rate','TPR']):
   values=pd.to_numeric(g[metric]);ax.barh(np.arange(len(g)),values);ax.set_yticks(np.arange(len(g)),labels,fontsize=7);ax.invert_yaxis();ax.set_xlim(0,1);ax.set_title(metric+'; blank=counts-only/undefined')
  fig.suptitle('Frozen '+attr+' groups | unique external employees | exploratory, not fairness certification');fig.tight_layout();save(fig,'Phase11_Fairness_'+attr,'fairness')
 o.figure_files=files;return {'Saved_Figures':len(files),'Source_Rank_Only_New_Procedures':True,'Suppressed_Statistics_Not_Fabricated':True}

def readback(o):
 required=[o.paths['fairness']/'Step5_Transfer_Fairness_Results.csv',o.out/'Step5_Confidence_Intervals.csv',o.paths['result']/'Step5_Phase11_Robustness_Results.csv',o.paths['result']/'Phase11_Matched_Robustness_Comparisons.csv',o.paths['governance']/'Step5_Experiment_Register_v13_Phase11_Preexecution.csv',o.paths['governance']/'Phase11_Fairness_Preregistration.json']
 for p in required:need(p.is_file() and p.stat().st_size>0,'Missing required output '+str(p))
 need(len(o.receipts)==14 and len(o.metrics_df)==36 and len(pd.read_csv(required[0]))==704,'Required scientific counts differ')
 for r in o.receipts.values():
  for pin in o.receipt_files(r):need(Path(pin['Path']).is_file() and sha(pin['Path'])==pin['SHA256'],'Output identity changed '+pin['Path'])
 return {'Required_Outputs':[ref(p) for p in required],'Completed_New_Full_Source_Procedures':14,'Reconciled_Reused_Primary':4,'Technical_Repeats_Executed':0,'Phase12_Executed':False}

def show(o,r):
 from IPython.display import display
 print('PHASE11 COMPLETE:',r['Phase11_Complete'],'| procedures',r['New_Procedures_Completed'],'/14 | reused primary4; no primary retraining.')
 print('Mandatory checks:',r['Mandatory_Checks']);print('Outstanding:',r['Outstanding']);print('Supplementary reference decisions remain missing:HR RaceDesc,HispanicLatino,CitizenDesc; counts only, no invented references.')
 if hasattr(o,'metrics_df'):display(o.metrics_df[o.metrics_df.Stream.eq('CALIBRATED_PRINCIPAL')])
 print('Intervals:',r['Interval_Status_Counts']);print('Output paths:',r['Paths']);print('Review ZIP:',r['Review_ZIP']['Path']);print('STOP.Phase12,Phase13,RPT_P01,RPT_P03 NOT RUN.')

def finish(o):
 from phase11_engine import CHECKS
 p=o.out/'Final_Receipt.json'
 if p.exists():
  r=json.loads(p.read_bytes());need(sha(r['Review_ZIP']['Path'])==r['Review_ZIP']['SHA256'],'Completed review changed');pin=r['Artifact_Inventory'];need(sha(pin['Path'])==pin['SHA256'],'Completed inventory changed')
  for row in readcsv(Path(pin['Path']).read_bytes()):need(Path(row['Exact_Path']).is_file() and sha(row['Exact_Path'])==row['SHA256'],'Completed artifact changed '+row['Exact_Path'])
  for path,h in json.loads((o.out/'Preservation_Readback.json').read_bytes())['Files'].items():need(sha(path)==h,'Prior input/checkpoint changed '+path)
  show(o,r);return r
 bad={k:o.rows.get(k,{}).get('Status','NOT_RUN') for k in CHECKS if o.rows.get(k,{}).get('Status')!='PASS'};complete=not bad;o.flush();tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6];review=o.out/'reviews'/tag;review.mkdir(parents=True,exist_ok=False);gov=o.paths['governance']/tag;gov.mkdir(parents=True,exist_ok=False)
 if hasattr(o,'observed_rows'):
  rows=copy.deepcopy(o.observed_rows)
  for row in rows:
   fid=row['Fit_ID']
   if fid in o.receipts:row.update(Status='EXECUTED_VERIFIED',Phase11_Run=o.id,Evidence_Path=str(o.receipt_path(fid)),Evidence_SHA256=sha(o.receipt_path(fid)))
  ep=immutable(gov/'Step5_Experiment_Register_v14_Phase11_Observed.csv',csvbytes(rows));o.public.append(str(ep));progress=readcsv(o.prior_progress);before=copy.deepcopy(progress);row=progress[10];row.update(Status='COMPLETE_PHASE11_FAIRNESS_AND_REGISTERED_ROBUSTNESS' if complete else 'INCOMPLETE_PHASE11_REVIEW_REQUIRED',Work_Actually_Performed=f'{len(o.receipts)}/14F/A/B/Z procedures; primary results reused; registered fairness with uncertainty; supplementary refs missing/counts-only',Substantive_Model_Execution_Status='EXECUTED_VERIFIED' if complete else 'PARTIAL_OR_NOT_RUN',Evidence_Paths=str(o.out/'Step5_Verification_Report.csv'),Evidence_Hashes=sha(o.out/'Step5_Verification_Report.csv'),Next_Action='Review Phase11; Phase12 separately authorized; technical repeats remainPhase13' if complete else 'Resolve exact checks; reuse compatible checkpoints');need(all(progress[i]==before[i] for i in range(13) if i!=10),'Another phase status changed');pp=immutable(gov/'Step5_Phase_Progress_Register_v14_Phase11.csv',csvbytes(progress));o.public.append(str(pp));cp=immutable(gov/'Step5_Change_and_Deviation_Register_Phase11_Observed.json',jb({'Decision':o.delivery_spec['Decision'],'Run':o.id,'Recorded_UTC':utc(),'Primary_Status_Reconciliation':o.reconciliation,'Completed_Registered_Procedures':list(o.receipts),'Methods_Changed':False,'Phase12_Or_Technical_Repeats_Executed':False}));o.public.append(str(cp))
 public=set(o.public)|{str(o.out/'Run_Started.json'),str(o.out/'Step5_Verification_Report.csv')};allfiles=set(public)
 for folder in o.paths.values():allfiles.update(str(p) for p in folder.rglob('*') if p.is_file() and 'reviews' not in p.parts and p.suffix!='.tmp')
 inventory=[{'Exact_Path':p,'SHA256':sha(p),'Bytes':Path(p).stat().st_size,'Included_In_Review':p in public} for p in sorted(allfiles)];ip=immutable(review/'Phase11_Artifact_Inventory.csv',csvbytes(inventory));summary={'Run_ID':o.id,'Phase11_Complete':complete,'New_Procedures_Completed':len(o.receipts),'Required_New_Procedures':14,'Primary_Models_Retrained':0,'Mandatory_Checks':{k:o.rows.get(k,{}).get('Status','NOT_RUN') for k in CHECKS},'Outstanding':bad,'Missing_Supplementary_Reference_Decisions':['RaceDesc','HispanicLatino','CitizenDesc'],'Supplementary_Reporting':'COUNTS_ONLY; no invented references; not a completed rate-comparison decision','Decision_Date':'2026-11-11','Decision_By':'Hawraa Slaiman','Interval_Status_Counts':o.intervals.Interval_Status.value_counts().to_dict() if hasattr(o,'intervals') else {'NOT_RUN':True},'Paths':{k:str(v) for k,v in o.paths.items()},'Artifact_Inventory':ref(ip),'Phase12_Executed':False,'RPT_P01_RPT_P03_Executed':False};sp=immutable(review/'Phase11_Review_Summary.json',jb(summary));public.update([str(ip),str(sp)]);zp=review/(o.id+'_Review.zip');members=[]
 with zipfile.ZipFile(zp,'x',zipfile.ZIP_DEFLATED) as z:
  for n,path in enumerate(sorted(public)):
   arc='artifacts/'+str(n).zfill(4)+'_'+Path(path).name;z.write(path,arc);members.append({'Member':arc,'Original_Path':path,'SHA256':sha(path)})
  z.writestr('Review_Member_Manifest.json',jb({'Members':members,'Excluded':'Employee-level predictions/protected rows, fitted checkpoints and bootstrap details remain inDrive; exact identities in inventory'}))
 with zipfile.ZipFile(zp) as z:
  for m in members:need(hb(z.read(m['Member']))==m['SHA256'],'Review ZIP member hash differs')
 r={**summary,'Review_ZIP':ref(zp)}
 if complete:immutable(p,jb(r))
 show(o,r);return r
