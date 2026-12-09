#!/usr/bin/env python3
"""Read receipt intent/resources using pinned dirfds; never mutates workspace."""
import hashlib,json,os,re,stat,sys
from pathlib import Path

class SnapshotError(Exception): pass

def snapshot(request):
 root=Path(request['root']); run=request['run_id']; owner=request['owner']; journals=request['journals']; processes=request['processes']; workspaces=request.get('workspaces',[])
 if not root.is_absolute() or root.resolve()!=root or not re.fullmatch(r'qa-[a-z0-9-]+',run):raise SnapshotError('invalid root or run id')
 flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW; fds=[]
 def open_dir(name,parent=None):
  fd=os.open(name,flags,dir_fd=parent);fds.append(fd);return fd
 def ident(fd):
  s=os.fstat(fd);return (str(s.st_dev),str(s.st_ino))
 def inspect_named(parent,name):
  try:s=os.stat(name,dir_fd=parent,follow_symlinks=False)
  except FileNotFoundError:return None
  if stat.S_ISLNK(s.st_mode) or not (stat.S_ISREG(s.st_mode) or stat.S_ISDIR(s.st_mode)):raise SnapshotError('untrusted resource type')
  return {'exists':True,'size':s.st_size,'type':'directory' if stat.S_ISDIR(s.st_mode) else 'file','dev':str(s.st_dev),'ino':str(s.st_ino),'mtime_ns':str(s.st_mtime_ns),'ctime_ns':str(s.st_ctime_ns)}
 def read_private(parent,name,with_hash=False):
  fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=parent)
  try:
   s=os.fstat(fd)
   if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_uid!=os.geteuid() or stat.S_IMODE(s.st_mode)!=0o600 or s.st_size>2_000_000:raise SnapshotError('untrusted private proof')
   chunks=[]
   while True:
    b=os.read(fd,65536)
    if not b:break
    chunks.append(b)
   data=b''.join(chunks); current=inspect_named(parent,name)
   if not current or (current['dev'],current['ino'])!=(str(s.st_dev),str(s.st_ino)):raise SnapshotError('proof identity changed')
   result=json.loads(data)
   return (result,hashlib.sha256(data).hexdigest()) if with_hash else result
  finally:os.close(fd)
 def inspect_output(parent,name):
  observed=inspect_named(parent,name)
  if observed is None or observed['type']!='file':return observed
  if observed['size']>512*1024*1024:raise SnapshotError('receipt output exceeds bounded hashing limit')
  fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=parent)
  try:
   before=os.fstat(fd)
   if (str(before.st_dev),str(before.st_ino))!=(observed['dev'],observed['ino']):raise SnapshotError('receipt output changed before hashing')
   digest=hashlib.sha256()
   while True:
    chunk=os.read(fd,1024*1024)
    if not chunk:break
    digest.update(chunk)
   after=os.fstat(fd);named=inspect_named(parent,name)
   if (before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns or before.st_ctime_ns!=after.st_ctime_ns
       or not named or (named['dev'],named['ino'])!=(observed['dev'],observed['ino'])):raise SnapshotError('receipt output changed while hashing')
   return {**observed,'sha256':digest.hexdigest()}
  finally:os.close(fd)
 try:
  rootfd=open_dir(root);varfd=open_dir('var',rootfd);jobsfd=open_dir('jobs',varfd);runfd=open_dir(run,jobsfd)
  anchors=[(None,str(root),rootfd),(rootfd,'var',varfd),(varfd,'jobs',jobsfd),(jobsfd,run,runfd)]
  bundlesfd=None
  output=[];seen=set()
  for journal in journals:
   name=journal['name']
   if not isinstance(name,str) or not name or '/' in name or name in ('.','..'):raise SnapshotError('bad journal name')
   if inspect_named(runfd,name) is None:
    for p in processes:
     for key in ('child','ready'):
      n=p.get(key)
      if n and inspect_named(runfd,n) is not None:raise SnapshotError('journal missing after watchdog start')
    continue
   intent,journal_sha256=read_private(runfd,name,with_hash=True); pub=intent.get('publication');plan_json=intent.get('plan_json')
   if (intent.get('schema') not in ('curriculos/receipt-intent-v2','curriculos/receipt-intent-v3','curriculos/receipt-intent-v4') or intent.get('run_id')!=run or not isinstance(pub,str) or not re.fullmatch(r'ca-[a-f0-9]{20}',pub)
       or not isinstance(plan_json,str) or hashlib.sha256(plan_json.encode()).hexdigest()!=intent.get('plan_sha256') or type(intent.get('owner_pid')) is not int or intent['owner_pid']<1):raise SnapshotError('invalid receipt intent')
   plan=json.loads(plan_json); sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
   from receipt_claim import _validate_plan
   expected=_validate_plan(plan)
   if plan.get('publication')!=pub or intent.get('directory')!=plan['directory'] or intent.get('paths')!=sorted(expected):raise SnapshotError('intent and plan paths differ')
   template_path=intent.get('template_path')
   if intent['schema'] in ('curriculos/receipt-intent-v3','curriculos/receipt-intent-v4'):
    prefix=f'var/jobs/{run}/receipt-template-'
    if not isinstance(template_path,str) or not template_path.startswith(prefix) or not re.fullmatch(r'[a-f0-9]{32}',template_path[len(prefix):]):raise SnapshotError('invalid private template path')
   elif template_path is not None:raise SnapshotError('unexpected legacy template path')
   reservation_path=intent.get('reservation_path')
   if reservation_path is not None and (not template_path or reservation_path!=template_path+'/reservation'):raise SnapshotError('invalid staged reservation path')
   matching=[]
   for p in processes:
    child,ready=p.get('child'),p.get('ready')
    if not child or not ready or inspect_named(runfd,child) is None or inspect_named(runfd,ready) is None:continue
    c,r=read_private(runfd,child),read_private(runfd,ready)
    if (c.get('schema')=='curriculos/qa-command-watchdog-v1' and r.get('schema')==c['schema'] and c.get('run_id')==run and r.get('run_id')==run
        and c.get('process',{}).get('pid')==intent['owner_pid'] and c.get('child_pid')==intent['owner_pid'] and c.get('process_group')==intent['owner_pid']
        and c.get('parent')==r.get('process') and r.get('parent')==owner and c.get('process',{}).get('host')==owner.get('host') and c.get('process',{}).get('start')):matching.append(c)
   if len(matching)!=1:raise SnapshotError('watchdog child identity missing or ambiguous')
   output_prefix=''; output_bundlesfd=None
   if intent['schema']=='curriculos/receipt-intent-v4':
    expected_workspace=f'var/jobs/{run}/receipt-workspace'
    workspace=intent.get('workspace')
    if not isinstance(workspace,dict) or workspace.get('path')!=expected_workspace:raise SnapshotError('invalid child workspace declaration')
    matches=[w for w in workspaces if w.get('path')==str(root/expected_workspace)]
    if len(matches)!=1:raise SnapshotError('child workspace not uniquely registered')
    registered=matches[0]
    if (registered.get('owned') is not True or registered.get('disposition')!='retain' or registered.get('status')!='created'
        or not isinstance(registered.get('device'),str) or not isinstance(registered.get('inode'),str)
        or workspace.get('device')!=registered['device'] or workspace.get('inode')!=registered['inode']):raise SnapshotError('child workspace identity missing')
    childfd=open_dir('receipt-workspace',runfd); child=os.fstat(childfd)
    if (str(child.st_dev),str(child.st_ino))!=(registered['device'],registered['inode']) or child.st_uid!=os.geteuid() or stat.S_IMODE(child.st_mode)!=0o700:raise SnapshotError('child workspace identity changed')
    childdatafd=open_dir('data',childfd);output_bundlesfd=open_dir('bundles',childdatafd)
    anchors.extend([(runfd,'receipt-workspace',childfd),(childfd,'data',childdatafd),(childdatafd,'bundles',output_bundlesfd)])
    output_prefix=expected_workspace+'/'
   else:
    if intent.get('workspace') is not None:raise SnapshotError('unexpected legacy workspace')
    if bundlesfd is None:
     datafd=open_dir('data',rootfd);bundlesfd=open_dir('bundles',datafd)
     anchors.extend([(rootfd,'data',datafd),(datafd,'bundles',bundlesfd)])
    output_bundlesfd=bundlesfd
   directory_name=pub; directory=inspect_named(output_bundlesfd,directory_name); bundlefd=None
   if directory:
    if directory['type']!='directory':raise SnapshotError('bundle path is not a directory')
    bundlefd=open_dir(directory_name,output_bundlesfd)
    if ident(bundlefd)!=(directory['dev'],directory['ino']):raise SnapshotError('bundle directory changed')
    allowed={Path(p).name for p in expected if Path(p).parent.as_posix()==plan['directory']}
    if set(os.listdir(bundlefd))-allowed:raise SnapshotError('unplanned bundle entries')
    anchors.append((output_bundlesfd,directory_name,bundlefd))
   missing={'exists':False,'size':0,'type':'missing','dev':None,'ino':None,'mtime_ns':None,'ctime_ns':None,'sha256':None}
   if template_path:
    if template_path in seen:raise SnapshotError('duplicate intent resource')
    seen.add(template_path); template_name=Path(template_path).name; template=inspect_named(runfd,template_name)
    if template:
     if template['type']!='directory':raise SnapshotError('private template is not a directory')
     templatefd=open_dir(template_name,runfd)
     info=os.fstat(templatefd);entries=os.listdir(templatefd)
     if ident(templatefd)!=(template['dev'],template['ino']) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:raise SnapshotError('private template changed')
     if entries:
      if not reservation_path or entries!=['reservation']:raise SnapshotError('unplanned entries in private template')
      staged=inspect_named(templatefd,'reservation')
      if not staged or staged['type']!='directory':raise SnapshotError('invalid staged directory')
      stagedfd=open_dir('reservation',templatefd); info=os.fstat(stagedfd)
      if ident(stagedfd)!=(staged['dev'],staged['ino']) or info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700 or os.listdir(stagedfd):raise SnapshotError('staged directory changed')
      anchors.append((templatefd,'reservation',stagedfd))
      output.append({'path':reservation_path,'publication':pub,'journal_sha256':journal_sha256,'plan_sha256':intent['plan_sha256'],'owner_pid':intent['owner_pid'],**staged})
     anchors.append((runfd,template_name,templatefd))
    output.append({'path':template_path,'publication':pub,'journal_sha256':journal_sha256,'plan_sha256':intent['plan_sha256'],'owner_pid':intent['owner_pid'],**(template or missing)})
   for path in [plan['directory'],*sorted(expected)]:
    full_path=output_prefix+path
    if full_path in seen:raise SnapshotError('duplicate intent resource')
    seen.add(full_path)
    if path==plan['directory']:observed=directory or missing
    elif Path(path).parent.as_posix()=='data/bundles':observed=inspect_output(output_bundlesfd,Path(path).name) or missing
    else:observed=(inspect_output(bundlefd,Path(path).name) if bundlefd is not None else None) or missing
    output.append({'path':full_path,'publication':pub,'journal_sha256':journal_sha256,'plan_sha256':intent['plan_sha256'],'owner_pid':intent['owner_pid'],**observed})
  # Confirm the still-open directory chain remains the named workspace chain.
  for parent,name,fd in anchors:
   s=os.stat(name,dir_fd=parent,follow_symlinks=False)
   if not stat.S_ISDIR(s.st_mode) or (str(s.st_dev),str(s.st_ino))!=ident(fd):raise SnapshotError('workspace directory changed')
  return output
 finally:
  for fd in reversed(fds):os.close(fd)

def main():
 try:
  data=sys.stdin.buffer.read(2_000_001)
  if len(data)>2_000_000:raise SnapshotError('request too large')
  print(json.dumps({'resources':snapshot(json.loads(data))},sort_keys=True))
 except Exception as exc:
  print(type(exc).__name__+': '+str(exc),file=sys.stderr);return 1
 return 0
if __name__=='__main__':raise SystemExit(main())
