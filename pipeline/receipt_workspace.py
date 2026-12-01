"""Descriptor-pinned child workspace for a parent-owned receipt lease.

This primitive alone does not authorize ingestion or receipt writes. The parent
executor must first own its lease and predeclare the child workspace in its
ledger. ReceiptClaim, journal and reconciliation still need explicit dual-root
support before this primitive can be used for real work.
"""
from __future__ import annotations

import os
import re
import stat
from contextlib import ExitStack
from pathlib import Path

from receipt_claim import ClaimError


class ReceiptWorkspace:
    """Pin the exact run-private child and reject replacement or symlinks."""

    def __init__(self, parent_root, run_id, record):
        self._fds = ExitStack()
        try:
            self._initialize(parent_root, run_id, record)
        except BaseException:
            self._fds.close()
            raise

    def __enter__(self): return self
    def __exit__(self, *args): self.close()
    def close(self): self._fds.close()

    def _initialize(self, parent_root, run_id, record):
        root = Path(parent_root)
        if not root.is_absolute() or root.resolve(strict=True) != root:
            raise ClaimError('parent workspace root is not canonical')
        if not re.fullmatch(r'qa-[a-z0-9-]+', run_id or ''):
            raise ClaimError('invalid QA run ID')
        if record.get('id') != run_id or record.get('root') != str(root) or record.get('status') != 'running':
            raise ClaimError('workspace ledger does not match running parent')
        run_dir = root / 'var' / 'jobs' / run_id
        workspace = run_dir / 'receipt-workspace'
        entries = [item for item in record.get('resources', [])
                   if item.get('kind') == 'receipt-workspace' and item.get('path') == str(workspace)]
        if len(entries) != 1:
            raise ClaimError('exact child workspace must be registered once')
        row = entries[0]
        meta = row.get('metadata') or {}
        if (row.get('owned') is not True or row.get('disposition') != 'retain'
                or row.get('status') != 'created' or not isinstance(meta.get('device'), str)
                or not isinstance(meta.get('inode'), str)):
            raise ClaimError('child workspace lacks registered identity and retention')
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        def opendir(name, parent=None):
            fd = os.open(name, flags, dir_fd=parent)
            self._fds.callback(os.close, fd)
            return fd
        root_fd = opendir(root)
        var_fd = opendir('var', root_fd)
        jobs_fd = opendir('jobs', var_fd)
        run_fd = opendir(run_id, jobs_fd)
        workspace_fd = opendir('receipt-workspace', run_fd)
        run_info, info = os.fstat(run_fd), os.fstat(workspace_fd)
        if (run_info.st_uid != os.geteuid() or stat.S_IMODE(run_info.st_mode) != 0o700
                or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700
                or str(info.st_dev) != meta['device'] or str(info.st_ino) != meta['inode']):
            raise ClaimError('child workspace differs from registered identity')
        self.root = workspace
        self.fd = workspace_fd
        self._anchors = [(None, str(root), root_fd), (root_fd, 'var', var_fd),
                         (var_fd, 'jobs', jobs_fd), (jobs_fd, run_id, run_fd),
                         (run_fd, 'receipt-workspace', workspace_fd)]
        self.verify()

    def verify(self):
        for index, (parent_fd, name, fd) in enumerate(self._anchors):
            try:
                named = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                held = os.fstat(fd)
            except OSError as exc:
                raise ClaimError('child workspace ancestor unavailable') from exc
            if (not stat.S_ISDIR(named.st_mode) or not stat.S_ISDIR(held.st_mode)
                    or (named.st_dev, named.st_ino) != (held.st_dev, held.st_ino)):
                raise ClaimError('child workspace ancestor changed')
            if index >= 3 and (held.st_uid != os.geteuid() or stat.S_IMODE(held.st_mode) != 0o700):
                raise ClaimError('child workspace privacy changed')
