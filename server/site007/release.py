#!/usr/bin/env python3
"""Restricted one-release helper for #23 / PR24, never a generic SSH shell."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import fcntl

SHA = "3a3c17951c2585616d91e6cf7fb9c33308e0b7f8"
HTML = ("index.html", "404.html", "company/index.html", "contacts/index.html",
        "pologenie/index.html", "angar-ceny/index.html", "angar-garazh/index.html",
        "angar-leasing/index.html", "angar-magazin/index.html", "angar-office/index.html",
        "angar-portfolio/index.html", "angar-proizvodstvo/index.html", "angar-selhoz/index.html",
        "angar-sklad/index.html", "angar-sportkompleks/index.html",
        "angar-sto-avtomoyka/index.html", "angar-uslugi/index.html")
FILES = (*HTML, "assets/site.css")
CONFIG = Path("/etc/site-deploy/site007-manifest.json")
STATE = Path("/home/site-deploy/site007-state")
FRAGMENTS = Path(__file__).resolve().parent
MEDIA_OLD = b".hero-grid, .split, .tech-grid, .faq, .contact-grid, .footer-grid, .cards, .steps { grid-template-columns: 1fr; }"
MEDIA_NEW = b".hero-grid, .split, .tech-grid, .faq, .contact-grid, .cards, .steps { grid-template-columns: 1fr; }"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def one(data, before, after):
    if not before or data.count(before) != 1:
        raise ValueError("reviewed fragment not unique")
    return data.replace(before, after, 1)

def patch(name, data, fragments=FRAGMENTS):
    def get(n): return (fragments / n).read_bytes()
    if name in HTML:
        old, new = get("original-footer.html"), get("compact-footer.html")
        if data.count(b"<footer") != 1 or data.count(b"</footer>") != 1:
            raise ValueError("unexpected footer count")
        if b"mailto:smartangar@yandex.ru" not in old or b"mailto:smartangar@yandex.ru" not in new:
            raise ValueError("SITE-004 contact mismatch")
        if any(x in new.lower() for x in (b"<script", b"<form", b"<iframe", b"javascript:")):
            raise ValueError("unsafe footer fragment")
        result = one(data, old, new)
        if result.replace(new, old, 1) != data:
            raise ValueError("change outside footer")
        return result
    if name == "assets/site.css":
        return one(one(data, get("original-footer.css").rstrip(b"\n"),
                       get("compact-footer.css").rstrip(b"\n")), MEDIA_OLD, MEDIA_NEW)
    raise ValueError("file not allowlisted")

def locked_regular(path):
    s = path.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_uid != 0 or s.st_mode & 0o022:
        raise ValueError("configuration must be a non-writable root-owned regular file")

def load_config(path=CONFIG):
    locked_regular(path)
    raw = path.read_bytes()
    config = json.loads(raw)
    if set(config) != {"source_sha","root","files"} or config["source_sha"] != SHA:
        raise ValueError("wrong release")
    if set(config["files"]) != set(FILES):
        raise ValueError("unexpected file set")
    root = Path(config["root"])
    if not root.is_absolute() or root == Path("/") or root.resolve() != root or not root.is_dir():
        raise ValueError("invalid pinned docroot")
    for pair in config["files"].values():
        if set(pair) != {"before","after"} or not all(re.fullmatch(r"[a-f0-9]{64}", v) for v in pair.values()):
            raise ValueError("invalid hash")
        if pair["before"] == pair["after"]:
            raise ValueError("unchanged file")
    return root, config["files"], digest(raw)

def safe_file(root, name):
    if name not in FILES:
        raise ValueError("unexpected filename")
    p = root / name
    if p.resolve() != p or not p.is_file():
        raise ValueError("symlink or missing file")
    s = p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_uid != os.geteuid():
        raise ValueError("file must be unprivileged-owned, regular and not hardlinked")
    return p

def atomic_write(path, data):
    original = path.stat()
    fd, temp = tempfile.mkstemp(prefix=".site007-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), stat.S_IMODE(original.st_mode))
            if os.fstat(stream.fileno()).st_gid != original.st_gid:
                os.fchown(stream.fileno(), -1, original.st_gid)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def verify(root, expected):
    for name in FILES:
        if digest(safe_file(root, name).read_bytes()) != expected[name]:
            raise ValueError("unexpected live hash: " + name)

def apply_transaction(root, old, new):
    verify(root, {n:digest(old[n]) for n in FILES})
    changed = []
    try:
        for name in FILES:
            p = safe_file(root, name)
            if p.read_bytes() != old[name]:
                raise ValueError("file changed during release")
            atomic_write(p, new[name])
            changed.append(name)
        verify(root, {n:digest(new[n]) for n in FILES})
    except BaseException:
        for name in reversed(changed):
            p = safe_file(root, name)
            if p.read_bytes() != new[name]:
                raise RuntimeError("concurrent edit; manual rollback required")
            atomic_write(p, old[name])
        raise

def prepare(root, pairs, manifest, state):
    original = {name:safe_file(root, name).read_bytes() for name in FILES}
    updated = {name:patch(name, original[name]) for name in FILES}
    for name in FILES:
        if digest(original[name]) != pairs[name]["before"] or digest(updated[name]) != pairs[name]["after"]:
            raise ValueError("manifest hash mismatch: "+name)
    backup = state / manifest
    backup.mkdir(mode=0o700, exist_ok=False)
    for name in FILES:
        dest=backup/name
        dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        dest.write_bytes(original[name])
        dest.chmod(0o600)
    (backup/"ready").write_text(manifest, encoding="ascii")
    (backup/"ready").chmod(0o600)

def read_backup(state, manifest, pairs):
    backup = state/manifest
    if (backup/"ready").read_text(encoding="ascii") != manifest:
        raise ValueError("backup not prepared")
    original={n:(backup/n).read_bytes() for n in FILES}
    updated={n:patch(n,original[n]) for n in FILES}
    for n in FILES:
        if digest(original[n])!=pairs[n]["before"] or digest(updated[n])!=pairs[n]["after"]:
            raise ValueError("backup/hash mismatch: "+n)
    return original,updated

def canary(root):
    # Only non-secret random bytes; remove even on failed verification.
    fd, p = tempfile.mkstemp(prefix=".site007-canary-", dir=root)
    try:
        token=os.urandom(32)
        with os.fdopen(fd,"wb") as f:
            f.write(token)
            f.flush()
            os.fsync(f.fileno())
        if Path(p).read_bytes()!=token:
            raise ValueError("canary readback failed")
    finally:
        Path(p).unlink(missing_ok=True)
    if Path(p).exists():
        raise ValueError("canary removal failed")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("op",choices=("canary","prepare","publish","rollback"))
    args=parser.parse_args()
    if os.geteuid()==0 or os.getuid()==0:
        raise ValueError("unprivileged site-deploy only")
    for p in (FRAGMENTS/"release.py",FRAGMENTS/"guard.py",*(FRAGMENTS/n for n in ("original-footer.html","compact-footer.html","original-footer.css","compact-footer.css"))):
        locked_regular(p)
    root,pairs,manifest=load_config()
    if STATE.resolve()!=STATE or root in STATE.parents or STATE in root.parents:
        raise ValueError("private backup must be outside docroot")
    s=STATE.stat()
    if not STATE.is_dir() or s.st_uid!=os.geteuid() or s.st_mode & 0o077:
        raise ValueError("private state must be owned by publisher, mode 0700")
    os.umask(0o077)
    with (STATE/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.op=="canary":
            canary(root)
            verify(root,{n:pairs[n]["before"] for n in FILES})
            (STATE / (manifest+".canary")).write_text(manifest,encoding="ascii")
        elif args.op=="prepare":
            if (STATE / (manifest+".canary")).read_text(encoding="ascii") != manifest:
                raise ValueError("canary not verified for this manifest")
            prepare(root,pairs,manifest,STATE)
        else:
            old,new=read_backup(STATE,manifest,pairs)
            if args.op=="publish":
                apply_transaction(root,old,new)
            else:
                apply_transaction(root,new,old)
    print(json.dumps({"op":args.op,"source_sha":SHA,"manifest_sha256":manifest,
                      "backup_id":manifest,"files":{n:pairs[n]["after" if args.op=="publish" else "before"] for n in FILES}},sort_keys=True))

if __name__=="__main__":
    main()
