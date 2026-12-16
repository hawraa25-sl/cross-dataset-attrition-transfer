"""Target-specific employee frames; within-target compensation pairing only."""
from phase7_common import *
from phase9_analysis import CompensationUncertainty
from phase8_metrics import PROB,CLASS
import types

class TargetUncertainty(CompensationUncertainty):
 def __init__(self,owner,cohort):
  self.main=owner;self.cohort=cohort;subroot=owner.out/'uncertainty'/cohort;subroot.mkdir(parents=True,exist_ok=True)
  def save(relative,b,folder='verification',private=False):return owner.save('uncertainty/'+cohort+'/'+relative,b,'verification',private)
  def table(name,df,folder='verification',logical=None):return save(name,df.to_csv(index=False,lineterminator='\n',na_rep='N/A').encode('utf-8-sig'))
  scopes=[]
  for s in owner.allscopes:
   if s['HR_Target']!=cohort:continue
   v=dict(s);v['Fitting_Procedure_ID']=s['Procedure_ID'];v['Procedure_ID']=s['Evaluation_Role_ID'];scopes.append(v)
  need(len(scopes)==12,'Exactly12 target-specific evaluation cells required')
  self.owner=types.SimpleNamespace(allscopes=scopes,frames_data=owner.frames_data,met=owner.met)
  self.o=types.SimpleNamespace(out=subroot,identity=digest({'Execution':owner.identity,'Target':cohort,'Prediction_Identities':[ref(owner.path((owner.receipts.get(s['Fit_Unit_ID']) if s['Evaluation_Role_ID'].startswith(('T','I')) else owner.reuse_receipts[s['Evaluation_Role_ID']])['External_Evaluation']['Path'])) for s in scopes]}),u=owner.u,p5_binding=owner.p5_binding,save=save,save_table=table,private=owner.private,frozen_metrics=owner.met,spec={'Modules':{'phase8_metrics':owner.delivery_spec['Modules']['phase8_metrics']}})
  self.u=owner.u;self.cache={};self.draw=-1;self.panels={};self.estimands=[];self.callbacks={};self.masks={};self.callbacks_metric={}
  frames={'HR':tuple(sorted(owner.label_series(cohort).index)),'IBM':tuple(sorted(owner.label_series('IBM').index))};self.plan=self.u.draw_plan(frames);need(self.plan['Seed']==542 and self.plan['Draws']==2000 and self.plan['Minimum_Valid']==1900,'Frozen bootstrap settings conflict')
  p8frames=json.loads(owner.extra('P8_FRAMES'));z=np.load(io.BytesIO(owner.extra('P8_DRAWS')),allow_pickle=False);need(tuple(p8frames['IBM'])==self.plan['Frames']['IBM'] and np.array_equal(z['IBM'],self.plan['Indices']['IBM']),'Compatible IBM draw identity mismatch');self.plan['Indices']['IBM']=z['IBM'].astype(int);z.close()
  # The HR frame is this exact A/B target, never a subset of Primary's draws.
  self.o.frames=self.plan['Frames'];save('Employee_Frames.json',jb(self.plan['Frames']),private=True);stream=io.BytesIO();np.savez_compressed(stream,**{d:v.astype('int32') for d,v in self.plan['Indices'].items()});p=save('Employee_Draw_Indices.npz',stream.getvalue(),private=True);self.drawpin=ref(p)
  save('Draw_Identity.json',jb({'Indices':self.drawpin,'Frames':ref(subroot/'Employee_Frames.json'),'HR_Target':cohort,'Seed':542,'Draws':2000,'Minimum_Valid':1900,'RNG':self.plan['RNG'],'Sampling':self.plan['Sampling'],'IBM_Identity_Reused':owner.delivery_spec['Extra_Controls']['P8_DRAWS'],'HR_Draws':'New exact eligible A/B frame, unchanged registered RNG protocol; not subsetted Primary draws','Cross_Target_Inferential_Pairing':False}))
  self.build_panels();self.build_estimands();self.point={eid:fn(self.plan['Frames']) for eid,fn in self.callbacks.items()};need(len(self.estimands)==400,'Required target-specific absolute/paired estimands incomplete');save('uncertainty/Estimand_Register.csv',csvbytes(self.estimands));save('uncertainty/Point_Components.json.gz',gzip.compress(jb(self.point),mtime=0),private=True)
 def build_estimands(self):
  for s in self.owner.allscopes:
   eid=s['Evaluation_Role_ID']
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    a=self.panel(eid,'FULL_SOURCE','EXTERNAL',stream)
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):
     self.add('MEAN',eid,'FULL_SOURCE','EXTERNAL',stream,metric,a);self.estimands[-1].update(HR_Target=self.cohort,Evaluation_Role_ID=eid,Fitting_Procedure_ID=s['Fitting_Procedure_ID'],Configuration=s['Configuration'],Representation=s['Representation'])
     parent=s['Comparison_Parent_Evaluation_Role_ID']
     if parent:
      self.add('PAIRED',eid,'FULL_SOURCE','EXTERNAL',stream,metric,a,self.panel(parent,'FULL_SOURCE','EXTERNAL',stream),'Within-target compensation minus '+parent);self.estimands[-1].update(HR_Target=self.cohort,Evaluation_Role_ID=eid,Parent_Evaluation_Role_ID=parent,Fitting_Procedure_ID=s['Fitting_Procedure_ID'],Configuration=s['Configuration'],Representation=s['Representation'])

def bootstrap(owner):
 frames=[];observed=[]
 for cohort in ['HR_A','HR_B']:
  runner=TargetUncertainty(owner,cohort);r=runner.run();frames.append(runner.results);observed.append({'HR_Target':cohort,**r})
 owner.intervals=pd.concat(frames,ignore_index=True);need(len(owner.intervals)==800,'Complete24cells and16paired contrasts uncertainty missing');owner.save_table('Step5_Confidence_Intervals.csv',owner.intervals,'result');return {'Targets':observed,'Estimands':800,'Cross_Target_Paired_Intervals':0,'Refitting_Uncertainty_Included':False}
