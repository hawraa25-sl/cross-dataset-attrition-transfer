"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis.
Launch all S4 verification/native synthetic work in fresh Python subprocesses.
Notebook imports are not accepted as compatibility evidence.
"""
from pathlib import Path
from datetime import datetime,timezone
import json,hashlib,sys,os,uuid,subprocess,importlib.util,types

class S4FreshLauncher:
    def __init__(self,cfg,sources,installation_markers,predecessors):
        self.cfg=cfg;self.sources=sources;self.ready=False
        name='supplementary_s4_run_v1.py'
        key='s4_worker_parent_'+hashlib.sha256(sources[name].encode()).hexdigest()[:16]
        self.module=types.ModuleType(key);sys.modules[key]=self.module
        exec(compile(sources[name],name,'exec'),self.module.__dict__)
        self.r=self.module.S4Run(cfg,sources)
        self.transport=self.r.out.with_name(self.r.id+'_transport')
        self.transport.mkdir(exist_ok=True)
        self.installation_pins=[];migration=[]
        for path in installation_markers:
            p=Path(path);blob=p.read_bytes();record=json.loads(blob)
            pin=record['Install_Record']
            assert Path(pin['Path']).is_file() and self.module.filehash(pin['Path'])==pin['SHA256'],'Original installation evidence changed'
            original={'Path':str(p),'SHA256':self.module.hb(blob)}
            copy=self.r.put(self.r.out/'environment'/p.parent.name/'Restart_Required.json',blob)
            self.installation_pins.extend([original,pin])
            migration.append({'Original_Restart_Record':original,'Unchanged_Successor_Copy':copy,'Original_Installation':pin})
        assert migration,'No original restart/installation evidence'
        self.r.save(self.r.out/'Fresh_Worker_Execution_Provenance.json',{
            'Predecessor_Runs_Preserved':predecessors,'Current_Run':str(self.r.out),
            'Correction':'All S4 checks and native synthetic fits execute in freshly spawned Python interpreters; process birth and accepted imports must pass',
            'Installation_Evidence':migration,'Code_Identities':self.r.code_ids,
            'Scientific_Methods_Changed':False,'Parent_Notebook_Environment_Is_Not_Compatibility_Evidence':True,
            'Transport_Records':str(self.transport),'Freeze':'PENDING','Training_Release':False
        })
        print('Use the NEW worker cells only. Original failed runs are preserved.')
    def receipt(self):
        p=self.r.out/'S4_External_Delivery_Receipt.json'
        if not p.is_file():return None
        value=json.loads(p.read_bytes())
        assert value['Code_Identities']==self.r.code_ids,'Finalized worker code identity conflict'
        assert self.module.filehash(value['Review_ZIP']['Path'])==value['Review_ZIP']['SHA256'],'Finalized ZIP hash differs'
        return value
    def launch(self,action,**extra):
        done=self.receipt()
        if done is not None:
            print('Exact worker run already finalized; no additional process or fit launched.')
            return {'Return_Code':0 if done['S4_Complete'] else 2,'Reused_Finalized_Run':True}
        tag=datetime.now(timezone.utc).strftime('%H%M%S%f')+'_'+uuid.uuid4().hex[:8]
        request=self.transport/('R_'+tag+'.json')
        spawn=self.transport/('S_'+tag+'.json')
        q={'Analysis_Label':self.module.LABEL,'Action':action,'Configuration':self.cfg,'Run_ID':self.r.id,
           'Sources':{n:{'Path':str(p),'SHA256':self.r.code_ids[n]} for n,p in self.r.paths.items()},
           'Code_Identities':self.r.code_ids,'Parent_PID':os.getpid(),'Python_Executable':sys.executable,
           'Parent_Launch_UTC':datetime.now(timezone.utc).isoformat(),'Nonce':uuid.uuid4().hex,
           'Spawn_Receipt_Path':str(spawn),'Preserved_Installation_Evidence':self.installation_pins,**extra}
        blob=self.module.jb(q)
        with request.open('xb') as f:f.write(blob)
        cmd=[sys.executable,'-u',str(self.r.paths['supplementary_s4_fresh_worker_v1.py']),str(request),self.module.hb(blob)]
        print('Starting a fresh Python worker:',action,extra,flush=True)
        child=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                               encoding='utf-8',errors='replace')
        sp={'Analysis_Label':self.module.LABEL,'Request_SHA256':self.module.hb(blob),
            'Worker_PID':child.pid,'Parent_PID':os.getpid(),'Nonce':q['Nonce'],'Command':cmd,
            'Spawned_UTC':datetime.now(timezone.utc).isoformat()}
        with spawn.open('xb') as f:f.write(self.module.jb(sp))
        lines=[]
        try:
            for line in child.stdout:
                print(line,end='',flush=True);lines.append(line)
            rc=child.wait()
        finally:
            child.stdout.close()
        log=self.transport/('L_'+tag+'.txt')
        with log.open('x',encoding='utf-8',newline='') as f:f.write(''.join(lines))
        result={'Return_Code':rc,'Action':action,'Request':{'Path':str(request),'SHA256':self.module.hb(blob)},
                'Spawn_Receipt':{'Path':str(spawn),'SHA256':self.module.filehash(spawn)},
                'Worker_Log':{'Path':str(log),'SHA256':self.module.filehash(log)}}
        with (self.transport/('E_'+tag+'.json')).open('xb') as f:f.write(self.module.jb(result))
        print('WORKER EXIT:',rc,'| Log:',log,flush=True)
        if rc:print('STOP affected work. No failed check is treated as PASS; FINALIZE can preserve diagnostics.')
        return result
    def prepare(self):
        result=self.launch('PREPARE');self.ready=result['Return_Code']==0
        print('FRESH-WORKER AUTHORITY/ENVIRONMENT READY:',self.ready)
        return result
    def run_group(self,family,configuration):
        if not self.ready:
            print('BLOCKED: run the fresh-worker PREPARE cell and obtain READY True first.');return
        return self.launch('GROUP',Family=family,Feature_Configuration=configuration)
    def finish(self):
        result=self.launch('FINALIZE')
        delivery=self.receipt()
        if delivery:
            view=self.module.S4Run.__new__(self.module.S4Run);view.out=self.r.out
            view.display_receipt(delivery)  # Saved evidence only; no parent scientific imports/fits.
            print('Worker launch logs and post-packaging transport receipts:',self.transport)
            return delivery['Review_ZIP']
        print('No final receipt exists; inspect the exact worker log above. Completion remains false.')
        return None
