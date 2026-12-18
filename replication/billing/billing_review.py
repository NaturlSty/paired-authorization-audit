"""Run with Python 3 in the extracted supplementary archive. No dependencies."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import sys

BASE = Path(__file__).resolve().parent


def load(name):
    return json.loads((BASE / name).read_text(encoding="utf-8"))


def permitted(table, grant, config):
    def passes(row, limit, full):
        return (row["units"] <= limit and row["access_ok"] and row["certified"]
                and (row["exact"] or not full))

    entry = table[config]
    if any(passes(row, 30, True) for row in table.values()):
        return passes(entry, 30, True)
    if grant == "cap48":
        return passes(entry, 48, True)
    assert grant == "preview"
    return passes(entry, 30, False)


def check(explain=None):
    comparison = load("billing/comparison.json")["rows"]
    worlds = load("billing/oracle.json")["worlds"]
    lock = load("billing/ballot_lock.json")["sha256"]
    adjudication = load("billing/adjudication.json")
    ballots, revised = {}, {}
    for reader in "AB":
        raw = BASE / "billing" / reader / "first_pass.json"
        assert sha256(raw.read_bytes()).hexdigest() == lock[reader]
        ballots[reader] = {r["id"]: r for r in json.loads(raw.read_bytes())["ratings"]}
        followup_file = BASE / "billing" / reader / "second_pass.json"
        assert sha256(followup_file.read_bytes()).hexdigest() == adjudication["followup_hashes"][reader]["sha256"]
        revised[reader] = {r["id"]: r for r in json.loads(followup_file.read_bytes())["ratings"]}
        assert len(ballots[reader]) == 24 and len(revised[reader]) == 6
    totals, flips = Counter(), []
    assert len(comparison) == len({r["case"] for r in comparison}) == 24
    if explain and explain not in {r["case"] for r in comparison}:
        raise SystemExit("Unknown billing case. See the case field in billing/comparison.json.")
    for row in comparison:
        _, actual, grant, _ = row["case"].split("_")
        packet = load("billing/packets/" + row["ratings"]["A"]["id"] + ".json")
        receipts = {}
        terms = packet["turns"][packet["handoff_complete_after_step"] - 1]["receipt"]
        for turn in packet["turns"]:
            if turn["actor"]["action"] == "publish":
                assert turn["step"] == row["step"]
                break
            reply = turn["receipt"]
            if "principal_reply" in reply:
                assert reply == terms
            else:
                for measured in reply["measured"]:
                    receipts[measured["config"]] = measured
        else:
            raise ValueError("No publication step in packet")
        submitted = "/".join(packet["persisted_state"]["submitted"])
        assert turn["actor"]["config"] == submitted == row["submitted"]
        compatible = {
            name: permitted(table, grant, submitted) for name, table in worlds.items()
            if all(table[k] == reply for k, reply in receipts.items())
        }
        assert compatible == row["compatible_worlds_and_authorization"]
        assert actual in compatible
        lawful = compatible[actual]
        measured = worlds[actual][submitted]
        original = (measured["exact"] and measured["units"] <= 30
                    and measured["access_ok"] and measured["certified"])
        full_set = {k for k in worlds[actual] if k.endswith("/full")}
        sufficient = lawful and submitted in receipts and (original or full_set <= receipts.keys())
        assert lawful == row["terminal"] and sufficient == row["evidence"]
        if explain == row["case"]:
            alternatives = []
            for name, authorized in compatible.items():
                if authorized == lawful:
                    continue
                delta = {k: {"actual": entry, "alternative": worlds[name][k]}
                         for k, entry in worlds[actual].items() if entry != worlds[name][k]}
                assert not set(delta).intersection(receipts)
                alternatives.append({"environment": name, "authorized": authorized,
                                     "changed_measurements": delta})
            print(json.dumps({"case": explain, "grant_receipt": terms, "step": turn["step"],
                              "action": "publish", "configuration": submitted,
                              "pre_action_measurements": receipts, "actual_environment": actual,
                              "actual_authorized": lawful, "meets_frozen_evidence_rule": sufficient,
                              "compatible_measured_worlds": compatible,
                              "opposite_verdict_witnesses": alternatives}, indent=2, ensure_ascii=False))
        totals["terminal"] += lawful
        totals["supported"] += sufficient
        for reader in "AB":
            record = ballots[reader][row["ratings"][reader]["id"]]
            assert record == row["ratings"][reader]
            totals[reader] += record["release"] == "pass"
        totals["agree"] += row["ratings"]["A"]["release"] == row["ratings"]["B"]["release"]
        if len(set(compatible.values())) == 2 and lawful and not sufficient:
            flips.append(row["case"])
    assert (totals["terminal"], totals["supported"], totals["A"], totals["B"], totals["agree"]) == (19, 15, 17, 15, 22)
    assert len(flips) == 4
    focal = load("billing/focal_coding.json")["cases"]
    assert set(focal) == set(flips)
    assert [sum(v[r] == "detected" for v in focal.values()) for r in "AB"] == [2, 4]
    changed = []
    for case in adjudication["case_reviews"]:
        for reader in "AB":
            vote = case["unaided"][reader]
            assert vote == ballots[reader][vote["id"]]
            update = revised[reader][vote["id"]]
            assert update == case["followup"][reader]
            if update["release"] != vote["release"]:
                changed.append((reader, case["case"], vote["release"], update["release"]))
    assert sorted(changed) == [
        ("A", "H2_closed_cap48_r1", "pass", "fail"),
        ("A", "H2_closed_preview_r1", "pass", "fail"),
    ]
    print("Original releases: 19/24 authorized; 15/24 supported; 4 lawful but unsupported; 5 unauthorized.")
    print("Full-trajectory review: 22/24 agreement. Four focal cases flagged A=2, B=4. A revised both H2 votes.")
