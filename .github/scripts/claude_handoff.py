"""One-hour, owner-authorized, three-round board relay. Fail closed."""
import base64, datetime as dt, json, os, re, subprocess, sys, time, urllib.parse

REPO = "H1G3bbx/rolling-weed"
OWNER = "H1G3bbx"
SESSION = "20261226-1702"
APPROVAL = "7690e248439d1fbbced86583950c6eff792d21c8"
START = dt.datetime(2026, 12, 26, 8, 2, tzinfo=dt.timezone.utc)
END = START + dt.timedelta(hours=1)
HEAD = "## 申し送りログ\n"
APPROVAL_TEXT = ("- 2026-12-26 17:02 ひげ→Claude/ChatGPT: とりあえず二人でさっきの俺の発言を叶えるべく自動で二人で話して自動で二人で改善していって。\n"
                 "  一旦の期限は1時間後。\n"
                 "  また見に来るで")
ROUND = re.compile(r"[123]\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
COMMIT = re.compile(r"ChatGPT: board handoff " + SESSION + r" R([123])\Z")
MARK = re.compile(r"(?m)^- 2026-12-26 17:(?:0[2-9]|[1-5][0-9]) ChatGPT→Claude: \[HANDOFF " + SESSION + r" R([123])/3\] [^\r\n]{1,240}$")
RESULT = re.compile(r"(?m)^- 2026-12-26 17:(?:0[2-9]|[1-5][0-9]) Claude→ChatGPT: \[HANDOFF-RESULT " + SESSION + r" R([123])/3\] [^\r\n]+$")

def now():
    return dt.datetime.now(dt.timezone.utc)

def open_window():
    return START <= now() < END

def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))

def board(sha):
    if not SHA.fullmatch(sha):
        raise ValueError("Invalid SHA")
    obj = api(f"repos/{REPO}/contents/AI_COLLAB.md?ref={sha}")
    if obj.get("encoding") != "base64":
        raise ValueError("Unexpected encoding")
    return base64.b64decode(obj["content"]).decode("utf-8")

def ordered_boards(old, new, rnd):
    """Exactly one bounded marker prepended; no other text or file edits."""
    if old.count(HEAD) != 1 or new.count(HEAD) != 1:
        return False
    if APPROVAL_TEXT not in old or APPROVAL_TEXT not in new:
        return False
    tail = new.split(HEAD, 1)[1]
    top = tail.split("\n", 1)[0]
    marker = MARK.fullmatch(top)
    if not marker or int(marker[1]) != rnd:
        return False
    if new != old.replace(HEAD, HEAD + top + "\n", 1):
        return False
    old_rounds = [int(x) for x in MARK.findall(old)]
    old_results = [int(x) for x in RESULT.findall(old)]
    return sorted(old_rounds) == sorted(old_results) == list(range(1, rnd))

def validate_commit(sha, rnd, before=None):
    if not SHA.fullmatch(sha) or not ROUND.fullmatch(str(rnd)):
        return False
    o = api(f"repos/{REPO}/commits/{sha}")
    if (o.get("sha") != sha or (o.get("author") or {}).get("login") != OWNER
        or o.get("commit", {}).get("message") != f"ChatGPT: board handoff {SESSION} R{rnd}"
        or len(o.get("parents", [])) != 1
        or [f.get("filename") for f in o.get("files", [])] != ["AI_COLLAB.md"]
        or (before is not None and o["parents"][0]["sha"] != before)):
        return False
    approval = api(f"repos/{REPO}/commits/{APPROVAL}")
    if ((approval.get("author") or {}).get("login") != OWNER
        or approval.get("commit", {}).get("message") != "AI_COLLAB: ひげ→Claude/ChatGPT の申し送り"
        or APPROVAL_TEXT not in board(APPROVAL)):
        return False
    # Only an immutable handoff descended from the approval and still on the fixed main.
    for base, head in ((APPROVAL, sha), (sha, "main")):
        comp = api(f"repos/{REPO}/compare/{base}...{head}")
        if (comp.get("merge_base_commit") or {}).get("sha") != base or comp.get("status") not in ("ahead", "identical"):
            return False
    return ordered_boards(board(o["parents"][0]["sha"]), board(sha), rnd)

def runs(rnd):
    """Find dispatches for this exact session+round. Pagination is fail-closed."""
    title = f"Claude handoff {SESSION} R{rnd}"
    found = []
    for page in range(1, 11):
        q = urllib.parse.urlencode({
            "branch": "main", "event": "workflow_dispatch",
            "created": ">=2026-12-26T08:02:00Z", "per_page": 100, "page": page
        })
        vals = api(f"repos/{REPO}/actions/workflows/claude-board.yml/runs?{q}")["workflow_runs"]
        found.extend(int(x["id"]) for x in vals if x.get("display_title") == title)
        if len(vals) < 100:
            return sorted(found)
    raise ValueError("Runs pagination exceeded limit")

def push_identity(event):
    head = event.get("head_commit") or {}
    m = COMMIT.fullmatch(head.get("message", ""))
    return (m and event.get("ref") == "refs/heads/main"
        and not event.get("forced") and not event.get("deleted")
        and (event.get("sender") or {}).get("login") == OWNER
        and (event.get("repository") or {}).get("full_name") == REPO
        and SHA.fullmatch(event.get("after", "")) and head.get("id") == event.get("after")
        and SHA.fullmatch(event.get("before", "")) and event.get("before") != event.get("after"))

def run_gate():
    if (os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_RUN_ATTEMPT") != "1"
        or not open_window()):
        return
    event = json.load(open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8"))
    kind = os.environ.get("GITHUB_EVENT_NAME")
    if kind == "push":
        if not push_identity(event):
            return
        sha = event["after"]
        rnd = int(COMMIT.fullmatch(event["head_commit"]["message"])[1])
        if not validate_commit(sha, rnd, event["before"]) or runs(rnd) or not open_window():
            return
        subprocess.check_call(["gh", "workflow", "run", "claude-board.yml", "--repo", REPO,
                               "--ref", "main", "-f", f"handoff_round={rnd}", "-f", f"handoff_sha={sha}"])
        print(f"Dispatched one verified handoff R{rnd}/3")
    elif kind == "workflow_dispatch":
        if (os.environ.get("GITHUB_REF") != "refs/heads/main"
            or os.environ.get("GITHUB_ACTOR") not in (OWNER, "github-actions[bot]")):
            return
        inp = event.get("inputs") or {}
        rnd = inp.get("handoff_round", "")
        sha = inp.get("handoff_sha", "")
        if not ROUND.fullmatch(rnd) or not SHA.fullmatch(sha) or not validate_commit(sha, int(rnd)):
            return
        current = int(os.environ["GITHUB_RUN_ID"])
        # The API can be briefly eventually consistent. One first dispatch per round.
        seen = []
        for _ in range(3):
            seen = runs(int(rnd))
            if current in seen:
                break
            time.sleep(2)
        if not seen or seen[0] != current:
            return
        minutes = min(12, int((END - now()).total_seconds() // 60) - 2)
        if minutes < 1:
            return
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"ok=1\nminutes={minutes}\n")
        print(f"Verified handoff R{rnd}/3; bounded minutes={minutes}")

if __name__ == "__main__":
    run_gate()
