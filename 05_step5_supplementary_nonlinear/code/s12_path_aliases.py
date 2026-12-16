"""Exact evidence aliases and conservative verification-ledger migration."""
from s12_evidence import *
from s12_relocation_aliases import resolve_relocation
REGISTRY={'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Transfer_Analysis_Plan_v3_Decisions_Recorded_Draft_20261116.docx': {'SHA256': '2cabaac8e999cd14b767d43fdf4f853e042362f5619f87402f7df1618a1ef0af', 'Name': 'Supplementary_Nonlinear_Transfer_Analysis_Plan_v3_Decisions_Recorded_Draft_20261116.docx', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Decision_Record_v1_20261116.json': {'SHA256': 'bd00050e746b6ff439eee818cf0fa1cf0e3d2786a059e70f84341f7cb5f637c2', 'Name': 'Supplementary_Nonlinear_Decision_Record_v1_20261116.json', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Experiment_Register_v1.csv': {'SHA256': '81c2ccbfb506b934e345d9bc3409a1d70622f21ac1a23bc8f57060b9ed0fd3ba', 'Name': 'Supplementary_Nonlinear_Experiment_Register_v1.csv', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Hyperparameter_Register_v1.csv': {'SHA256': 'bcf7bf6e7c552c17dafc3c187c7f4850e0f859c2a2d4a44e632eabe51e7cad39', 'Name': 'Supplementary_Nonlinear_Hyperparameter_Register_v1.csv', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Seed_Register_v1.csv': {'SHA256': '713bcbcee78ad2f3241ae70e966f1d0b6cbedf006ba3ccd5f866a55af65b93a6', 'Name': 'Supplementary_Nonlinear_Seed_Register_v1.csv', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Verification_Plan_v1.csv': {'SHA256': '8c1f169d878ef41478bbb6c4de526e20544953844666c5d8c1ca1cb08f4aa9f8', 'Name': 'Supplementary_Nonlinear_Verification_Plan_v1.csv', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Draft_Consistency_Report_v1_20261116.json': {'SHA256': '5c534e8b5ce05088780ef045dddaa103da8eec307047a774783cd563cc77a1f0', 'Name': 'Supplementary_Nonlinear_Draft_Consistency_Report_v1_20261116.json', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Accepted_Draft_20261116\\Supplementary_Nonlinear_Draft_File_Inventory_v1_20261116.csv': {'SHA256': '37b8912722b79639fe2503dec77ba6ff629ae6f5b40e662503b8720d1da46d6b', 'Name': 'Supplementary_Nonlinear_Draft_File_Inventory_v1_20261116.csv', 'Kind': 'S2_SELECTED_SOURCE'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Draft_20261116\\Supplementary_Nonlinear_Transfer_Analysis_Plan_v1.docx': {'SHA256': '778a219e2053374ab65586a775eb87a82fc7a2ec24d49ae186af08b923486ef0', 'Name': 'Supplementary_Nonlinear_Transfer_Analysis_Plan_v1.docx', 'Kind': 'HISTORICAL_DRAFT_ONLY'}, 'C:\\Users\\user\\OneDrive\\Documents\\New project\\Supplementary_Nonlinear_Draft_20261116\\Supplementary_Nonlinear_Transfer_Analysis_Plan_v2_Revised_Draft_20261116.docx': {'SHA256': 'eb288ef7720c5c9f7c3d12437680de9c4a83983477bc6789a489fc7a19a08021', 'Name': 'Supplementary_Nonlinear_Transfer_Analysis_Plan_v2_Revised_Draft_20261116.docx', 'Kind': 'HISTORICAL_DRAFT_ONLY'}}
S2_SOURCE_HASHES={'Supplementary_Nonlinear_Transfer_Analysis_Plan_v3_Decisions_Recorded_Draft_20261116.docx': '2cabaac8e999cd14b767d43fdf4f853e042362f5619f87402f7df1618a1ef0af', 'Supplementary_Nonlinear_Decision_Record_v1_20261116.json': 'bd00050e746b6ff439eee818cf0fa1cf0e3d2786a059e70f84341f7cb5f637c2', 'Supplementary_Nonlinear_Experiment_Register_v1.csv': '81c2ccbfb506b934e345d9bc3409a1d70622f21ac1a23bc8f57060b9ed0fd3ba', 'Supplementary_Nonlinear_Hyperparameter_Register_v1.csv': 'bcf7bf6e7c552c17dafc3c187c7f4850e0f859c2a2d4a44e632eabe51e7cad39', 'Supplementary_Nonlinear_Seed_Register_v1.csv': '713bcbcee78ad2f3241ae70e966f1d0b6cbedf006ba3ccd5f866a55af65b93a6', 'Supplementary_Nonlinear_Verification_Plan_v1.csv': '8c1f169d878ef41478bbb6c4de526e20544953844666c5d8c1ca1cb08f4aa9f8', 'Supplementary_Nonlinear_Draft_Consistency_Report_v1_20261116.json': '5c534e8b5ce05088780ef045dddaa103da8eec307047a774783cd563cc77a1f0', 'Supplementary_Nonlinear_Draft_File_Inventory_v1_20261116.csv': '37b8912722b79639fe2503dec77ba6ff629ae6f5b40e662503b8720d1da46d6b'}

def stage_windows_aliases(out,historical_blobs):
 out=Path(out);root=out.parent.parent;selected=root/'01_governance/S2_SCIENTIFIC_20261118T205950887139Z_6116e6ba/selected_sources'
 package={'Path':str(root/'01_governance/Supplementary_Nonlinear_S2_Draft_Package_20261116.zip'),'SHA256':'aa25219685609de54003f8aa349ab7c9a089ccd7819d212294bdbc0e24c73151'}
 with zipfile.ZipFile(io.BytesIO(read(package))) as z:
  need(len(z.namelist())==len(set(z.namelist())) and set(z.namelist())==set(S2_SOURCE_HASHES) and z.testzip() is None,'Unexpected original S2 source package')
  for n,h in S2_SOURCE_HASHES.items():need(hb(z.read(n))==h,'Changed S2 package member '+n)
 aliases=[]
 for windows,r in sorted(REGISTRY.items()):
  original={'Path':windows,'SHA256':r['SHA256']}
  if r['Kind']=='S2_SELECTED_SOURCE':target={'Path':str(selected/r['Name']),'SHA256':r['SHA256']};read(target);target=pin(target['Path'])
  else:
   raw=historical_blobs[r['Name']];need(hb(raw)==r['SHA256'],'Historical draft byte identity differs');target=put(out/'historical_draft_snapshots'/r['Name'],raw)
  need(target['SHA256']==original['SHA256'],'Alias changes expected digest')
  aliases.append({'Recorded_Reference':original,'Drive_Target':target,'Kind':r['Kind'],'Match':'EXACT_SHA256','Original_Record_Changed':False,'Historical_Draft_Is_Current_Plan':False,'S2_Source_Package':package})
 dp={'Path':str(selected/'Supplementary_Nonlinear_Decision_Record_v1_20261116.json'),'SHA256':'bd00050e746b6ff439eee818cf0fa1cf0e3d2786a059e70f84341f7cb5f637c2'};d=obj(dp)
 matches=[a for a in aliases if a['Recorded_Reference']==d['Plan']];need(len(matches)==1 and matches[0]['Drive_Target']['SHA256']=='2cabaac8e999cd14b767d43fdf4f853e042362f5619f87402f7df1618a1ef0af','Required plan alias differs')
 for source in [dp,{'Path':str(selected/'Supplementary_Nonlinear_Draft_Consistency_Report_v1_20261116.json'),'SHA256':S2_SOURCE_HASHES['Supplementary_Nonlinear_Draft_Consistency_Report_v1_20261116.json']}]:
  for role,p in pins(obj(source)):
   if not p['Path'].startswith('/content/drive/MyDrive/'):
    need(any(a['Recorded_Reference']==p for a in aliases),'Unmapped S2 reference '+p['Path'])
 receipt=save(out/'S12_Windows_Evidence_Alias_Receipt.json',{'Analysis_Label':LABEL,'Aliases':aliases,'Governing_Plan':matches[0],'Governing_Decision':dp,'Original_S2_Package':package,'Original_Historical_Drafts_Preserved':True,'Scientific_Methods_Changed':False,'Training_Performed':False})
 cross=table(out/'S12_Windows_Evidence_Path_Aliases.csv',[{'Recorded_Path':a['Recorded_Reference']['Path'],'Expected_SHA256':a['Recorded_Reference']['SHA256'],'Drive_Path':a['Drive_Target']['Path'],'Observed_SHA256':a['Drive_Target']['SHA256'],'Kind':a['Kind'],'Status':'EXACT_BYTES_VERIFIED'} for a in aliases]);return aliases,receipt,cross

def resolve_windows(o,p):
 if p['Path'].startswith('/content/drive/MyDrive/'):return p
 aa=[a for a in o.cfg.get('Evidence_Path_Aliases',[]) if a['Recorded_Reference']=={'Path':p['Path'],'SHA256':p['SHA256']}]
 if not aa:return p
 need(len(aa)==1,'Ambiguous Windows evidence alias');a=aa[0];r=REGISTRY.get(p['Path']);need(r and r['SHA256']==p['SHA256'] and a['Drive_Target']['SHA256']==p['SHA256'],'Unregistered evidence alias')
 selected=o.root/'01_governance/S2_SCIENTIFIC_20261118T205950887139Z_6116e6ba/selected_sources'
 target=Path(a['Drive_Target']['Path']);expected=selected/r['Name'] if r['Kind']=='S2_SELECTED_SOURCE' else o.out/'historical_draft_snapshots'/r['Name'];need(target==expected,'Unexpected evidence alias destination')
 read(a['Drive_Target']);return a['Drive_Target']

def imported_observations(o,add,known,seq,ledger):
 source=o.cfg.get('Prior_Verification_Ledger');cache={};newedges=[]
 if not source:return cache,seq
 configuration=obj(source['Configuration']);need(configuration['Run_ID']==source.get('Expected_Predecessor_Run_ID','S12_FINAL_20261124_v5_journalhistory'),'Wrong predecessor ledger run')
 for cp in source['Chunks']:
  c=json.loads(gzip.decompress(read(cp)));need(c['Configuration_SHA256']==source['Configuration']['SHA256'],'Predecessor ledger/config identity differs')
  for r in c['Discovered']:
   added=add(r['Role'],r,r['Referenced_By'])
   if added is not None:newedges.append(added)
  for r in c['Verified']:
   resolved=resolve_relocation(o,r)
   if resolved['Path']!=r['Path']:r={**r,'Path':resolved['Path'],'Original_Recorded_Path':r['Path']}
   if r['Path'] not in known:
    added=add(r['Role'],r,r.get('Referenced_By',''))
    if added is not None:newedges.append(added)
   need(r['Path'] in known and known[r['Path']]['SHA256']==r['SHA256'],'Predecessor verified observation has no matching discovered identity')
   cache[r['Path']]={**r,'Original_Observation_Chunk':cp}
 if seq==0:
  put(ledger/'000000.json.gz',gzip.compress(jb({'Configuration_SHA256':o.identity,'Verified':[],'Discovered':newedges,'Import_Receipt':o.cfg['Prior_Verification_Ledger_Receipt'],'Policy':'Old observations are candidates only. Fresh exact SHA256 equality is required before they become verified under this run.'}),mtime=0));seq=1
 print('Preserved predecessor observations:',len(cache),'| discovered graph imported; each candidate requires current-byte hash equality before reuse.',flush=True);return cache,seq
