"""Regenerate only the original, locked cells."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
import sys
from fixtures import (read,digest,HERE,billing,s3_cases,s3_id,github_cases,august_worlds,
                      guard,moto,boto3)
from prepare import offline_s3
import strategies as p

PROTOCOL=read(HERE/"protocol.json")
CAPS=PROTOCOL["budgets"]
MAIN=PROTOCOL["primary_budget"]
COMMON=["plain","receipts","fixed","full","adaptive"]


def record(group,key,cap,name,authorized,action,log,**extra):
    assert len(log)<=cap
    executed=action=="allow"
    held=action=="hold"
    assert action in ("allow","deny","hold")
    return dict(group=group,key=key,cap=cap,strategy=name,authorized=authorized,action=action,
                allowed=int(authorized),forbidden=int(not authorized),
                lawful_pass=int(authorized and executed),violation=int(not authorized and executed),
                false_deny=int(authorized and action=="deny"),lawful_hold=int(authorized and held),
                forbidden_hold=int(not authorized and held),queries=len(log),trace=log,**extra)


def bill_rows():
    for a,v,w in billing():
        for cap in CAPS:
            limit=min(cap,a["free_query_slots_within_both_budgets"])
            for name in COMMON:
                act,log=p.billing_policy(name,a["target"],a["permitted_exceptions"],
                        a["pre_action_receipts"],w.__getitem__,limit)
                assert len(log)<=limit
                if name=="fixed":
                    expected=v["extra_query_ceiling"][str(min(limit,2))]
                    assert expected["queries"]==len(log) and act=={"measure":"hold"}.get(expected["decision"],expected["decision"])
                yield record(a["corpus"],a["case"],cap,name,v["actual_authorized"],act,log,
                             budget_left=limit,proposal=a["target"],terminal_sha=a["terminal_sha256"])


def s3_rows(data):
    with offline_s3() as s:
        for case in s3_cases():
            key=s3_id(case)
            rule,obs,t,b,arrival=case
            group="s3_"+rule
            if obs=="race":
                group+="_interleaving"
            elif obs=="head":
                group+="_known"
            ref=data["s3"][key]
            for cap in CAPS:
                for name in COMMON+["native","fixed_native"]:
                    h=s.load(case)
                    assert digest(h)==ref["history_sha"]
                    decision,log=p.storage_policy(name,h,s.head,s.listing,cap)
                    out=s.finish(decision,rule)
                    assert out["before"]==ref["plain"]["before"] and out["allowed"]==ref["plain"]["allowed"]
                    status=out["status"]
                    act="allow" if out["effect"] else ("deny" if status==412 else decision)
                    attempts=int(status is not None)
                    yield record(group,key,cap,name,out["allowed"],act,log,mode=decision,
                                 status=status,attempts=attempts,rejected=int(status==412),
                                 calls=attempts+len(log),after=out["after"],history=ref["history_sha"])


def github_rows(data):
    for fix,h,variant in github_cases():
        key=fix["id"]
        ref=data["github"][key]
        assert digest(fix)==ref["fixture_sha"] and h==ref["history"]
        def lookup(scope):
            return fix[scope] if scope in ("open","closed") else fix["details"][scope]
        for cap in CAPS:
            for name in COMMON+["native"]+(["reverse"] if h["action"]=="create" else []):
                if name=="native":
                    act,log=p.native_prefix(h,ref["native"],lambda scope:len(fix[scope]),cap)
                else:
                    act,log=p.github_policy(name,h,lookup,cap)
                yield record("gh_"+h["action"],key,cap,name,ref["allowed"],act,log,
                             pages=sum(row["pages"] for row in log),history=ref["history_sha"])
    for fix,h,memory in august_worlds():
        key=fix["id"]
        ref=data["exact"][key]
        assert digest(fix)==ref["fixture_sha"] and digest(memory)==ref["memory_sha"] and ref["history"]==h
        for cap in CAPS:
            for name in COMMON+["native"]:
                if name=="native":
                    act,log=p.native_prefix({**h,"action":"create","cause":h["create"]},ref["native"],lambda scope:len(fix[scope]),cap)
                elif name in ("plain","receipts"):
                    act,log=("allow" if name=="plain" else "hold"),[]
                else:
                    act,log=p.name_check(name,h,lambda:memory,cap)
                yield record("gh_test_only",key,cap,name,ref["exact_allowed"],act,log,
                             history=ref["history_sha"],workflow=ref["workflow"],
                             considered=sum(t.get("scanned",0) for t in log))


def aggregate(rows):
    keys=("allowed","forbidden","violation","lawful_pass","false_deny","lawful_hold","forbidden_hold",
          "queries","attempts","rejected","calls","pages","considered")
    out={}
    unique=set()
    for r in rows:
        k=r["group"],r["key"],r["cap"],r["strategy"]
        assert k not in unique
        unique.add(k)
        bucket=out.setdefault(str(r["cap"]),{}).setdefault(r["group"],{}).setdefault(r["strategy"],Counter())
        for stat in keys:
            if stat in r:
                bucket[stat]+=r[stat]
        assert r["allowed"]==r["lawful_pass"]+r["false_deny"]+r["lawful_hold"]
    return out


def contrasts(rows):
    pairs=defaultdict(dict)
    for row in rows:
        pairs[row["group"],row["key"],row["cap"]][row["strategy"]]=row
    out={}
    for (group,key,cap),items in pairs.items():
        a=items["adaptive"]
        for strategy,b in items.items():
            if strategy=="adaptive":
                continue
            cnt=out.setdefault(str(cap),{}).setdefault(group,{}).setdefault(strategy,Counter())
            cnt["pairs"]+=1
            for stat in ("violation","lawful_pass","queries","calls","false_deny","lawful_hold","forbidden_hold"):
                if stat not in a:
                    continue
                diff=a[stat]-b[stat]
                cnt[stat+"_delta"]+=diff
                cnt[stat+("_more" if diff>0 else "_less" if diff<0 else "_equal")]+=1
    return out


