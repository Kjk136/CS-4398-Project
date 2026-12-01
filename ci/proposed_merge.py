"""Select the current GitHub-generated merge and guard its two parents through packaging."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

FORK = "https://github.com/Kjk136/CS-4398-Project.git"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def proposed(number, base):
    refs = [f"refs/heads/{base}", f"refs/pull/{number}/head", f"refs/pull/{number}/merge"]
    advertised = {ref: sha for sha, ref in (line.split() for line in git("ls-remote", FORK, *refs).splitlines())}
    if not all(ref in advertised for ref in refs):
        return None
    base_sha, head_sha, merge_sha = (advertised[ref] for ref in refs)
    git("fetch", "--quiet", "--no-tags", "--filter=blob:none", FORK, merge_sha)
    if git("show", "-s", "--format=%P", merge_sha).split() != [base_sha, head_sha]:
        return None
    return merge_sha, head_sha


def run(action):
    checked = git("rev-parse", "HEAD")
    event_sha = os.environ["GITHUB_SHA"]
    if os.environ["GITHUB_EVENT_NAME"] == "pull_request":
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
        pr = event["pull_request"]
        base, number = pr["base"]["ref"], int(event["number"])
        if base not in ("dev", "main") or pr["base"]["repo"]["full_name"] != "Kjk136/CS-4398-Project":
            raise ValueError("Unexpected pull request target")
        for attempt in range(12):
            result = proposed(number, base)
            if result:
                break
            if attempt < 11:
                time.sleep(5)
        if not result or result[1] != pr["head"]["sha"]:
            raise ValueError("No current merge for this pull request head")
        merge_sha = result[0]
        if action == "select":
            if checked != merge_sha:
                git("checkout", "--detach", merge_sha)
            checked = merge_sha
        elif git("show", "-s", "--format=%P %T", checked) != git("show", "-s", "--format=%P %T", merge_sha):
            raise ValueError("The proposed source or base changed during testing")
    elif checked != event_sha:
        raise ValueError("Push checkout does not match the event commit")
    if not re.fullmatch("[0-9a-f]{40}", checked):
        raise ValueError("Invalid tested commit")
    if action == "select":
        with Path(os.environ["GITHUB_ENV"]).open("a", encoding="utf8") as out:
            out.write(f"TESTED_SHA={checked}\n")
    elif checked != os.environ["TESTED_SHA"]:
        raise ValueError("Packaged commit changed during testing")
    print("Verified Git revision", checked, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] not in (["select"], ["verify"]):
        sys.exit("Usage: proposed_merge.py select|verify")
    run(sys.argv[1])
