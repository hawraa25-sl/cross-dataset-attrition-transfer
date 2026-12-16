"""Restart-safe manuscript publication/checking. No P13 object, scientific imports or fitting."""
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone
from copy import deepcopy
import json,csv,io,hashlib,zipfile,uuid,math,platform,sys,xml.etree.ElementTree as E

def need(value,message):
 if not value:raise ValueError(message)
def hb(blob):return hashlib.sha256(blob).hexdigest()
def jb(obj):return (json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False,default=str)+'\n').encode('utf-8')
def records(blob):return list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))
def cb(rs):
 fields=list(dict.fromkeys(k for r in rs for k in r));s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rs);return s.getvalue().encode('utf-8-sig')
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';NS={'w':W}
def para_text(p):return ''.join(t.text or '' for t in p.findall('.//w:t',NS))

class PaperChecker:
 def __init__(self,config):
  self.cfg=config;self.project=PurePosixPath(config['Project']);self.source_run=PurePosixPath(config['Source_Run']);self.old_final=PurePosixPath(config['Source_Finalization']);self.input=PurePosixPath(config['Input_Folder']);self.observed={};self.new_files={}
  tag='IEEE_REPORTING_RECOVERY_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:6];self.out=self.project/'14_step5_verification'/tag;self.paper=self.project/'15_paper_update'/tag;self.gov=self.project/'02_transfer_governance'/tag;self.tag=tag
 def physical(self,path):return Path(str(path))
 def read(self,path,expected=None):
  path=str(path);p=self.physical(path);need(p.is_file(),'Missing exact file: '+path);blob=p.read_bytes();actual=hb(blob)
  if expected is not None:need(actual==expected,'SHA256 mismatch: '+path+' expected='+expected+' observed='+actual)
  self.observed[path]=actual;return blob
 def pinread(self,pin):return self.read(pin.get('Path',pin.get('Exact_Path')),pin.get('SHA256',pin.get('Recorded_SHA256')))
 def save(self,path,blob):
  path=str(path);p=self.physical(path);p.parent.mkdir(parents=True,exist_ok=True)
  with p.open('xb') as handle:handle.write(blob)
  need(hb(p.read_bytes())==hb(blob),'New file readback mismatch '+path);pin={'Path':path,'SHA256':hb(blob)};self.new_files[path]=pin['SHA256'];return pin
 def recover_saved_checks(self):
  started=json.loads(self.read(self.source_run/'Run_Started.json'));self.spec=json.loads(self.read(self.source_run/'Phase13_Specification.json'));names=['phase13_core.py','phase13_final.py','phase13_worker.py','phase7_common.py','phase7_engine.py','phase7_scope.py','phase7_runtime.py','phase7_metrics.py'];code={n:hb(self.read(self.source_run/'code'/n)) for n in names}
  need(started['Identity']==hb(jb({'Specification':self.spec,'Code':code})),'Saved Phase13 code/specification identity differs from Run_Started.json; no older run selected')
  need(self.spec['Pins']['FROZEN_PLAN']['SHA256']=='ad5985009d3fe90d5056a0709e795a763fee1d741114e1f498b16fc4b04889e7','Not the selected frozen v5');self.pinread(self.spec['Pins']['FROZEN_PLAN'])
  raw=self.read(self.old_final/'Step5_Verification_Report.csv');self.old_report_pin={'Path':str(self.old_final/'Step5_Verification_Report.csv'),'SHA256':hb(raw)};self.old_rows=records(raw);byid={r['Check_ID']:r for r in self.old_rows};need(len(byid)==len(self.old_rows),'Duplicate saved check IDs')
  required=['P13_AUTHORITY','P13_ENVIRONMENT','P13_RPT_P01','P13_RPT_P03','P13_EXPERIMENT_COVERAGE','P13_METRIC_READBACK','P13_UNCERTAINTY_FAIRNESS','P13_LINEAGE_PRESERVATION','P13_REPORTS_REGISTERS'];self.saved={}
  for key in required:
   need(key in byid,'Missing saved prerequisite '+key);row=byid[key];need(row['Status']=='PASS','Saved prerequisite is not PASS: '+key+'; '+row.get('Comments',''));path=PurePosixPath(row['Evidence_File']);need('..' not in path.parts and path.is_relative_to(self.source_run),'Saved check is outside the exact Phase13 run: '+key);pin={'Path':str(path),'SHA256':row['Evidence_SHA256']};obj=json.loads(self.pinread(pin));need(obj['Check_ID']==key and obj['Status']=='PASS' and obj['Observed']==json.loads(row['Observed']),'Saved CSV/check JSON mismatch '+key);self.saved[key]={'Status':'PASS','Observed':obj['Observed'],'Evidence':pin,'Original_Checked_At_UTC':obj.get('At_UTC'),'Recovery_Mode':'REUSED_VERIFIED_SAVED_CHECK; not re-executed in the new runtime'}
  # Verify the completed Cell10 output identities, without rerunning its report generation.
  report=self.saved['P13_REPORTS_REGISTERS']['Observed'];self.pinread(report['Artifact_Crosswalk']);self.pinread(report['Completion_Report'])
  tokens=[]
  for repeat,nfits in [('RPT_P01',41),('RPT_P03',37)]:
   result=self.saved['P13_'+repeat]['Observed'];need(result['Status']=='PASS' and result['Original_States_Reused'] is False,'Repeat comparison metadata conflict '+repeat);process=result['Fresh_Process'];need(process['PID']!=process['Parent_PID'] and process.get('Process_Token'),'Missing independent-process evidence '+repeat);tokens.append(process['Process_Token']);value=float(result['Maximum_Absolute_Difference']);need(math.isfinite(value) and value>=0,'Invalid recorded repeat difference '+repeat)
   comparisons=records(self.pinread(result['Comparison']));need(len(comparisons)==int(result['Observed_Comparisons']) and all(r['Status']=='PASS' for r in comparisons),'Saved repeat comparison coverage differs '+repeat)
   threshold=[r for r in comparisons if r['Quantity']=='Source_Threshold'];need(len(threshold)==1 and threshold[0]['Rule']=='EXACT' and float(threshold[0]['Maximum_Absolute_Difference'])==0,'Saved exact-threshold check differs '+repeat)
   receipt=json.loads(self.pinread(result['Independent']));need(receipt['Status']=='VERIFIED_COMPLETE' and receipt['Independent_Repeat']==repeat and receipt['Reused_Components_This_Invocation']==0 and receipt['New_Base_Fits_This_Invocation']==nfits and all(receipt['Technical_Checks'].values()),'Independent repeat receipt incomplete '+repeat)
  need(len(set(tokens))==2,'Repeats lack distinct process tokens')
  publication=json.loads(self.pinread(self.spec['Publication_Receipt']));need(publication['Publication_Status']=='PASS','P12 publication not PASS');self.publication_rows=records(self.pinread(publication['Publication_Inventory']));self.pub={r['Published_Path']:r['Expected_SHA256'] for r in self.publication_rows if r['Status']=='PASS'}
  print('Cell10 recovered: PASS from its exact saved CSV and check JSON. No Cell9/Cell10 rerun.',flush=True)
  print('Both independent-repeat outcomes recovered from saved comparison/receipt records. No fitting.',flush=True)
 def check_claims(self,docblob,prov):
  need(prov['Frozen_Plan']==self.spec['Pins']['FROZEN_PLAN'],'Manuscript/frozen v5 binding differs');archive=zipfile.ZipFile(io.BytesIO(docblob));need(archive.testzip() is None,'Uploaded Word file corrupt');root=E.fromstring(archive.read('word/document.xml'));text='\n'.join(para_text(p) for p in root.findall('.//w:p',NS));allowed={(p['Path'],p['SHA256']) for group in self.spec['Prior']['Published_Aggregates'].values() for p in group};tables={};audit=[];principal=set()
  for pin in prov['Result_Sources']:need((pin['Path'],pin['SHA256']) in allowed,'Unregistered result-table version: '+pin['Path']);tables[(pin['Path'],pin['SHA256'])]=records(self.pinread(pin))
  for pin in prov.get('Supporting_Evidence',[]):need(self.pub.get(pin['Path'])==pin['SHA256'],'Supporting source is not bound by the reviewed P12 publication');tables[(pin['Path'],pin['SHA256'])]=records(self.pinread(pin))
  for claim in prov['Claims']+prov.get('Supporting_Claims',[]):
   key=(claim['Source']['Path'],claim['Source']['SHA256']);need(key in tables,'Unlisted numerical claim source');matches=[r for r in tables[key] if all(r.get(k)==str(v) for k,v in claim['Row_Key'].items())];need(len(matches)==1,'Missing/ambiguous numerical claim row');row=matches[0];rendered=format(float(row[claim['Column']]),claim['Format']);need(rendered==claim['Rendered_Value'] and claim['Text'] in text,'Numerical manuscript claim differs: '+str(claim.get('Document_Location',claim['Column'])));audit.append({'Column':claim['Column'],'Rendered_Value':rendered,'Source_Path':key[0],'Source_SHA256':key[1],'Row_Key_JSON':json.dumps(claim['Row_Key'],sort_keys=True),'Status':'PASS'})
   if row.get('Procedure_ID') in ['P01','P02','P03','P04']:principal.add(row['Procedure_ID'])
  need(principal=={'P01','P02','P03','P04'},'Principal result coverage incomplete');ci=records(self.pinread(prov['Unavailable_Interval_Source']));need(sum(r['Interval_Status']=='N/A_INSUFFICIENT_VALID_DRAWS' for r in ci)==74,'The74 unavailable interval flags differ');decision=json.loads(self.pinread(prov['Reporting_Decision']));need(decision['Attributed_To']=='Hawraa Slaiman' and decision['Decision_Date']=='2026-11-12' and decision['Selected_Reporting']=='COUNTS_ONLY' and decision['Supervisor_Approval'] is None,'Reporting-scope decision differs');return audit
 def link_repeat_results(self,blob):
  source=zipfile.ZipFile(io.BytesIO(blob));xml=source.read('word/document.xml');bindings={}
  for _,(prefix,uri) in E.iterparse(io.BytesIO(xml),events=['start-ns']):
   bindings[prefix]=uri
   if prefix and prefix!='xml' and not prefix.startswith('ns'):E.register_namespace(prefix,uri)
  root=E.fromstring(xml);found=[]
  for p in root.findall('.//w:p',NS):
   if para_text(p).startswith('Independent technical-repeat outcomes are not certified in this draft'):
    found.append(p)
  need(len(found)==1,'Expected one explicit pending-reproducibility paragraph; do not replace unknown text')
  outcomes=[]
  for repeat in ['RPT_P01','RPT_P03']:outcomes.append(repeat+' PASS (recorded maximum absolute difference '+format(float(self.saved['P13_'+repeat]['Observed']['Maximum_Absolute_Difference']),'.3g')+')')
  newtext='Independent full-source Strict repeats rebuilt the complete source-only procedures in distinct Python processes: '+'; '.join(outcomes)+'. These outcomes and their numerical/identity checks were verified from the original saved Phase13 comparison and receipt records after recovery of the reporting session. The repeats occurred after earlier result inspection. Numerical comparison tolerances remain atol=1e-10 and rtol=1e-8 with exact required thresholds and classes. No fitted state was reused from the original procedures. These technical results do not establish predictive utility or deployment readiness. Final Step5 completion remains controlled by the full Phase13 release receipt; Step6 explanation experiments remain future work.'
  newtext=newtext.replace('Phase13','Phase 13').replace('Step5','Step 5').replace('Step6','Step 6');p=found[0]
  for child in list(p):
   if child.tag!='{'+W+'}pPr':p.remove(child)
  E.SubElement(E.SubElement(p,'{'+W+'}r'),'{'+W+'}t').text=newtext
  # Remove the now-resolved pending-record wording without altering saved numerical claims.
  for t in root.findall('.//w:t',NS):
   if t.text:t.text=t.text.replace('Independent full-pipeline repeats and their result-inspection history require final evidence verification.','Independent full-pipeline Strict repeats pass the recorded comparison rules after earlier result inspection.').replace('Independent full-pipeline reproducibility and its result-inspection history remain subject to linkage of the original Phase 13 check evidence.','The linked independent full-pipeline Strict checks support technical reproducibility after earlier result inspection, without establishing deployment readiness or fairness.')
  serialized=E.tostring(root,encoding='utf-8',xml_declaration=True)
  for prefix,uri in bindings.items():
   decl=(('xmlns:'+prefix) if prefix else 'xmlns')+'='
   if decl.encode() not in serialized:root.set(('xmlns:'+prefix) if prefix else 'xmlns',uri)
  serialized=E.tostring(root,encoding='utf-8',xml_declaration=True);result=io.BytesIO()
  with zipfile.ZipFile(result,'w',zipfile.ZIP_DEFLATED) as z:
   for entry in source.infolist():z.writestr(deepcopy(entry),serialized if entry.filename=='word/document.xml' else source.read(entry.filename))
  return result.getvalue(),newtext
 def run(self):
  self.recover_saved_checks();doc=self.read(self.input/self.cfg['Manuscript_Name'],self.cfg['Manuscript_SHA256']);rawprov=self.read(self.input/self.cfg['Provenance_Name'],self.cfg['Provenance_SHA256']);prov=json.loads(rawprov);audit=self.check_claims(doc,prov);updated,reprotext=self.link_repeat_results(doc);self.check_claims(updated,prov)
  for folder in [self.out,self.paper,self.gov]:self.physical(folder).mkdir(parents=True,exist_ok=False)
  original=self.save(self.paper/'uploaded_original'/self.cfg['Manuscript_Name'],doc);originalprov=self.save(self.paper/'uploaded_original'/self.cfg['Provenance_Name'],rawprov);paper=self.save(self.paper/'IEEE_Conference_Paper_Step5_Checked_20261113.docx',updated)
  newprov=dict(prov);newprov.update(Updated_Manuscript=paper,Pre_Upload_Manuscript=original,Pre_Upload_Provenance=originalprov,Pending_Saved_P13_Check_Links=[],Prerequisite_Checks={k:v['Evidence'] for k,v in self.saved.items()},Current_Drive_Verification='PASS for manuscript source claims and saved check metadata; no scientific fits or historical lineage check re-executed',Recovery_Status='RESTART_SAFE_REPORTING_ONLY',Repeat_Timing='After earlier result inspection; saved records verified',Linked_Reproducibility_Text=reprotext,Verified_At_UTC=datetime.now(timezone.utc).isoformat(),Phase13_Complete=False,Step5_Complete=False)
  provenance=self.save(self.paper/'IEEE_Step5_Manuscript_Provenance_Checked.json',jb(newprov));claimpin=self.save(self.out/'IEEE_Manuscript_Claim_Verification.csv',cb(audit));evidence=self.save(self.out/'P13_MANUSCRIPT_Recovered_Check.json',jb({'Check_ID':'P13_MANUSCRIPT','Status':'PASS','Observed':{'Manuscript':paper,'Provenance':provenance,'Claim_Verification':claimpin,'Verified_Claims':len(audit),'Saved_Checks_Reused':self.saved,'Model_Fitting':False,'Scientific_Lineage_Rehashed':False,'Phase13_Complete':False}}))
  updated_rows=[]
  for row in self.old_rows:
   r=dict(row)
   if r['Check_ID'] in self.saved:r['Check_Scope']='REUSED_ORIGINAL_SAVED_CHECK_AT_ITS_RECORDED_TIME';r['Comments']=(r.get('Comments','')+' | Recorded check identity verified during reporting recovery; original scientific check not re-executed.').strip(' |')
   if r['Check_ID']=='P13_MANUSCRIPT':r.update(Status='PASS',Observed=json.dumps({'Manuscript':paper,'Provenance':provenance,'Claim_Count':len(audit)}),Evidence_File=evidence['Path'],Evidence_SHA256=evidence['SHA256'],Comments='New standalone manuscript/source check; originals preserved',Check_Scope='NEW_REPORTING_CHECK_NO_TRAINING')
   updated_rows.append(r)
  report=self.save(self.out/'Step5_Verification_Report_Manuscript_Successor.csv',cb(updated_rows));binding=self.save(self.gov/'Step5_Current_IEEE_Manuscript_Binding.json',jb({'Manuscript':paper,'Provenance':provenance,'Verification_Report':report,'Original_Phase13_Report':self.old_report_pin,'Original_Inputs_Preserved':True,'P13_Object_Required':False,'No_Training':True,'Phase13_Finalization_Not_Performed':True}))
  need(hb(self.read(self.old_final/'Step5_Verification_Report.csv'))==self.old_report_pin['SHA256'],'Original Phase13 report changed during recovery')
  receipt={'P13_REPORTS_REGISTERS':'PASS_REUSED_VERIFIED_SAVED_RECORD','P13_MANUSCRIPT':'PASS','Manuscript':paper,'Provenance':provenance,'Verification_Report':report,'Active_Manuscript_Binding':binding,'Original_Checks_Reexecuted':False,'Models_Retrained':False,'Intervals_Recalculated':False,'Unavailable_Intervals_Preserved':74,'Phase13_Complete':False,'Step5_Complete':False,'Remaining_Work':'Executed-notebook/final-package gates remain separate; do not run training to repair missing runtime variables.','Reporting_Runtime':{'Python':sys.version,'Platform':platform.platform()}}
  final=self.save(self.out/'IEEE_Reporting_Recovery_Receipt.json',jb(receipt));print(json.dumps(receipt,indent=2),flush=True);print('RECEIPT:',final,flush=True);return receipt
