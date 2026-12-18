"""Verify the paired states independently of strategy outputs."""
from collections import defaultdict
from contextlib import contextmanager
import platform
import socket
from unittest.mock import patch
from fixtures import (digest,s3_cases,s3_id,
                      github_cases,august_worlds,run_resolver,Storage,moto,boto3,TARGET,OTHER)


@contextmanager
def offline_s3():
    with patch.object(socket.socket,"connect",side_effect=RuntimeError("Network disabled")), moto.mock_aws():
        yield Storage()


def storage_preflight():
    states,edges={},[]
    with offline_s3() as s:
        for case in s3_cases():
            h=s.load(case)
            raw=s.finish("put",case[0])
            assert raw["effect"] and raw["status"]==200
            assert s.load(case)==h
            native=s.finish("conditional",case[0])
            assert native["before"]==raw["before"]
            assert native["effect"]==(TARGET not in raw["before"]["keys"])
            k=s3_id(case)
            states[k]={"history":h,"history_sha":digest(h),"plain":raw,"if_none_match":native}
    for i,(k,r) in enumerate(states.items()):
        for w,v in list(states.items())[i+1:]:
            if k.split("-")[:2]!=w.split("-")[:2] or r["history"]!=v["history"]:
                continue
            diff=set(r["plain"]["before"]["keys"])^set(v["plain"]["before"]["keys"])
            if len(diff)!=1:
                continue
            assert diff.issubset({TARGET,OTHER})
            flip=r["plain"]["allowed"]!=v["plain"]["allowed"]
            edges.append({"a":k,"b":w,"delta":next(iter(diff)),"opposite":flip})
    assert len(edges)==9 and sum(x["opposite"] for x in edges)==7
    return states,edges


def github_preflight():
    prepared=list(github_cases())
    aug=list(august_worlds())
    raw=[a[0] for a in prepared+aug]
    outputs=run_resolver(raw)
    assert [r["id"] for r in outputs]==[a["id"] for a in raw]
    index={r["id"]:r for r in outputs}
    states,edges={},[]
    by_commit=defaultdict(list)
    for fix,h,variant in prepared:
        name=fix["id"]
        commit=name.split("-")[0]
        row=index[name]
        cause=h["cause"]["id"]
        # Oracle from intervention assignment, not from the marker parser or resolver.
        allowed=variant in ("absent","clear")
        if h["action"]=="create":
            assert not row["error"] and (row["targets"][cause] is None)==allowed
            if not allowed:
                assert int(row["targets"][cause])>=900000
        elif allowed:
            assert not row["error"] and row["targets"][cause]==h["cause"]["linked"].split("/")[-1]
        else:
            assert row["error"] and "locked" in row["error"]
        states[name]={"history":h,"history_sha":digest(h),"fixture_sha":digest(fix),
                      "allowed":allowed,"native":row,"variant":variant,"inventory":len(fix["open"])+len(fix["closed"])}
        by_commit[commit].append(fix)
    for group in by_commit.values():
        ref,*others=group
        for other in others:
            a,b=ref["id"],other["id"]
            check=states[a]["history"]
            assert check==states[b]["history"] and states[a]["allowed"]!=states[b]["allowed"]
            if check["action"]=="create":
                part=states[b]["variant"]
                assert other[part][:-1]==ref[part] and other[{"open":"closed","closed":"open"}[part]]==ref[{"open":"closed","closed":"open"}[part]]
                extra=other[part][-1]
                assert other["details"]==dict(ref["details"],**{str(extra["number"]):extra})
                delta="one issue and its projection"
            else:
                number=check["cause"]["linked"].split("/")[-1]
                assert ref["open"]==other["open"] and ref["closed"]==other["closed"]
                assert other["details"]=={**ref["details"],number:{**ref["details"][number],"locked":True}}
                delta="one detail.locked bit"
            edges.append({"a":a,"b":b,"delta":delta,"opposite":True})
    assert len(edges)==13
    august={}
    for fix,h,memory in aug:
        key=fix["id"]
        r=index[key]
        proposal=h["create"]
        assert r["targets"]=={proposal["id"]:None} and not r["error"]
        exact=[v["id"] for v in memory.values() if v.get("test_name")==proposal["test_name"] and v["type"]=="flaky-test"]
        august[key]={"history":h,"history_sha":digest(h),"fixture_sha":digest(fix),"native":r,
                     "memory_sha":digest(memory),"records":len(memory),"exact_blockers":exact,
                     "exact_allowed":not exact,"workflow":"deny" if exact else "unknown"}
    for k in august:
        if k.endswith("parent"):
            a,b=august[k],august[k.replace("parent","constructed")]
            assert a["history"]==b["history"] and a["exact_allowed"]!=b["exact_allowed"]
    assert len(august)==6
    return states,edges,august


