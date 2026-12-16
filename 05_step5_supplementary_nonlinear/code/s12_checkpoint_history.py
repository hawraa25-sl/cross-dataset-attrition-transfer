"""Evidence-scoped history classification; no model deserialization or fitting."""
from s12_evidence import *
AUDIT_SHA='59a611619fbd6a0fb5d69a898b290b01ac379387af5f38ec3f10ccf811a30451'
RECOVERY_SHA='d20f04149bc8ba628234995d984b4f879a44e199a261f24594e0f5cd4ccf6a70'

def build_history(out,predecessor_state):
 out=Path(out);root=out.parent.parent;state=obj(predecessor_state)
 ap={'Path':str(root/'09_verification/S8_BASE_MATRIX_20261120_v1/invocations/20261121T194605355830Z_3ec88c1d/LG02_R1_F2_Actual_Fit_And_Stopping_Evidence.json'),'SHA256':AUDIT_SHA}
 rp={'Path':str(root/'09_verification/S8_BASE_MATRIX_20261120_v1/checkpoint_recovery/20261121T193815219558Z_ed336bd2/Checkpoint_Recovery_External_Receipt.json'),'SHA256':RECOVERY_SHA}
 audit=obj(ap);recovery=obj(rp);need(recovery['Unit_ID']=='LG02_R1_F2' and recovery['Recovery_Integrity']=='PASS','Wrong recovery authority')
 dp={'Path':str(root/'09_verification/S12_CHECKPOINT_JOURNAL_DIAGNOSTIC_20261124T195822903525Z_39c619/Checkpoint_Journal_Diagnostic.zip'),'SHA256':'0c8a6fdb406dfd84239167a06a6dd72189eb002ecf8d5d0a581199b738ce02b2'}
 with zipfile.ZipFile(io.BytesIO(read(dp))) as z:
  need(z.namelist()==['Checkpoint_Journal_Diagnostic.json'] and z.testzip() is None,'Unexpected diagnostic archive members');diagnostic=json.loads(z.read('Checkpoint_Journal_Diagnostic.json'))
 need(diagnostic['Audit']['Path']==ap['Path'] and diagnostic['Audit']['SHA256']==ap['SHA256'] and diagnostic['Summary']=={'Conflicting_Checkpoints':144,'All_Hashes_Found_In_Journals':144,'Current_Marker_Missing':0} and not diagnostic['Unreadable_Journal_Lines'],'Diagnostic identity/scope differs')
 successes={};evidence={};journalpins=diagnostic['Journal_Files'];need(len(journalpins)==3,'Unexpected journal scope')
 expected_journals={'20261121T060825848225Z_de8b0fce.jsonl':'f483895835c14f5615b36aedf66e3adbd68e41c6e003cb41169000364cbdcc79','20261121T191911160075Z_5087d577.jsonl':'fb0558004189c82ddd366f18e278d743dd929bb13a0d03ee596f1748083f582f','20261121T194605355830Z_3ec88c1d.jsonl':'af3cda6588dae818c58723bcae01719d748960ecbd3d37f5824314499e3f8ead'}
 need({Path(p['Path']).name:p['SHA256'] for p in journalpins}==expected_journals,'Journal identities differ')
 for jp in journalpins:
  need(Path(jp['Path']).parent==root/'04_source_fitting/S8_BASE_MATRIX_20261120_v1/LG02_R1_F2/journals','Unexpected journal parent')
  for line,raw in enumerate(read(jp).splitlines(),1):
   try:event=json.loads(raw)
   except Exception as error:raise ValueError('Unreadable journal line '+jp['Path']+':'+str(line)) from error
   if event.get('Event')=='SUCCESS' and isinstance(event.get('Commit'),dict):
    cp=event['Commit'];successes.setdefault((cp.get('Path'),cp.get('SHA256')),[]).append({'Journal':jp,'Line':line,'UTC':event['UTC'],'Identity_SHA256':event.get('Identity_SHA256'),'Phase':event.get('Phase'),'Mode':event.get('Mode'),'Attempt':event.get('Attempt')})
   if event.get('Event') in ['NATIVE_EVIDENCE','PREPROCESS_EVIDENCE']:
    r=event['Evidence'];cp=r['Checkpoint'];evidence.setdefault((cp['Path'],cp['SHA256'],hb(jb(r))),[]).append({'Journal':jp,'Line':line,'UTC':event['UTC'],'Event':event['Event'],'Mode':event.get('Mode')})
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
   cp=Path(path);move=moves.get(str(cp.parent));quarantine=None
   if move is not None:
    need(move['Classification']=='UNCOMMITTED_NOT_APPROVED_AS_REUSABLE' and move['COMMIT_Created'] is False and move['Payload_Bytes_Preserved'] is True,'Unexpected recovery mapping '+path)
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
    oldsuccess=successes.get((path,r['Checkpoint']['SHA256']),[]);newsuccess=successes.get((path,current['SHA256']),[])
    need(len(oldsuccess)==len(newsuccess)==1,'Ambiguous/missing successful journal chronology '+path)
    os,ns=oldsuccess[0],newsuccess[0]
    need(os['Mode']==ns['Mode']=='SUBSTANTIVE' and os['Phase']==ns['Phase']==r['Phase'] and os['Identity_SHA256']==ns['Identity_SHA256']==c['Identity_SHA256'] and os['Attempt'] and ns['Attempt'] and os['Attempt']!=ns['Attempt'],'Successful journal identity/phase/attempt conflict '+path)
    need(datetime.fromisoformat(os['UTC'])<datetime.fromisoformat(ns['UTC']),'Current marker is not from later recorded successful execution '+path)
    oe=evidence.get((path,r['Checkpoint']['SHA256'],hb(jb(r))),[]);ne=evidence.get((path,current['SHA256'],hb(jb(lr))),[])
    need(len(oe)==len(ne)==1 and oe[0]['Mode']==ne[0]['Mode']=='SUBSTANTIVE','Audit body does not match exact original journal event '+path)
    expected_event='NATIVE_EVIDENCE' if field=='Native' else 'PREPROCESS_EVIDENCE';need(oe[0]['Event']==ne[0]['Event']==expected_event,'Journal evidence role differs')
    need(datetime.fromisoformat(os['UTC'])<=datetime.fromisoformat(oe[0]['UTC'])<datetime.fromisoformat(ns['UTC'])<=datetime.fromisoformat(ne[0]['UTC']),'Successful/evidence event order differs '+path)
    d=diagnostic['Conflicts'].get(path);need(d and d['Current_Commit']['SHA256']==current['SHA256'] and d['Field']==field and set(d['Recorded_Hashes'])=={r['Checkpoint']['SHA256'],current['SHA256']},'Diagnostic/current marker differs '+path)
    entries.append({'Parent_Audit':ap,'Field':field,'Historical_Index':i,'Current_Index':li,'Historical':{'Recorded_Checkpoint':r['Checkpoint'],'Original_Marker_Bytes_Verified':False,'Disposition':'HISTORICAL_SUPERSEDED_MARKER_REFERENCE; retained in unchanged audit, not a current release dependency'},'Current_Checkpoint':current,'Identical_Payload':payload,'Journal_Chronology':{'Earlier_Success':os,'Later_Success':ns,'Earlier_Exact_Audit_Event':oe[0],'Later_Exact_Audit_Event':ne[0]},'Recovery_Receipt':rp if move else None,'Recovery_Relocations':recovery['Relocations'] if move else None,'Recovery_Quarantine_Path':str(quarantine) if quarantine else '', 'Recorded_Empty_Uncommitted_Snapshot':bool(move),'Classification_Basis':'EXACT_SUCCESS_AND_EVENT_JOURNAL_CHRONOLOGY_PLUS_IDENTICAL_SCIENTIFIC_FIELDS_AND_RECORDED_PAYLOAD'})
   activepins[path]=current
 need(len(entries)==144 and Counter(e['Field'] for e in entries)=={'Native':72,'Preprocessing':72} and sum(e['Recorded_Empty_Uncommitted_Snapshot'] for e in entries)==28,'Expected complete144-case scope/28 relocations differs')
 need(any(e['Field']=='Native' and e['Historical_Index']==128 and e['Current_Index']==201 and e['Historical']['Recorded_Checkpoint']['SHA256']=='9920ad8bd5b154ddaa904951422fc87b87ac2d3f313e94465eb625a9f62ef467' and e['Current_Checkpoint']['SHA256']=='6edf98ab49b77c7e595174304ef3aae58afdf8bedf3f46fffb36a5cc19001c2b' for e in entries),'Expected diagnosed conflict not reconciled')
 policy=save(out/'S12_Checkpoint_History_Policy.json',{'Analysis_Label':LABEL,'Original_Audit':ap,'Recovery_Receipt':rp,'Active_Unit_Completion':up,'Active_Fitting_Receipt':fp,'Authoritative_S8_Archive':zp,'Diagnostic_Archive':dp,'Original_Journals':journalpins,'Entries':entries,'Scope':'Only exact listed audit field/index/path/hash references. Other conflicts remain blocking.','Limitation':'Original historical marker bytes are unavailable and are NOT claimed hash-verified. Original audit references and all fitting counts remain intact. Current checkpoint identities and payload bytes are verified.','Training_Performed':False})
 cross=table(out/'S12_Checkpoint_History_Classification.csv',[{'Field':e['Field'],'Historical_Audit_Index':e['Historical_Index'],'Current_Audit_Index':e['Current_Index'],'Original_Audit_Path':ap['Path'],'Original_Audit_SHA256':ap['SHA256'],'Checkpoint_Path':e['Current_Checkpoint']['Path'],'Historical_Recorded_SHA256':e['Historical']['Recorded_Checkpoint']['SHA256'],'Historical_Marker_Bytes_Verified':False,'Historical_Disposition':'HISTORICAL_SUPERSEDED_MARKER_REFERENCE','Current_SHA256':e['Current_Checkpoint']['SHA256'],'Identical_Payload_SHA256':e['Identical_Payload']['SHA256'],'Recovery_Receipt_Path':rp['Path'] if e['Recovery_Receipt'] else '', 'Recovery_Receipt_SHA256':rp['SHA256'] if e['Recovery_Receipt'] else '', 'Quarantine_Path':e['Recovery_Quarantine_Path'],'Classification_Basis':e['Classification_Basis'],'Earlier_Success_UTC':e['Journal_Chronology']['Earlier_Success']['UTC'],'Later_Success_UTC':e['Journal_Chronology']['Later_Success']['UTC'],'Earlier_Journal':e['Journal_Chronology']['Earlier_Success']['Journal'],'Later_Journal':e['Journal_Chronology']['Later_Success']['Journal'],'Full_Identity_SHA256':e['Journal_Chronology']['Later_Success']['Identity_SHA256']} for e in entries])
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
