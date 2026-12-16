"""Post-primary, hypothesis-driven supplementary model-family sensitivity analysis."""
import os,sys,json,hashlib,traceback
from pathlib import Path
if __name__=='__main__':
    sys.dont_write_bytecode=True
    request=Path(sys.argv[1]);raw=request.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sys.argv[2]:raise ValueError('Recovery launch-request hash differs')
    q=json.loads(raw)
    for key in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[key]='1'
    for name,pin in q['Code'].items():
        if hashlib.sha256(Path(pin['Path']).read_bytes()).hexdigest()!=pin['SHA256']:raise ValueError('Recovery executable identity differs '+name)
    sys.path.insert(0,str(Path(q['Code']['supplementary_s6_input_recovery_v1.py']['Path']).parent))
    import supplementary_s6_input_recovery_v1 as recovery
    q['Configuration']['Launch_Request']={'Path':str(request),'SHA256':sys.argv[2]}
    gate=recovery.make_class()(q['Configuration'],q['Code'])
    try:ok=gate.run()
    except Exception:traceback.print_exc();sys.exit(3)
    sys.exit(0 if ok else 2)
