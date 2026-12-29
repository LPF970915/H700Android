"""Allowlisted ext4 additions and read-only SELinux queries for optional experiments."""
import ctypes as ct
import os
from pathlib import Path
import re

from feedback_image import replace_files, snapshot
from feedback_review import regular, require, sha
from package_002 import debugfs, install, tree_delta


def populate(part, image, original, payloads, work, *, files, folders, replace_vendor, file_meta, check_metadata,
             replacements=None, preopt=None):
    """Only allow the listed additions in the private copy of this one variant."""
    require(part in ('system', 'vendor') and image == work/(part+'.raw') and regular(image).stat().st_nlink == 1,
            'Refuse an external filesystem')
    replacing = ({'system': {'/system/build.prop'}, 'vendor': {replace_vendor}}[part]
                 if replacements is None else replacements)
    remove = preopt or {}
    require(not (remove.keys() & payloads.keys()) and (not remove or part == 'system'),
            'Unapproved preopt removal')
    for name, pin in remove.items():
        require(original.get(name, {}).get('sha256') == pin, 'Unexpected precompiled file '+name)
    for name in replacing:
        require(original.get(name, {}).get('kind') == 'file', 'Missing replacement target '+name)
    require(set(payloads) == set(files) | replacing and
            not original.keys() & (set(files) | set(folders)), 'Unexpected new or existing paths')
    before = {name: payloads[name] for name in replacing}
    installed = replace_files(image, before, remove, work)
    for name in folders+list(files):
        directory = name in folders
        parent = str(Path(name).parent)
        require(re.fullmatch(r'/[a-zA-Z0-9_./@-]+', name) and '..' not in Path(name).parts
                and (parent in folders or original.get(parent, {}).get('kind') == 'directory'),
                'Unexpected parent '+name)
        meta = file_meta(part, name)
        if directory:
            debugfs(image, 'mkdir '+name, True)
            for key, value in [('mode','0040755'), ('uid','0'), ('gid',str(meta['gid']))]:
                debugfs(image, f'set_inode_field {name} {key} {value}', True)
            label = work/'dir-label.bin'
            label.write_bytes(meta['selinux'].encode()+b'\0')
            debugfs(image, f'ea_set -f {label} {name} security.selinux', True)
        else:
            require(sha(regular(payloads[name])) == files[name], 'Changed input '+name)
            install(image, payloads[name], name, meta, work)
            installed[name] = dict(meta, sha256=files[name])
    check_metadata(image, part)
    current = snapshot(image, work/(part+'-after'), {k:v['sha256'] for k,v in installed.items()})
    delta = tree_delta(original, current)
    require(delta == dict(added=sorted(folders+list(files)), removed=sorted(remove), changed=sorted(replacing)),
            'Unexpected partition changes '+str(delta)[:650])
    return dict(delta=delta, files=installed, ext4_checked=True, entries=len(current))


class CompiledPolicy:
    """Read the Android policy in userspace. Never load a host kernel policy."""
    def __init__(self, path):
        sepol = self.lib = ct.CDLL('libsepol.so.2')
        libc = ct.CDLL(None)
        libc.fdopen.restype = ct.c_void_p
        with path.open('rb') as f:
            ptr = ct.c_void_p(libc.fdopen(os.dup(f.fileno()), b'rb'))
            require(ptr and sepol.sepol_set_policydb_from_file(ptr) == 0, 'Cannot inspect compiled policy')
            libc.fclose(ptr)

    def sid(self, ctx):
        val = ct.c_uint32()
        require(self.lib.sepol_context_to_sid(ctx, ct.c_size_t(len(ctx)+1), ct.byref(val)) == 0, 'Cannot inspect compiled policy')
        return val

    def missing(self, service, target, cls, names):
        source = self.sid(f'u:r:{service}:s0'.encode())
        obj = self.sid(f'u:object_r:{target}:s0'.encode())
        sec = ct.c_uint16()
        require(self.lib.sepol_string_to_security_class(cls.encode(), ct.byref(sec)) == 0, 'Cannot inspect compiled policy')
        denied = []
        for perm in names.split():
            request = ct.c_uint32()
            decision = (ct.c_uint32*8)()
            require(self.lib.sepol_string_to_av_perm(sec, perm.encode(), ct.byref(request)) == 0, 'Cannot inspect compiled policy')
            require(self.lib.sepol_compute_av(source, obj, sec, request, decision) == 0, 'Cannot inspect compiled policy')
            if decision[0] & request.value != request.value:
                denied.append(perm)
        return denied
