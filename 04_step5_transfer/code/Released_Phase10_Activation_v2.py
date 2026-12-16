"""Read-only Phase10 preflight: current activation controls scope, never history."""
from pathlib import Path
import csv,io,json,hashlib

EXPECTED_IDS={f'I{i:02d}' for i in range(1,9)}|{f'E{i:02d}' for i in range(5,13)}
def sha(data):return hashlib.sha256(data).hexdigest()
def require(ok,reason):
 if not ok:raise ValueError(reason)
def checked(pin):
 p=Path(pin['Path']);require(p.is_file(),'Missing exact activation evidence: '+str(p));b=p.read_bytes();require(sha(b)==pin['SHA256'],'Activation evidence hash mismatch: '+str(p));return b
def rows(data):return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
def validate_successor(current,original):
 require(len(current)==len(original)==16,'Complete16-role conditional extension required')
 require({r['Fit_ID'] for r in current}==EXPECTED_IDS and len({r['Fit_ID'] for r in current})==16,'Missing/duplicated/unregistered Phase10 extension roles')
 require('Status' not in current[0],'Ambiguous Status column prohibited in successor; use Historical_Frozen_Status')
 prior={r['Fit_ID']:r for r in original}
 for r in current:
  old=prior[r['Fit_ID']]
  require(old['Status']=='CONDITIONAL_NOT_ACTIVATED' and r['Historical_Frozen_Status']==old['Status'],'Historical frozen status changed')
  for k,v in old.items():
   if k!='Status':require(r[k]==v,'Original scientific/activation field changed: '+r['Fit_ID']+'/'+k)
  require(r['Activation_Status']=='TRIGGERED','Current activation must remain TRIGGERED')
  require(r['Phase10_Activation_Field']=='Activation_Status','Wrong Phase10 activation field')
  require(r['Execution_Status']=='NOT_RUN','Clarification must not claim Phase10 execution')
 return current
def load_phase10_activated_scope(binding_path,expected_binding_sha256):
 raw=checked({'Path':str(binding_path),'SHA256':expected_binding_sha256});binding=json.loads(raw)
 require(binding['Binding_Status']=='VERIFIED_ACTIVATION_CLARIFICATION','Activation binding not verified')
 require(binding['Activation_Control_Field']=='Activation_Status' and binding['Historical_Field_Is_Not_An_Execution_Gate'] is True,'Historical status must not control execution')
 require(sha(Path(__file__).read_bytes())==binding['Consumer_Code']['SHA256'],'Executing activation-consumer code identity mismatch')
 original=rows(checked(binding['Original_Register']));current=rows(checked(binding['Successor_Register']));gate=rows(checked(binding['C5_Gate']));summary=json.loads(checked(binding['Phase9_Summary']))
 require(summary['Phase9_Complete'] is True and summary['C5_Status']=='TRIGGERED' and summary['Phase10_Executed'] is False,'Phase9 completion/current activation evidence conflict')
 require(len(gate)==8 and {r['Overall_C5_Status'] for r in gate}=={'TRIGGERED'},'C5 current activation evidence conflict')
 validate_successor(current,original)
 # The sole selection predicate is the CURRENT activation field.
 activated=tuple(r for r in current if r['Activation_Status']=='TRIGGERED')
 require(len(activated)==16,'Any trigger must carry the complete predefined16-role extension')
 return activated
