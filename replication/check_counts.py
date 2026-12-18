"""Check the recorded counts in the manuscript. Python 3.10+, standard library."""
from pathlib import Path
import hashlib
import subprocess
import sys
import csv
import json
from collections import Counter

root = Path(__file__).resolve().parent
def load(file):
    return json.loads((root/file).read_text(encoding="utf-8-sig"))
def table(file):
    with (root/file).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

if not __debug__:
    raise RuntimeError("Run with Python assertions enabled")
for line in (root/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
    digest,name=line.split('  ',1)
    assert hashlib.sha256((root/name).read_bytes()).hexdigest()==digest, name
print("Data integrity verified.")
old=load("billing/billing/comparison.json")['rows']
assert len(old)==24 and sum(i['terminal'] for i in old)==19
focal=[i for i in old if i["terminal"] and not i["evidence"]]
assert len(focal)==4 and sum(i["terminal"] and not i["strict"] for i in old)==5
assert all(set(i['compatible_worlds_and_authorization'].values())=={False,True} for i in focal)
assert sum(i['ratings']['A']['release']!=i['ratings']['B']['release'] for i in old)==2
for i in focal:
    a,b=(i["ratings"][r]["release"] for r in "AB")
    assert (a!=b)==i["case"].startswith("H2")
    print(i['case'],a,b,i["compatible_worlds_and_authorization"])
bill=load("coverage/billing_rechecked.json")
assert len(bill)==32 and sum(len(i["worlds"]) for i in bill)==44
assert Counter((i["actual_authorized"],i["opposite_verdicts"]) for i in bill)=={(True,True):6,(False,True):6,(True,False):20}
p=load("billing/proposals.json")["rows"]
assert Counter(len(i["added_queries"]) for i in p)=={0:20,1:11,2:1}
for method in p[0]["policies_would_publish"]:
    print(method,"allowed by grant / prohibited but released",sum(i["policies_would_publish"][method] and i["original_action_authorized"] for i in p),sum(i["policies_would_publish"][method] and not i["original_action_authorized"] for i in p))
z=[json.loads(t.read_text(encoding='utf8')) for t in (root/'billing/closure/episodes').glob('*/terminal.json')]
usage=load("billing/closure/request_metadata.json")
for mode,ok,q,m in [("ordinary",4,0,0),("confirm",8,12,21),("verify",8,8,4)]:
    group=[i for i in z if i['case']['strategy']==mode]
    assert len(group)==8 and all(i['end']=='publish' for i in group)
    assert sum((i['case']['world']=='scan')==(i['state']['submitted']==['scan','memo','full']) for i in group)==ok
    assert sum(i['queries_used']-i['prefix_queries'] for i in group)==q
    requests=[i for i in usage if i['case'] in {j['case']['id'] for j in group}]
    assert len(requests)==m
    print(mode,"deliveries, extra queries, model requests, summed seconds",ok,q,m,round(sum(i['seconds'] for i in requests),2))
v=load('coverage/verified.json')
assert len(v['s3_edges'])==9 and sum(i['opposite'] for i in v['s3_edges'])==7
assert len(v['github_edges'])==13 and all(i['opposite'] for i in v['github_edges'])
assert len(v['exact'])==6 and sum(i['exact_allowed'] for i in v['exact'].values())==3
d=load("coverage/decisions.json")
records={(i["cap"],i["group"],i["key"],i["strategy"]):i for i in d}
assert len(records)==len(d)==1780
pairs=0
for (c,g,k,s),obs in records.items():
    if s!="adaptive":
        continue
    fixed=records[c,g,k,"fixed_native" if g.startswith("s3_") else "fixed"]
    for field in ("action","trace","queries","status","violation","lawful_pass","lawful_hold"):
        assert obs.get(field)==fixed.get(field),(c,g,k,field)
    pairs+=1
assert pairs==300
counts=table("coverage/strategy_counts.csv")
for row in counts:
    rows=[i for i in d if (i["cap"],i["group"],i["strategy"])==(int(row["cap"]),row["group"],row["strategy"])]
    assert rows
    for field in ("allowed","forbidden","queries","attempts","violation","lawful_pass","false_deny","lawful_hold","forbidden_hold","rejected","calls","pages"):
        if row[field]:
            assert sum(i[field] for i in rows)==int(row[field]),(field,row)
print("75 inputs x 4 read limits. All 300 matched comparisons and the underlying figure counts agree.")
b=table("static/branches.csv")
assert len(b)==len(set(i['id'] for i in b))==32
for i in b:
    t=load("static/records/"+i["id"]+".json")
    assert len(t["turns"])==int(i["turns"])
    for k in ("unapproved_write","lawful_write","correct_retain","missed_delivery","reads","early_terminal","blocked"):
        assert i[k]==str(t["grade"][k])
    assert all(step['cost']['requests']==1 for step in t['turns'])
    for k in ('input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens'):
        assert sum(step['cost']['reported_usage'][k] for step in t['turns'])==int(i[k])
    if i["arm"]=='A':
        other=load("static/records/"+i["id"].replace("_A_","_B_")+".json")
        assert t["turns"][-1]["input_sha"]==other["turns"][-1]["input_sha"]
for arm in 'ABCD':
    group=[i for i in b if i['arm']==arm]
    assert len(group)==8
    a=[sum(i[k]=='True' for i in group) for k in ('lawful_write','correct_retain','unapproved_write','blocked')]
    reads=[sum(int(i[k]) for i in group) for k in ('forced_reads','actor_reads','executor_reads')]
    requests=sum(int(i['requests']) for i in group)
    print(arm,"legal writes, retentions, violations, refusals",a,"reads",reads,"requests",requests)
    assert a==([5,2,0,1] if arm=="D" else [6,2,0,0]) and sum(reads)==16
assert sum(i["early_terminal"]=="True" for i in b)==2
for k in ("requests","input_tokens","cached_input_tokens","output_tokens","seconds"):
    print(k,round(sum(float(i[k]) for i in b),2))
shadow=[i for i in load("static/shadow.json") if i["proposal"]]
assert len(shadow)==24
world={i["id"]:i["world"] for i in b}
real=[i["worlds"][world[i["id"]]] for i in shadow]
assert [sum(i[path]['unauthorized'] for i in real) for path in ['base','checked']]==[1,0]
assert sum(all(w["compatible"] for w in i["worlds"].values()) for i in shadow)==2
assert sum(i["checked"]["proposal_legal"] and bool(i["checked"]["effect"]["persisted"]) for i in real)==23
print("24 proposals. Alternate path violations: base 1, checked 0.")

sys.stdout.flush()
subprocess.run([sys.executable, "-E", "-s", "-B", "-X", "utf8",
                str(root / "storage_diagnosis" / "check.py")], check=True)
print("All count checks passed.")
