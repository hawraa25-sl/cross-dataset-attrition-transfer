"""Resolve the released Phase5 relocation, never rename folders or alter hashes."""
from s12_evidence import *
OLD='/content/drive/MyDrive/Step5_Project/05_source_folds_seeds_uncertainty'
NEW='/content/drive/MyDrive/Step5_Project/17_source_folds_seeds_uncertainty'

def stage_relocation(out):
 out=Path(out)
 activation={'Path':'/content/drive/MyDrive/Step5_Project/02_transfer_governance/RELOCATE_PHASE5_AUTOSAVE_REPAIR_20261110T093601Z_3e6838/Relocation_Activation_Receipt.json','SHA256':'b9935a354181773dc4717d19f723201fe596829ddfe0a20aec826449edca7a4e'}
 recordpin={'Path':'/content/drive/MyDrive/Step5_Project/02_transfer_governance/RELOCATE_PHASE5_AUTOSAVE_REPAIR_20261110T093601Z_3e6838/Step5_Folder_Relocation_Record.json','SHA256':'fbb9d06f995b01d133cc25747d722aca770e9a12917368b3183ac7896d07a604'}
 s3pin={'Path':'/content/drive/MyDrive/Step5_Supplementary_Nonlinear/02_input_bindings/S3_BIND_20261119T135707026379Z_5c1d6f4a/Supplementary_Nonlinear_S3_Binding_Receipt_v1.json','SHA256':'bb2c2c61ef4419766357398c312c37c016acb976242eaee0ea5431a3bd15f444'}
 s3=obj(s3pin);need(s3['S3_Complete'] and not s3['Unresolved_Required_Identities'],'S3 binding incomplete');checks=[c for c in s3['Mandatory_Checks'] if c['Check_ID']=='S3_RELOCATION'];need(len(checks)==1 and checks[0]['Status']=='PASS','Missing verified S3 relocation check');cp={'Path':checks[0]['Evidence_Path'],'SHA256':checks[0]['Evidence_SHA256']};need(cp['SHA256']=='e187443f135a4cc565b804c13e396dd36dbbf89a71daea4b9cb8ba86c0bb90f6' and obj(cp)['Status']=='PASS','S3 relocation evidence differs')
 rr=obj(activation);need(rr['Status']=='VERIFIED_RELOCATION' and rr['Scientific_Methods_Changed'] is False and rr['Old_Root']==OLD and rr['New_Root']==NEW,'Relocation authority/root mismatch');need(rr['Relocation_Record']['Path']==recordpin['Path'] and rr['Relocation_Record']['SHA256']==recordpin['SHA256'],'Relocation record authority differs');record=obj(recordpin);configpin={'Path':rr['Active_Config_Path'],'SHA256':rr['Active_Config_SHA256']};read(configpin)
 mapping={}
 for r in record['Files']:
  before,after=r['Old_Exact_Path'],r['New_Exact_Path'];need(before.startswith(OLD+'/') and after.startswith(NEW+'/') and before[len(OLD):]==after[len(NEW):] and safe(before[len(OLD)+1:]),'Relocation row escapes exact roots or changes suffix')
  need(before not in mapping,'Duplicate relocation row');mapping[before]={'Path':after,'SHA256':r['SHA256']}
 required=OLD+'/PHASE5_SOURCE_VERIFICATION_20261108T234101707235Z_4bc80fd7/Step5_Phase5_Implementation_Binding.json';need(required in mapping and mapping[required]['SHA256']=='3ccc2873801e94884f9992c36bb056848241d745bba0af7244ffdb216cdc8ccf','Required Phase5 binding absent from recorded relocation');read(mapping[required]);binding=obj(mapping[required]);need(binding['Status']=='VERIFIED_PHASE5_IMPLEMENTATION','Relocated Phase5 binding is not released')
 policy=save(out/'S12_Phase5_Relocation_Alias_Receipt.json',{'Analysis_Label':LABEL,'Relocation_Activation':activation,'Relocation_Record':recordpin,'S3_Completion':s3pin,'S3_Relocation_Check':cp,'Old_Root':OLD,'New_Root':NEW,'Mapping':mapping,'Verified_Current_Phase5_Binding':mapping[required],'Historical_Activation_And_Config':[activation,configpin],'Policy':'Only exact per-file relocation rows with unchanged expected SHA256. Required target bytes are checked on use. Historical activation/configuration documents are byte-verified provenance; their historical live-notebook references do not become new live-notebook requirements. Current Phase5 implementation and scientific dependencies remain recursively verified.','Original_Records_Changed':False,'Folders_Renamed':False,'Training_Performed':False})
 cross=table(out/'S12_Phase5_Relocation_Path_Crosswalk.csv',[{'Recorded_Path':p,'Resolved_Path':r['Path'],'Expected_SHA256':r['SHA256'],'Authority_Path':recordpin['Path'],'Authority_SHA256':recordpin['SHA256'],'Status':'REGISTERED_RELOCATION_ROW; REQUIRED_BYTES_CHECKED_ON_USE'} for p,r in sorted(mapping.items())]);print('Released Phase5 relocation verified:',len(mapping),'registered paths; required binding SHA256 matched.',flush=True);return policy,cross

def policy(o):
 if not hasattr(o,'_phase5_relocation'):o._phase5_relocation=obj(o.cfg['Phase5_Relocation_Alias_Receipt']) if o.cfg.get('Phase5_Relocation_Alias_Receipt') else None
 return o._phase5_relocation

def resolve_relocation(o,p):
 if not p['Path'].startswith(OLD+'/'):return p
 pp=policy(o);need(pp is not None,'No released Phase5 relocation policy');target=pp['Mapping'].get(p['Path']);need(target is not None and target['SHA256']==p['SHA256'],'Missing/conflicting exact Phase5 relocation row '+p['Path']);need(target['Path']==NEW+p['Path'][len(OLD):],'Relocation suffix changed');read(target);return target

def historical_activation_leaf(o,p):
 pp=policy(o)
 return bool(pp and any(q['Path']==p['Path'] and q['SHA256']==p['SHA256'] for q in pp['Historical_Activation_And_Config']))
