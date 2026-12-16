"""Evidence-scoped history classification; no model deserialization or fitting."""
from s12_evidence import *
AUDIT_SHA='59a611619fbd6a0fb5d69a898b290b01ac379387af5f38ec3f10ccf811a30451'
RECOVERY_SHA='d20f04149bc8ba628234995d984b4f879a44e199a261f24594e0f5cd4ccf6a70'

def build_history(out,predecessor_state):
 out=Path(out);root=out.parent.parent;state=obj(predecessor_state)
 ap={'Path':str(root/'09_verification/S8_BASE_MATRIX_20261120_v1/invocations/20261121T194605355830Z_3ec88c1d/LG02_R1_F2_Actual_Fit_And_Stopping_Evidence.json'),'SHA256':AUDIT_SHA}
 rp={'Path':str(root/'09_verification/S8_BASE_MATRIX_20261120_v1/checkpoint_recovery/20261121T193815219558Z_ed336bd2/Checkpoint_Recovery_External_Receipt.json'),'SHA256':RECOVERY_SHA}
 audit=obj(ap);recovery=obj(rp);need(recovery['Unit_ID']=='LG02_R1_F2' and recovery['Recovery_Integrity']=='PASS','Wrong recovery authority')
 verification=obj(recovery['Verification']);need(verification['Status']=='PASS' and verification['Methods_Code_Inputs_Memberships_Seeds_Unchanged'] is True and verification['Training_Performed'] is False,'Recovery integrity/method evidence failed')
 for k in ['Before_Inventory','After_Inventory']:read(recovery[k])
 relocation=obj(recovery['Relocations']);moves={m['Old_Path']:m for m in relocation['Moves']}
 # Bind the active unit through the exact completed S8 archive, rather than choosing an audit by recency.
 zp=state['S8']['Review_ZIP'];need(zp['SHA256']=='d7f2604f73cc810730aade86b96c8cdf51624aa2f8731a1d70424a51fc177897','Unexpected authoritative S8 review archive')
 with zipfile.ZipFile(io.BytesIO(read(zp))) as z:
  names=z.namelist();need(len(names)==len(set(names)) and all(safe(n) for n in names) and z.testzip() is None,'Invalid authoritative S8 archive')
  h=json.loads(z.read('S8_Payload_SHA256.json'));need(set(names)=={r['Member_Path'] for r in h['Members']}|{'S8_Payload_SHA256.json'},'S8 member coverage differs')
  for r in h['Members']:need(hb(z.read(r['Member_Path']))==r['SHA256'] and len(z.read(r['Member_Path']))==int(r['Bytes']),'S8 archive member mismatch')
  nn=[n for n in names if PurePosixPath(n).name=='S8_Unit_Status.csv'];need(len(nn)==1,'Missing exact S8 status table');rr=[r for r in rows(z.read(nn[0])) if r['Unit_ID']=='LG02_R1_F2'];need(len(rr)==1 and rr[0].get('Observed_Status',rr[0].get('Status'))=='COMPLETE_NEW','LG02 completion not verified');up=json.loads(rr[0]['Completion'])
 unit=obj(up);need(unit['Status']=='PASS' and unit['Unit']['Unit_ID']=='LG02_R1_F2' and unit['Base_Binding']==state['Base'],'Current LG02 unit binding conflict');fp=unit['Fitting_Receipt'];fit=obj(fp);need(fit['Actual_Fit_Evidence']['Path']==ap['Path'] and fit['Actual_Fit_Evidence']['SHA256']==ap['SHA256'],'Audit does not govern completed unit')
 entries=[];activepins={}
 for field in ['Native','Preprocessing']:
  groups={}
  for i,r in enumerate(audit.get(field,[])):groups.setdefault(r['Checkpoint']['Path'],[]).append((i,r))
  for path,group in groups.items():
   if len({r['Checkpoint']['SHA256'] for _,r in group})<2:continue
   cp=Path(path);move=moves.get(str(cp.parent));need(move is not None and move['Classification']=='UNCOMMITTED_NOT_APPROVED_AS_REUSABLE' and move['COMMIT_Created'] is False and move['Payload_Bytes_Preserved'] is True,'No exact uncommitted recovery mapping '+path)
   need(not move['Original_Snapshot']['Files'] and not move['Original_Snapshot']['Directories'],'Nonempty historical snapshot needs separate reconciliation: '+path)
   quarantine=Path(move['Quarantine_Path']);need(quarantine.is_dir() and not list(quarantine.iterdir()),'Recorded empty quarantine changed '+str(quarantine))
   current=pin(cp);c=obj(current);need(c['Status']=='COMMITTED' and c['Identity_SHA256']==hb(jb(c['Identity'])) and cp.parent.name==c['Identity']['Role']+'_'+c['Identity_SHA256'][:32],'Current checkpoint identity/name differs')
   need(c['Identity']['Task']['Unit_ID']=='LG02_R1_F2' and c['Identity']['Bindings']==unit['Binding'],'Current checkpoint execution binding differs')
   need(set(c['Required'])<=set(c['Members']),'Required current checkpoint payload missing')
   for name,member in c['Members'].items():
    need(safe(name),'Unsafe current checkpoint member');p=pin(cp.parent/name);need(p['SHA256']==member['SHA256'] and p['Bytes']==int(member['Bytes']),'Current checkpoint payload differs '+str(cp.parent/name))
   live=[(i,r) for i,r in group if r['Checkpoint']['SHA256']==current['SHA256']];need(live,'No audit event agrees with current checkpoint '+path);li,lr=live[-1]
   for i,r in group:
    if r['Checkpoint']['SHA256']==current['SHA256']:continue
    # Full scientific/event body agreement, allowing only observational mode/log fields and the replaced marker bytes.
    strip=lambda x:{k:v for k,v in x.items() if k not in ['Checkpoint','Mode','Warnings','Native_Logs']}
    need(strip(r)==strip(lr),'Old/current event scientific or payload identity differs; manual reconciliation required '+path)
    payloadkey='Model' if field=='Native' else 'State';payload=r[payloadkey];need(payload==lr[payloadkey] and Path(payload['Path']).parent==cp.parent,'Old/current payload pin differs '+path);read(payload)
    entries.append({'Parent_Audit':ap,'Field':field,'Historical_Index':i,'Current_Index':li,'Historical':{'Recorded_Checkpoint':r['Checkpoint'],'Original_Marker_Bytes_Verified':False,'Disposition':'HISTORICAL_SUPERSEDED_MARKER_REFERENCE; retained in unchanged audit, not a current release dependency'},'Current_Checkpoint':current,'Identical_Payload':payload,'Recovery_Receipt':rp,'Recovery_Relocations':recovery['Relocations'],'Recovery_Quarantine_Path':str(quarantine),'Recorded_Empty_Uncommitted_Snapshot':True})
   activepins[path]=current
 need(entries,'No documented marker conflicts found; do not issue a generic history exemption')
 need(any(e['Field']=='Native' and e['Historical_Index']==128 and e['Current_Index']==201 and e['Historical']['Recorded_Checkpoint']['SHA256']=='9920ad8bd5b154ddaa904951422fc87b87ac2d3f313e94465eb625a9f62ef467' and e['Current_Checkpoint']['SHA256']=='6edf98ab49b77c7e595174304ef3aae58afdf8bedf3f46fffb36a5cc19001c2b' for e in entries),'Expected diagnosed conflict not reconciled')
 policy=save(out/'S12_Checkpoint_History_Policy.json',{'Analysis_Label':LABEL,'Original_Audit':ap,'Recovery_Receipt':rp,'Active_Unit_Completion':up,'Active_Fitting_Receipt':fp,'Authoritative_S8_Archive':zp,'Entries':entries,'Scope':'Only exact listed audit field/index/path/hash references. Other conflicts remain blocking.','Limitation':'Original historical marker bytes are unavailable and are NOT claimed hash-verified. Original audit references and all fitting counts remain intact. Current checkpoint identities and payload bytes are verified.','Training_Performed':False})
 cross=table(out/'S12_Checkpoint_History_Classification.csv',[{'Field':e['Field'],'Historical_Audit_Index':e['Historical_Index'],'Current_Audit_Index':e['Current_Index'],'Original_Audit_Path':ap['Path'],'Original_Audit_SHA256':ap['SHA256'],'Checkpoint_Path':e['Current_Checkpoint']['Path'],'Historical_Recorded_SHA256':e['Historical']['Recorded_Checkpoint']['SHA256'],'Historical_Marker_Bytes_Verified':False,'Historical_Disposition':'HISTORICAL_SUPERSEDED_MARKER_REFERENCE','Current_SHA256':e['Current_Checkpoint']['SHA256'],'Identical_Payload_SHA256':e['Identical_Payload']['SHA256'],'Recovery_Receipt_Path':rp['Path'],'Recovery_Receipt_SHA256':rp['SHA256'],'Quarantine_Path':e['Recovery_Quarantine_Path']} for e in entries])
 print('Documented historical marker references classified:',len(entries),'across',len(activepins),'checkpoints; historical marker bytes NOT claimed verified.',flush=True);return policy,cross

def entries(o):
 if not hasattr(o,'_checkpoint_history_entries'):o._checkpoint_history_entries=obj(o.cfg['Checkpoint_History_Policy'])['Entries'] if o.cfg.get('Checkpoint_History_Policy') else []
 return o._checkpoint_history_entries

def historical_reference(o,role,p,parent):
 matches=[e for e in entries(o) if e['Parent_Audit']['Path']==parent and e['Historical']['Recorded_Checkpoint']['Path']==p['Path'] and e['Historical']['Recorded_Checkpoint']['SHA256']==p['SHA256'] and role.endswith('/'+e['Field']+'/'+str(e['Historical_Index'])+'/Checkpoint')]
 need(len(matches)<=1,'Ambiguous history classification')
 return bool(matches)

def current_records(o,a,auditpin,field):
 for i,r in enumerate(a.get(field,[])):
  role='/'+field+'/'+str(i)+'/Checkpoint'
  if historical_reference(o,role,r['Checkpoint'],auditpin['Path']):
   need(any(e['Parent_Audit']==auditpin or e['Parent_Audit']['Path']==auditpin['Path'] and e['Parent_Audit']['SHA256']==auditpin['SHA256'] for e in entries(o)),'History audit source identity differs')
   continue
  yield r
