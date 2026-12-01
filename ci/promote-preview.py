"""Outbound, serialized frontend promotion for the private PowerEdge team-preview route."""
import argparse
import contextlib
import fcntl
import hashlib
import http.client
import json
from pathlib import Path
import runpy
import socket
import ssl
from urllib.parse import quote

from frontend_release import VERSION, current, prepare, recover, require, rollback, switch, write_state
from release_source import REPOSITORY

STATE = Path("/var/lib/cfd-fork-preview")
CONFIG = Path("/etc/cfd-fork-preview")
HOST = "app.coinflipdefense.com"
PORTS = {"trial": 19445, "preview": 19443}
FETCH = runpy.run_path(str(Path(__file__).with_name("fetch-candidate.py")))


def github(path):
    return json.loads(FETCH["gh"]("api", "repos/" + REPOSITORY + path))


class PrivateHTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection(("127.0.0.1", self.port), self.timeout)
        self.sock = self._context.wrap_socket(raw, server_hostname=HOST)


def get(role, path, expected=200):
    ctx = ssl.create_default_context(cafile=str(CONFIG / "preview.crt"))
    conn = PrivateHTTPS(HOST, PORTS[role], timeout=8, context=ctx)
    try:
        conn.request("GET", path, headers={"Host": HOST, "Accept-Encoding": "identity", "Cache-Control": "no-cache"})
        r = conn.getresponse()
        require(r.status == expected, f"{role} {path} HTTP {r.status}, expected {expected}")
        data = r.read(12 * 1024**2 + 1)
        require(len(data) <= 12 * 1024**2, "Oversized preview response")
        return data
    finally:
        conn.close()


def verify_site(role, name, backend):
    commit, digest = name.split("-")
    doc = json.loads(get(role, "/" + VERSION))
    require(doc == {"frontend_commit": commit, "archive_sha256": digest}, "Frontend identity mismatch")
    directory = STATE / role / "versions" / name
    for asset in sorted(directory.rglob("*")):
        if not asset.is_file() or asset.name == VERSION:
            continue
        path = "/" + quote(asset.relative_to(directory).as_posix())
        require(get(role, path) == asset.read_bytes(), "Served asset differs: " + path)
    require(get(role, "/") == (directory / "index.html").read_bytes(), "Landing route mismatch")
    require(b'id="localSignIn"' in get(role, "/") and b'id="file-input"' in get(role, "/dashboard/home.html"), "Missing private sign-in or Scan Center")
    auth = json.loads(get(role, "/api/auth/config"))
    require(auth["local_login"] and auth["require_authentication"] and not auth["google"], "Wrong private authentication")
    get(role, "/api/samples", 401)
    ready = json.loads(get(role, "/api/ready"))
    require(ready["application_ready"] and ready["release"]["id"] == backend, "Backend changed or unavailable")
    require(json.loads(get(role, "/version.json")) == {"commit": backend}, "Backend version mismatch")


def root_tree(commit):
    tree = github("/git/commits/" + commit)["tree"]["sha"]
    obj = github("/git/trees/" + tree)
    require(not obj.get("truncated"), "Cannot classify an incomplete Git tree")
    return {v["path"]: (v["mode"], v["type"], v["sha"]) for v in obj["tree"]}


def require_frontend_delta(base, head):
    comparison = github(f"/compare/{base}...{head}?per_page=1")
    require(comparison["status"] == "ahead" and comparison["merge_base_commit"]["sha"] == base,
            "Release is not a descendant of the accepted main")
    parents = github("/git/commits/" + head)["parents"]
    require(len(parents) == 2, "Expected a normal release PR merge commit")
    parent = parents[0]["sha"]
    a, b = root_tree(parent), root_tree(head)
    changed = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    require(changed == {"website"}, "Hold for component qualification: " + ", ".join(sorted(changed)))
    # A previously held component-only release can precede a UI-only release.
    # Its frontend must match the accepted frontend baseline before that UI is promoted.
    require(root_tree(base).get("website") == a.get("website"), "Earlier unqualified frontend changes are outstanding")


@contextlib.contextmanager
def locked():
    with (STATE / "deployment.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def promote():
    backend = json.loads((CONFIG / "baseline.json").read_bytes())["backend_commit"]
    for role in PORTS:
        recover(STATE / role)
    receipt = FETCH["fetch"](STATE / "spool")
    target = receipt["commit"] + "-" + receipt["sha256"]
    head = receipt["commit"]
    anchor_file = STATE / "accepted-main.json"
    if not anchor_file.exists():
        # The initial fork merge establishes ancestry only. No pointer is changed.
        for role in PORTS:
            d = STATE / role
            old = current(d)
            prepared = prepare(d, Path(receipt["archive"]), head, receipt["sha256"])
            def assets(n):
                src = d / "versions" / n
                return {p.relative_to(src):hashlib.sha256(p.read_bytes()).digest() for p in src.rglob("*") if p.is_file() and p.name != VERSION}
            require(assets(old) == assets(prepared), "Bootstrap bytes differ from the accepted test frontend")
            verify_site(role, old, backend)
        require(FETCH["main_head"]() == head, "Bootstrap was superseded")
        write_state(anchor_file, {"commit": head, "bootstrap": True, "receipt": receipt})
        return
    anchor = json.loads(anchor_file.read_bytes())
    if anchor["commit"] == head:
        return
    require_frontend_delta(anchor["commit"], head)
    for role in PORTS:
        verify_site(role, current(STATE / role), backend)
        if role == "preview":
            again = FETCH["fetch"](STATE / "spool")
            require(again == receipt, "Fork main, signed artifact, release PR or workflow run changed during staging")
        name = prepare(STATE / role, Path(receipt["archive"]), head, receipt["sha256"])
        require(name == target, "Release identity mismatch")
        switch(STATE / role, name, lambda n: verify_site(role, n, backend),
               lambda: require(FETCH["main_head"]() == head, "Newer main already exists"))
    if FETCH["main_head"]() != head:
        rollback(STATE / "preview", lambda n: verify_site("preview", n, backend))
        raise ValueError("Main advanced before acceptance")
    write_state(anchor_file, {"commit": head, "receipt": receipt, "previous_commit": anchor["commit"]})


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("action", choices=["poll", "rollback", "recover"])
    action = args.parse_args().action
    with locked():
        backend = json.loads((CONFIG / "baseline.json").read_bytes())["backend_commit"]
        if action == "recover":
            for role in PORTS:
                recover(STATE / role)
        elif action == "rollback":
            anchor = json.loads((STATE / "accepted-main.json").read_bytes())
            require(not anchor.get("bootstrap") and "previous_commit" in anchor, "No accepted automatic release to roll back")
            rollback(STATE / "preview", lambda n: verify_site("preview", n, backend))
            write_state(STATE/"accepted-main.json", {"commit":anchor["previous_commit"], "rolled_back":anchor["commit"]})
        else:
            promote()


if __name__ == "__main__":
    main()
