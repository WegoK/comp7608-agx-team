from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_fps_jump_recovery import load
from evaluate_fps_retake import fixture, equal, synthetic_checks
from evaluate_fps_navigation import check_action

base = load("v11", "83ffa37")[0]
candidate = load("support")[0]
checks = synthetic_checks(base, candidate, candidate.AIM_HOLD_TICKS)
o = fixture()
o.update(side="attack", seat=0, bomb=dict(state="held", carrier=1, position=[10, 0, 0]))
p = candidate.Candidate()
for tick, x, expected in [(0, 10, None), (3, 17, 1), (6, 0, 1)]:
    o["match_tick"] = tick
    o["bomb"]["position"][0] = x
    check_action(p.act(o))
    assert p.support_site == expected
o["bomb"]["carrier"] = 2
o["match_tick"] = 720
check_action(p.act(o))
assert p.support_site is None
o["round_index"] += 1
o["match_tick"] += 3
check_action(p.act(o))
assert p.support_site == 0
o["bomb"].update(state="world", carrier=None)
o["match_tick"] += 3
check_action(p.act(o))
assert p.support_site is None
print("retake checks", len(checks), "support checks", 6)
for file in sys.argv[1:]:
    digest = hashlib.sha256()
    total = changes = faults = 0
    a, b = base.Candidate(), candidate.Candidate()
    with open(file, "rb") as stream:
        header = json.loads(next(stream))
        assert header["game_id"] == "fps"
        for line in stream:
            row = json.loads(line)
            if row.get("type") == "export_complete":
                assert row["complete"] and total == row["rows"] and digest.hexdigest() == row["sha256"]
                break
            if "observation" not in row:
                continue
            digest.update(line)
            o = row["observation"]
            x, y = a.act(o), b.act(o)
            check_action(y)
            changes += not equal(x, y)
            faults += bool(row.get("fault"))
            total += 1
        else:
            raise ValueError("incomplete export")
    print(header["job_id"][:8], total, changes, faults)
