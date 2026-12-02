"""Compare the wet opening cap with the previous Racing controller."""
import argparse
import json
from pathlib import Path

from evaluate_racing_recovery import ROOT, Policy, blob, equal, lateral, module


BASE = "da1bb61e97f1e979f933c6bada217942c3d2cdf4"


def compare(old, new, *, wetness=.89, station=216., speed=53., lap=0,
            phase="race", track="crossover", pit_state=0):
    def run(policy):
        driver = policy.Driver()
        start = lateral.observation(track=track, phase=phase, station=0.)
        driver.act(start)
        view = lateral.observation(track=track, phase=phase, time=6., station=station)
        view["self"].update(speed_mps=speed, vx=speed, lap=lap, pit_state=pit_state)
        view["weather"]["track_wetness"] = wetness
        action = driver.act(view)
        lateral.legal(action)
        return action

    return run(old), run(new)


def check_guards(old, new):
    before, after = compare(old, new)
    assert before["throttle"] > 0 and after["throttle"] == 0 and after["brake"] == 1
    a, b = compare(old, new, speed=45.)
    assert a["throttle"] > b["throttle"] and a["brake"] < b["brake"]
    dry_side, wet_side = compare(old, new, wetness=.5, speed=52.)
    assert dry_side["brake"] == 0 and wet_side["brake"] == 1
    _, around_finish = compare(old, new, station=375., speed=58.)
    assert 0 < around_finish["brake"] < 1
    guards = {
        "below_wet_threshold": {"wetness": .499},
        "qualifying": {"phase": "qualifying"},
        "later_lap": {"lap": 1},
        "after_release": {"station": 440.},
        "highland": {"track": "highland"},
        "parkland": {"track": "parkland"},
        "pit": {"pit_state": 1},
        "below_cap": {"speed": 30.},
    }
    for name, options in guards.items():
        assert equal(*compare(old, new, **options)), name
    return {"wet_opening_cases": 4, "unchanged_cases": list(guards)}


def check_history(path):
    old, new = Policy("opening_old", BASE), Policy("opening_new")
    rows = changed = 0
    footer = None
    with path.open("rb") as history:
        header = json.loads(next(history))
        for line in history:
            row = json.loads(line)
            if "observation" not in row:
                if row.get("type") == "export_complete":
                    footer = row
                continue
            view = row["observation"]
            before, after = old.act(view), new.act(view)
            rows += 1
            if equal(before, after):
                continue
            changed += 1
            car = view["self"]
            travelled = car.get("distance", car["s"]) - new.preview._driver.start_distance
            assert view["phase"] == "race" and car["lap"] == 0 and not car["pit_state"]
            assert view["weather"]["track_wetness"] >= .5 and 0 <= travelled < 440
            assert abs(view["track_length_m"] - 5803.167) < .5
            assert after["throttle"] <= before["throttle"] and after["brake"] >= before["brake"]
            assert all(equal(after[key], before[key]) for key in before
                       if key not in {"throttle", "brake", "ers_mode"})
    assert footer and footer["complete"] and footer["rows"] == rows and rows > 0
    return {"match_id": header["job_id"], "observations": rows, "changed_actions": changed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", action="append", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    old = module("opening_old_preview", blob(BASE, "preview_driver.py"))
    new = module("opening_new_preview", (ROOT / "strategies/racing/preview_driver.py").read_bytes())
    checks = {"baseline": BASE, "guards": check_guards(old, new),
              "observations": [check_history(path) for path in args.log]}
    args.output.write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(checks, indent=2))
