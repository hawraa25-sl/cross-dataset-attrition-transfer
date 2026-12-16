# Required Phase10 activation preflight. No training.
from pathlib import Path
import json,hashlib,importlib.util
binding_path='/content/drive/MyDrive/Step5_Project/02_transfer_governance/PHASE10_ACTIVATION_CLARIFICATION_V2_20261110T194129Z_e74510/Phase10_Activation_Binding_v2_20261110T194129Z_e74510.json'
binding_sha256='91ed14d066c0bfcbf1a5b05dc44813490ba14c89f153553a4617c0849b29673c'
raw=Path(binding_path).read_bytes()
assert hashlib.sha256(raw).hexdigest()==binding_sha256, "Activation binding changed"
binding=json.loads(raw)
code_path=Path(binding["Consumer_Code"]["Path"])
assert hashlib.sha256(code_path.read_bytes()).hexdigest()==binding["Consumer_Code"]["SHA256"], "Consumer code changed"
module_spec=importlib.util.spec_from_file_location("step5_phase10_activation_v2",code_path)
module=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(module)
PHASE10_ACTIVATED_ROLES=module.load_phase10_activated_scope(binding_path,binding_sha256)
assert len(PHASE10_ACTIVATED_ROLES)==16
print("Current Activation_Status=TRIGGERED:16 conditional roles; no training executed.")
