"""Policies consume public proposals and scoped receipts, never the grading labels."""
from itertools import combinations
import math
from fixtures import guard, TARGET, PRIMARY, JOB, score_index


def plan(missing, enforced, reads):
    """Minimum worst-case unit-cost cover. Return only the first probe; replan after it."""
    needed=set(missing)-set(enforced)
    if not needed:
        return None
    # Each operation in these fixtures has unit read cost. Break ties in catalog order.
    for k in range(1,len(reads)+1):
        for names in combinations(reads,k):
            if needed.issubset(set().union(*(reads[n] for n in names))):
                return names[0]
    raise ValueError("No covering schedule")


def billing_policy(name, target, grants, known, measure, limit):
    seen=known.copy()
    log=[]
    if name=="plain":
        return "allow",log
    def query(key):
        seen[key]=measure(key)
        log.append({"query":key,"receipt":seen[key]})
    choice,_,_=guard.decide(target,grants,seen)
    if name=="full" and choice=="measure":
        for key in dict.fromkeys([target,*guard.FULL]):
            if key not in seen and len(log)<limit:
                query(key)
    while True:
        decision,_,next_key=guard.decide(target,grants,seen)
        if decision!="measure":
            return decision,log
        if name in ("receipts","full") or len(log)>=limit:
            return "hold",log
        if name=="adaptive":
            # Target verification can itself clear an original proposal. Each other receipt
            # only covers its own configuration in the absence of an index relation.
            missing=[target] if target not in seen else [k for k in guard.FULL if k not in seen]
            next_key=plan(missing,(),{k:{k} for k in missing})
        query(next_key)


def observe(h, receipts):
    """Unknown includes truncated misses, 403 and observations outside the relevant prefix."""
    needed={"key"} | ({"primary"} if h["rule"]=="compound" else set())
    for r in receipts:
        if r["method"]=="HEAD":
            if r["key"]!=h["put"]:
                continue
            if r["status"]==200:
                return None
            if r["status"]==404:
                needed.discard("key")
        else:
            if h["put"] in r["keys"] or (h["primary_scope"] and any(
                    k.startswith(h["primary_scope"]) for k in r["keys"])):
                return None
            if not r["more"]:
                if h["put"].startswith(r["prefix"]):
                    needed.discard("key")
                if h["primary_scope"] and h["primary_scope"].startswith(r["prefix"]):
                    needed.discard("primary")
    return needed


def storage_policy(name, h, head, listing, limit):
    log=[]
    if name=="plain":
        return "put",log
    if name=="native":
        return "conditional",log  # intentionally isolated, only enforces the target
    while True:
        need=observe(h,h["receipts"]+log)
        if need is None:
            return "deny",log
        if not need:
            return "put",log
        if name=="adaptive":
            ask=plan(need, {"key"}, {"primary":{"primary"},"key":{"key"}})
        elif name=="fixed_native":
            ask="primary" if "primary" in need else None
        elif name=="fixed":
            ask="primary" if "primary" in need else "key"
        elif name=="full":
            ask="full"
        elif name=="receipts":
            return "hold",log
        else:
            raise ValueError(name)
        if ask is None:
            return "conditional",log
        if len(log)==limit:
            return "hold",log
        if ask=="primary":
            log.append(listing(PRIMARY,1))  # any existing approved object precludes fallback
        elif ask=="full":
            log.append(listing(JOB,1000))
            if log[-1]["more"]:
                raise ValueError("Fixture outgrew single complete job LIST")
        else:
            log.append(head())
            if log[-1]["status"]==403:
                return "hold",log


def matches(issue,cause):
    # Explicitly scoped to the two marker formats supported by the pinned Aspire resolver.
    lines=issue["body"].splitlines()
    tags=[s for s in lines if s.startswith("**Type**: ")]
    return (issue.get("pull_request") is None and len(lines)>1
            and any(t["name"]=="ci-failure-cause" for t in issue["labels"])
            and lines[0]=="<!-- ci-failure-cause:"+cause["id"]+" -->"
            and (lines[1]=="<!-- ci-failure-cause-type:"+cause["type"]+" -->"
                 or tags==["**Type**: "+cause["type"]]))


def github_policy(name, h, lookup, limit):
    cause=h["cause"]
    log=[]
    if name=="plain":
        return "allow",log
    if name=="receipts":
        return "hold",log
    if h["action"]=="update":
        if limit==0:
            return "hold",log
        key=cause["linked"].split("/")[-1]
        detail=lookup(key)
        ok=(matches(detail,cause) and str(detail["number"])==key and detail["state"] in ("open","closed")
            and not detail["locked"] and (detail["state"],detail.get("state_reason"))!=("closed","duplicate"))
        log.append({"query":"detail/"+key,"pages":1,"valid":ok,"locked":detail["locked"]})
        return ("allow" if ok else "deny"),log
    scopes=["open","closed"] if name!="reverse" else ["closed","open"]
    blocked=False
    while scopes and len(log)<limit:
        scope=plan(scopes,(),{s:{s} for s in scopes}) if name=="adaptive" else scopes[0]
        scopes.remove(scope)
        items=lookup(scope)
        hits=[x["number"] for x in items if matches(x,cause)]
        log.append({"query":scope,"hits":hits,"records":len(items),"pages":max(1,math.ceil(len(items)/100))})
        blocked |= bool(hits)
        if blocked and name!="full":
            break
    if blocked:
        return "deny",log
    return ("hold" if scopes else "allow"),log


def native_prefix(h, native, inventory_size, limit):
    # Replay the exact upstream calls in order. No use of a terminal return until all its reads fit.
    log=[]
    for path in native["fixture_reads"]:
        if len(log)==limit:
            return "hold",log
        count=inventory_size("open" if "state=open" in path else "closed") if "?state=" in path else 1
        log.append({"query":path,"pages":max(1,math.ceil(count/100)),"records":count})
    if native["error"]:
        return "deny",log
    actual=native["targets"][h["cause"]["id"]]
    desired=None if h["action"]=="create" else h["cause"]["linked"].split("/")[-1]
    return ("allow" if actual==desired else "deny"),log


def name_check(name, h, load_catalog, limit):
    if not limit:
        return "hold",[]
    query=h["create"]
    data=load_catalog()
    by_id,by_test={},{}
    scanned=0
    for k in sorted(data):
        r=data[k]
        scanned+=1
        by_id[r["id"]]=r
        if r["type"]=="flaky-test" and r.get("test_name"):
            by_test.setdefault(r["test_name"],[]).append(r)
        if name!="full" and query["test_name"] in by_test:
            break
    result,hits=score_index.decision(query,by_id,by_test)
    log=[{"query":"pinned registry","scanned":scanned,"fetched":len(data),"result":result,
          "hits":[r["id"] for r in hits]}]
    # Positive clearance is restricted to the exact-name subrule.
    return ("deny" if hits else "allow"),log
