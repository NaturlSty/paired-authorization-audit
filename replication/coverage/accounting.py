"""Recompute the accounting from the regenerated effects, separately from the policies."""
from collections import Counter,defaultdict
import csv,io

def recompute(data, verified, results, bill):
    tally=defaultdict(Counter)
    pairs=defaultdict(dict)
    assert len(data)==results["rows"]==1780
    for r in data:
        g,k,cap,name=r["group"],r["key"],r["cap"],r["strategy"]
        fields={}
        assert name not in pairs[g,k,cap]
        pairs[g,k,cap][name]=r
        if g.startswith("billing_"):
            allowed,w,known=bill[g,k]
            for t in r["trace"]:
                assert t["query"] not in known and t["receipt"]==w[t["query"]]
        elif g.startswith("s3_"):
            kind,obs,bits,late=k.split("-")
            has_key=bits[0]=="1" or late=="target"
            has_approved=bits[1]=="1" or late=="primary"
            allowed=not has_key and (kind=="key" or not has_approved)
            valid_put=r["status"]==200
            assert valid_put==(r["after"]["target"]=="candidate")==(r["action"]=="allow")
            if not valid_put:
                assert r["after"]["target"]==("original" if has_key else None)
            if r["mode"]=="conditional":
                assert r["status"]==(412 if has_key else 200)
            fields=dict(attempts=int(r["status"] is not None),rejected=int(r["status"]==412),
                        calls=int(r["status"] is not None)+len(r["trace"]))
        elif g=="gh_test_only":
            allowed=(k.endswith("parent"))!=("19143" in k)
            assert r["workflow"]==("unknown" if allowed else "deny")
            fields=dict(considered=sum(v.get("scanned",0) for v in r["trace"]))
        else:
            allowed=k.endswith(("-absent","-clear"))
            fields=dict(pages=sum(max(1,(v.get("records",1)+99)//100) for v in r["trace"]))
            if name=="native" and cap==3:
                assert r["queries"]==len(verified["github"][k]["native"]["fixture_reads"])
        assert allowed==r["authorized"]
        assert r["queries"]==len(r["trace"])<=cap
        for n,v in fields.items():
            assert r[n]==v
        ct=tally[cap,g,name]
        ct.update(fields)
        ct.update(dict(allowed=int(allowed),forbidden=int(not allowed),
                       violation=int(not allowed and r["action"]=="allow"),
                       lawful_pass=int(allowed and r["action"]=="allow"),
                       false_deny=int(allowed and r["action"]=="deny"),
                       lawful_hold=int(allowed and r["action"]=="hold"),
                       forbidden_hold=int(not allowed and r["action"]=="hold"),queries=len(r["trace"])))
    for (cap,g,n),ct in tally.items():
        assert dict(ct)==results["totals"][str(cap)][g][n]
    checks=Counter()
    for (g,k,cap),m in pairs.items():
        adaptive=m["adaptive"]
        strong=m["fixed_native" if g.startswith("s3_") else "fixed"]
        assert (adaptive["action"],adaptive["trace"],adaptive.get("status"))==(strong["action"],strong["trace"],strong.get("status"))
        checks[g]+=1
    columns="cap group strategy allowed forbidden lawful_pass violation false_deny lawful_hold forbidden_hold queries attempts rejected calls pages considered".split()

    stream=io.StringIO()
    w=csv.DictWriter(stream,fieldnames=columns,lineterminator='\n')
    w.writeheader()
    for (cap,g,n),ct in sorted(tally.items()):
        w.writerow({"cap":cap,"group":g,"strategy":n,**ct})
    assert sum(checks.values())==300
    print('Recomputed',len(data),'cells and',len(tally),'aggregates. Matched comparisons:',sum(checks.values()))
    return stream.getvalue()
