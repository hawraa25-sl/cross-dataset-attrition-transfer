"""Orchestrate saved-data analysis only; model/shap execution is absent."""
from stability_common import *
import stability_runtime as runtime
import subprocess

def setup(run):return runtime.environment(Path(run))
def execute(run,stage):
    run=Path(run);need(stage in ['units','summary','bootstrap','finish'],'Unregistered stability stage');integrity(run);er=read(run/'environment/Environment_Receipt.json');need(er['Status']=='PASS','Numeric environment not PASS');receipt=run/'reports'/('Stage_'+stage+'.json')
    if receipt.exists():
        previous=read(receipt);need(previous['Status']=='COMPUTED','Prior stage failed; start a new versioned run from Cell2')
        for ref in previous['Outputs']:check_file(ref)
        print('REUSED ANALYSIS STAGE:',stage,flush=True);return previous
    py=er['Python'];bootstrap="import runpy,sys;sys.path.insert(0,sys.argv[1]);sys.argv=sys.argv[2:];runpy.run_path(sys.argv[0],run_name='__main__')";runtime.command([py,'-I','-c',bootstrap,run/'code',run/'code/stability_engine.py','--run',run,'--stage',stage],run/'logs'/(stage+'.log'));r=read(receipt);need(r['Status']=='COMPUTED','Stability stage failed; inspect '+str(run/'logs'/(stage+'.log')));return r
