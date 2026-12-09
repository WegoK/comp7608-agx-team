"""Audit Parkland's first-lap energy allocation on frozen observations."""
import argparse
import json
from pathlib import Path

from evaluate_racing_first_lap_energy import fixture
from evaluate_racing_recovery import CAPS, Policy, equal, lateral

BASE = "43e578a8c1b8ae88e00fe08187f7c5a79259b911"


def guards(before, after):
    for wetness in (.5, .75, 1.):
        old, new = fixture(before.Driver), fixture(after.Driver)
        old.wet = new.wet = wetness
        assert not old.energy_budget_active(False, 0.)
        assert new.energy_budget_active(False, 0.)
        new.s = 1500.
        assert after.Driver.budget_deployment(new, 3, False, 0.) == 1
        assert new.diagnostic["energy_veto"] == "STORE_FOR_STRAIGHT"
    options = {
        "time": ("o", "tick", 599), "distance": (None, "s", 299.99),
        "speed": (None, "v", 19.99), "qualifying": ("o", "phase", "qualifying"),
        "pit": ("c", "pit_state", 1), "status": ("c", "status", "finished"),
        "defending": (None, "mode", "DEFEND"),
        "hot": ("c", "pu_temp_c", 115.01), "empty": ("c", "fuel_kg", 0.),
        **{key: ("c", key, True) for key in
           ("aid_available", "override_available", "front_sliding", "rear_sliding")},
    }
    for label, (obj, key, value) in options.items():
        p = fixture(after.Driver)
        p.wet = .75
        if obj:
            getattr(p, obj)[key] = value
        else:
            setattr(p, key, value)
        assert not p.energy_budget_active(False, 0.), label
    p = fixture(after.Driver)
    p.wet = .75
    assert not p.energy_budget_active(True, 0.)
    assert not p.energy_budget_active(False, 1.)
    p.deployment_approach_safe = lambda: False
    assert after.Driver.budget_deployment(p, 3, False, 0.) == 1
    assert p.diagnostic["energy_veto"] == "PREDICTED_BRAKE_QUEUE"
    return {"wetness_cases": 3, "preserved_vetoes": [*options, "yield", "braking", "queue"]}


def replay(path):
    a, b = Policy("wet_lap_before", BASE), Policy("wet_lap_after")
    rows = changed = wet_first_lap = lower_ers = higher_ers = 0
    with path.open("rb") as stream:
        header = json.loads(next(stream))
        footer = None
        for line in stream:
            r = json.loads(line)
            if r.get("type") == "export_complete":
                footer = r
            if "observation" not in r:
                continue
            o = r["observation"]
            x, y = a.act(o), b.act(o)
            lateral.legal(y)
            rows += 1
            old, new = a.main._driver, b.main._driver
            parkland = abs(o["track_length_m"] - new.length) < .5
            wet_opening = parkland and o["phase"] == "race" and o["self"]["lap"] == 0 and new.wet >= .5
            wet_first_lap += wet_opening
            if parkland:
                assert all(equal(old.diagnostic[key], new.diagnostic[key]) for key in CAPS)
            if equal(x, y):
                continue
            assert wet_opening and o["tick"] - new.launch_tick >= 600
            assert new.s - new.launch_distance >= 300 and new.v >= 20
            assert all(equal(x[key], y[key]) for key in x if key not in {"ers_mode", "throttle"})
            changed += 1
            lower_ers += y["ers_mode"] < x["ers_mode"]
            higher_ers += y["ers_mode"] > x["ers_mode"]
        assert footer and footer["complete"] and footer["rows"] == rows
    return {"match_id": header["job_id"], "rows": rows, "wet_first_lap": wet_first_lap,
            "changed_actions": changed, "lower_ers_requests": lower_ers,
            "higher_ers_requests": higher_ers}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before, after = Policy("wet_budget_guard_before", BASE), Policy("wet_budget_guard_after")
    result = {"baseline": BASE, "guards": guards(before.main, after.main),
              "history": [replay(path) for path in args.log]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
