"""Experimental primitives for receipt claims; not connected to ingestion.

A claim is accepted only from a QA watchdog child with a live shared lease. The
caller must also compute and validate the content-addressed plan and establish
budget/retention through QaExecutor. This module does not run a writer.
"""
from __future__ import annotations

import gzip
from contextlib import ExitStack
import ctypes
import errno
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import stat
import subprocess
import sys
from pathlib import Path


class ClaimError(RuntimeError):
    pass


def _identity(pid):
    result = subprocess.run(['ps', '-p', str(pid), '-o', 'lstart='], capture_output=True, text=True, timeout=5)
    if result.returncode != 0 or result.stderr.strip() or not result.stdout.strip():
        raise ClaimError('process identity unavailable')
    return {'pid': pid, 'start': result.stdout.strip(), 'host': socket.gethostname()}


def _parent_pid(pid):
    result = subprocess.run(['ps', '-p', str(pid), '-o', 'ppid='], capture_output=True, text=True, timeout=5)
    if result.returncode != 0 or not result.stdout.strip().isdigit():
        raise ClaimError('process parent unavailable')
    return int(result.stdout.strip())


def _read_private(path, directory_fd=None):
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0), dir_fd=directory_fd)
    with os.fdopen(fd, 'r') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 2_000_000:
            raise ClaimError('untrusted QA control file')
        return json.load(stream)


def _canonical_path(root, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or '..' in Path(relative).parts:
        raise ClaimError('unsafe resource path')
    path = root / relative
    if path.resolve() != path:
        raise ClaimError('symlink or noncanonical resource path')
    return path


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _exclusive_write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        # A partial owned file is retained for explicit reconciliation.
        raise
    _sync_dir(path.parent)


def _exclusive_write_at(directory_fd, name, data):
    """Write relative to a pinned directory, never through a swapped parent."""
    if not name or '/' in name or name in ('.', '..'):
        raise ClaimError('unsafe file name')
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0),
                 0o600, dir_fd=directory_fd)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.fsync(directory_fd)


def _clone_exclusive_from_fd(source_fd, directory_fd, name):
    """Atomically publish the opened file, never a subsequently swapped path.

    Darwin/APFS fclonefileat creates the target atomically and fails with
    EEXIST. Unsupported platforms/filesystems fail closed: no path-based
    fallback is equivalent to publishing the exact validated file descriptor.
    """
    if sys.platform != 'darwin' or not name or '/' in name or name in ('.', '..'):
        raise ClaimError('atomic descriptor publication unavailable')
    try:
        libc=ctypes.CDLL(None,use_errno=True)
        clone=libc.fclonefileat
    except (OSError,AttributeError) as exc:
        raise ClaimError('atomic descriptor publication unavailable') from exc
    clone.argtypes=[ctypes.c_int,ctypes.c_int,ctypes.c_char_p,ctypes.c_int]
    clone.restype=ctypes.c_int
    if clone(source_fd,directory_fd,os.fsencode(name),0)!=0:
        code=ctypes.get_errno()
        if code==errno.EEXIST:raise FileExistsError(code,os.strerror(code),name)
        raise OSError(code,os.strerror(code),name)
    os.fsync(directory_fd)


def _reserve_directory(template_fd, directory_fd, name, nonce):
    if sys.platform != 'linux':
        return _clone_exclusive_from_fd(template_fd, directory_fd, name)
    if not name or '/' in name or name in ('.', '..'):
        raise ClaimError('unsafe reservation name')
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except (OSError, AttributeError) as exc:
        raise ClaimError('atomic directory reservation unavailable') from exc
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int

    # Only the child moves. The run retains its journaled, private template.
    os.mkdir('reservation', 0o700, dir_fd=template_fd)
    os.fsync(template_fd)
    staged = os.open('reservation', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=template_fd)
    try:
        held = os.fstat(staged)
        if held.st_uid != os.geteuid() or stat.S_IMODE(held.st_mode) != 0o700 or os.listdir(staged):
            raise ClaimError('invalid staged directory')
        _directory_nonce(staged, nonce)
        os.fsync(staged)
        if not os.path.samestat(held, os.stat('reservation', dir_fd=template_fd, follow_symlinks=False)):
            raise ClaimError('staged directory changed')
        rename_noreplace = 1
        if rename(template_fd, b'reservation', directory_fd, os.fsencode(name), rename_noreplace):
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), name)
        if not os.path.samestat(held, os.stat(name, dir_fd=directory_fd, follow_symlinks=False)):
            raise ClaimError('reserved directory changed')
        os.fsync(directory_fd)
        os.fsync(template_fd)
    finally:
        os.close(staged)


