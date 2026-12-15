from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from evaluate_racing_recovery import Policy, equal, lateral

base = Policy("v14", "9a155d6").preview
candidate = Policy("merge").preview
for dn, rate, gap, speed, reserve, change in (
    (3.2, -1, 10, 22, True, True), (-3.2, 1, 10, 22, True, True),
    (3.2, 1, 10, 22, True, False), (3.2, 0, 10, 22, True, False),
    (3.2, -1, -1, 22, True, False), (3.2, -1, 24, 22, True, False),
    (3.2, -1, 10, 32, True, False), (3.2, -1, 10, 22, False, False),
    (2, -1, 10, 22, True, False)):
    o = lateral.observation()
    o["rivals"] = [lateral.rival(2, gap, dn, speed, rate)]
    a, b = [m.traffic_plan(o, 50, 0, reserve) for m in (base, candidate)]
    assert a[1] == b[1] and (b[0] < a[0]) == change and b[0] <= a[0]
print("merge checks", 9)
for file in sys.argv[1:]:
    digest = hashlib.sha256()
    total = changes = faults = 0
    a, b = Policy("old", "9a155d6"), Policy("new")
    with open(file, "rb") as stream:
        header = json.loads(next(stream))
        assert header["game_id"] == "racing"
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
            lateral.legal(y)
            changes += not equal(x, y)
            faults += bool(row.get("fault"))
            total += 1
        else:
            raise ValueError("incomplete export")
    print(header["job_id"][:8], total, changes, faults)
