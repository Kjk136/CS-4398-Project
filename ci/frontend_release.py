"""Install verified static overlay bytes and select them with one recoverable rename on Linux."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
import uuid

ROOT_ASSETS = {"api.js", "head.svg", "index.html", "retro-loading.js", "retro-pages.css",
               "retro.css", "style.css", "tail.svg"}
PUBLIC_EXTENSIONS = {".html", ".js", ".css", ".svg", ".mp3", ".png", ".jpg", ".webp", ".ico", ".woff2"}


def public_asset(name):
    return name in ROOT_ASSETS or (re.fullmatch(r"dashboard/[A-Za-z0-9_-]+[.][A-Za-z0-9]+", name)
                                   and Path(name).suffix in PUBLIC_EXTENSIONS)


VERSION = "frontend-version.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def flush_dir(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_state(path, record):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write((json.dumps(record, sort_keys=True) + "\n").encode())
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    os.replace(temp, path)
    flush_dir(path.parent)


def prepare(root, archive, commit, digest):
    require(re.fullmatch(r"[a-f0-9]{40}", commit) and re.fullmatch(r"[a-f0-9]{64}", digest), "Invalid release identity")
    final = root / "versions" / (commit + "-" + digest)
    final.parent.mkdir(parents=True, exist_ok=True)
    require(archive.stat().st_size <= 70 * 1024**2, "Oversized archive")
    with archive.open("rb") as raw:
        require(hashlib.file_digest(raw, "sha256").hexdigest() == digest, "Archive digest mismatch")
        raw.seek(0)
        with tarfile.open(fileobj=raw, mode="r:") as tar:
            members = tar.getmembers()
            names = [m.name for m in members]
            require(len(members) <= 2048 and len(set(names)) == len(names), "Unexpected archive inventory")
            require(all(m.isfile() and not m.name.startswith("/") and "\\" not in m.name
                        and ".." not in m.name.split("/") and m.size <= 12 * 1024**2 for m in members), "Unsafe archive member")
            manifest = json.load(tar.extractfile("release-manifest.json"))
            require(manifest.get("format") == "cfd-staging-candidate-v1" and manifest.get("commit") == commit, "Wrong manifest")
            hashes = manifest["sha256"]
            require(set(hashes) == set(names) - {"release-manifest.json"}, "Manifest inventory mismatch")
            public = {n[8:] for n in names if n.startswith("website/") and n != "website/version.json"}
            require(all(public_asset(n) for n in public) and {"index.html", "dashboard/home.html", "dashboard/reports.html"} <= public, "Unqualified private frontend paths")
            require(json.load(tar.extractfile("website/version.json")) == {"commit": commit}, "Wrong package version")
            assets = {}
            for name in hashes:
                data = tar.extractfile(name).read()
                require(sha(data) == hashes[name], "Member digest mismatch: " + name)
                if name.startswith("website/") and name[8:] in public:
                    assets[name[8:]] = data
    version = {"frontend_commit": commit, "archive_sha256": digest}
    assets[VERSION] = (json.dumps(version, sort_keys=True) + "\n").encode()
    if not final.exists():
        temp = Path(tempfile.mkdtemp(dir=final.parent))
        try:
            for name, data in assets.items():
                p = temp / name
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open("xb") as dest:
                    dest.write(data)
                    dest.flush()
                    os.fsync(dest.fileno())
                p.chmod(0o444)
            for d in sorted((p for p in temp.rglob("*") if p.is_dir()), reverse=True):
                d.chmod(0o755)
                flush_dir(d)
            temp.chmod(0o755)
            flush_dir(temp)
            os.rename(temp, final)
            flush_dir(final.parent)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    require(not final.is_symlink() and {p.relative_to(final).as_posix() for p in final.rglob("*") if p.is_file()} == set(assets), "Installed inventory mismatch")
    for name, expected in assets.items():
        p = final / name
        require(not p.is_symlink() and p.resolve().is_relative_to(final) and p.read_bytes() == expected, "Installed bytes changed: " + name)
    return final.name


def select(root, name):
    require(re.fullmatch(r"[a-f0-9]{40}-[a-f0-9]{64}", name), "Invalid selector")
    dest = root / "versions" / name
    require(dest.is_dir() and not dest.is_symlink(), "Missing immutable release directory")
    link = root / (".select-" + uuid.uuid4().hex)
    try:
        link.symlink_to(Path("versions") / name, target_is_directory=True)
        os.replace(link, root / "current")
        flush_dir(root)
    finally:
        link.unlink(missing_ok=True)


def current(root):
    link = root / "current"
    require(link.is_symlink(), "Bootstrap a verified baseline before enabling promotion")
    name = link.readlink().name
    require(link.readlink() == Path("versions") / name and re.fullmatch(r"[a-f0-9]{40}-[a-f0-9]{64}", name), "Unexpected active selector")
    return name


def recover(root):
    journal = root / "pending.json"
    if journal.exists():
        record = json.loads(journal.read_bytes())
        select(root, record["previous"])
        write_state(root / "rejected.json", record)
        journal.unlink()
        flush_dir(root)


def switch(root, target, verify, before=lambda: None):
    """Caller holds the deployment lock. A crash before acceptance restores the prior release."""
    recover(root)
    old = current(root)
    if old == target:
        verify(target)
        return
    rejected = root / "rejected.json"
    if rejected.exists():
        require(json.loads(rejected.read_bytes()).get("candidate") != target, "Candidate was rolled back")
    record = {"previous": old, "candidate": target}
    write_state(root / "pending.json", record)
    try:
        before()
        select(root, target)
        verify(target)
        write_state(root / "last-switch.json", record)
        (root / "pending.json").unlink()
        flush_dir(root)
    except BaseException:
        recover(root)
        verify(old)
        raise


def rollback(root, verify):
    recover(root)
    record = json.loads((root / "last-switch.json").read_bytes())
    require(current(root) in (record["candidate"], record["previous"]), "Later release already selected")
    write_state(root / "pending.json", record)
    recover(root)
    verify(record["previous"])