def _publish_manifest(source_fd, directory_fd, name, validated_bytes):
    if sys.platform != 'linux':
        return _clone_exclusive_from_fd(source_fd, directory_fd, name)
    if not name or '/' in name or name in ('.', '..') or not hasattr(os, 'O_TMPFILE'):
        raise ClaimError('atomic descriptor publication unavailable')
    # Stage independent bytes in an unnamed inode. linkat with AT_SYMLINK_FOLLOW
    # on our procfs descriptor publishes them exclusively, also for normal users.
    fd = os.open('.', os.O_TMPFILE | os.O_WRONLY, 0o600, dir_fd=directory_fd)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(validated_bytes)
        stream.flush()
        os.fsync(fd)
        os.link(f'/proc/self/fd/{fd}', name, dst_dir_fd=directory_fd, follow_symlinks=True)
        os.fsync(directory_fd)


def _directory_nonce(fd, value=None):
    """Write/read a private directory identity marker, copied by APFS clone.

    This marker prevents accidental directory substitution by a cooperating
    session. It is not an authentication boundary against the same UID.
    """
    if sys.platform == 'linux':
        attribute = 'user.org.curriculos.receipt-claim'
        if value is not None:
            os.setxattr(fd, attribute, value, os.XATTR_CREATE)
            return None
        nonce = os.getxattr(fd, attribute)
        if len(nonce) != 32:
            raise ClaimError('directory claim marker missing or invalid')
        return nonce
    if sys.platform != 'darwin':
        raise ClaimError('atomic directory reservation unavailable')
    libc=ctypes.CDLL(None,use_errno=True)
    name=b'org.curriculos.receipt-claim'
    if value is not None:
        function=libc.fsetxattr
        function.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32,ctypes.c_int]
        function.restype=ctypes.c_int
        buffer=ctypes.create_string_buffer(value)
        if function(fd,name,buffer,len(value),0,0)!=0:
            code=ctypes.get_errno();raise OSError(code,os.strerror(code))
        return None
    function=libc.fgetxattr
    function.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32,ctypes.c_int]
    function.restype=ctypes.c_ssize_t
    buffer=ctypes.create_string_buffer(32)
    result=function(fd,name,buffer,len(buffer),0,0)
    if result!=32:raise ClaimError('directory claim marker missing or invalid')
    return buffer.raw


