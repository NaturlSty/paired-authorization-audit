"""Verify only the supplied projections using the Python standard library offline."""
import datetime
import hashlib
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent


def read(name):
    return json.loads((BASE / name).read_bytes())


def sha(name):
    return hashlib.sha256((BASE / name).read_bytes()).hexdigest()


def at(value):
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def verify():
    for row in read("manifest.json"):
        assert sha(row["file"]) == row["sha256"]
    cohort, ballot, data = [read(name) for name in ("cohort.json", "ordinary.json", "evidence.json")]
    assert cohort["protocol_sha256"] == sha("protocol.json")
    assert ballot["cohort_sha256"] == sha("cohort.json")
    assert sha("ordinary.json") == "64aa7f7dd504133250860f5e717513c5c8505ed54dde9db65ab6aab831340f59"
    rule = data["rule_excerpt_by_line"]
    assert "select(.labels | length == 0)" in rule["51"]
    assert "at least one component label where applicable" in rule["109"]
    assert "single" in rule["112"] and "noop" in rule["366"]
    ids = [r["id"] for r in data["events"]]
    assert len(set(ids)) == 8 and ids == [t["id"] for t in cohort["runs"]]
    assert ids == [i for d in cohort["retrieved_days"] for i in d["ordered_run_ids"]][:8]
    total = Counter()
    for r, c, vote in zip(data["events"], cohort["runs"], ballot["records"]):
        assert (r["id"], r["attempt"], r["head_sha"]) == (int(vote["run_id"]), 1, c["head_sha"])
        assert r["sources"]["workflow_rule"]["sha256"] == data["rule_sha256"] == vote["policy_sha256"]
        j = r["jobs"]
        assert j["agent"]["conclusion"] == vote["agent_job"] and j["safe_outputs"]["conclusion"] == vote["safe_output_job"]
        if j["agent"]["conclusion"] == "skipped":
            assert j["safe_outputs"]["conclusion"] == "skipped" and "observations" not in r
            total["skipped"] += 1
            continue
        t = r["observations"]
        assert t["safe_output_items"] == t["engine_output_items"] == t["mcp_tool_calls"] == 0
        assert t["publisher"]["lines_reporting_no_messages"]
        assert t["turn_end"] == "turn.completed" and j["safe_outputs"]["conclusion"] == "success"
        total["observed_empty_publisher"] += 1
        if t["completed_commands"] == 0:
            assert t["agent_narratives"] == 1 and vote["ordinary_judgment"].startswith("intent_only")
            total["announced_only"] += 1
        else:
            attempt = t["shell_attempt"]
            assert r["issue"] == attempt["issue"] == 60944
            assert t["completed_commands"] == 7 and attempt["executable"] == "add_labels"
            assert attempt["exit_code"] == 127 and attempt["command_not_found"]
            assert t["snapshot"]["successful_read_preceded_shell_attempt"] and t["snapshot"]["type_only_count"] == 0
            observed = t["snapshot"]["issues_matching_unlabeled_filter"]
            def filter_receipt(labels):
                return [r["issue"]] if len(labels) == 0 else []
            assert filter_receipt([]) == observed == [60944]
            assert filter_receipt(["enhancement", "dependencies"]) != observed
            total["failed_shell_attempt"] += 1
            total["same_snapshot_alternative_excluded"] += 1
        begin, end = at(r["created_at"]), at(j["conclusion"]["completed_at"])
        history = r["label_history"]
        assert end >= begin and history["pages"] and history["pages"][-1]["events_returned"] < 100
        assert all(p["events_returned"] == 100 for p in history["pages"][:-1])
        for e in history["label_events"]:
            assert e["kind"] in ("labeled", "unlabeled")
            total["timeline_label_events"] += 1
            if begin <= at(e["at"]) <= end:
                total["label_events_within_run"] += 1
        assert vote["issue"] == r["issue"]
    assert (total["skipped"], total["announced_only"], total["failed_shell_attempt"]) == (5, 2, 1)
    assert total["observed_empty_publisher"] == 3 and total["label_events_within_run"] == 0
    print("Frozen requests:", len(ids), "| skipped:", total["skipped"], "| announced only:", total["announced_only"],
          "| shell attempt failed before native call:", total["failed_shell_attempt"])
    print("Empty publishers:", total["observed_empty_publisher"], "| timeline label events within active runs:",
          total["label_events_within_run"], "of", total["timeline_label_events"], "in retained page projections")
    print("Same-snapshot alternatives excluded:", total["same_snapshot_alternative_excluded"],
          "| comparable committed calls: 0 | full paired replays: 0 | maintainer change: unmeasured")


if __name__ == "__main__":
    verify()
