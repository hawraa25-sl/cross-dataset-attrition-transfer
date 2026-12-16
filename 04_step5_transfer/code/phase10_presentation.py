"""Presentation-only Phase10 figures from pinned saved aggregate results."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,io,csv,uuid,zipfile
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

REPS={'source_rank':'Source-fitted compensation rank','raw':'Raw monthly compensation','transductive':'Transductive within-domain percentile'}
TARGETS={'HR_A':'HR A','HR_B':'HR B'}
ORDER={'source_rank':0,'raw':1,'transductive':2}
def need(ok,reason):
 if not ok:raise ValueError(reason)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def jb(x):return (json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+'\n').encode()
def csvread(b):return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def exclusive(p,b):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 with p.open('xb') as f:f.write(b)
 need(p.read_bytes()==b,'Output readback differs '+str(p));return p

class Presentation:
 def __init__(self,project,spec,code,path_map=None):
  self.project=Path(project);self.spec=spec;self.path_map=path_map or {};self.before={};self.outputs=[];self.drawn=[]
  need(hashlib.sha256(code).hexdigest()==spec['Code_SHA256'],'Presentation code hash differs')
  # Verify existing evidence before making any new presentation directory.
  raw={k:self.bound(pin) for k,pin in spec['Inputs'].items()};summary=json.loads(raw['SUMMARY']);need(summary['Run_ID']==spec['Run_ID'] and summary['Phase10_Complete'] and all(v=='PASS' for v in summary['Mandatory_Checks'].values()),'Phase10 review is not verified complete')
  self.results=pd.read_csv(io.BytesIO(raw['RESULTS']),float_precision='round_trip');self.contrasts=pd.read_csv(io.BytesIO(raw['CONTRASTS']),float_precision='round_trip');self.register=csvread(raw['REGISTER']);self.matrix=csvread(raw['MATRIX']);self.result_copy=self.results.copy(deep=True);self.contrast_copy=self.contrasts.copy(deep=True)
  self.labels=self.make_labels();self.validate();tag=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
  self.out=self.project/'09_target_sensitivity'/('PHASE10_PRESENTATION_LABELS_V2_'+tag);self.out.mkdir(parents=True,exist_ok=False)
  self.save('code/phase10_presentation.py',code);self.save('Presentation_Source_Bindings.json',jb(spec));self.save('Phase10_Verified_Figure_Label_Key.csv',self.labels.to_csv(index=False,lineterminator='\n').encode('utf-8-sig'))
  self.save('Presentation_Configuration.json',jb({'Source_Run':spec['Run_ID'],'Probability_Stream':'CALIBRATED_PRINCIPAL','New_Values_Calculated':False,'Predictions_Read':False,'Thresholds_Recalculated':False,'Predictive_Fits':0,'Labels_Derived_From':'Hash-verified observed experiment register, checked against saved execution matrix/results','Figure_Families':'Two directions x4 metrics;4within-target compensation contrast metrics;4direction/target confusion pages','Original_Figures_Preserved':True}))
  print('New presentation folder:',self.out)
 def bound(self,pin):
  p=Path(self.path_map.get(pin['Path'],pin['Path']));need(p.is_file(),'Missing exact presentation input: '+str(p));h=sha(p);need(h==pin['SHA256'],'Recorded hash mismatch: '+str(p));self.before[str(p)]=h;return p.read_bytes()
 def save(self,name,b):
  p=exclusive(self.out/name,b);self.outputs.append(p);return p
 def make_labels(self):
  reg={r['Fit_ID']:r for r in self.register};need(len(reg)==len(self.register),'Duplicate experiment register Fit_ID');matrix={r['Evaluation_Role_ID']:r for r in self.matrix};need(len(matrix)==24,'Expected24 saved evaluation roles')
  aliases={'HR A':('HR_A',None),'HR B':('HR_B',None),'HR A Strict':('HR_A','Strict'),'HR A Expanded':('HR_A','Expanded'),'HR B Strict':('HR_B','Strict'),'HR B Expanded':('HR_B','Expanded')};labels=[]
  for eid,m in matrix.items():
   need(eid in reg,'Evaluation role absent from verified register: '+eid);r=reg[eid];pid=r['Procedure_ID'];need(pid==m['Procedure_ID'],'Register/matrix procedure differs '+eid)
   if r['Scope']=='REUSE_EVALUATION':
    need(r['External_Cohort'] in aliases and pid in reg,'Unresolved registered reuse target '+eid);co,config_hint=aliases[r['External_Cohort']];source=reg[pid];need(source['Cohort']=='IBM','Reuse source must be registered IBM');config=source['Feature_Configuration'];rep=source['Representation'];direction='IBM -> HR';need(config_hint is None or config_hint==config,'Registered reuse configuration conflict')
   else:
    need(r['Scope'] in ['FULL_SOURCE','CONDITIONAL'] and m['Fit_Scope']=='FULL_SOURCE' and r['Cohort'] in TARGETS,'Unexpected target-source role '+eid);co=r['Cohort'];config=r['Feature_Configuration'];rep=r['Representation'];direction='HR -> IBM'
   need(config in ['Strict','Expanded'] and rep in REPS,'Unregistered configuration/representation '+eid)
   for k,v in [('HR_Target',co),('Configuration',config),('Representation',rep),('Direction',direction)]:need(m[k]==v,'Register/matrix '+k+' conflict for '+eid)
   pretty=direction.replace('->','→');idtext=eid if eid==pid else eid+' (procedure '+pid+')';label=idtext+' | '+pretty+' | '+TARGETS[co]+' | '+config+'\n'+REPS[rep]
   labels.append({'Evaluation_Role_ID':eid,'Procedure_ID':pid,'Direction':direction,'HR_Target':co,'Configuration':config,'Representation':rep,'Display_Direction':pretty,'Display_Target':TARGETS[co],'Display_Compensation':REPS[rep],'Full_Figure_Label':label,'Comparison_Parent_Evaluation_Role_ID':m['Comparison_Parent_Evaluation_Role_ID'],'Registered_External_Description':r['External_Cohort']})
  return pd.DataFrame(labels).set_index('Evaluation_Role_ID',drop=False)
 def validate(self):
  r=self.results;need(len(r)==48 and r.Evaluation_Role_ID.nunique()==24 and not r.duplicated(['Evaluation_Role_ID','Stream']).any(),'Saved result coverage/keys differ');need(set(r.Stream)=={'CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR'},'Probability streams differ')
  for row in r.itertuples():
   need(row.Evaluation_Role_ID in self.labels.index,'Unknown result role');label=self.labels.loc[row.Evaluation_Role_ID]
   for k in ['Procedure_ID','Direction','HR_Target','Configuration','Representation']:need(getattr(row,k)==label[k],'Result/register label conflict: '+row.Evaluation_Role_ID+'/'+k)
  c=self.contrasts;need(len(c)==320 and len(c[c.Stream.eq('CALIBRATED_PRINCIPAL')].Evaluation_Role_ID.unique())==16,'Saved paired-contrast coverage differs')
  for row in c.itertuples():
   a=self.labels.loc[row.Evaluation_Role_ID];b=self.labels.loc[row.Parent_Evaluation_Role_ID];need(a.Comparison_Parent_Evaluation_Role_ID==row.Parent_Evaluation_Role_ID and b.Representation=='source_rank','Contrast parent mapping differs')
   for k in ['Direction','HR_Target','Configuration']:need(a[k]==b[k]==getattr(row,k),'Contrast label/target pairing differs')
 def ordered(self,frame):
  return frame.assign(_c=frame.Configuration.map({'Strict':0,'Expanded':1}),_t=frame.HR_Target.map({'HR_A':0,'HR_B':1}),_r=frame.Representation.map(ORDER)).sort_values(['_t','_c','_r','Evaluation_Role_ID'])
 def render(self,fig,name,role_values):
  # role_values retain exact saved floating values/counts; only labels/format change.
  for suffix in ['png','pdf']:
   p=self.out/'figures'/(name+'.'+suffix);p.parent.mkdir(exist_ok=True);need(not p.exists(),'Refusing figure overwrite');fig.savefig(p,dpi=170,bbox_inches='tight',facecolor='white');need(p.stat().st_size>1000,'Empty rendered figure');self.outputs.append(p)
  self.drawn.extend(role_values)
  from IPython.display import display,Image
  display(Image(filename=str(self.out/'figures'/(name+'.png'))));plt.close(fig)
 def metric_figures(self):
  df=self.results[self.results.Stream.eq('CALIBRATED_PRINCIPAL')]
  colors={'source_rank':'#3268a8','raw':'#b87319','transductive':'#258575'}
  for direction in ['IBM -> HR','HR -> IBM']:
   g=self.ordered(df[df.Direction.eq(direction)]);ids=g.Evaluation_Role_ID.tolist();labels=[self.labels.loc[e,'Full_Figure_Label'] for e in ids];y=np.arange(len(g))
   for metric,title in [('AP','Average precision'),('ROC_AUC','ROC-AUC'),('Brier','Brier score'),('Selection_Rate','Selection rate')]:
    values=g[metric].to_numpy(float);fig,ax=plt.subplots(figsize=(15,10));bars=ax.barh(y,values,color=[colors[v] for v in g.Representation],height=.58);ax.set_yticks(y,labels,fontsize=9);ax.invert_yaxis();ax.set_xlabel(title);ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
    if metric in ['AP','ROC_AUC','Selection_Rate']:ax.set_xlim(0,1)
    else:ax.set_xlim(left=0)
    ax.text(1.015,1.015,'Saved value',transform=ax.transAxes,fontsize=9)
    for j,value in enumerate(values):
     if np.isfinite(value):ax.text(1.015,j,format(value,'.6g'),transform=ax.get_yaxis_transform(),va='center',fontsize=9,clip_on=False)
     else:ax.text(1.015,j,'N/A',transform=ax.get_yaxis_transform(),va='center',fontsize=9,clip_on=False)
    if metric=='AP':ax.scatter(g.Prevalence.to_numpy(float),y,marker='|',s=140,color='black',label='Eligible target prevalence');ax.legend(loc='lower right')
    fig.suptitle(direction.replace('->','→')+' | '+title+' | calibrated principal',fontsize=15,y=.98);fig.subplots_adjust(left=.46,right=.94,top=.93,bottom=.10);fig.text(.02,.025,'Saved full-source external results only. Labels identify evaluation role and reused procedure.\nA/B definitions, eligibility and prevalence differ; AP differences are not pure model effects.',fontsize=9)
    self.render(fig,'Target_Metrics_'+('IBM_to_HR' if direction=='IBM -> HR' else 'HR_to_IBM')+'_'+metric,[{'Figure':'Target_Metrics_'+direction+'_'+metric,'Evaluation_Role_ID':eid,'Metric':metric,'Saved_Value':None if not np.isfinite(v) else float(v),'Source_Table':'RESULTS'} for eid,v in zip(ids,values)])
 def contrast_figures(self):
  c=self.contrasts[self.contrasts.Stream.eq('CALIBRATED_PRINCIPAL')]
  for metric in ['AP','ROC_AUC','Brier','Selection_Rate']:
   g=c[c.Metric.eq(metric)].copy();need(len(g)==16,'Missing contrast rows');g=g.sort_values(['Direction','HR_Target','Configuration','Representation','Evaluation_Role_ID']);labels=[]
   for row in g.itertuples():
    a=self.labels.loc[row.Evaluation_Role_ID];b=self.labels.loc[row.Parent_Evaluation_Role_ID];alt=a.Evaluation_Role_ID+(' (procedure '+a.Procedure_ID+')' if a.Evaluation_Role_ID!=a.Procedure_ID else '');parent=b.Evaluation_Role_ID+(' (procedure '+b.Procedure_ID+')' if b.Evaluation_Role_ID!=b.Procedure_ID else '')
    labels.append(alt+' − '+parent+' | '+a.Display_Direction+' | '+a.Display_Target+' | '+a.Configuration+'\n'+a.Display_Compensation+' − Source-fitted compensation rank')
   values=g.Difference.to_numpy(float);y=np.arange(len(g));fig,ax=plt.subplots(figsize=(18,13));ax.barh(y,values,color='#3268a8',height=.6);ax.set_yticks(y,labels,fontsize=8.5);ax.invert_yaxis();ax.axvline(0,color='black',lw=1);ax.set_xlabel(metric+' difference: compensation sensitivity minus matched source-rank parent');ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
   for j,v in enumerate(values):
    if not np.isfinite(v):ax.text(.02,j,'N/A — saved undefined contrast',transform=ax.get_yaxis_transform(),va='center',fontsize=8)
   fig.suptitle('Within-target compensation comparisons | '+metric+' | calibrated principal',fontsize=15,y=.98);fig.subplots_adjust(left=.52,right=.96,top=.94,bottom=.08);fig.text(.02,.02,'Uses the saved Difference column unchanged; no metric or threshold recomputation.\nEach comparison keeps direction, target, configuration and employees matched. Point estimates only; this figure adds no inference.',fontsize=9)
   self.render(fig,'Compensation_Contrasts_'+metric,[{'Figure':'Compensation_Contrasts_'+metric,'Evaluation_Role_ID':r.Evaluation_Role_ID,'Parent_Evaluation_Role_ID':r.Parent_Evaluation_Role_ID,'Metric':metric,'Saved_Value':None if pd.isna(r.Difference) else float(r.Difference),'Source_Table':'CONTRASTS'} for r in g.itertuples()])
 def confusion_figures(self):
  d=self.results[self.results.Stream.eq('CALIBRATED_PRINCIPAL')]
  for direction in ['IBM -> HR','HR -> IBM']:
   for target in ['HR_A','HR_B']:
    g=self.ordered(d[d.Direction.eq(direction)&d.HR_Target.eq(target)]);need(len(g)==6,'Expected6 cells per direction/target');fig,axes=plt.subplots(2,3,figsize=(17,11));evidence=[]
    for ax,row in zip(axes.flat,g.itertuples()):
     numbers=[row.TN,row.FP,row.FN,row.TP];need(all(pd.notna(v) and float(v).is_integer() and v>=0 for v in numbers),'Invalid saved confusion count');counts=np.array(numbers,int).reshape(2,2);ax.imshow(counts,cmap='Blues',vmin=0)
     for (j,k),v in np.ndenumerate(counts):ax.text(k,j,str(v),ha='center',va='center',color='white' if v>counts.max()*.55 else 'black',fontsize=13)
     label=self.labels.loc[row.Evaluation_Role_ID];idtext=row.Evaluation_Role_ID+(' (procedure '+row.Procedure_ID+')' if row.Evaluation_Role_ID!=row.Procedure_ID else '');ax.set_title(idtext+' | '+label.Display_Direction+' | '+label.Display_Target+'\n'+label.Configuration+' | '+label.Display_Compensation+'\nSource threshold='+format(float(row.Selected_Source_Threshold),'.17g'),fontsize=9,pad=12);ax.set_xticks([0,1],['Predicted negative','Predicted positive']);ax.set_yticks([0,1],['Observed negative','Observed positive']);evidence.extend({'Figure':'Confusion_'+direction+'_'+target,'Evaluation_Role_ID':row.Evaluation_Role_ID,'Metric':m,'Saved_Value':float(getattr(row,m)),'Source_Table':'RESULTS'} for m in ['TN','FP','FN','TP','Selected_Source_Threshold'])
    fig.suptitle(direction.replace('->','→')+' | '+TARGETS[target]+' | observed saved confusion counts',fontsize=16);fig.tight_layout(rect=[0,.03,1,.94],h_pad=3);fig.text(.02,.01,'Calibrated principal probabilities; original source-selected thresholds, predictions and counts unchanged.',fontsize=10);self.render(fig,'Confusion_'+('IBM_to_HR' if direction=='IBM -> HR' else 'HR_to_IBM')+'_'+target,evidence)
 def finish(self):
  pd.testing.assert_frame_equal(self.results,self.result_copy);pd.testing.assert_frame_equal(self.contrasts,self.contrast_copy)
  # Check plotted metrics against the saved tables, without deriving new metrics.
  for r in self.drawn:
   table=self.results if r['Source_Table']=='RESULTS' else self.contrasts;g=table[table.Evaluation_Role_ID.eq(r['Evaluation_Role_ID'])&table.Stream.eq('CALIBRATED_PRINCIPAL')]
   value=float(g.iloc[0][r['Metric']]) if r['Source_Table']=='RESULTS' else float(g[g.Metric.eq(r['Metric'])].Difference.iloc[0]);need((pd.isna(value) and r['Saved_Value'] is None) or value==r['Saved_Value'],'Plotted saved value differs')
  for p,h in self.before.items():need(Path(p).is_file() and sha(p)==h,'Original input or figure changed: '+p)
  self.save('Plotted_Saved_Values_Audit.json',jb(self.drawn));self.save('Presentation_Verification.json',jb({'Status':'PASS','Observed':{'Roles_Labelled':len(self.labels),'PNG_Figures':len([p for p in self.outputs if p.suffix=='.png']),'PDF_Figures':len([p for p in self.outputs if p.suffix=='.pdf']),'Saved_Value_Readback':len(self.drawn),'Source_Files_And_Original_Figures_Rehashed_Unchanged':self.before,'Prediction_Files_Read':0,'Models_Fitted':0,'Thresholds_Recalculated':0,'Original_Results_DataFrames_Unchanged':True,'Probability_Stream':'CALIBRATED_PRINCIPAL'}}))
  inventory=[{'Path':str(p),'SHA256':sha(p),'Bytes':p.stat().st_size} for p in self.outputs];ip=self.save('Presentation_Artifact_Inventory.json',jb(inventory));zip_path=self.out/'Phase10_Relabelled_Presentation_v2.zip'
  with zipfile.ZipFile(zip_path,'x',zipfile.ZIP_DEFLATED) as z:
   for p in self.outputs:z.write(p,p.relative_to(self.out).as_posix())
  with zipfile.ZipFile(zip_path) as z:
   for r in inventory:need(hashlib.sha256(z.read(Path(r['Path']).relative_to(self.out).as_posix())).hexdigest()==r['SHA256'],'Presentation ZIP readback differs')
  print('PRESENTATION COMPLETE — saved values and originals unchanged.')
  for p in self.outputs:print(p)
  print('Presentation ZIP:',zip_path);print('ZIP SHA256:',sha(zip_path));return zip_path