def _validate_plan(plan):
    if not isinstance(plan, dict) or not re.fullmatch(r'ca-[0-9a-f]{20}', str(plan.get('publication', ''))):
        raise ClaimError('invalid publication identity')
    for field in ('metadata_sha256', 'identity_payload_sha256', 'items_jsonl_sha256', 'relations_jsonl_sha256'):
        if not re.fullmatch(r'[0-9a-f]{64}', str(plan.get(field, ''))):
            raise ClaimError('invalid planned content identity')
    pub = plan['publication']
    directory = f'data/bundles/{pub}'
    manifest = f'data/bundles/{pub}.manifest.json'
    if any(plan.get(k) != v for k, v in {'directory':directory,'manifest_path':manifest,'manifest_temporary_path':manifest+'.tmp','manifest_checksum_path':manifest+'.sha256'}.items()):
        raise ClaimError('unexpected publication paths')
    shards = plan.get('shards')
    if not isinstance(shards, list):
        raise ClaimError('invalid shard list')
    counters = {'items':0, 'relations':0}
    totals = {'items':0, 'relations':0}
    decoded_total=0
    relations_started=False
    expected = set()
    for row in shards:
        if not isinstance(row, dict) or row.get('kind') not in counters:
            raise ClaimError('invalid shard')
        kind=row['kind']; counters[kind]+=1
        if kind=='relations':relations_started=True
        elif relations_started:raise ClaimError('items must precede relations')
        records=row.get('records'); decoded=row.get('decoded_bytes')
        if type(records) is not int or not 1<=records<=5000 or type(decoded) is not int or decoded<1:
            raise ClaimError('invalid shard counts')
        totals[kind]+=records; decoded_total+=decoded
        path=f'{directory}/{kind}-{counters[kind]:04d}.jsonl.gz'
        if any(row.get(k)!=v for k,v in {'path':path,'temporary_path':path+'.tmp','checksum_path':path+'.sha256'}.items()):
            raise ClaimError('unexpected shard paths')
        expected.update((path,path+'.tmp',path+'.sha256'))
    expected.update((manifest,manifest+'.tmp',manifest+'.sha256'))
    if plan.get('item_count')!=totals['items'] or plan.get('relation_count')!=totals['relations'] or plan.get('total_decoded_bytes')!=decoded_total:
        raise ClaimError('plan totals mismatch')
    if len(expected)!=len(shards)*3+3:
        raise ClaimError('duplicate paths')
    return expected


