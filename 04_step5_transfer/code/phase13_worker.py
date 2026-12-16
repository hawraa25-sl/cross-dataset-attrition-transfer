"""Fresh-process runner: rebuild ONE registered complete procedure; never load original fitted state."""
import sys,os,json,uuid,traceback,gzip,base64,importlib.util
from pathlib import Path
from phase13_core import Phase13,need,hb,sha,jb,ref,immutable,environment,digest,rows

def main(config_path):
 cfg=json.loads(Path(config_path).read_bytes());root=Path(cfg['Root']);spec=cfg['Spec'];repeat=cfg['Repeat_ID'];proc=repeat.removeprefix('RPT_');code=Path(cfg['Code'])
 seal=json.loads((root/'Pre_Fit_Code_And_Config_Seal.json').read_bytes());need(sha(config_path)==seal['Configuration']['SHA256'],'Repeat config changed after seal')
 for p in seal['Code'].values():need(sha(p['Path'])==p['SHA256'],'Executing repeat code changed after seal')
 process={'PID':os.getpid(),'Parent_PID':os.getppid(),'Process_Token':uuid.uuid4().hex,'Executable':sys.executable,'Python':sys.version,'Original_Fitted_State_Loaded':False,'Earlier_Results_Already_Inspected':True}
 need(process['PID']!=cfg['Parent_PID'] and process['Parent_PID']==cfg['Parent_PID'],'Fresh-process requirement failed');immutable(root/'Process_Identity.json',jb(process))
 # Read-only authority helper, without constructing prior engine owners or loading their checkpoints.
 verifier=object.__new__(Phase13);verifier.spec=spec;verifier.sources={};verifier.relocation=cfg['Relocation']
 read=verifier.read
 env,drift=environment(json.loads(read(spec['Pins']['D0_ENVIRONMENT'])));immutable(root/'Actual_Independent_Environment.json',jb({'Actual':env,'Drift':drift}));need(not drift,'Fresh worker environment differs from pinned D0 environment')
 for n,pin in spec['Original_Code'].items():need(sha(code/n)==pin['SHA256'],'Original engine implementation identity differs '+n)
 from phase7_engine import MainTransfer
 from phase7_scope import SourceScope
 from phase7_common import np,pd
 class Owner(MainTransfer):
  def __init__(self):
   self.spec=spec['P7_Specification'];self.originals={};self.sources={};self.public=[];self.id=cfg['Phase13_Run']+'_'+repeat;self.retry=set();self._features={};self._source={};self.relocation=cfg['Relocation'];self.fixture=False;self.events=[];self.session_base_fits=0
   self.paths={k:root/v for k,v in {'source':'source','verification':'verification','strict':'results','expanded':'expanded_unused','compensation':'compensation','calibration':'calibration','governance':'governance'}.items()}
   for p in self.paths.values():p.mkdir(exist_ok=False)
   self.out=self.paths['verification']
  def bound(self,p,h,role):
   b=read({'Path':p,'SHA256':h},role);physical=verifier.physical(p);self.originals[str(physical)]=h;self.sources[role]={'Path':str(physical),'Recorded_Path':p,'Observed_SHA256':h};return b
  def progress(self,s,stage):print(repeat,stage,flush=True)
  def external_labels(self,s,lockpath):
   self.events.append({'Event':'EXTERNAL_LABEL_JOIN','Lock':ref(lockpath),'After_Procedure_And_Master_Locks':True});return super().external_labels(s,lockpath)
 o=Owner();o.inputs={r['Input_Role']:r for r in rows(read(spec['Pins']['INPUT_MANIFEST']))};o.target={r['Cohort']:r for r in rows(read(spec['Pins']['TARGET_REGISTER']))};reg={r['Fit_ID']:r for r in rows(read(spec['Pins']['EXPERIMENT_REGISTER']))};role=reg[repeat];parent=reg[proc]
 need(role['Scope']=='TECHNICAL_REPEAT' and parent['Scope']=='FULL_SOURCE','Wrong repeat/parent role')
 for k in ['Procedure_ID','Cohort','Feature_Configuration','Columns','Representation','C_Rule','s','Alternative_Offset','Membership_Group']:need(role[k]==parent[k],'Repeat/parent registered difference '+k)
 need(role['Feature_Configuration']=='Strict' and role['Representation']=='source_rank' and role['C_Rule']=='SOURCE_ONLY_SEARCH' and int(role['s'])==100 and int(role['Alternative_Offset'])==0,'Frozen repeat method differs')
 p4=json.loads(read(spec['Pins']['P4_BINDING']));p5=json.loads(read(spec['Pins']['P5_BINDING']));need(p4['Status']=='RELEASED_PHASE4_REPAIR' and p5['Status']=='VERIFIED_PHASE5_IMPLEMENTATION','Implementation release conflict');need(p5['P4_Released_Binding']==spec['Pins']['P4_BINDING'],'P5/P4 binding conflict');o.memberpin=p5['Memberships'];records=[json.loads(line) for line in gzip.decompress(read(o.memberpin)).decode().splitlines()];o.members={}
 for r in records:o.members.setdefault(r['Membership_Group'],[]).append(r)
 group=o.members[role['Membership_Group']];need(len(group)==23,'Expected23 membership records');inner=next(r for r in group if r['Layer']=='INNER');train=inner['Parent_IDs'];held=inner['Source_Held_Out_IDs'];need(not held and len(set(train))==len(train),'Full-source repeat membership differs')
 expected={'INNER':51100,'THRESHOLD':54100,'FINAL_CALIBRATION':57100,**{'THRESHOLD_CALIBRATION_'+str(k):57000+k for k in range(4)},'LR_INITIALIZATION':53100}
 seeds=rows(read(spec['Pins']['SEED_REGISTER']));declared={r['Component']:int(r['Seed']) for r in seeds if r['Fit_ID']==repeat};need(declared==expected,'Registered repeat seed schedule differs')
 for r in group:
  need(r['Seed']==expected[r['Layer']] and r['Cohort']==role['Cohort'] and not r['Source_Held_Out_IDs'],'Registered membership seed/cohort differs');a,b,c=map(set,[r['Train_IDs'],r['Validation_IDs'],r['Parent_IDs']]);need(not a&b and a|b==c and c<=set(train),'Membership nesting/disjointness/coverage differs')
 o.layer_names=set(r['Layer'] for r in group);configuration=json.loads(read(spec['Pins']['D0_MODEL_CONFIG']));o.lrsettings=configuration['LR'];o.grids=configuration['C_Grids'];need(o.lrsettings=={'penalty':'l2','solver':'lbfgs','max_iter':5000,'class_weight':None,'tol':1e-4,'fit_intercept':True},'LR settings differ');need(configuration['Calibration']=={'method':'sigmoid','ensemble':False,'folds':3} and configuration['Threshold']=={'comparison':'>=','criterion':'MCC','folds':4,'ties':'higher cutoff'},'Calibration/threshold contract differs')
 o.canonical=[r['Canonical input'] for r in rows(read(spec['Pins']['FEATURE_REGISTER']))];need(json.loads(role['Columns'])==o.canonical[:4],'Strict feature order differs');o.data_paths={}
 for key in ['IBM_STRICT','IBM_EXPANDED','HR_STRICT','HR_EXPANDED']:
  r=o.inputs[key];o.bound(r['Path'],r['Recorded_SHA256'],key);o.data_paths[key]=verifier.physical(r['Path'])
 marital=o.inputs['Marital_Status_Mapping_Table_v1.csv'];o.marital=rows(read({'Path':marital['Path'],'SHA256':marital['Recorded_SHA256']}))
 for key in ['FEATURE_DICTIONARY','Scale_Harmonization_Table_v1.csv','CORRECTION_REGISTRATION']:
  r=o.inputs[key];read({'Path':r['Path'],'SHA256':r['Recorded_SHA256']},key)
 implpath=root/'verification'/'Released_Phase4_Features.py';immutable(implpath,read(p4['Implementation']));impl=o.module(implpath,p4['Import_Module_Key'],'step5_p7_verified_features');rankpath=root/'verification'/'Registered_Source_Rank.py';immutable(rankpath,read(p4['Source_Rank_Code']));impl.configure_verified_source_rank(rankpath,p4['Source_Rank_Code']['SHA256']);o.rt=o.module(code/'phase7_runtime.py','phase13_repeat_runtime_'+process['Process_Token']);o.met=o.module(code/'phase7_metrics.py','phase13_repeat_metrics_'+process['Process_Token'])
 domain='IBM' if role['Cohort']=='IBM' else 'HR';scope={'Fit_Unit_ID':repeat,'Procedure_ID':proc,'Fit_Scope':'FULL_SOURCE','Source_Cohort':role['Cohort'],'External_Cohort':'HR_Primary' if domain=='IBM' else 'IBM','Source_Domain':domain,'External_Domain':'HR' if domain=='IBM' else 'IBM','Direction':'IBM -> HR' if domain=='IBM' else 'HR -> IBM','Configuration':'Strict','Membership_Group':role['Membership_Group'],'Membership_Path':o.memberpin['Path'],'Membership_SHA256':o.memberpin['SHA256'],'Train_IDs':train,'Heldout_IDs':[],'Train_N':len(train),'Heldout_N':0,'Source_Repetition':'NOT_APPLICABLE','Source_Outer_Fold':'NOT_APPLICABLE','LR_Seed':53100,'Outer_Seed':'NOT_APPLICABLE','s':100}
 o.identity=digest({'Repeat':repeat,'Configuration':ref(config_path),'Code':seal['Code'],'Environment':env,'Membership':o.memberpin,'Scope':o.public_scope(scope)})
 # Everything above is saved/verified before SourceScope can call fit.
 immutable(root/'Pre_Fit_Resolved_Configuration.json',jb({'Scope':o.public_scope(scope),'Source_Training_IDs_SHA256':digest(train),'Memberships':o.memberpin,'Seeds':declared,'Grid':o.grids[domain],'LR':o.lrsettings,'Inputs':verifier.sources,'Identity':o.identity,'Original_Fit_Checkpoints_Imported':False}))
 result=SourceScope(o,scope).run();result['Origin']='NEW_PHASE13_INDEPENDENT_REPEAT';result['Origin_Run_ID']=o.id;need(result['Reused_Components_This_Invocation']==0,'Independent repeat unexpectedly reused fitted components');need(all(result['Technical_Checks'].values()),'Repeat technical checks failed');need(len(o.events)==1,'Unexpected external outcome-access sequence');immutable(root/'External_Outcome_Access_Events.json',jb(o.events));receipt=immutable(root/'Independent_Procedure_Receipt.json',jb({**result,'Status':'VERIFIED_COMPLETE','Independent_Repeat':repeat,'Process':process,'After_Previous_Result_Inspection':True}))
 outputs={str(p):sha(p) for p in root.rglob('*') if p.is_file() and p.name not in ['Worker_Console.log','Repeat_Completed.json']};immutable(root/'Repeat_Completed.json',jb({'Independent_Repeat':repeat,'Process':process,'Receipt':receipt,'Output_Hashes':outputs,'Original_Inputs':verifier.sources,'Fresh_Full_Pipeline':True,'Original_Fitted_Checkpoints_Loaded':False,'Reused_Component_Count':0}));print(repeat,'COMPLETE_FIT_PENDING_ORIGINAL_COMPARISON',flush=True)

if __name__=='__main__':
 try:main(sys.argv[1])
 except Exception as exc:
  cfg=json.loads(Path(sys.argv[1]).read_bytes());immutable(Path(cfg['Root'])/'Repeat_Failure.json',jb({'Status':'FAIL','Reason':str(exc),'Traceback':traceback.format_exc(),'No_Automatic_Retry':True}));traceback.print_exc();sys.exit(1)
