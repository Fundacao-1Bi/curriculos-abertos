#!/usr/bin/env python3
"""Bounded inventory for one reviewed failure before receipt claim.

This is not a general missing-journal exception.  The caller must opt in, and
the exact run and immutable watchdog/completion proofs below must match.
Nothing is deleted or written by this program.
"""
import hashlib,json,os,stat,sys
from pathlib import Path

RUN='qa-reviewed-to-3a82cb37-3727-48fa-af80-76d59e64309d'
PIPELINE='1d404d39abb9cdb91083f23c864735d01d080689c831f0ebcef4326b8d0bb31e'
PROOFS={
 'command-08e7c34f-9986-4517-ae62-cbe945b9bcda.result.json':'c28c16e1fd1b39fd8a729d18f160709ab397adf2cc48d006053a9cec3e00b03c',
 'command-08e7c34f-9986-4517-ae62-cbe945b9bcda.child.json':'12797e64e78d5d0b02b701db5671cc51b5883bb44789e202214b6a16b76b51b3',
 'command-08e7c34f-9986-4517-ae62-cbe945b9bcda.ready.json':'85fd9dc9d8eb2080b4fc6a9cc958f47da82a69036e7ab452b7bc1ae6cae74ff9',
 'completion-ca9ddfd7-2328-43b7-a5a6-b7b7c603b7af.json':'575987956e0e26c60902723bed20b621f59fbae971a1a8b69f757a0ad650e8fc',
}
PYC={
 'qa_reviewed_to_worker.cpython-311.pyc':'655b5eaa4b3d90a3444a2cee3cf189b72f40c15d0107fadea66beebd36d1f98a',
 'receipt_claim.cpython-311.pyc':'25238cd6ca259f7bb9f1a5150da9116fc57312c10ab3e1232ab41629ebd458f6',
 'receipt_workspace.cpython-311.pyc':'340f2018e5bb423f5e300ee0b2ec0950369a47e3276a63ca65518fb5f6cab7fe',
 'validate_artifact.cpython-311.pyc':'c6227c573dab5ce015e636a46c9178f6dfa27cf2cfaf6f6ae5e396818d4ce8b6',
}

def require(value,message):
 if not value:raise ValueError(message)

def sha_fd(fd):
 digest=hashlib.sha256()
 while True:
  chunk=os.read(fd,1024*1024)
  if not chunk:break
  digest.update(chunk)
 return digest.hexdigest()

def inspect_tree(fd,declared,pyc):
 """Inventory all child files using dirfds; reject unknown or changed paths."""
 seen={}; extras=[]
 def walk(dfd,prefix):
  for name in sorted(os.listdir(dfd)):
   require(name not in ('.','..') and '/' not in name,'bad entry')
   rel=f'{prefix}/{name}' if prefix else name
   s=os.stat(name,dir_fd=dfd,follow_symlinks=False)
   require(not stat.S_ISLNK(s.st_mode),'symlink in workspace')
   directory=stat.S_ISDIR(s.st_mode); require(directory or stat.S_ISREG(s.st_mode),'unexpected type')
   flags=os.O_RDONLY|os.O_NOFOLLOW|(os.O_DIRECTORY if directory else 0)
   child=os.open(name,flags,dir_fd=dfd)
   try:
    first=os.fstat(child); require((first.st_dev,first.st_ino)==(s.st_dev,s.st_ino),'entry changed before open')
    known=declared.get(rel)
    is_cache=rel=='pipeline/__pycache__' or rel.startswith('pipeline/__pycache__/')
    require(known is not None or is_cache,'unregistered workspace entry')
    if known:
     require((known['kind']=='reviewed-input-directory')==directory,'input type changed')
     if not directory:
      require(first.st_size==known['bytes'] and sha_fd(child)==known['sha256'],'input bytes changed')
    elif directory:
     require(rel=='pipeline/__pycache__','unexpected cache directory')
    else:
     leaf=rel.removeprefix('pipeline/__pycache__/')
     require(leaf in pyc and sha_fd(child)==pyc[leaf],'unexpected or changed cache file')
    if directory:walk(child,rel)
    last=os.fstat(child); again=os.stat(name,dir_fd=dfd,follow_symlinks=False)
    require((first.st_dev,first.st_ino,first.st_size,first.st_mtime_ns,first.st_ctime_ns)==(last.st_dev,last.st_ino,last.st_size,last.st_mtime_ns,last.st_ctime_ns) and (again.st_dev,again.st_ino)==(first.st_dev,first.st_ino),'entry changed during inventory')
    seen[rel]=True
    if is_cache:
     extras.append({'path':rel,'type':'directory' if directory else 'file','size':first.st_size,'dev':str(first.st_dev),'ino':str(first.st_ino),'mtime_ns':str(first.st_mtime_ns),'ctime_ns':str(first.st_ctime_ns),'sha256':'' if directory else pyc[leaf]})
   finally:os.close(child)
 walk(fd,'')
 require(set(declared)==set(seen)-{r['path'] for r in extras},'declared input missing')
 require({r['path'] for r in extras}=={'pipeline/__pycache__',*(f'pipeline/__pycache__/{n}' for n in pyc)},'cache inventory differs')
 return extras

