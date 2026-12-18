"""Recompute the storage negative control from recorded evidence, in memory."""
import argparse
import csv
import io
from collections import Counter
from pathlib import Path

from analyze import diagnostic, live, load, sha

BASE = Path(__file__).resolve().parent
FIRST = BASE / "first"


def check_hashes(folder, hashes):
    for name, expected in hashes.items():
        f = folder / name
        assert f.resolve().is_relative_to(BASE.parent) and sha(f) == expected, name


def verify_records(extra):
    check_hashes(BASE, load(BASE / "design_lock.json")["sha256"])
    check_hashes(BASE, load(BASE / "run_lock.json")["files"])
    rep = load(BASE / "reproduction.json")
    assert rep["same_operation_counts"] and len(rep["identical_sha256"]) == 10
    recorded = load(FIRST / "run.json")
    for name in ["first", "verify"] + ([extra] if extra else []):
        folder = BASE / name
        assert name.isalnum() and folder.resolve().parent == BASE
        assert load(folder / "start.json")["run_lock"] == sha(BASE / "run_lock.json")
        run = load(folder / "run.json")
        if name in ("first", "verify"):
            assert run["end"] == rep["first_run" if name == "first" else "second_run"]
        assert run["calls"] == recorded["calls"] and run["sha256"] == recorded["sha256"]
        assert run["rows"] == 13824 and run["unique_terminals"] == 1128
        check_hashes(folder, run["sha256"])
        check_hashes(folder, rep["identical_sha256"])
    shadow = {k: v for k, v in recorded["calls"].items() if k.startswith("shadow.")}
    assert load(FIRST / "admission.json")["calls"] == shadow
    assert len(load(FIRST / "shadow.json")) == 576 and sum(shadow.values()) == 6192
    print("Frozen files and both recorded runs agree. Shadow operations per run:", sum(shadow.values()))


def check_csv(name, rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=rows[0])
    writer.writeheader()
    writer.writerows(rows)
    assert out.getvalue().encode("utf8") == (FIRST / name).read_bytes(), name


def recount():
    cases = load(FIRST / "diagnosis.json")
    index = {r["id"]: r for r in cases}
    assert len(index) == len(cases) == 252
    assert Counter(len(r["truth"]["pivotal"]) for r in cases) == {0: 231, 1: 17, 2: 4}
    localization, edges = diagnostic(cases)
    check_csv("localization.csv", localization)
    check_csv("edges.csv", edges)

    terminals = load(FIRST / "physical.json")
    with (FIRST / "delivery.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 13824 and len(terminals) == 1128
    assert {r["end"] for r in rows} == set(terminals)
    totals, paired = live(rows, index, terminals)
    check_csv("totals.csv", totals)
    check_csv("paired.csv", paired)
    summary = dict(
        edges=len(edges),
        edge_counts={k: sum(e[k] for e in edges) for k in
                     ("grant_flip", "pivotal", "refusal_change", "violation_change")},
        localization=[r for r in localization if r["group"] == "all" and r["bit"] == "*"],
        delivery=[r for r in totals if r["group"] == "all"],
        paired=paired,
    )
    assert summary == load(FIRST / "summary.json")
    assert all(r["unauthorized"] == r["false_denial"] == 0 for r in rows)
    print("252 histories, 21 with pivotal facts. One-bit pairs:", len(edges))
    print("Method   exact/252  delivered/216  lawful holds  reads  ineffective  attempts  HTTP412")
    for method in ("R0", "R1", "R2", "PA"):
        exact = next(r["exact"] for r in summary["localization"]
                     if r["method"] == method and r["endpoint"] == "effective")
        main = next(r for r in summary["delivery"] if r["method"] == method
                    and r["plan"] == "narrow" and r["budget"] == 1)
        assert main["opportunities"] == 576 and main["authorized"] == 216
        print(f"{method:6} {exact:11} {main['delivered']:14} {main['hold_legal']:13}"
              f" {main['reads']:6} {main['ineffective']:12} {main['attempt']:9} {main['http412']:8}")

    # Match each observation and state, including the exact query sequence and terminal.
    def by_method(method):
        return {(r["history"], r["world"], r["plan"], r["budget"]):
                {k: v for k, v in r.items() if k != "method"}
                for r in rows if r["method"] == method}

    audit = by_method("PA")
    assert len(audit) == 3456 and audit == by_method("R2")
    print("R2 and PA agree on all 3,456 matched records across plans and budgets.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions by omitting -O and -OO.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extra", nargs="?", help="Also check a completed local rerun by folder name")
    verify_records(parser.parse_args().extra)
    recount()
