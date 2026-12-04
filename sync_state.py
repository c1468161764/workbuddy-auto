"""在 public 仓库与 private 状态仓库之间同步 wb_refresh_tokens.json（零第三方依赖）。"""

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

REPO = os.environ.get("STATE_REPO", "")
PAT = os.environ.get("WB_STATE_PAT", "")
NAME = "wb_refresh_tokens.json"
LOCAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), NAME)
API = "https://api.github.com/repos/%s/contents/%s" % (REPO, NAME)


def call(method, url, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, method=method, data=body)
    req.add_header("Authorization", "Bearer " + PAT)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "wb-auto-sync")
    if body:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def pull():
    try:
        d = call("GET", API + "?ref=main")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print("no remote state yet, skip")
            return
        raise
    text = base64.b64decode(d["content"]).decode("utf-8")
    open(LOCAL, "w", encoding="utf-8").write(text)
    print("state restored: %d account(s)" % len(json.loads(text)))


def push():
    if not os.path.exists(LOCAL):
        print("no local state, skip")
        return
    raw = open(LOCAL, "rb").read()
    payload = {"message": "chore: update token state [skip ci]",
               "content": base64.b64encode(raw).decode(), "branch": "main"}
    try:
        d = call("GET", API + "?ref=main")
        payload["sha"] = d["sha"]
        if base64.b64decode(d["content"]) == raw:
            print("state unchanged")
            return
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    call("PUT", API, payload)
    print("state pushed")


def push_log(path="run.log", outcome="unknown"):
    """把完整运行日志推到私有仓库的 logs/ 目录，公有仓库的 Actions 控制台保持干净。"""
    if not os.path.exists(path):
        print("no log file, skip")
        return
    with open(path, "rb") as f:
        raw = f.read()
    if not raw.strip():
        print("empty log, skip")
        return
    if len(raw) > 300000:
        raw = raw[-300000:]
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    name = "logs/%s.log" % stamp
    payload = {
        "message": "log %s (%s) [skip ci]" % (stamp, outcome),
        "content": base64.b64encode(raw).decode(),
        "branch": "main",
    }
    call("PUT", "https://api.github.com/repos/%s/contents/%s" % (REPO, name), payload)
    print("log uploaded: %s" % name)


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "pull"
    if not REPO or not PAT:
        sys.exit("STATE_REPO / WB_STATE_PAT missing")
    if action == "push-log":
        push_log(sys.argv[2] if len(sys.argv) > 2 else "run.log",
                 sys.argv[3] if len(sys.argv) > 3 else "unknown")
    elif action == "pull":
        pull()
    else:
        push()
