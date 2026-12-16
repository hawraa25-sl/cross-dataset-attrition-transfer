from pathlib import Path
import json,hashlib,types
def hashfile(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
class RelocatedPaths:
 def __init__(self,config_path,expected_config_sha256,require_release=True):
  b=Path(config_path).read_bytes()
  if hashlib.sha256(b).hexdigest()!=expected_config_sha256:raise ValueError('Relocation configuration identity mismatch')
  self.config=json.loads(b);self.old=self.config['Old_Root'];self.new=self.config['New_Root'];self.files={r['Relative_Path']:r for r in self.config['Files']}
  if require_release:
   receipt=json.loads(Path(self.config['Activation_Receipt']).read_bytes())
   if receipt['Status']!='VERIFIED_RELOCATION' or receipt['Active_Config_SHA256']!=expected_config_sha256:raise ValueError('Relocation is not released')
   report=Path(receipt['Verification_Report']['Path'])
   if hashfile(report)!=receipt['Verification_Report']['SHA256']:raise ValueError('Relocation verification report changed')
 def path(self,recorded_path):
  s=Path(recorded_path).as_posix().rstrip('/')
  if s==self.old:return Path(self.new)
  if s.startswith(self.old+'/'):return Path(self.new)/s[len(self.old)+1:]
  return Path(recorded_path)
 def verified(self,recorded_path,expected_sha256=None):
  p=self.path(recorded_path);s=p.as_posix();rel=s[len(self.new)+1:] if s.startswith(self.new+'/') else None
  if rel is not None:
   if rel not in self.files:raise ValueError('Unregistered relocated file: '+rel)
   registered=self.files[rel]['SHA256']
   if expected_sha256 and expected_sha256!=registered:raise ValueError('Recorded hash conflicts with relocation inventory')
   expected_sha256=registered
  if expected_sha256 and hashfile(p)!=expected_sha256:raise ValueError('Relocated file identity mismatch: '+str(p))
  if not p.exists():raise FileNotFoundError(str(p))
  return p
 def bind(self,obj):
  if getattr(obj,'_step5_relocation_id',None)==self.config['Relocation_ID']:return obj
  original=obj.path;resolver=self
  def mapped(instance,value):return resolver.path(original(value))
  obj.path=types.MethodType(mapped,obj);obj._step5_relocation_id=self.config['Relocation_ID'];return obj
 def install(self,namespace):
  attached=[]
  for name,obj in list(namespace.items()):
   if getattr(type(obj),'__name__','') in self.config['Supported_Consumer_Classes'] and callable(getattr(obj,'path',None)):
    self.bind(obj);attached.append(name)
  return attached
