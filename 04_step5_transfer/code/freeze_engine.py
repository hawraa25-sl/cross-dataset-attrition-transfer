"""Hash-pinned researcher freeze only. Standard library; no model-fitting code."""
from pathlib import Path
from datetime import datetime,timezone
import base64,csv,hashlib,io,json,uuid,zipfile,traceback

def h(data):return hashlib.sha256(data).hexdigest()
def sha(p):return h(Path(p).read_bytes())
def jb(x):return (json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n').encode('utf-8')
def require(ok,msg):
    if not ok:raise ValueError(msg)
def csvrows(data):return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
def csvbytes(rows,fields):
    out=io.StringIO(newline='');w=csv.DictWriter(out,fieldnames=fields,lineterminator='\n');w.writeheader();w.writerows(rows)
    return out.getvalue().encode('utf-8-sig')

class FreezeRun:
    def __init__(self,project,spec,embedded,engine_bytes,fixture=False):
        self.project=Path(project);self.gov=self.project/'02_transfer_governance'
        require(self.gov.is_dir(),'Existing governance folder missing: '+str(self.gov))
        self.spec=spec;self.embedded=embedded;self.fixture=fixture
        self.id='STEP5_FREEZE_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'_'+uuid.uuid4().hex[:8]
        self.folder=self.gov/self.id;self.folder.mkdir(exist_ok=False)
        self.receipt=self.gov/('Step5_Specification_Freeze_Receipt_20261108_'+self.id.rsplit('_',1)[1]+'.json')
        self.protected={};self.bindings=[];self.artifacts=[];self.results={};self.verified=False;self.failed=False
        self.write('code/freeze_engine.py',engine_bytes)
        self.write('code/Freeze_Specification.json',jb(spec))
        require(h(engine_bytes)==spec['Engine_SHA256'],'Delivered freeze code hash mismatch')
        self.save('Freeze_Run_Started.json',{'Run_ID':self.id,'Status':'NOT_COMPLETE','Decision_Date':'2026-11-08','Date_Precision':'DAY',
            'Run_Created_At_UTC':self.now(),'Runtime':'LOCAL_FIXTURE' if fixture else 'ACTUAL_GOOGLE_COLAB','Training_Started':False,'Inputs_Preserved':True})
    def now(self):return datetime.now(timezone.utc).isoformat()
    def write(self,relative,data):
        p=self.folder/relative;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write(data)
        return p
    def save(self,relative,x):return self.write(relative,jb(x))
    def ref(self,p):return {'Exact_Path':str(p),'SHA256':sha(p)}
    def exact_path(self,record):
        # Exact recorded path only. Test rebasing is explicitly fixture-only.
        if self.fixture and record['Path'] in self.spec.get('Fixture_Path_Map',{}):return Path(self.spec['Fixture_Path_Map'][record['Path']])
        return Path(record['Path'])
    def read_live(self,role,record):
        p=self.exact_path(record);require(p.is_file(),f'Missing required exact file for {role}: {p}; expected SHA256={record["SHA256"]}. No older-version or filename-search fallback.')
        data=p.read_bytes();observed=h(data)
        require(observed==record['SHA256'],f'Identity conflict {role}: {p}; recorded={record["SHA256"]}; observed={observed}. Preserve and investigate; do not change the pin to force a match.')
        self.protected[str(p)]=observed
        self.bindings.append({'Role':role,'Original_Exact_Path':str(p),'Recorded_Original_Path':record['Path'],'Recorded_SHA256':record['SHA256'],
            'Observed_SHA256':observed,'Source_Mode':'LIVE_EXACT_PATH','Verification':'MATCH'})
        return data
    def step(self,name,fn):
        require(name not in self.results,'Stage already executed. Start a new run from Cell1 to retry.')
        try:
            require(not self.failed,'A prior freeze stage failed. Start a fresh run after resolving it.')
            observed=fn();status='PASS'
        except Exception as exc:
            self.failed=True;status='FAIL';observed={'Reason':str(exc),'Traceback':traceback.format_exc()}
        p=self.save('verification/'+name+'.json',{'Stage':name,'Status':status,'Observed':observed,'Observed_At_UTC':self.now()})
        self.results[name]={'Status':status,'Evidence':self.ref(p)}
        print(name,status,observed.get('Reason','') if isinstance(observed,dict) else '')
        return status

    def verify_sources(self):
        require(self.fixture or ('google.colab' in __import__('sys').modules and Path('/content/drive/MyDrive').is_dir()),'Run in Colab with mounted Drive')
        self.live={role:self.read_live(role,r) for role,r in self.spec['Live_Inputs'].items()}
        require(h(self.live['PLAN'])=='ad5985009d3fe90d5056a0709e795a763fee1d741114e1f498b16fc4b04889e7','Wrong v5 plan')
        summary=json.loads(self.live['D0_SUMMARY']);report=csvrows(self.live['D0_REPORT'])
        require(summary['D0_Status']=='PASS' and summary['Substantive_Model_Fits']==0,'Saved D0 evidence is not the reviewed passing run')
        require(summary['Runtime_Origin']=='ACTUAL_GOOGLE_COLAB','Wrong D0 execution origin')
        require(len(summary['Mandatory_Checks'])==17 and all(v=='PASS' for v in summary['Mandatory_Checks'].values()),'Not all mandatory saved D0 checks passed')
        require(all(r['Status']=='PASS' for r in report if r['Domain']=='D0_PRETRAINING'),'Saved D0 report conflicts with summary')
        require(all(r['Status']=='NOT_RUN' for r in report if r['Domain']=='LATER_MODELING_OR_FINAL'),'Later model/final execution state differs from reviewed D0')
        cross=csvrows(self.live['REGISTER_CROSSWALK']);require(len(cross)==7,'Seven register roles required')
        for r in cross:
            matching=[v for k,v in self.spec['Live_Inputs'].items() if k.startswith('GOV_REGISTER_') and v['Path']==r['Exact_Active_Successor_Path']]
            require(len(matching)==1 and matching[0]['SHA256']==r['Observed_SHA256'],'Register role/path/hash conflicts with exact reviewed crosswalk')
        seal=json.loads(self.live['HANDOFF_SEAL'])
        require(seal['Files']['Approval/Dr_Ali_Acceptance_Verbatim_20261104.txt']==self.spec['Doctor_Reply_SHA256'],'Doctor reply recorded seal pin conflicts')
        # Optional canonical copies are never overwritten. A conflicting existing file blocks.
        self.reviewed={}
        for name,record in self.spec['Embedded_Reviewed_Files'].items():
            b=base64.b64decode(self.embedded[name]);require(h(b)==record['SHA256'],'Embedded reviewed bytes changed: '+name)
            candidate=self.gov/name
            if candidate.is_file():
                actual=candidate.read_bytes();require(h(actual)==record['SHA256'],'Conflicting existing canonical reviewed file: '+str(candidate))
                self.protected[str(candidate)]=h(actual);mode='LIVE_CANONICAL_COPY_MATCHES_REVIEWED_BYTES';b=actual
            else:mode='EXACT_REVIEWED_BYTES_MATERIALIZED_IN_NEW_FREEZE_FOLDER'
            self.reviewed[name]=b
            self.bindings.append({'Role':record['Role'],'Original_Exact_Path':record['Reviewed_Origin_Path'],'Recorded_SHA256':record['SHA256'],
                'Observed_SHA256':h(b),'Source_Mode':mode,'Canonical_Drive_Path_Checked':str(candidate),'Canonical_Drive_File_Existed':candidate.is_file(),'Verification':'MATCH'})
        reply_path=self.exact_path({'Path':self.spec['Doctor_Live_Path']})
        if reply_path.is_file():
            b=reply_path.read_bytes();require(h(b)==self.spec['Doctor_Reply_SHA256'],'Live doctor reply differs from recorded seal: '+str(reply_path))
            self.protected[str(reply_path)]=h(b);self.doctor_mode='LIVE_EXACT_REPLY_MATCHES_RECORDED_SEAL'
        else:
            b=self.reviewed['Dr_Ali_Acceptance_Verbatim_20261104.txt'];self.doctor_mode='REVIEWED_VERBATIM_BYTES_MATCH_RECORDED_CURRENT_SEAL;LIVE_REPLY_PATH_NOT_PRESENT'
        require(h(b)==self.spec['Doctor_Reply_SHA256'],'Doctor reply bytes conflict')
        self.doctor_bytes=b
        return {'Live_Exact_Files_Verified':len(self.live),'Reviewed_Additional_Files':len(self.reviewed),'Plan_SHA256':h(self.live['PLAN']),
            'Doctor_Preservation_Mode':self.doctor_mode,'D0_Checks_Rerun':0,'Model_Fits':0}

    def prepare_snapshots(self):
        require(self.results.get('01_SOURCE_IDENTITIES',{}).get('Status')=='PASS','Source identities must pass first')
        for role,data in self.live.items():
            pin=self.spec['Live_Inputs'][role];name=Path(pin['Path']).name
            scientific=role=='PLAN' or role.startswith('GOV_REGISTER_')
            p=self.write(('frozen_specification/' if scientific else 'preserved_evidence/D0_and_handoff/')+name,data)
            if scientific:
                self.artifacts.append({'Role':role,'Original_Exact_Path':str(self.exact_path(pin)),'Recorded_Original_Path':pin['Path'],
                    'Recorded_SHA256':pin['SHA256'],'Observed_SHA256':h(data),'Frozen_Snapshot':self.ref(p),'Source_Mode':'LIVE_EXACT_PATH'})
        for name,data in self.reviewed.items():
            role=self.spec['Embedded_Reviewed_Files'][name]['Role']
            scientific=role in ['REVIEWED_ENVIRONMENT_REGISTER','REVIEWED_DECISION_REGISTER']
            p=self.write(('frozen_specification/' if scientific else 'preserved_evidence/reviewed_documentation/')+name,data)
            if scientific:self.artifacts.append({'Role':role,'Original_Exact_Path':self.spec['Embedded_Reviewed_Files'][name]['Reviewed_Origin_Path'],
                'Recorded_SHA256':self.spec['Embedded_Reviewed_Files'][name]['SHA256'],'Observed_SHA256':h(data),'Frozen_Snapshot':self.ref(p),
                'Source_Mode':next(r['Source_Mode'] for r in self.bindings if r['Role']==role)})
        require(len(self.artifacts)==10,'Expected exact v5 plus nine reviewed registers')
        self.reply=self.write('doctor_reply/Dr_Ali_Acceptance_Verbatim_20261104.txt',self.doctor_bytes)
        self.instruction=self.write('authority/Hawraa_Slaiman_Confirmation_20261108.txt',self.spec['User_Confirmation_Verbatim'].encode('utf-8'))
        self.implementation_instruction=self.write('authority/Colab_Implementation_Request_20261108.txt',self.spec['Colab_Instruction_Verbatim'].encode('utf-8'))
        self.save('Input_Identity_Bindings.json',self.bindings)
        for artifact in self.artifacts:require(sha(artifact['Frozen_Snapshot']['Exact_Path'])==artifact['Recorded_SHA256'],'Written frozen snapshot differs')
        return {'Specification_Artifacts':10,'Doctor_Reply_SHA256':sha(self.reply),'Reply_Text_Changed':False,'Existing_Files_Overwritten':0}

    def prepare_receipt(self):
        require(self.results.get('02_PRESERVED_SNAPSHOTS',{}).get('Status')=='PASS','Snapshot stage must pass')
        self.draft={
            'Receipt_ID':self.id,'Receipt_Type':'DATED_RESEARCHER_SPECIFICATION_FREEZE','Freeze_Status':'PENDING_VERIFICATION',
            'Finalized_By':'Hawraa Slaiman','Finalizer_Role':'Researcher','Finalization_Date':'2026-11-08','Decision_Date_Precision':'DAY','Exact_Decision_Time':'NOT_SUPPLIED',
            'Receipt_Generated_At_UTC':self.now(),'Generation_Time_Meaning':'System creation time; not the researcher’s exact decision time.',
            'Authority':'Explicit confirmation by Hawraa Slaiman in the supplied current chat instruction','User_Confirmation_Record':self.ref(self.instruction),
            'Colab_Implementation_Request':self.ref(self.implementation_instruction),'Plan_Reviewed_Desktop_Origin':self.spec['Plan_Reviewed_Desktop_Origin'],
            'Live_Selected_Plan_Path':str(self.exact_path(self.spec['Live_Inputs']['PLAN'])),'Selected_Plan_SHA256':h(self.live['PLAN']),
            'Frozen_Specification_Artifacts':self.artifacts,'Input_Identity_Bindings':self.ref(self.folder/'Input_Identity_Bindings.json'),
            'Doctor_Reply':{'Exact_Preserved_Text':self.ref(self.reply),'Original_Recorded_Path':self.spec['Doctor_Live_Path'],'Source_Mode':self.doctor_mode,
                'Recorded_Sealed_SHA256':self.spec['Doctor_Reply_SHA256'],'Reply_Date_As_Recorded':'2026-11-04','Evidence_Form':'USER_SUPPLIED_VERBATIM_TRANSCRIPTION',
                'Preserved_Original_Metadata':self.ref(self.folder/'preserved_evidence/reviewed_documentation/Supervisor_Acceptance_Transcription_20261104.json'),
                'Scope':'Step4 execution-governance amendment and proceeding to Step5. This v5 freeze is attributed to Hawraa Slaiman’s confirmation.',
                'Doctor_Signature_Added':False,'Doctor_Approval_Of_V5_Claimed':False,'Time_Metadata':'Supplied original clock/timezone fields preserved unchanged; no UTC conversion inferred.'},
            'Lifecycle_Transition':{'From':'NOT_ISSUED','To_After_Verification':'FROZEN_BY_RESEARCHER_CONFIRMATION','Effective_Date':'2026-11-08',
                'Historical_Wording':'No-freeze wording in unchanged plan/decision/progress snapshots records the pre-confirmation state. This additive receipt establishes the new lifecycle status without changing selected methods.'},
            'Phase_Status':{'Phase1':'COMPLETE_PLAN_AND_REGISTERS_FROZEN_AFTER_VERIFICATION','Phases2_5':'AWAITING_INDIVIDUAL_EVIDENCE_REVIEW','Phases6_13':'NOT STARTED'},
            'Execution_Control':{'Training_Started':False,'Model_Fits':0,'D0_Checks_Rerun':0,'Model_Execution_Authorized_By_This_Receipt':False,
                'Next_Action':'Phase2 individual evidence review; do not train.'},
            'Preservation':'Original plan, registers, D0, doctor evidence, corrected inputs, Step4 work and original folds remain unchanged. Snapshots are exact copies, not revised methods.',
            'Receipt_Validity':'Authoritative only with matching Step5_Freeze_Commit.json and verified receipt SHA256. An uncommitted draft is not a completed freeze.',
            'Verification_Run_Folder':str(self.folder),'Runtime_Origin':'LOCAL_FIXTURE_NOT_A_REAL_FREEZE' if self.fixture else 'ACTUAL_GOOGLE_COLAB'}
        self.save('Step5_Freeze_Receipt_Draft.json',self.draft)
        return {'Draft_Only':True,'Final_Receipt_Path':str(self.receipt),'Final_Receipt_Not_Yet_Issued':True}

    def finalize(self):
        require(self.results.get('03_RECEIPT_DRAFT',{}).get('Status')=='PASS','Receipt draft required')
        checks=[]
        def check(name,condition,details):
            require(condition,name+': '+details);checks.append({'Check':name,'Status':'PASS','Observed':details})
        check('Exact v5 identity',h(self.live['PLAN'])==self.spec['Live_Inputs']['PLAN']['SHA256'],'Pinned ad5985…v5 bytes; no older plan selection')
        check('Named researcher and date',self.draft['Finalized_By']=='Hawraa Slaiman' and self.draft['Finalization_Date']=='2026-11-08','Explicit researcher confirmation; decision precision DAY')
        for a in self.artifacts:check('Snapshot '+a['Role'],sha(a['Frozen_Snapshot']['Exact_Path'])==a['Recorded_SHA256'],a['Frozen_Snapshot']['Exact_Path'])
        for p,expected in self.protected.items():check('Original unchanged',Path(p).is_file() and sha(p)==expected,p)
        check('Doctor exact sealed text',sha(self.reply)==self.spec['Doctor_Reply_SHA256'],'Exact UTF8 text unchanged; hash equals existing handoff seal')
        metadata=json.loads(self.reviewed['Supervisor_Acceptance_Transcription_20261104.json'])
        check('Doctor metadata preserved',metadata['Exact_Reply'].encode('utf-8')==self.reply.read_bytes(),'Original supplied metadata retained; no signature added')
        check('No model execution',self.draft['Execution_Control']['Model_Fits']==0 and not self.draft['Execution_Control']['Training_Started'],'No model or fitting-library code in this workflow')
        check('Saved draft readback',json.loads((self.folder/'Step5_Freeze_Receipt_Draft.json').read_bytes())==self.draft,'Draft serialization read back exactly')
        final=dict(self.draft);final['Freeze_Status']='FROZEN_BY_RESEARCHER_CONFIRMATION' if not self.fixture else 'LOCAL_FIXTURE_NOT_AN_ACTUAL_FREEZE'
        final['Phase_Status']=dict(final['Phase_Status'],Phase1='COMPLETE_PLAN_AND_REGISTERS_FROZEN')
        final['Receipt_Identity_Verification']='PASSED_READBACK_AND_SOURCE_PRESERVATION'
        with self.receipt.open('xb') as f:f.write(jb(final))
        check('Final receipt readback',json.loads(self.receipt.read_bytes())==final,str(self.receipt))
        receiptref=self.ref(self.receipt)
        # A versioned progress successor is additive. It cannot alter original phase rows.
        original=self.reviewed['Step5_Phase_Progress_Register.csv'];rows=csvrows(original);fields=list(rows[0]);before=json.loads(json.dumps(rows))
        require(len(rows)==13,'Expected exact thirteen-phase progress register')
        rows[0]['Status']='COMPLETE_PLAN_AND_REGISTERS_FROZEN'
        rows[0]['Preparation_Status']='Exact v5 and nine reviewed registers finalized by Hawraa Slaiman on 2026-11-08; dated verified receipt issued.'
        rows[0]['Work_Actually_Performed']+=' Explicit researcher confirmation and verified dated freeze receipt now complete Phase1 plan/register preparation.'
        rows[0]['Missing_Deliverables_Or_Review']='None for reviewed Phase1 plan/register and freeze documentation; Phases2–5 remain pending individual review.'
        rows[0]['Next_Action']='Phase2 individual evidence review. Do not train models.'
        refs=json.loads(rows[0]['Evidence_References_JSON']);refs.append(receiptref);rows[0]['Evidence_References_JSON']=json.dumps(refs,ensure_ascii=False)
        check('Other phases unchanged',rows[1:]==before[1:],'Phases2–5 pending review; Phases6–13 NOT STARTED')
        progress=self.write('Step5_Phase_Progress_Register_v2_Frozen_20261108.csv',csvbytes(rows,fields))
        check('Progress CSV readback',csvrows(progress.read_bytes())==rows,str(progress))
        report=self.save('verification/Step5_Freeze_Verification_Report.json',{'Status':'PASS','Checks':checks,'Receipt':receiptref,
            'Source_Identities':self.bindings,'Original_Files_Unchanged':True,'Model_Fits':0,'Successful_D0_Checks_Rerun':0,'Observed_At_UTC':self.now()})
        self.commit=self.save('Step5_Freeze_Commit.json',{'Status':'VERIFIED_RESEARCHER_FREEZE' if not self.fixture else 'LOCAL_FIXTURE_ONLY',
            'Receipt':receiptref,'Verification_Report':self.ref(report),'Progress_Successor':self.ref(progress),'Frozen_Artifacts':self.artifacts,
            'Finalized_By':'Hawraa Slaiman','Finalization_Date':'2026-11-08','Training_Started':False})
        for item in [receiptref,self.ref(report),self.ref(progress)]:require(sha(item['Exact_Path'])==item['SHA256'],'Commit identity readback failed')
        self.verified=True;self.final=final;self.progress=progress
        return {'Receipt':receiptref,'Verification_Report':self.ref(report),'Commit':self.ref(self.commit),'Observed_Checks':len(checks),'Training_Started':False}

    def package_and_show(self):
        if self.failed or not self.verified:
            print('FREEZE NOT COMPLETE. No model execution. Resolve the recorded stage failure and start a new run.')
            print('Run folder:',self.folder)
            print('A draft or uncommitted receipt is not a valid freeze. Inspect verification/*.json.')
            return None
        commit=json.loads(self.commit.read_bytes())
        for key in ['Receipt','Verification_Report','Progress_Successor']:
            r=commit[key];require(sha(r['Exact_Path'])==r['SHA256'],'Committed artifact changed: '+r['Exact_Path'])
        for a in commit['Frozen_Artifacts']:
            r=a['Frozen_Snapshot'];require(sha(r['Exact_Path'])==r['SHA256']==a['Recorded_SHA256'],'Frozen snapshot changed: '+r['Exact_Path'])
        require(sha(self.reply)==self.spec['Doctor_Reply_SHA256'],'Preserved doctor reply changed')
        for p,expected in self.protected.items():require(sha(p)==expected,'Original file changed before package readback: '+p)
        if getattr(self,'package_verified',False):
            require(sha(self.zip_path)==self.package_hash,'Existing review ZIP changed')
            print('Existing verified freeze receipt:',self.receipt,'\nReview ZIP:',self.zip_path);return self.zip_path
        candidates=[self.receipt]+[p for p in self.folder.rglob('*') if p.is_file()]
        members=[{'Exact_Path':str(p),'Archive_Member':p.name if p==self.receipt else self.id+'/'+p.relative_to(self.folder).as_posix(),'SHA256':sha(p)} for p in candidates]
        manifest=self.save('Freeze_Package_Member_Manifest.json',{'Files':members,'ZIP_Outside_Freeze_Folder':True,'Employee_Datasets_Included':False})
        self.zip_path=self.gov/(self.id+'_Review.zip')
        with zipfile.ZipFile(self.zip_path,'x',zipfile.ZIP_DEFLATED) as z:
            for r in members:z.write(r['Exact_Path'],r['Archive_Member'])
            z.write(manifest,self.id+'/Freeze_Package_Member_Manifest.json')
        with zipfile.ZipFile(self.zip_path) as z:
            require(z.testzip() is None,'ZIP CRC failed')
            for r in members:require(h(z.read(r['Archive_Member']))==r['SHA256'],'ZIP member hash mismatch')
        seal=self.gov/(self.id+'_Review.zip.sha256.json')
        with seal.open('xb') as f:f.write(jb({'ZIP':self.ref(self.zip_path),'Member_Manifest':self.ref(manifest),'ZIP_CRC':'PASS','Member_Hashes':'ALL_MATCH'}))
        self.package_hash=sha(self.zip_path);self.package_verified=True
        print('\nFREEZE VERIFIED' if not self.fixture else '\nLOCAL FIXTURE ONLY — NO ACTUAL FREEZE')
        print('Finalized by: Hawraa Slaiman; 8 November 2026; day precision.')
        print('Exact v5 + nine reviewed registers preserved and hash pinned. Doctor reply preserved verbatim; no signature added.')
        print('Phase1 plan/register preparation complete. Phases2–5 await individual review. Phases6–13 NOT STARTED.')
        print('TRAINING NOT STARTED. NO MODEL FITS. No successful D0 checks rerun.')
        print('Receipt:',self.receipt,'\nReceipt SHA256:',sha(self.receipt),'\nCommit:',self.commit,'\nProgress successor:',self.progress)
        print('Review ZIP:',self.zip_path,'\nZIP SHA256:',sha(self.zip_path),'\nZIP seal:',seal)
        return self.zip_path
