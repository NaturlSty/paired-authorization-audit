"""Pinned data sources and disposable back ends. No online client is needed."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(ROOT/'billing'))
from native.resolve import run_resolver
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
    # Recomputed outcomes and tables are loaded by replay.py before this iterator.
    import billing_pairs as bp
    for p, r in zip(read(ROOT/"billing/proposals.json")["rows"],bp.verified_rows,strict=True):
        assert (p["case"],p["corpus"])==(r["case"],r["corpus"])
        yield p,r,bp.verified_tables[r["actual_world"]]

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
    rows = probe.projection()["selected"]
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
    for case in probe.projection()['august']:
        yield case['issue'],case['proposal'],case['registry']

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


