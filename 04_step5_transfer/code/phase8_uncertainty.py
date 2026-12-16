"""Cached adapter around the unchanged, verified Phase5 employee-bootstrap functions."""
from phase8_common import *
import gzip
from phase8_metrics import PROB,CLASS,metrics

class EvaluationUncertainty:
 def __init__(self,owner):
  self.o=owner;self.u=owner.u;self.cache={};self.draw=-1;self.panels={};self.estimands=[];self.callbacks={};self.masks={};self.callbacks_metric={}
  self.plan=self.u.draw_plan(owner.frames);need(self.plan['Seed']==542 and self.plan['Draws']==2000 and self.plan['Minimum_Valid']==1900,'Released settings conflict')
  need(self.plan['Frames']==self.u.frames_checked(owner.frames),'Canonical frames differ')
  owner.save('uncertainty/Employee_Frames.json',jb(self.plan['Frames']),private=True)
  s=io.BytesIO();np.savez_compressed(s,**{d:a.astype('int32') for d,a in self.plan['Indices'].items()});owner.save('uncertainty/Employee_Draw_Indices.npz',s.getvalue(),private=True)
  self.drawpin=ref(owner.out/'uncertainty/Employee_Draw_Indices.npz');owner.save('uncertainty/Draw_Identity.json',jb({'Indices':self.drawpin,'Frames':ref(owner.out/'uncertainty/Employee_Frames.json'),'Seed':542,'Draws':2000,'Minimum_Valid':1900,'RNG':self.plan['RNG'],'Sampling':self.plan['Sampling']}))
  self.build_panels();self.build_estimands();self.point={}
  self.draw=-1
  for eid,fn in self.callbacks.items():self.point[eid]=fn(self.plan['Frames'])
  owner.save('uncertainty/Estimand_Register.csv',csvbytes(self.estimands));owner.save('uncertainty/Point_Components.json.gz',gzip.compress(jb(self.point),mtime=0),private=True)

 def panel(self,proc,scope,evaluation,stream):return self.panels[(proc,scope,evaluation,stream)]
 def build_panels(self):
  u=self.u;adapter=self;parent=u.SavedPanel
  class CachedSavedPanel(parent):
   def metric(self,fit,drawn_ids,callback):
    key=(self.panel_key,fit,adapter.draw)
    if key not in adapter.cache:
     def evaluate_once(y,p,pred):
      t=self.rows[fit][next(iter(self.rows[fit]))][2] if self.stream=='CALIBRATED_PRINCIPAL' else None
      adapter.cache[key]=metrics(y,p,t,adapter.o.frozen_metrics.diagnostic);return 0.
     _,reason=parent.metric(self,fit,drawn_ids,evaluate_once)
     if key not in adapter.cache:adapter.cache[key]={'Undefined_Metric_Reasons':{callback.metric_name:reason},'_all_invalid':reason}
    r=adapter.cache[key];name=callback.metric_name;v=r.get(name)
    if v is None:return None,r.get('_all_invalid') or r.get('Undefined_Metric_Reasons',{}).get(name,'Undefined '+name)
    return float(v),''
  for proc in ['P01','P02','P03','P04']:
   source='IBM' if proc in ['P01','P02'] else 'HR';external='HR' if source=='IBM' else 'IBM'
   for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
    fits=[s for s in self.o.scopes if s['Procedure_ID']==proc and s['Fit_Scope']==scope];need(len(fits)==(1 if scope=='FULL_SOURCE' else 15),'Panel scope count differs')
    for evaluation in (['EXTERNAL'] if scope=='FULL_SOURCE' else ['EXTERNAL','SOURCE_OUTER_HELD_OUT']):
     domain=external if evaluation=='EXTERNAL' else source
     for stream,col in [('CALIBRATED_PRINCIPAL','Calibrated_Probability'),('RAW_PROBABILITY_COMPARATOR','Uncalibrated_Probability')]:
      records={};mapping={}
      for s in fits:
       f=self.o.frames_data[(s['Fit_Unit_ID'],evaluation)];alias=self.o.alias(s);mapping[alias]=s['Fit_Unit_ID'];records[alias]={str(i):(int(row.Observed_Target),float(getattr(row,col)),float(row.Selected_Source_Threshold)) for i,row in f.iterrows()}
      key=(proc,scope,evaluation,stream);p=CachedSavedPanel(domain,self.o.frames[domain],tuple(records),records,'external' if evaluation=='EXTERNAL' else 'source_heldout',self.o.target_versions[domain]);p.panel_key=key;p.stream=stream;p.actual_fit_ids=mapping;self.panels[key]=p
 def metric_callback(self,name):
  if name not in self.callbacks_metric:
   def callback(y,p,pred):raise AssertionError('Metric callback is handled by the verified cached SavedPanel adapter')
   callback.metric_name=name;self.callbacks_metric[name]=callback
  return self.callbacks_metric[name]
 def add(self,kind,proc,scope,evaluation,stream,metric,a,b=None,comparison=''):
  eid='E'+str(len(self.estimands)).zfill(4);m=self.metric_callback(metric)
  if kind=='MEAN':fn=lambda ids,a=a,m=m:self.u.panel_mean(a,ids,m)
  elif kind=='PAIRED':self.u.matched(a,b);fn=lambda ids,a=a,b=b,m=m:self.u.paired_difference(a,b,ids,m)
  else:fn=lambda ids,a=a,b=b,m=m:self.u.degradation(a,b,ids,m)
  self.callbacks[eid]=fn;self.estimands.append({'Estimand_ID':eid,'Kind':kind,'Procedure_ID':proc,'Fit_Scope':scope,'Evaluation_Scope':evaluation,'Stream':stream,'Metric':metric,'Comparison':comparison,'Configuration':'Strict' if proc in ['P01','P03'] else 'Expanded' if proc in ['P02','P04'] else 'Strict_Expanded_Comparison','Alternative':str(a.panel_key),'Reference':str(b.panel_key) if b else '',
   'Sampling_Frames':';'.join(sorted({a.domain}|({b.domain} if b else set()))),'Fixed_Refits':len(a.refits),'Uncertainty':'Conditional on saved fitted source models; employee resampling only'})
 def build_estimands(self):
  for proc in ['P01','P02','P03','P04']:
   for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
    for evaluation in (['EXTERNAL'] if scope=='FULL_SOURCE' else ['EXTERNAL','SOURCE_OUTER_HELD_OUT']):
     for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
      a=self.panel(proc,scope,evaluation,stream)
      for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):self.add('MEAN',proc,scope,evaluation,stream,metric,a)
     cal=self.panel(proc,scope,evaluation,'CALIBRATED_PRINCIPAL');raw=self.panel(proc,scope,evaluation,'RAW_PROBABILITY_COMPARATOR')
     for metric in PROB:self.add('PAIRED',proc,scope,evaluation,'CALIBRATED_MINUS_RAW',metric,cal,raw,'Calibrated minus raw on the same employees and fixed refits')
   for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
    a=self.panel(proc,'OUTER_SOURCE_REFIT','EXTERNAL',stream);b=self.panel(proc,'OUTER_SOURCE_REFIT','SOURCE_OUTER_HELD_OUT',stream)
    for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):self.add('DEGRADATION',proc,'OUTER_SOURCE_REFIT','MATCHED_EXTERNAL_MINUS_SOURCE',stream,metric,a,b,'Mean of15 within-refit external-minus-heldout differences; independent IBM/HR draws')
  for strict,expanded in [('P01','P02'),('P03','P04')]:
   for scope in ['FULL_SOURCE','OUTER_SOURCE_REFIT']:
    for evaluation in (['EXTERNAL'] if scope=='FULL_SOURCE' else ['EXTERNAL','SOURCE_OUTER_HELD_OUT']):
     for stream in ['CALIBRATED_PRINCIPAL','RAW_PROBABILITY_COMPARATOR']:
      a=self.panel(expanded,scope,evaluation,stream);b=self.panel(strict,scope,evaluation,stream)
      for metric in PROB+(CLASS if stream=='CALIBRATED_PRINCIPAL' else []):self.add('PAIRED',expanded,scope,evaluation,stream,metric,a,b,'Expanded minus Strict; '+strict+' -> '+expanded)
 def run(self):
  o=self.o;indexpath=o.out/'uncertainty/Checkpoint_Index.json';index=json.loads(indexpath.read_bytes()) if indexpath.is_file() else {};identity=digest({'Input_Identity':o.identity,'Draw_Indices':self.drawpin,'Estimands':self.estimands,'Metrics_Code':o.spec['Modules']['phase8_metrics']['SHA256'],'Released_Code':o.p5_binding['Uncertainty_Code']['SHA256']});summaries={r['Estimand_ID']:[] for r in self.estimands};parts=[];completed=0
  for start in range(0,2000,25):
   end=min(start+25,2000);key=str(start);path=o.out/'uncertainty'/('draws_'+str(start).zfill(4)+'_'+str(end-1).zfill(4)+'.json.gz')
   if key in index:
    entry=index[key];need(entry['Identity']==identity and entry['Start']==start and entry['End_Exclusive']==end and Path(entry['Path'])==path and filehash(path)==entry['SHA256'],'Incompatible/changed uncertainty checkpoint; preserved, no silent restart')
    data=json.loads(gzip.decompress(path.read_bytes()));need(data['Identity']==identity and len(data['Draws'])==end-start,'Incomplete uncertainty checkpoint')
    print('Reused bootstrap draws',start,'to',end-1,flush=True)
   else:
    need(not path.exists(),'Uncommitted bootstrap file exists; inspect exact file before recovery: '+str(path));records=[]
    for b in range(start,end):
     self.draw=b;self.cache={};drawn={d:tuple(self.plan['Frames'][d][j] for j in self.plan['Indices'][d][b]) for d in self.plan['Frames']};values={}
     for eid,fn in self.callbacks.items():
      r=fn(drawn);need(set(r)>=set(['Value','Reason','Components']),'Released estimator result contract differs');values[eid]=r
     records.append({'Draw':b,'Values':values})
     if b%5==0:print('Conditional employee bootstrap',b+1,'/2000; fixed saved fits; no redraw',flush=True)
    data={'Identity':identity,'Start':start,'End_Exclusive':end,'Draws':records};atomic(path,gzip.compress(jb(data),mtime=0));index[key]={'Identity':identity,'Path':str(path),'SHA256':filehash(path),'Start':start,'End_Exclusive':end};atomic(indexpath,jb(index))
   for draw in data['Draws']:
    need(set(draw['Values'])==set(self.callbacks),'Missing estimand in saved draw')
    for eid,r in draw['Values'].items():summaries[eid].append((draw['Draw'],r['Value'],r['Reason']))
   o.private.add(str(path));parts.append(ref(path));completed=end
  result=[];reasonrows=[]
  for meta in self.estimands:
   eid=meta['Estimand_ID'];records=summaries[eid];need([r[0] for r in records]==list(range(2000)),'Draw identities missing/duplicated');values=[r[1] for r in records];interval=self.u.interval(values,self.point[eid]['Value']);result.append({**meta,**interval,'Point_Undefined_Reason':self.point[eid]['Reason'],'Draw_Detail_Index':str(indexpath),'Draw_Detail_Index_SHA256':filehash(indexpath),'Draw_Indices_SHA256':self.drawpin['SHA256']})
   for reason,count in Counter(r[2] for r in records if r[1] is None).items():reasonrows.append({'Estimand_ID':eid,'Invalid_Draws_With_Reason':count,'Reason':reason})
  o.save('uncertainty/Bootstrap_Invalid_Reasons.csv',csvbytes(reasonrows));o.save('uncertainty/Bootstrap_Chunk_Manifest.json',jb({'Identity':identity,'Chunks':parts,'Completed_Draws':completed,'No_Redraw':True,'Fixed_Models':True}));self.results=pd.DataFrame(result);o.intervals=self.results
  o.save_table('Step5_Confidence_Intervals.csv',self.results);o.save_table('Bootstrap_Invalid_Reasons.csv',pd.DataFrame(reasonrows));return {'Draws':completed,'Estimands':len(result),'Interval_Reported':int(self.results.Interval_Status.eq('REPORTED').sum()),'Interval_Not_Reportable':int(self.results.Interval_Status.ne('REPORTED').sum()),'Minimum_Valid':1900,'Predictive_Fits':0,'Private_Checkpoint_Chunks':len(parts)}

def filehash(p):
 import hashlib
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
