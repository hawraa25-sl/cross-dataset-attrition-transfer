"""Targeted input preparation for the exact, independently reviewed 179 -> 176 diff."""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,types,uuid

assert 'P5C' in globals(), 'Run Cell 1 of the separate control notebook first; keep its P5C object after the reported stop.'
assert '_P5C_PATCH_BYTES' in globals(), 'Run the supplied one-cell loader so executed patch provenance is retained.'
_p5_hash=lambda b:hashlib.sha256(b).hexdigest()
_p5_spec=P5C.spec
_p5_root=Path(_p5_spec['Project'])
assert (_p5_root/'05_source_folds_seeds_uncertainty').is_dir(), 'Exact old source folder is missing.'
assert not (_p5_root/'17_source_folds_seeds_uncertainty').exists(), 'STOP: destination already exists. No merge or repeat rename.'
assert P5C.m is None or not P5C.m.moved, 'A move already occurred; this input-only patch must not restart it.'
_p5_failed=Path(_p5_spec['Failed_Run'])
_p5_code=(_p5_failed/'relocate_phase5.py').read_bytes()
assert _p5_hash(_p5_code)==_p5_spec['Relocation_Module_SHA256'], 'Earlier relocation implementation identity changed.'
_p5_module=types.ModuleType('step5_exact_176_input_verified_relocation')
exec(compile(_p5_code,'relocate_phase5.py','exec'),_p5_module.__dict__)
_p5_states=json.loads((_p5_failed/'Notebook_Snapshot_Identities.json').read_bytes())
_p5_state=_p5_states[_p5_spec['Live_Notebook']]
_p5_baseline_bytes=Path(_p5_state['Snapshot_Path']).read_bytes()
assert _p5_hash(_p5_baseline_bytes)==_p5_state['SHA256'], 'Earlier notebook snapshot identity changed.'
assert _p5_module.notebook_source_identity(_p5_baseline_bytes)==_p5_state['Source_Identity_SHA256'], 'Earlier source-identity record changed.'
_p5_baseline=json.loads(_p5_baseline_bytes)
_p5_live_bytes=Path(_p5_spec['Live_Notebook']).read_bytes()
_p5_live=json.loads(_p5_live_bytes)
assert len(_p5_baseline['cells'])==179 and len(_p5_live['cells'])==176, 'This patch accepts only the reported exact 179 -> 176 case.'
_p5_tail_expected=[
 ('code','ba6395fd362b542e2d40868758e0fb4338f4849ba32fb53631983d33a826535d','Previously supplied read-only folder/status diagnostic'),
 ('markdown','f75b88b28b422d8398f196101bf70acae4cb42123fc4e43cd6bc366b4134ef26','Repair-section title only'),
 ('code','0c14ae2f11483e0ddbd0925f2249e8f0ecb544e3c95062616c21dba4d7b7335a','Previously supplied relocation-repair initializer'),
]
_p5_removed=[]
for _p5_index,(_p5_cell,(_p5_kind,_p5_sha,_p5_description)) in enumerate(zip(_p5_baseline['cells'][176:],_p5_tail_expected),176):
 _p5_source=_p5_cell.get('source','');_p5_source=''.join(_p5_source) if isinstance(_p5_source,list) else _p5_source
 assert _p5_cell['cell_type']==_p5_kind and _p5_hash(_p5_source.encode())==_p5_sha, 'Removed cell does not match the independently reviewed preparation code/title.'
 _p5_removed.append({'Snapshot_Cell_Index':_p5_index,'Cell_Type':_p5_kind,'Source_SHA256':_p5_sha,'Classification':_p5_description})
_p5_prefix=dict(_p5_baseline);_p5_prefix['cells']=_p5_baseline['cells'][:176]
assert _p5_module.notebook_source_identity(_p5_module.jb(_p5_prefix))==_p5_module.notebook_source_identity(_p5_live_bytes), 'A protected source cell changed; this patch does not exempt it.'
_p5_selected=json.loads((_p5_failed/'Selected_Active_Files.json').read_bytes())
assert _p5_selected['Notebooks']==[_p5_spec['Live_Notebook']], 'Earlier selected notebook identity differs.'
for _p5_check,_p5_status in [('BEFORE_MOVE_INVENTORY','PASS'),('REFERENCE_SCAN','PASS'),('STAGE_ACTIVE_VERSIONS','PASS'),('RENAME_ONE_FOLDER','FAIL')]:
 assert json.loads((_p5_failed/'checks'/(_p5_check+'.json')).read_bytes())['Status']==_p5_status, 'Unexpected earlier transaction state.'
_p5_stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:6]
_p5_capture=_p5_root/'14_step5_verification'/('VERIFIED_176_CELL_NOTEBOOK_INPUT_'+_p5_stamp)
_p5_capture.mkdir(parents=True,exist_ok=False)
_p5_input=_p5_capture/'Step5_Transfer_Development.ipynb'
_p5_module.newfile(_p5_input,_p5_live_bytes)
assert _p5_module.filehash(_p5_input)==_p5_hash(_p5_live_bytes)
_p5_proof={'At_UTC':datetime.now(timezone.utc).isoformat(),'Decision_Basis':'Exact reviewed deletion of three non-model preparation cells; all first 176 source cells/attachments remain identical. No scientific-method change is inferred or authorized.','Live_Original_Notebook':_p5_spec['Live_Notebook'],'Live_Observed_Raw_SHA256':_p5_hash(_p5_live_bytes),'Earlier_Snapshot_Path':_p5_state['Snapshot_Path'],'Earlier_Snapshot_SHA256':_p5_state['SHA256'],'Protected_Source_Prefix_Cells':176,'Protected_Source_Prefix_Unchanged':True,'Removed_Known_Preparation_Cells':_p5_removed,'Immutable_Notebook_Input':_p5_input.as_posix(),'Immutable_Input_SHA256':_p5_hash(_p5_live_bytes),'Original_Live_Notebook_Written_By_Control':False,'Previously_Failed_Run':str(_p5_failed),'Relocation_Module_SHA256':_p5_hash(_p5_code),'Targeted_Input_Patch_SHA256':_p5_hash(_P5C_PATCH_BYTES),'Model_Fits':0}
_p5_module.newfile(_p5_capture/'Notebook_Input_Provenance.json',_p5_module.jb(_p5_proof))
_p5_module.newfile(_p5_capture/'prepare_verified_176_input.py',_P5C_PATCH_BYTES)
P5C.module=_p5_module;P5C.code=_p5_code;P5C.capture=_p5_capture;P5C.input=_p5_input;P5C.proof=_p5_proof
P5C.m=_p5_module.RelocatePhase5(_p5_root,_p5_spec['Phase5_Pins'],[_p5_input],_p5_code,_p5_selected['Active_JSON_Configurations'],_p5_selected['Existing_Folder_Guides'])
P5C.m.previous_failed_run=str(_p5_failed);P5C.captured=True
print('VERIFIED: all first 176 source cells unchanged; only the exact three known preparation cells were removed.')
print('Stable input:',_p5_input)
print('No folder moved yet. Now run the EXISTING control notebook cells 2, 3 and 4, in order. Do not rerun cell 1.')
