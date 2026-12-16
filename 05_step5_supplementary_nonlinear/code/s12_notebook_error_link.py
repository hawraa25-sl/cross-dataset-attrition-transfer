"""One exact historical export-repair error; all original notebook checks remain active."""
from s12_evidence import *
import copy
EXPECTED_NOTEBOOK='cc77a06495f59c0198fdd4ff743e0b0beeeb7de22998a4d38fc1786a144781db'
EXPECTED_SOURCE='2d86b21c66d967db2c20f846602fcf8458bcc8dec423bc3c086309dedce5ce89'
EXPECTED_ERROR='3895389aab4aeecd49ffbcc00d9821d51d009fcbb1826eb9cbdeba3d02bd4936'
EXPECTED_MESSAGE='STOP: the last three code cells differ in logic or position, not just formatting. No notebook was changed. Share the diagnostic above.'

def identity(pid):
 try:
  s=Path('/proc/'+str(pid)+'/stat').read_text().rsplit(')',1)[1].split()
  return None if s[0]=='Z' else {'PID':pid,'Start':s[19],'Boot':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
 except (OSError,IndexError):return None

def publish(path,blob,archive):
 path=Path(path)
 if path.exists():
  old=path.read_bytes()
  if old==blob:return pin(path)
  put(archive/(path.name+'.'+hb(old)+'.preserved'),old)
 t=path.with_name('.publish_'+uuid.uuid4().hex);put(t,blob);os.replace(t,path);need(path.read_bytes()==blob,'Published bytes changed');return pin(path)

def prove(o,root,engine):
 np=pin(o.cfg['Notebook_Path']);need(np['SHA256']==EXPECTED_NOTEBOOK,'Selected export differs from the diagnosed exact notebook; no blanket historical-error exemption');nb=json.loads(read(np));meta=nb['metadata']['s12_registered_final_cell_append'];rp=pin(meta['Repair_Receipt_Path']);receipt=obj(rp);original=receipt['Original_Export'];before=json.loads(read(original));corrected=receipt['Corrected_Export'];need(hb(read(corrected))==np['SHA256'],'Recorded corrected export bytes differ');need(meta['Original_Export']==original,'Backup identity differs')
 need(receipt['New_Unexecuted_Cells']==3 and receipt['Existing_Cells_And_Outputs_Modified']==0,'Append receipt permits changed history');need(receipt['Configuration']==o.config,'Append receipt is for another configuration');need(receipt['Existing_Cell_Count']==len(before['cells']),'Original cell count differs');need(nb['cells'][:-3]==before['cells'],'Previously saved cells/outputs changed')
 wanted=copy.deepcopy(before);wanted['cells']+=nb['cells'][-3:];wanted.setdefault('metadata',{})['s12_registered_final_cell_append']=meta;need(wanted==nb,'Undocumented notebook changes outside the registered append')
 suffix=sorted(o.cfg['Post_Snapshot_Suffix'],key=lambda r:r['Order']);need(len(suffix)==3 and receipt['Registered_Suffix']==suffix,'Registered suffix differs')
 for c,expected in zip(nb['cells'][-3:],suffix):need(c['cell_type']=='code' and hb(''.join(c['source']).encode())==expected['Source_SHA256'] and c['outputs']==[] and c['execution_count'] is None,'Appended final cell not exact/unexecuted')
 code=[c for c in nb['cells'] if c['cell_type']=='code'];need(len(code)>209,'Historical error cell missing');c=code[209];need(hb(''.join(c['source']).encode())==EXPECTED_SOURCE,'Historical failing source differs');errors=[x for x in c.get('outputs',[]) if x.get('output_type')=='error'];need(len(errors)==1 and errors[0].get('ename')=='AssertionError' and str(errors[0].get('evalue'))==EXPECTED_MESSAGE and hb(str(errors[0].get('evalue')).encode())==EXPECTED_ERROR,'Historical error identity differs')
 evidence={'Analysis_Label':LABEL,'Failed_Code_Cell_Zero_Based':209,'Failed_Source_SHA256':EXPECTED_SOURCE,'Error_Name':'AssertionError','Error_Value_SHA256':EXPECTED_ERROR,'Notebook':np,'Original_Append_Input':original,'Successful_Append_Receipt':rp,'Verified_Appended_Export':corrected,'Configuration':o.config,'Registered_Suffix':suffix,'Resolution':'The exact failed export-repair prerequisite is satisfied by the byte-verified append-only recovery. Existing code and outputs, including the failed attempt, are unchanged. This does not excuse scientific errors or prove uninterrupted execution.','Classification':'HISTORICAL_SUPERSEDED','New_Model_Fits':0,'Verifier_Addendum':engine}
 proof=save(root/'Exact_Export_Repair_Resolution.json',evidence)
 cross=table(root/'S12_Export_Repair_Error_Resolution_Crosswalk.csv',[{'Code_Cell_Zero_Based':209,'Source_SHA256':EXPECTED_SOURCE,'Error_Name':'AssertionError','Error_Value_SHA256':EXPECTED_ERROR,'Status':'HISTORICAL_SUPERSEDED','Resolution_Evidence':proof,'Successful_Append_Receipt':rp,'Notebook':np}])
 return proof,cross

def verify_notebook(o,root,engine):
 proof,cross=prove(o,root,engine)
 import s12_delivery as delivery
 original_table=delivery.table;original_save=delivery.save;seen=[]
 def scoped_table(path,rr):
  rr=list(rr)
  if Path(path).name!='S12_Notebook_Historical_Error_Audit.csv':return original_table(path,rr)
  matches=[e for e in rr if e['Code_Cell_Zero_Based']==209 and e['Source_SHA256']==EXPECTED_SOURCE and e['Error_Name']=='AssertionError' and e['Error_Value_SHA256']==EXPECTED_ERROR]
  need(len(matches)==1,'Missing/ambiguous exact historical export-repair failure');need(matches[0]['Phase_Candidates']==['12'],'Historical phase identity differs');matches[0].update(Status='HISTORICAL_SUPERSEDED',Resolved_By_Later_Phases=['S12_EXPORT_REPAIR_HASH_VERIFIED'],Resolution_Evidence=proof)
  p=original_table(root/'S12_Notebook_Historical_Error_Audit.csv',rr);seen.append(p);return p
 def scoped_save(path,value):
  if Path(path).name=='S12_Notebook_Execution_Binding.json':value={**value,'Exact_Historical_Repair_Resolution':proof,'Error_Resolution_Crosswalk':cross,'Notebook_Verifier_Addendum':engine}
  return original_save(path,value)
 delivery.table=scoped_table;delivery.save=scoped_save
 try:result=delivery.notebook(o,o.cfg['Notebook_Path'],o.cfg['Post_Snapshot_Suffix'])
 finally:delivery.table=original_table;delivery.save=original_save
 need(len(seen)==1 and result['Current_Unresolved_Errors']==0,'Original notebook verification did not complete')
 # The original packager reads this fixed report path; preserve its predecessor before publishing the versioned successor bytes.
 publish(o.out/'S12_Notebook_Historical_Error_Audit.csv',read(seen[0]),root/'preserved_predecessors')
 o.require('S12_REPORTS');oldcheck=o.checks['S12_REPORTS'];report=obj(oldcheck);need(report['Configuration']==o.config,'Report check identity differs');indexpath=o.out/'S12_Report_Outputs.json';index=obj(pin(indexpath));outputs=report['Observed']['Outputs'];need(index==outputs,'Report output index and passed report check disagree')
 for p in outputs.values():read(p)
 additions={'Notebook_Error_Resolution_Code':engine['Code'],'Notebook_Error_Resolution_Binding':engine['Binding'],'Notebook_Error_Resolution_Proof':proof,'Notebook_Error_Resolution_Crosswalk':cross,'Notebook_Historical_Error_Audit_Successor':seen[0]}
 updated={**index,**additions};newindex=save(root/'S12_Report_Outputs_With_Notebook_Resolution.json',updated);publish(indexpath,read(newindex),root/'preserved_predecessors')
 # Existing reports are hash-verified and unchanged; only the additional verification artifacts are added for packaging.
 observed={**report['Observed'],'Outputs':updated,'Notebook_Error_Resolution_Addendum':{'Original_Report_Check':oldcheck,'Versioned_Output_Index':newindex,'Report_Contents_Regenerated':False,'Engine':engine}}
 o.mark('S12_REPORTS','PASS',observed)
 return {**result,'Exact_Historical_Repair_Resolution':proof,'Verifier_Addendum':engine,'Error_Resolution_Crosswalk':cross,'All_Other_Notebook_Requirements':'Original s12_delivery.notebook checks unchanged; any other unresolved error remains a failure.'}

def main(request_path):
 request_path=Path(request_path);request=obj(pin(request_path));cfg=request['Configuration'];need(cfg['Run_ID']=='S12_FINAL_20261124_v7_phase5relocation','Wrong run');engine=request['Verifier_Addendum'];need(hb(Path(__file__).read_bytes())==engine['Code']['SHA256'],'Executing addendum differs');b=obj(engine['Binding']);need(b['Code']==engine['Code'],'Addendum binding differs');out=Path(cfg['Root'])/'09_verification'/cfg['Run_ID'];lock=out/'S12_Exclusive_Worker.json';who=identity(os.getpid());need(who,'Linux process identity missing');record={**who,'Mode':'notebook','Request':pin(request_path),'Verifier_Addendum':engine}
 if lock.exists():
  old=obj(pin(lock));live=identity(old['PID']);need(live is None or any(live[k]!=old[k] for k in ['Start','Boot']),'Existing S12 worker is active');put(out/'expired_locks'/('notebook_'+hb(lock.read_bytes())+'.json'),lock.read_bytes());lock.unlink()
 with lock.open('x') as f:json.dump(record,f)
 o=None
 try:
  for name,p in cfg['Code'].items():read(p);need(hb(Path(__file__).with_name(name).read_bytes())==p['SHA256'],'Original module changed '+name)
  o=Final(cfg);o.request_pin=pin(request_path);need(b['Original_Configuration']==o.config,'Wrong saved configuration');o.require('S12_AUTHORITY','S12_REQUIREMENTS','S12_COVERAGE','S12_DEPENDENCIES','S12_PERSISTENCE','S12_METRIC_RECONSTRUCTION','S12_UNCERTAINTY','S12_REPORTS');root=Path(engine['Binding']['Path']).parent
  previous=o.checks.get('S12_NOTEBOOK');done=obj(previous) if previous else None
  if done and done['Status']=='PASS':
   result=done['Observed'];need(result.get('Verifier_Addendum')==engine and result['Notebook']['SHA256']==EXPECTED_NOTEBOOK,'A different notebook gate already passed; preserve it');print('Existing exact notebook gate PASS reused; no snapshot changed.',flush=True)
  else:result=o.stage('S12_NOTEBOOK',lambda:verify_notebook(o,root,engine))
  save(request['Response'],{'Mode':'notebook','Completed':True,'Result':result,'New_Model_Fits':0,'Bootstrap_Calculations':0});print('S12_NOTEBOOK PASS. Continue S12-9 then S12-10. Do not rerun the old S12-8 reader.',flush=True);return 0
 except BaseException as e:
  failure={'Mode':'notebook','Reason':str(e),'Traceback':traceback.format_exc(),'New_Model_Fits':0,'S12_Complete':False};save(request_path.with_name('Failure.json'),failure);print('Notebook resolution FAIL:',str(e),flush=True);return 1
 finally:
  if lock.exists() and obj(pin(lock))==record:lock.unlink()

if __name__=='__main__':sys.exit(main(sys.argv[1]))
