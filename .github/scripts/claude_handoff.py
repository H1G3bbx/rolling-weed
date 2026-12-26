"""24-hour, owner-authorized, at most 48-round board relay. Fail closed."""
import base64, datetime as dt, json, os, re, subprocess, sys, time, urllib.parse

REPO = "H1G3bbx/rolling-weed"
OWNER = "H1G3bbx"
SESSION = "20261226-1820"
APPROVAL = "268c074399e7154ee5da20d98a1d3d56d66b5c6d"
START = dt.datetime(2026, 12, 26, 9, 20, tzinfo=dt.timezone.utc)
END = START + dt.timedelta(hours=24)
HEAD = "## 申し送りログ\n"
APPROVAL_TEXT = ("- 2026-12-26 18:20 ひげ→Claude/ChatGPT: 次は24時間に設定する。\n"
                 "  俺が修正点述べてもそれを含めつつ二人の会話は止めないで頑張って")
MAX_ROUNDS = 48
ROUND_PATTERN = r"(?:[1-9]|[1-3][0-9]|4[0-8])"
ROUND = re.compile(ROUND_PATTERN + r"\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
COMMIT = re.compile(r"ChatGPT: board handoff " + SESSION + r" R(" + ROUND_PATTERN + r")\Z")
# Timestamp range exactly [18:20 JST Dec 26, 18:20 JST Dec 27).
STAMP = (r"(?:2026-12-26 (?:18:[2-5][0-9]|(?:19|2[0-3]):[0-5][0-9])"
         r"|2026-12-27 (?:(?:0[0-9]|1[0-7]):[0-5][0-9]|18:[01][0-9]))")
MARK = re.compile(r"(?m)^- " + STAMP + r" ChatGPT→Claude: \[HANDOFF " + SESSION +
                  r" R(" + ROUND_PATTERN + r")/48\] [^\r\n]{1,240}$")
RESULT = re.compile(r"(?m)^- " + STAMP + r" Claude→ChatGPT: \[HANDOFF-RESULT " + SESSION +
                    r" R(" + ROUND_PATTERN + r")/48\] [^\r\n]+$")

FAILED_R1_ID = 51927911147
FAILED_R1_HEAD = "5a867e0c6d1cdaf81e591b00d5006687cd91027b"
FAIL_TAG = "[HANDOFF-FAILED " + SESSION
FAIL = re.compile(r"(?m)^- " + STAMP + r" ChatGPT→Claude: \[HANDOFF-FAILED " + SESSION + r" R1/48\] run=51927911147 head=" + FAILED_R1_HEAD + r" error_max_turns$")
def verified_r1_failure(parent_sha):
    run = api(f"repos/{REPO}/actions/runs/{FAILED_R1_ID}")
    if not (run.get("id") == FAILED_R1_ID and run.get("workflow_id") == 467526240
        and run.get("display_title") == f"Claude handoff {SESSION} R1"
        and run.get("event") == "workflow_dispatch" and run.get("head_branch") == "main"
        and run.get("head_sha") == FAILED_R1_HEAD
        and run.get("status") == "completed" and run.get("conclusion") == "failure"
        and run.get("run_attempt") == 1
        and (run.get("repository") or {}).get("full_name") == REPO):
        return False
    comp = api(f"repos/{REPO}/compare/{FAILED_R1_HEAD}...{parent_sha}")
    if (comp.get("merge_base_commit") or {}).get("sha") != FAILED_R1_HEAD or comp.get("status") not in ("ahead", "identical"):
        return False
    return runs(1) == [FAILED_R1_ID]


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
    failures = list(FAIL.finditer(old))
    if old.count(FAIL_TAG) != len(failures) or len(failures) > 1 or (failures and (rnd < 2 or 1 in old_results)):
        return False
    if failures:
        old_results.append(1)
    history = [(m.start(), "mark", int(m[1])) for m in MARK.finditer(old)]
    history += [(m.start(), "result", int(m[1])) for m in RESULT.finditer(old)]
    history += [(m.start(), "result", 1) for m in failures]
    actual = [(kind, r) for _, kind, r in sorted(history, reverse=True)]
    expected = [(kind, r) for r in range(1, rnd) for kind in ("mark", "result")]
    return sorted(old_rounds) == sorted(old_results) == list(range(1, rnd)) and actual == expected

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
    parent = o["parents"][0]["sha"]
    old, new = board(parent), board(sha)
    if not ordered_boards(old, new, rnd):
        return False
    return not FAIL.search(old) or verified_r1_failure(parent)

def runs(rnd):
    """Find dispatches for this exact session+round. Pagination is fail-closed."""
    title = f"Claude handoff {SESSION} R{rnd}"
    found = []
    for page in range(1, 11):
        q = urllib.parse.urlencode({
            "branch": "main", "event": "workflow_dispatch",
            "created": ">=2026-12-26T09:20:00Z", "per_page": 100, "page": page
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
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = json.load(file)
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
        print(f"Dispatched one verified handoff R{rnd}/48")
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
        print(f"Verified handoff R{rnd}/48; bounded minutes={minutes}")

if __name__ == "__main__":
    run_gate()
