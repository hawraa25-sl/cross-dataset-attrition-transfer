"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis."""
import sys,os,json,hashlib,traceback
from pathlib import Path
if __name__=='__main__':
    sys.dont_write_bytecode=True
    request=Path(sys.argv[1]);b=request.read_bytes()
    if hashlib.sha256(b).hexdigest()!=sys.argv[2]:raise ValueError('S6 launch request identity differs')
    q=json.loads(b)
    for k in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[k]='1'
    for name,p in q['Code'].items():
        if hashlib.sha256(Path(p['Path']).read_bytes()).hexdigest()!=p['SHA256']:raise ValueError('S6 executable changed '+name)
    sys.path.insert(0,str(Path(q['Code']['supplementary_s6_gate_v1.py']['Path']).parent))
    from supplementary_s6_gate_v1 import S6
    q['Configuration']['Launch_Request']={'Path':str(request),'SHA256':sys.argv[2]}
    gate=S6(q['Configuration'],q['Code'])
    try:ok=gate.run()
    except Exception:
        traceback.print_exc();sys.exit(3)
    sys.exit(0 if ok else 2)