def validate_completion(completion,request):
 require(isinstance(completion,dict) and completion.get('id')==RUN and completion.get('status')=='failed','completion identity differs')
 resources=completion.get('resources');require(isinstance(resources,list),'completion resources missing')
 workspaces=[r for r in resources if r.get('kind')=='receipt-workspace']
 require(len(workspaces)==1 and workspaces[0].get('status')=='created' and workspaces[0].get('owned') is True and workspaces[0].get('disposition')=='retain' and workspaces[0].get('metadata',{}).get('device')==request['device'] and workspaces[0].get('metadata',{}).get('inode')==request['inode'],'workspace differs from completion')
 completed_inputs=[]
 for row in resources:
  if row.get('kind') not in ('reviewed-input-file','reviewed-input-directory'):continue
  require(row.get('owned') is True and row.get('disposition')=='retain' and row.get('status')=='retained','completion input not retained')
  completed_inputs.append({'kind':row['kind'],'path':row.get('path'),'bytes':row.get('metadata',{}).get('bytes'),'sha256':row.get('metadata',{}).get('sha256')})
 require(completed_inputs==request['inputs'],'inputs differ from completion')

def adjudicate(request):
 root=Path(request['root']); require(root.is_absolute() and root.resolve()==root,'unsafe root')
 # A crash after the ledger was retained but before the lease was released
 # may be retried.  The same pinned phase proofs and complete tree are still
 # required, and the executor compares any previously observed resources.
 require(request['run_id']==RUN and request['status'] in ('failed','retained') and request['pipeline_sha256']==PIPELINE,'wrong run or pipeline')
 flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW; fds=[]
 def od(name,parent=None):
  fd=os.open(name,flags,dir_fd=parent);fds.append(fd);return fd
 try:
  rootfd=od(str(root)); varfd=od('var',rootfd); jobsfd=od('jobs',varfd); runfd=od(RUN,jobsfd); childfd=od('receipt-workspace',runfd)
  child=os.fstat(childfd); require(str(child.st_dev)==request['device'] and str(child.st_ino)==request['inode'] and child.st_uid==os.geteuid() and stat.S_IMODE(child.st_mode)==0o700,'workspace identity differs')
  require('receipt-intent.json' not in os.listdir(runfd) and not any(n.startswith('receipt-template-') for n in os.listdir(runfd)),'journal or template exists')
  completion=None
  for name,expected in PROOFS.items():
   fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=runfd)
   try:
    s=os.fstat(fd);require(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o600 and sha_fd(fd)==expected,'phase proof differs')
    if name.startswith('completion-'):
     os.lseek(fd,0,os.SEEK_SET); chunks=[]
     while True:
      chunk=os.read(fd,65536)
      if not chunk:break
      chunks.append(chunk)
     data=b''.join(chunks);after=os.fstat(fd)
     require(len(data)==s.st_size and hashlib.sha256(data).hexdigest()==expected and (after.st_size,after.st_mtime_ns,after.st_ctime_ns)==(s.st_size,s.st_mtime_ns,s.st_ctime_ns),'completion changed while reading')
     completion=json.loads(data)
   finally:os.close(fd)
  validate_completion(completion,request)
  declared={}
  for row in request['inputs']:
   path=Path(row['path']);prefix=root/'var/jobs'/RUN/'receipt-workspace'
   require(path.is_absolute() and path.is_relative_to(prefix),'input outside workspace')
   rel=path.relative_to(prefix).as_posix();require(rel not in declared,'duplicate input')
   declared[rel]=row
  extras=inspect_tree(childfd,declared,PYC)
  for parent,name,fd in [(None,str(root),rootfd),(rootfd,'var',varfd),(varfd,'jobs',jobsfd),(jobsfd,RUN,runfd),(runfd,'receipt-workspace',childfd)]:
   s=os.stat(name,dir_fd=parent,follow_symlinks=False);cur=os.fstat(fd);require(stat.S_ISDIR(s.st_mode) and (s.st_dev,s.st_ino)==(cur.st_dev,cur.st_ino),'workspace chain changed')
  return extras
 finally:
  for fd in reversed(fds):os.close(fd)

if __name__=='__main__':
 try:print(json.dumps({'resources':adjudicate(json.load(sys.stdin))},sort_keys=True))
 except Exception as exc:print(type(exc).__name__+': '+str(exc),file=sys.stderr);sys.exit(1)