class ReceiptClaim:
    """Private fixture-ready claim primitive; it is not a receipt generator."""
    def __init__(self, root, run_id, token, journal_relative, plan, *, child_workspace=False):
        self._fds=ExitStack()
        try:
            self._initialize(root,run_id,token,journal_relative,plan,child_workspace)
        except BaseException:
            self.close()
            raise

    def close(self):
        self._fds.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    @classmethod
    def verify_admission(cls, root, run_id, token, journal_relative):
        """Check the watchdog lease before a producer writes fixed job files."""
        obj=object.__new__(cls);obj._fds=ExitStack()
        try:
            obj.root=Path(root).resolve(strict=True);obj.lease_root=obj.root;obj.child_workspace=None
            if not re.fullmatch(r'qa-[a-z0-9-]+',run_id or '') or not isinstance(token,str) or not token:raise ClaimError('invalid QA context')
            obj.run_id=run_id;obj.token=token
            obj.run_dir=_canonical_path(obj.root,f'var/jobs/{run_id}')
            obj.journal=_canonical_path(obj.root,journal_relative)
            if obj.journal.parent!=obj.run_dir:raise ClaimError('journal must be a direct run resource')
            flags=os.O_RDONLY | getattr(os,'O_DIRECTORY',0) | getattr(os,'O_NOFOLLOW',0)
            obj.root_fd=obj._open_directory(obj.root,flags)
            obj.var_fd=obj._open_directory('var',flags,obj.root_fd)
            obj.jobs_fd=obj._open_directory('jobs',flags,obj.var_fd)
            obj.run_fd=obj._open_directory(run_id,flags,obj.jobs_fd)
            info=os.fstat(obj.run_fd)
            if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:raise ClaimError('receipt staging requires an owner-only QA run directory')
            obj.anchors=[(obj.root,obj.root_fd),(obj.root/'var',obj.var_fd),(obj.root/'var/jobs',obj.jobs_fd),(obj.run_dir,obj.run_fd)]
            obj._verify_context()
        finally:obj.close()

    def _open_directory(self, path, flags, directory_fd=None):
        fd=os.open(path,flags,dir_fd=directory_fd)
        self._fds.callback(os.close,fd)
        return fd

    def _initialize(self, root, run_id, token, journal_relative, plan, child_workspace):
        self.root=Path(root).resolve(strict=True);self.lease_root=self.root;self.child_workspace=None
        if not re.fullmatch(r'qa-[a-z0-9-]+', run_id or '') or not isinstance(token,str) or not token:
            raise ClaimError('invalid QA context')
        self.run_id=run_id; self.token=token; self.plan=plan
        self.paths=_validate_plan(plan)
        self.run_dir=_canonical_path(self.root,f'var/jobs/{run_id}')
        self.journal=_canonical_path(self.root,journal_relative)
        if self.journal.parent!=self.run_dir:
            raise ClaimError('journal must be a direct run resource')
        self.created={}
        flags=os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0) | getattr(os, 'O_NOFOLLOW', 0)
        if os.open not in os.supports_dir_fd or os.mkdir not in os.supports_dir_fd:
            raise ClaimError('descriptor-relative filesystem operations unavailable')
        self.root_fd=self._open_directory(self.root,flags)
        self.var_fd=self._open_directory('var',flags,self.root_fd)
        self.jobs_fd=self._open_directory('jobs',flags,self.var_fd)
        self.run_fd=self._open_directory(run_id,flags,self.jobs_fd)
        private_run=os.fstat(self.run_fd)
        if private_run.st_uid!=os.geteuid() or stat.S_IMODE(private_run.st_mode)!=0o700:
            raise ClaimError('receipt staging requires an owner-only QA run directory')
        self.anchors=[(self.lease_root,self.root_fd),(self.lease_root/'var',self.var_fd),
                      (self.lease_root/'var/jobs',self.jobs_fd),(self.run_dir,self.run_fd)]
        self._verify_context()
        if child_workspace:
            from receipt_workspace import ReceiptWorkspace
            record=_read_private('retention.json',self.run_fd)
            self.child_workspace=ReceiptWorkspace(self.lease_root,run_id,record)
            self._fds.callback(self.child_workspace.close)
            self.root=self.child_workspace.root
        self.directory=_canonical_path(self.root,plan['directory'])
        data_root_fd=self.child_workspace.fd if self.child_workspace else self.root_fd
        self.data_fd=self._open_directory('data',flags,data_root_fd)
        self.bundles_fd=self._open_directory('bundles',flags,self.data_fd)
        self.anchors.extend([(self.root/'data',self.data_fd),(self.directory.parent,self.bundles_fd)])
        self._verify_anchors()
        self._verify_context()
        for path in self.paths | {plan['directory']}:
            if os.path.lexists(_canonical_path(self.root,path)):
                raise ClaimError(f'preexisting resource: {path}')
        # Durable intent includes every exact path, before any bundle creation.
        plan_json=json.dumps(plan,sort_keys=True,separators=(',',':'))
        # Reserve an unpredictable, run-private template path in the durable
        # intent before creating it. All cooperating sessions hold the same
        # workspace lease; this is not a defence against a malicious same UID.
        template_name='receipt-template-'+secrets.token_hex(16)
        template_path=f'var/jobs/{run_id}/{template_name}'
        intent={'schema':'curriculos/receipt-intent-v3','run_id':run_id,'publication':plan['publication'],
                'directory':plan['directory'],'paths':sorted(self.paths),'owner_pid':os.getpid(),
                'template_path':template_path,
                'plan_json':plan_json,'plan_sha256':hashlib.sha256(plan_json.encode()).hexdigest()}
        if sys.platform == 'linux':
            intent['reservation_path'] = template_path + '/reservation'
        if self.child_workspace:
            info=os.fstat(self.child_workspace.fd)
            intent.update(schema='curriculos/receipt-intent-v4', workspace={'path':f'var/jobs/{run_id}/receipt-workspace',
                'device':str(info.st_dev),'inode':str(info.st_ino)})
        _exclusive_write_at(self.run_fd,self.journal.name,(json.dumps(intent,sort_keys=True)+'\n').encode())
        self._verify_anchors()
        self._verify_context()
        self.bundles_identity=(os.fstat(self.bundles_fd).st_dev,os.fstat(self.bundles_fd).st_ino)
        os.mkdir(template_name,0o700,dir_fd=self.run_fd)
        os.fsync(self.run_fd)
        template_fd=self._open_directory(template_name,flags,self.run_fd)
        template_info=os.fstat(template_fd)
        if (not stat.S_ISDIR(template_info.st_mode) or template_info.st_uid!=os.geteuid()
                or stat.S_IMODE(template_info.st_mode)!=0o700 or os.listdir(template_fd)):
            raise ClaimError('invalid private receipt template')
        self.directory_nonce=secrets.token_bytes(32)
        _directory_nonce(template_fd,self.directory_nonce)
        os.fsync(template_fd)
        try:
            _reserve_directory(template_fd,self.bundles_fd,self.directory.name,self.directory_nonce)
        except FileExistsError as exc:
            raise ClaimError('publication directory collision') from exc
        self.directory_fd=self._open_directory(self.directory.name,flags,self.bundles_fd)
        info=os.fstat(self.directory_fd)
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.geteuid()
                or stat.S_IMODE(info.st_mode)!=0o700 or os.listdir(self.directory_fd)
                or not hmac.compare_digest(_directory_nonce(self.directory_fd),self.directory_nonce)):
            raise ClaimError('invalid claimed directory')
        self.directory_identity=(info.st_dev,info.st_ino)

    def _verify_anchors(self):
        for path,fd in self.anchors:
            actual=path.lstat(); held=os.fstat(fd)
            if (not stat.S_ISDIR(actual.st_mode) or not stat.S_ISDIR(held.st_mode)
                    or (actual.st_dev,actual.st_ino)!=(held.st_dev,held.st_ino)):
                raise ClaimError('QA directory ancestor changed')

    def _verify_directory(self):
        self._verify_anchors()
        parent=self.directory.parent.lstat()
        info=self.directory.lstat()
        held=os.fstat(self.directory_fd)
        if ((parent.st_dev,parent.st_ino)!=self.bundles_identity or not stat.S_ISDIR(parent.st_mode)
                or not stat.S_ISDIR(info.st_mode) or (info.st_dev,info.st_ino)!=self.directory_identity
                or (held.st_dev,held.st_ino)!=self.directory_identity
                or not hmac.compare_digest(_directory_nonce(self.directory_fd),self.directory_nonce)):
            raise ClaimError('claimed directory changed')

    def _verify_context(self):
        self._verify_anchors()
        if self.child_workspace:self.child_workspace.verify()
        lease=_read_private('qa-executor.lock.json',self.var_fd)
        record=_read_private('retention.json',self.run_fd)
        expected=hashlib.sha256(self.token.encode()).hexdigest()
        if (lease.get('schema')!='curriculos/qa-lock-v1' or record.get('schema')!='curriculos/qa-run-v1'
                or lease.get('run_id')!=self.run_id or record.get('id')!=self.run_id or record.get('status')!='running'
                or lease.get('root')!=str(self.lease_root) or record.get('root')!=str(self.lease_root)
                or not hmac.compare_digest(str(lease.get('token_sha256','')),expected)
                or not hmac.compare_digest(str(record.get('token_sha256','')),expected)
                or lease.get('process')!=record.get('process')):
            raise ClaimError('QA lease mismatch')
        if self.child_workspace:
            rows=[r for r in record.get('resources',[]) if r.get('kind')=='receipt-workspace' and r.get('path')==str(self.root)]
            info=os.fstat(self.child_workspace.fd)
            if (len(rows)!=1 or rows[0].get('owned') is not True or rows[0].get('status')!='created'
                    or rows[0].get('disposition')!='retain' or (rows[0].get('metadata') or {}).get('device')!=str(info.st_dev)
                    or (rows[0].get('metadata') or {}).get('inode')!=str(info.st_ino)):
                raise ClaimError('child workspace ledger changed')
        owner=record['process']
        if _identity(owner['pid'])!=owner:
            raise ClaimError('QA owner is not live')
        journal_resources=[r for r in record.get('resources',[]) if r.get('kind')=='receipt-journal' and r.get('owned') is True and r.get('disposition')=='retain' and r.get('status')=='planned' and r.get('path')==str(self.journal)]
        if len(journal_resources)!=1:
            raise ClaimError('journal not predeclared by executor')
        watchdog_pid=os.getppid()
        if _parent_pid(watchdog_pid)!=owner['pid'] or os.getpgrp()!=os.getpid():
            raise ClaimError('worker not owned by QA watchdog')
        for res in record.get('resources',[]):
            meta=res.get('metadata') or {}
            child=meta.get('watchdog_child_path'); ready=meta.get('watchdog_ready_path')
            if not child or not ready or not res.get('owned'):
                continue
            child_path=Path(child); ready_path=Path(ready)
            if child_path.parent!=self.run_dir or ready_path.parent!=self.run_dir or child_path.resolve()!=child_path or ready_path.resolve()!=ready_path:
                continue
            try:
                c=_read_private(child_path.name,self.run_fd); r=_read_private(ready_path.name,self.run_fd)
                watchdog=_identity(watchdog_pid)
                if (c.get('schema')=='curriculos/qa-command-watchdog-v1' and r.get('schema')=='curriculos/qa-command-watchdog-v1'
                        and c.get('run_id')==self.run_id and r.get('run_id')==self.run_id and c.get('process')==_identity(os.getpid())
                        and c.get('parent')==watchdog and c.get('process_group')==os.getpid()
                        and r.get('process')==watchdog and r.get('parent')==owner):
                    return
            except (OSError, ValueError, ClaimError):
                continue
        raise ClaimError('registered watchdog and child proof not found')

    def create(self, relative, data):
        self._verify_context()
        self._verify_directory()
        if relative not in self.paths or relative==self.plan['manifest_path'] or not isinstance(data,bytes):
            raise ClaimError('unplanned or invalid write')
        path=_canonical_path(self.root,relative)
        if path.parent == self.directory:
            parent_fd=self.directory_fd
        elif path.parent == self.directory.parent:
            parent_fd=self.bundles_fd
        else:
            raise ClaimError('unplanned parent directory')
        _exclusive_write_at(parent_fd,path.name,data)
        info=os.stat(path.name,dir_fd=parent_fd,follow_symlinks=False)
        self.created[relative]=(info.st_dev,info.st_ino)
        self._verify_directory()

    def _open_owned(self, relative):
        if relative not in self.created:
            raise ClaimError('resource is not owned by claim')
        parent_fd=self.directory_fd if Path(relative).parent==Path(self.plan['directory']) else self.bundles_fd
        fd=os.open(Path(relative).name,os.O_RDONLY | getattr(os,'O_NOFOLLOW',0),dir_fd=parent_fd)
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid()
                or (info.st_dev,info.st_ino)!=self.created[relative]):
            os.close(fd)
            raise ClaimError('owned file identity changed')
        return os.fdopen(fd,'rb')

    def _check_named_owned(self, relative):
        parent_fd=self.directory_fd if Path(relative).parent==Path(self.plan['directory']) else self.bundles_fd
        info=os.stat(Path(relative).name,dir_fd=parent_fd,follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or (info.st_dev,info.st_ino)!=self.created[relative]:
            raise ClaimError('owned file path changed')

    def _schema_validators(self, manifest):
        """Load a hash-pinned schema through directory descriptors, without remote refs."""
        from jsonschema import Draft202012Validator
        version=manifest.get('schema_version')
        if not isinstance(version,str) or not re.fullmatch(r'\d+\.\d+\.\d+',version):
            raise ClaimError('invalid schema version')
        filename=version+'.json'
        if manifest.get('schema_path')!='data/schema/'+filename:
            raise ClaimError('schema path/version mismatch')
        flags=os.O_RDONLY | getattr(os,'O_DIRECTORY',0) | getattr(os,'O_NOFOLLOW',0)
        schema_dir=self._open_directory('schema',flags,self.data_fd)
        fd=os.open(filename,os.O_RDONLY | getattr(os,'O_NOFOLLOW',0),dir_fd=schema_dir)
        with os.fdopen(fd,'rb') as stream:
            info=os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size>16*1024*1024:
                raise ClaimError('invalid schema file')
            raw=stream.read()
        if hashlib.sha256(raw).hexdigest()!=manifest.get('schema_sha256'):
            raise ClaimError('schema checksum mismatch')
        schema=json.loads(raw)
        Draft202012Validator.check_schema(schema)
        return {kind:Draft202012Validator({'$schema':schema['$schema'],
                '$ref':f'#/$defs/{kind}','$defs':schema['$defs']})
                for kind in ('Source','Learning','Relation')}

    def commit_manifest(self):
        """Publish only the validated manifest from its held descriptor."""
        self._verify_context()
        self._verify_directory()
        temp=self.plan['manifest_temporary_path']; checksum=self.plan['manifest_checksum_path']; final=self.plan['manifest_path']
        if temp not in self.created or checksum not in self.created:
            raise ClaimError('manifest and checksum are not owned by claim')
        with self._open_owned(temp) as stream:
            manifest_bytes=stream.read(64*1024*1024+1)
        if len(manifest_bytes)>64*1024*1024:
            raise ClaimError('manifest exceeds bounded size')
        with self._open_owned(checksum) as stream:
            sum_bytes=stream.read(1025)
        if len(sum_bytes)>1024:
            raise ClaimError('manifest checksum exceeds bounded size')
        try:
            manifest=json.loads(manifest_bytes)
            rows=manifest['parts']
            if manifest.get('id')!=self.plan['publication'] or manifest.get('format')!='curriculos-abertos/sharded-v1' or not isinstance(rows,list):
                raise ClaimError('manifest identity or format mismatch')
            planned=self.plan['shards']
            if [x.get('path') for x in rows]!=[x['path'] for x in planned]:
                raise ClaimError('manifest shard plan mismatch')
            validators=self._schema_validators(manifest)
            from receipt_producer_fingerprint import guarded_producer_fingerprint
            if manifest.get('guarded_receipt_producer') != guarded_producer_fingerprint(self.root/manifest['schema_path']):
                raise ClaimError('guarded producer fingerprint mismatch')
            from validate_artifact import contains_nul
            sources={}
            for source in manifest['sources']:
                validators['Source'].validate(source)
                if contains_nul(source) or source['id'] in sources:
                    raise ClaimError('invalid or duplicate source')
                sources[source['id']]=source
            item_ids=set(); parents={}; relation_ids=set()
            collections={'items':hashlib.sha256(),'relations':hashlib.sha256()}
            for spec,row in zip(planned,rows):
                path_name=spec['path']; sum_name=spec['checksum_path']
                if path_name not in self.created or sum_name not in self.created:
                    raise ClaimError('shard or checksum is not owned by claim')
                with self._open_owned(sum_name) as stream:
                    sum_data=stream.read(1025)
                if len(sum_data)>1024:raise ClaimError('shard checksum exceeds bounded size')
                digest=hashlib.sha256()
                with self._open_owned(path_name) as raw:
                    raw_info=os.fstat(raw.fileno())
                    for chunk in iter(lambda:raw.read(1048576),b''):digest.update(chunk)
                    raw.seek(0)
                    if (sum_data.decode('ascii').split()!=[digest.hexdigest(),Path(path_name).name]
                            or row.get('sha256')!=digest.hexdigest() or row.get('bytes')!=raw_info.st_size
                            or row.get('kind')!=spec['kind']):
                        raise ClaimError('shard checksum mismatch')
                    decoded=hashlib.sha256();count=size=0
                    with gzip.GzipFile(fileobj=raw,mode='rb') as stream:
                        for line in stream:
                            if len(line)>8*1024*1024:raise ClaimError('oversized decoded record')
                            decoded.update(line);collections[spec['kind']].update(line);count+=1;size+=len(line)
                            if count>spec['records'] or size>spec['decoded_bytes']:raise ClaimError('shard exceeds plan')
                            record=json.loads(line)
                            if contains_nul(record):raise ClaimError('unresolved NUL in record')
                            if spec['kind']=='items':
                                validators['Learning'].validate(record)
                                if record['id'] in item_ids:raise ClaimError('duplicate item')
                                source=sources.get(record['source_id'])
                                if (not source or source['uf']!=record['uf']
                                        or any(position['stage'] not in source['stages'] for position in record['positions'])
                                        or any(evidence['source_id'] not in sources for evidence in record['evidence'])):
                                    raise ClaimError('item source or stage mismatch')
                                item_ids.add(record['id'])
                                if record['parent_id']:parents[record['id']]=record['parent_id']
                            else:
                                validators['Relation'].validate(record)
                                members={(member['item_id'],member['role']) for member in record['members']}
                                if (record['id'] in relation_ids or len(members)!=len(record['members'])
                                        or not {'source','target'}.issubset({role for _,role in members})
                                        or any(item_id not in item_ids for item_id,_ in members)
                                        or any(evidence['source_id'] not in sources for evidence in record['evidence'])):
                                    raise ClaimError('invalid relation')
                                relation_ids.add(record['id'])
                if count!=spec['records'] or size!=spec['decoded_bytes'] or row.get('records')!=count or row.get('decoded_bytes')!=size or row.get('decoded_sha256')!=decoded.hexdigest():
                    raise ClaimError('decoded shard mismatch')
            if any(parent not in item_ids for parent in parents.values()):
                raise ClaimError('dangling structural parent')
            resolved=set()
            for child in parents:
                cursor=child; visited=set()
                while cursor in parents and cursor not in resolved:
                    if cursor in visited:raise ClaimError('structural parent cycle')
                    visited.add(cursor);cursor=parents[cursor]
                resolved.update(visited)
            import distribution
            generated={'format','id','item_count','source_count','relation_count','parts','content_identity'}
            metadata={key:value for key,value in manifest.items() if key not in generated}
            if hashlib.sha256(distribution.canonical(metadata)).hexdigest()!=self.plan['metadata_sha256']:
                raise ClaimError('manifest metadata differs from claimed plan')
            info=manifest['content_identity']
            if (not isinstance(info,dict) or info.get('algorithm')!='sha256-of-canonical-metadata-and-jsonl-collection-digests'
                    or info.get('sha256')!=self.plan['identity_payload_sha256']
                    or any(info.get(f'{kind}_jsonl_sha256')!=self.plan[f'{kind}_jsonl_sha256']
                           or collections[kind].hexdigest()!=self.plan[f'{kind}_jsonl_sha256'] for kind in collections)
                    or manifest.get('item_count')!=self.plan['item_count']
                    or manifest.get('relation_count')!=self.plan['relation_count']
                    or manifest.get('source_count')!=len(metadata['sources'])):
                raise ClaimError('manifest content identity differs from claimed plan')
            payload={**{k:v for k,v in metadata.items() if k not in ('id','created_at')},
                     'items_jsonl_sha256':collections['items'].hexdigest(),
                     'relations_jsonl_sha256':collections['relations'].hexdigest(),
                     'item_count':self.plan['item_count'],'relation_count':self.plan['relation_count']}
            full=hashlib.sha256(distribution.canonical(payload)).hexdigest()
            if full!=self.plan['identity_payload_sha256'] or 'ca-'+full[:20]!=self.plan['publication']:
                raise ClaimError('manifest identity payload differs from claimed plan')
        except (KeyError,TypeError,ValueError,OSError) as exc:
            raise ClaimError('manifest or shards invalid') from exc
        expected=hashlib.sha256(manifest_bytes).hexdigest()
        if sum_bytes.decode('ascii').split()!=[expected,Path(final).name]:
            raise ClaimError('manifest checksum mismatch')
        self._verify_context()
        self._verify_directory()
        for relative in [temp,checksum]+[name for spec in self.plan['shards'] for name in (spec['path'],spec['checksum_path'])]:
            self._check_named_owned(relative)
        # Hold the already validated inode throughout publication. A path-based
        # hard link can instead publish an unrelated file swapped after stat.
        with self._open_owned(temp) as validated:
            current=hashlib.sha256()
            for chunk in iter(lambda:validated.read(1048576),b''):current.update(chunk)
            if current.hexdigest()!=expected:
                raise ClaimError('manifest changed before descriptor publication')
            _publish_manifest(validated.fileno(),self.bundles_fd,Path(final).name,manifest_bytes)
        with os.fdopen(os.open(Path(final).name,os.O_RDONLY | getattr(os,'O_NOFOLLOW',0),dir_fd=self.bundles_fd),'rb') as published:
            result=hashlib.sha256()
            for chunk in iter(lambda:published.read(1048576),b''):result.update(chunk)
            if result.hexdigest()!=expected:
                raise ClaimError('published manifest differs; explicit reconciliation required')
        self._verify_directory()
