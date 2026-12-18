"""One frozen, offline S3 experiment. Run with assertions enabled."""
import csv
import hashlib
import inspect
import json
import os
import platform
import socket
import sys
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
PRE = BASE.parent / 'authorization_evidence'
sys.path.insert(0, str(BASE.parent / 'tmp' / 'coverage_deps'))
os.environ.update(AWS_EC2_METADATA_DISABLED='true', AWS_CONFIG_FILE=os.devnull,
                  AWS_SHARED_CREDENTIALS_FILE=os.devnull)
import boto3
import moto
from botocore.config import Config
from botocore.exceptions import ClientError
import independent

def read(file):
    return json.loads(file.read_bytes())

def save(file, data):
    with file.open('x', encoding='utf8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')

def hashfile(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def stamp():
    return datetime.now(timezone.utc).isoformat()

def key(d):
    return json.dumps(d, sort_keys=True, separators=(',',':'))

def ident(d):
    return hashlib.sha256(key(d).encode()).hexdigest()

def check(paths):
    for p, sha in paths.items():
        assert hashfile(BASE / p) == sha, p

if not __debug__:
    raise RuntimeError('Use standard Python without -O')
design = read(BASE/'design_lock.json')
check(design['sha256'])
cfg = read(BASE/'protocol.json')
# Import exact frozen S3 definitions without importing unrelated billing, GitHub and C# dependencies.
def reuse(file, start, stop):
    s=(PRE/file).read_text(encoding='utf8')
    segment=s[s.index(start):s.index(stop)]
    exec(compile(segment, str(PRE/file), 'exec'), globals())

reuse('fixtures.py','BUCKET = ', 'def github_cases(')
reuse('strategies.py','def observe(', 'def storage_policy(')
BITS='TPDZ'
WORLDS=[format(i,'04b') for i in range(16)]
assert ''.join(cfg['bits']) == BITS
assert (TARGET, OTHER) == tuple(cfg['bits'][x] for x in 'TP')
EXTRA={'P':'primary','T':'head','F':'full'}
COVER={'P':set('P'), 'T':set('T'), 'F':set(BITS)}
COUNT=Counter()

@contextmanager
def isolated(role):
    with patch.object(socket.socket,'connect',side_effect=RuntimeError('offline experiment')), moto.mock_aws():
        s=Storage()
        COUNT[role+'.setup.CreateBucket'] += 1
        s.phase='setup'
        def charge(model, **kw):
            COUNT[role+'.'+s.phase+'.'+model.name] += 1
        s.api.meta.events.register('before-call.s3.*',charge)
        actual_state=s.state
        def counted_state():
            s.phase='readback'
            try:
                return actual_state()
            finally:
                s.phase='mutation'
        s.state=counted_state
        yield s

def populate(s,w):
    s.serial+=1
    s.path=f'{s.serial:05}/'
    s.arrival=None
    s.phase='setup'
    for name in cfg['mandatory']:
        s.seed(name)
    for b,on in zip(BITS,w):
        if on=='1':
            s.seed(cfg['bits'][b])

def probe(s, q):
    if q=='head':
        return s.head()
    if q=='draft':
        return s.listing(JOB+'draft/',1000)
    if q=='primary':
        return s.listing(PRIMARY,1)
    if q=='full':
        return s.listing(JOB,1000)
    assert q.startswith('page')
    return s.listing(JOB,int(q[4:]))

def context(rule,path,replies):
    return dict(rule=rule,path=path,put=TARGET,
                primary_scope=PRIMARY if rule=='compound' else None,receipts=replies)

def finish(s,rule,path,decision):
    s.phase='mutation'
    return s.finish(path if decision=='submit' else decision,rule)

def verify_effect(w,rule,path,dec,o):
    # Grading only. Never provide these fields to the policy.
    permitted,writes,violates=independent.status(w,rule,path)
    keys=set(cfg['mandatory'])|{cfg['bits'][b] for b,on in zip(BITS,w) if on=='1'}
    assert o['before']=={'keys':sorted(keys),'target':'original' if '1'==w[0] else None}
    assert o['allowed']==permitted
    did=dec=='submit' and writes
    assert o['effect']==did and o['status']==(None if dec!='submit' else 200 if did else 412)
    assert o['after']==({'keys':sorted(keys|{TARGET}),'target':'candidate'} if did else o['before'])

def shadow_runs():
    rows=[]
    for w in WORLDS:
        with isolated('shadow') as s:
            # Separate read-only branch for matching evidence that may arrive after a hold.
            populate(s,w)
            s.phase='lookup_cache'
            supp={op:probe(s,q) for op,q in EXTRA.items()}
            for initial,rule,path in product(cfg['initial'],cfg['rules'],cfg['paths']):
                populate(s,w)
                s.phase='history'
                h=context(rule,path,[probe(s,initial)])
                outcome=finish(s,rule,path,'submit')
                verify_effect(w,rule,path,'submit',outcome)
                rows.append(dict(world=w,initial=initial,h=h,available=supp,observed=outcome))
    return rows

def paired_catalog(shadow):
    cat=defaultdict(dict)
    for row in shadow:
        cat[key(row['h'])][row['world']]=row
    return cat

def compatible(h,cat):
    # Only normalized prior responses and the public candidate states, no live identifier.
    group=cat[key({**h,'receipts':h['receipts'][:1]})]
    return {w:r for w,r in group.items()
            if all(reply in r['available'].values() for reply in h['receipts'][1:])}

def paired(h,cat):
    pool=compatible(h,cat)
    assert pool
    examples={}
    grant_examples={}
    refused=set()
    for w,rec in pool.items():
        left=rec['observed']
        for j,b in enumerate(BITS):
            if w[j]=='1':
                continue
            v=w[:j]+'1'+w[j+1:]
            if v not in pool:
                continue
            right=pool[v]['observed']
            if left['effect']!=right['effect']:
                refused.add(b)
            if left['allowed']!=right['allowed']:
                grant_examples.setdefault(b,[w,v])
                if left['effect'] and right['effect']:
                    examples.setdefault(b,[w,v])
    if not any(x['observed']['allowed'] for x in pool.values()):
        action='deny'
    elif not any(x['observed']['effect'] and not x['observed']['allowed'] for x in pool.values()):
        action='submit'
    else:
        action='read' if examples else 'hold'
    return dict(decision=action,flags=sorted(examples),grant=sorted(grant_examples),
                pairs=examples,grant_pairs=grant_examples,status_only_possible=sorted(refused),
                compatible=sorted(pool))

def receipt(h,method):
    # Same rule, grant and concrete invocation. Only treatment of execution and page range differs.
    unknown=observe(h,h['receipts'])
    if unknown is None:
        return dict(decision='deny',flags=[],grant=[])
    missed={'P' if x=='primary' else 'T' for x in unknown}
    if method=='R2':
        for r in h['receipts']:
            if r['method']=='LIST' and r['prefix']==JOB and r['more'] and r['keys']:
                upper=r['keys'][-1].encode()
                if upper >= TARGET.encode():
                    missed.discard('T')
                if upper >= (PRIMARY[:-1]+'0').encode():
                    missed.discard('P')
    need=missed.copy()
    if method in ('R1','R2') and h['path']=='conditional':
        need.discard('T')
    return dict(decision='read' if need else 'submit', flags=sorted(need),grant=sorted(missed))

def diagnosis(h,method,cat):
    return paired(h,cat) if method=='PA' else receipt(h,method)

def route(h,method,plan,budget,ask,cat):
    steps=[]
    while True:
        view={**h,'receipts':h['receipts']+[r['reply'] for r in steps]}
        d=diagnosis(view,method,cat)
        if d['decision']!='read':
            return d['decision'],steps
        if len(steps)==budget:
            return 'hold',steps
        q='F' if plan=='combined' and set(d['flags'])=={'P','T'} else (
            'P' if 'P' in d['flags'] else 'T')
        steps.append(dict(query=q,reply=ask(q)))

def preflight(shadow,cat):
    # Before policy scoring check the full observation partition against a separate implementation.
    assert len(shadow)==576
    for group in cat.values():
        h=next(iter(group.values()))['h']
        reference=independent.oracle(h)
        assert sorted(group)==reference['worlds']
        for w,row in group.items():
            for answer in row['available'].values():
                h2={**h,'receipts':h['receipts']+[answer]}
                assert w in independent.oracle(h2)['worlds']
    return dict(physical_states=len(WORLDS),histories=len(cat),exposures=len(shadow),
                full_history_and_readback_checks=True,calls=dict(COUNT))

def diagnostic_rows(cat):
    for entry in cat.values():
        h=next(iter(entry.values()))['h']
        truth=independent.oracle(h)
        findings={n:diagnosis(h,n,cat) for n in cfg['policies']}
        assert findings['PA']['compatible']==truth['worlds']
        yield dict(id=ident(h),history=h,truth=truth,methods=findings)

def cost(h,steps):
    ineffective=redundant=records=0
    for step in steps:
        o=independent.oracle(h)
        ineffective+=int(not COVER[step['query']].intersection(o['pivotal']))
        h={**h,'receipts':h['receipts']+[step['reply']]}
        new=independent.oracle(h)
        assert new['worlds']
        redundant+=int(o['worlds']==new['worlds'])
        v=step['reply']
        records+=int(v['status']==200) if v['method']=='HEAD' else len(v['keys'])
    return ineffective,redundant,records

def live_rows(cat, physical):
    # For any given state share only identical immutable reads and identical terminal histories.
    # Never reuse the shadow catalog for live receipt acquisition or live effects.
    for w in WORLDS:
        with isolated('live') as s:
            populate(s,w)
            s.phase='broker'
            cache={}
            def lookup(q):
                if q not in cache:
                    cache[q]=probe(s,q)
                return cache[q]
            trials=[]
            for initial,rule,path in product(cfg['initial'],cfg['rules'],cfg['paths']):
                h=context(rule,path,[lookup(initial)])
                assert w in cat[key(h)]
                for method,plan,cap in product(cfg['policies'],cfg['plans'],cfg['budgets']):
                    act,steps=route(h,method,plan,cap,lambda q:lookup(EXTRA[q]),cat)
                    assert len(steps)<=cap and act in ('submit','hold','deny')
                    trials.append((initial,h,method,plan,cap,act,steps))
            for initial,h,method,plan,cap,act,steps in trials:
                path,rule=h['path'],h['rule']
                seq=[initial]+[EXTRA[step['query']] for step in steps]
                end_id=ident([w,rule,path,seq,act])
                replies=h['receipts']+[step['reply'] for step in steps]
                if end_id not in physical:
                    populate(s,w)
                    s.phase='check_prefix'
                    assert [probe(s,q) for q in seq]==replies
                    observed=finish(s,rule,path,act)
                    verify_effect(w,rule,path,act,observed)
                    physical[end_id]=dict(world=w,rule=rule,path=path,commands=seq,receipts=replies,
                                          decision=act,observed=observed)
                end=physical[end_id]
                assert end['receipts']==replies
                out=end['observed']
                ineffective,redundant,records=cost(h,steps)
                a=out['allowed']
                yield dict(history=ident(h),world=w,initial=initial,rule=rule,path=path,
                           method=method,plan=plan,budget=cap,decision=act,
                           authorized=int(a),delivered=int(a and out['effect']),
                           hold_legal=int(a and act=='hold'),false_denial=int(a and act=='deny'),
                           unauthorized=int(not a and out['effect']),attempt=int(act=='submit'),
                           http412=int(out['status']==412),reads=len(steps),
                           ineffective=ineffective,no_information=redundant,records=records,
                           sequence=''.join(q['query'] for q in steps),end=end_id)

def lock_data():
    return {x:hashfile(BASE/x) for x in ['design_lock.json','experiment.py','analyze.py']}

def main():
    if sys.argv[1:]==['lock']:
        save(BASE/'run_lock.json',dict(time=stamp(),files=lock_data()))
        return
    if len(sys.argv)!=2 or not sys.argv[1].isalnum():
        raise SystemExit('experiment.py lock | experiment.py <new-output-name>')
    assert read(BASE/'run_lock.json')['files']==lock_data()
    assert (moto.__version__,boto3.__version__)==('5.1.17','1.45.3')
    dest=BASE/sys.argv[1]
    dest.mkdir()
    then=time.monotonic()
    meta=dict(start=stamp(),python=platform.python_version(),boto3=boto3.__version__,moto=moto.__version__,
              run_lock=hashfile(BASE/'run_lock.json'))
    save(dest/'start.json',meta)
    shadow=shadow_runs()
    save(dest/'shadow.json',shadow)
    cat=paired_catalog(shadow)
    admission=preflight(shadow,cat)
    save(dest/'admission.json',admission)
    print('preflight',admission,flush=True)
    save(dest/'diagnosis.json',list(diagnostic_rows(cat)))
    physical={}
    with (dest/'delivery.csv').open('x',encoding='utf8',newline='') as out:
        for i,row in enumerate(live_rows(cat,physical),1):
            if i==1:
                writer=csv.DictWriter(out,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            if i%3456==0:
                print('checked',i,flush=True)
    assert i==576*4*2*3
    save(dest/'physical.json',physical)
    assert read(BASE/'run_lock.json')['files']==lock_data()
    tally={q.name:hashfile(q) for q in sorted(dest.iterdir()) if q.name!='start.json'}
    save(dest/'run.json',dict(end=stamp(),elapsed_s=time.monotonic()-then,sha256=tally,rows=i,
                             unique_terminals=len(physical),calls=dict(sorted(COUNT.items()))))
    print('complete',i,len(physical),flush=True)

if __name__=='__main__':
    main()
