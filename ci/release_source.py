"""A main push is releasable only when it is the merge of this fork's dev PR."""
import json
import os
import re
import sys
import time
import urllib.request

REPOSITORY = "Kjk136/CS-4398-Project"


def merged_release(rows, commit):
    matches = [p for p in rows if p.get("merged_at") and p.get("merge_commit_sha") == commit
               and p["base"]["ref"] == "main" and p["head"]["ref"] == "dev"
               and p["base"]["repo"]["full_name"] == REPOSITORY and p["head"].get("repo")
               and p["head"]["repo"]["full_name"] == REPOSITORY]
    if len(matches) != 1:
        raise ValueError("Expected one merged fork dev → fork main PR for this exact commit")
    return int(matches[0]["number"])


if __name__ == "__main__":
    sha = os.environ["GITHUB_SHA"]
    if not (os.environ["GITHUB_REPOSITORY"] == REPOSITORY and os.environ["GITHUB_REF"] == "refs/heads/main"
            and os.environ["GITHUB_EVENT_NAME"] == "push" and re.fullmatch("[0-9a-f]{40}", sha)):
        sys.exit("Only a push to fork main can publish a release")
    req = urllib.request.Request(f"https://api.github.com/repos/{REPOSITORY}/commits/{sha}/pulls?per_page=100",
                                 headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"], "User-Agent": "CFD-main-ci"})
    for attempt in range(5):
        with urllib.request.urlopen(req, timeout=15) as r:
            rows = json.load(r)
        try:
            print("Verified release PR", merged_release(rows, sha))
            break
        except ValueError:
            if attempt == 4:
                raise
            time.sleep(3)
