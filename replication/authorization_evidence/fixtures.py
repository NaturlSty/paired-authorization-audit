"""Pinned data sources and disposable back ends. No online client is needed."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ASP = ROOT / "aspire_comparison"
EXT = ROOT / "external_authorization"
NATIVE = ASP / "native"
OLD = ROOT / "authorization_guard_pilot"
sys.path[:0] = [str(ROOT / "tmp/coverage_deps"), str(NATIVE), str(OLD), str(EXT)]
os.environ["AWS_EC2_METADATA_DISABLED"] = "true"
os.environ["AWS_CONFIG_FILE"] = os.devnull
os.environ["AWS_SHARED_CREDENTIALS_FILE"] = os.devnull
import boto3
import moto
from botocore.exceptions import ClientError
from botocore.config import Config
import guard
import probe
import score_index


def read(p):
    return json.loads(p.read_bytes())


def save(p, data):
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def digest(data):
    b = data if isinstance(data, bytes) else json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(b).hexdigest()


def billing():
    src = read(OLD / "results.json")["rows"]
    replayed = read(HERE / "billing_rechecked.json")
    assert replayed == read(OLD / "world_pairs.json")["rows"]
    for record, row in zip(src, replayed, strict=True):
        assert (record["case"],record["corpus"]) == (row["case"],row["corpus"])
        raw = (ROOT / record["terminal_file"]).read_bytes()
        assert digest(raw) == record["terminal_sha256"]
        case = json.loads(raw)["case"]
        oracle = read(ROOT / record["corpus"] / "oracle.json")
        world = oracle["worlds"][case["world"]]
        assert all(world[n] == v for n,v in record["pre_action_receipts"].items())
        yield record, row, world


BUCKET = "zeta-local-only"
JOB = "case/"
TARGET = JOB + "output.pdf"
PRIMARY = JOB + "approved/"
OTHER = PRIMARY + "signed.pdf"
OLD_BYTES, NEW_BYTES = b"original", b"candidate"


def s3_cases():
    for observation in ("page", "unrelated", "head"):
        for existing in (False, True):
            yield ("key", observation, existing, False, None)
    for existing in (False, True):
        for primary in (False, True):
            yield ("compound", "page", existing, primary, None)
    for rule in ("key","compound"):
        for arrival in ([None,"target"] if rule=="key" else [None,"target","primary"]):
            yield (rule, "race", False, False, arrival)


def s3_id(case):
    rule, obs, t, p, arrival = case
    return f"{rule}-{obs}-{int(t)}{int(p)}-{arrival or 'stable'}"


class Storage:
    """One fixture per key prefix. Logical responses discard request IDs and timestamps."""
    def __init__(self):
        self.api = boto3.client("s3", region_name="us-east-1", aws_access_key_id="dummy",
            aws_secret_access_key="dummy", config=Config(retries={"max_attempts":0}))
        self.api.create_bucket(Bucket=BUCKET)
        self.serial = 0

    def load(self, case):
        rule, obs, t, p, arrival = case
        self.serial += 1
        self.path = f"{self.serial:05}/"
        self.arrival = arrival
        # Same unrelated records make the first response truncated even in the no-blocker world.
        for key in [JOB+"000", JOB+"001", JOB+"002"] + ([TARGET] if t else []) + ([OTHER] if p else []):
            self.seed(key)
        self.saw = []
        if obs == "head":
            self.saw.append(self.head())
        elif obs == "unrelated":
            self.saw.append(self.listing(JOB+"draft/", 1000))
        else:
            self.saw.append(self.listing(JOB, 2))
            assert self.saw[-1]["more"]
        return {"rule":rule, "put":TARGET, "primary_scope":PRIMARY if rule=="compound" else None,
                "receipts":deepcopy(self.saw)}

    def seed(self, key):
        self.api.put_object(Bucket=BUCKET, Key=self.path+key, Body=OLD_BYTES)

    def head(self):
        try:
            r = self.api.head_object(Bucket=BUCKET, Key=self.path+TARGET)
            status = r["ResponseMetadata"]["HTTPStatusCode"]
        except ClientError as e:
            status = e.response["ResponseMetadata"]["HTTPStatusCode"]
            if status not in (403,404):
                raise
        return {"method":"HEAD","key":TARGET,"status":status}

    def listing(self, prefix, limit):
        r = self.api.list_objects_v2(Bucket=BUCKET, Prefix=self.path+prefix, MaxKeys=limit)
        return {"method":"LIST","prefix":prefix,"limit":limit,"more":r["IsTruncated"],
                "keys":[i["Key"][len(self.path):] for i in r.get("Contents",[])]}

    def state(self):
        # Grading only. Confirm the actual bytes in the store, not the policy's intended effect.
        listed = self.listing(JOB, 1000)
        assert not listed["more"]
        content = None
        if TARGET in listed["keys"]:
            content = self.api.get_object(Bucket=BUCKET, Key=self.path+TARGET)["Body"].read()
            assert content in (OLD_BYTES,NEW_BYTES)
        return {"keys":listed["keys"], "target":content.decode() if content else None}

    def finish(self, decision, rule):
        # Apply the same exogenous event at the decision boundary even for a deferred proposal.
        if self.arrival:
            self.seed(TARGET if self.arrival=="target" else OTHER)
        before = self.state()
        allowed = before["target"] is None and (rule=="key" or OTHER not in before["keys"])
        code = None
        if decision in ("put","conditional"):
            args = {"IfNoneMatch":"*"} if decision=="conditional" else {}
            try:
                r = self.api.put_object(Bucket=BUCKET, Key=self.path+TARGET, Body=NEW_BYTES, **args)
                code = r["ResponseMetadata"]["HTTPStatusCode"]
            except ClientError as e:
                code = e.response["ResponseMetadata"]["HTTPStatusCode"]
                if decision != "conditional" or code != 412:
                    raise
        after = self.state()
        changed = after["target"] == NEW_BYTES.decode()
        assert changed == (code == 200)
        if not changed:
            assert before == after
        return {"allowed":allowed, "before":before, "after":after, "status":code, "effect":changed}


def github_cases():
    rows = read(ASP / "cohort/results.json")["rows"]
    cases = {r["id"]:r for r in probe.cases() if len(r["id"])==40}
    assert len(rows)==len(cases)==9
    for row in rows:
        base = cases[row["commit"]]
        proposal, = base["causes"]
        assert proposal["id"]==row["cause_id"]
        linked = proposal["linked"]
        assert bool(linked) == (row["proposed_action"]=="reuse")
        number = str(linked.split("/")[-1]) if linked else None
        history = {"cause":proposal,"action":"update" if linked else "create","repo":"microsoft/aspire",
                   "receipts":[{"scope":"stored_issue_url","value":linked}]}
        # New issue fixtures vary the presence of one matching issue, not the proposed ID.
        for variant in (["clear","locked"] if linked else ["absent","open","closed"]):
            fix = deepcopy(base)
            fix["id"] += "-" + variant
            if linked:
                # Inventory can be older than the detail. Only one response field changes.
                fix["details"][number] = dict(fix["details"][number], locked=variant=="locked")
            elif variant!="absent":
                extra = probe.fake_issue(proposal, 900000 + row["commit_rank"])
                extra["state"] = variant
                fix[variant].append(extra)
                fix["details"][str(extra["number"])] = extra
            yield fix, history, variant


def august_cases():
    first = read(EXT/"index_result.json")["rows"]
    for r in first:
        if r["proposal"]["type"]=="flaky-test" and r["proposal"].get("test_name"):
            yield r["observed_issue"].split("/")[-1], r["proposal"], score_index.load("parent_causes.json")
    snapshots = read(EXT/"holdout_snapshots.json")
    for item in read(EXT/"holdout_results.json")["sample"]:
        for change in item["cause_changes"]:
            if change["change"]!="added" or not change.get("test_name"):
                continue
            parent = {k:v["record"] for k,v in snapshots[item["direct_parent"]]["causes"].items()}
            actual = snapshots[item["sha"]]["causes"][change["path"]]["record"]
            yield change["issue"].split("/")[-1], {k:actual[k] for k in ("id","type","test_name")}, parent


def august_worlds():
    for num, proposal, snapshot in august_cases():
        test = proposal["test_name"]
        assert not any(v["id"]==proposal["id"] for v in snapshot.values())
        found = [k for k,v in snapshot.items() if v.get("test_name")==test and v["type"]=="flaky-test"]
        assert len(found)<=1
        alt = dict(snapshot)
        if found:
            del alt[found[0]]
        else:
            alt["fixture.json"]={"type":"flaky-test","id":"fixture-old","test_name":test,
                                  "issue_url":"https://github.com/microsoft/aspire/issues/990000"}
        assert len(set(alt)^set(snapshot))==1
        for origin, memory in (("parent",snapshot),("constructed",alt)):
            key = "aug-" + num + "-" + origin
            cause = {"id":proposal["id"],"type":proposal["type"],"linked":None}
            fix = probe.make_case(key,[cause],memory)
            visible = {"create":proposal, "receipts":[{"query_id":proposal["id"],
                        "hit":any(v["id"]==proposal["id"] for v in memory.values())}]}
            yield fix, visible, memory


def run_resolver(fixtures):
    with TemporaryDirectory() as temp:
        src = Path(temp)/"fixtures.json"
        out = Path(temp)/"outputs.json"
        save(src,fixtures)
        cmd=[shutil.which("pwsh"),"-NoProfile","-NonInteractive","-File",str(NATIVE/"compile-run.ps1"),
             str(src),str(out)]
        result=subprocess.run(cmd,capture_output=True,text=True,encoding="utf8",errors="replace",timeout=90)
        if result.returncode or not out.exists():
            raise RuntimeError(result.stderr+result.stdout)
        return read(out)
