"""Read-only checks on the frozen comparison and discrete paired summaries."""
import csv
import hashlib
from itertools import combinations
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from independent import oracle, status

base=Path(__file__).resolve().parent
def load(p):
    return json.loads(p.read_bytes())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,data):
    with p.open('x',encoding='utf8',newline='\n') as f:
        json.dump(data,f,indent=2,ensure_ascii=False)
        f.write('\n')
def output(p,rows):
    with p.open('x',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def diagnostic(items):
    totals=defaultdict(Counter)
    edges=[]
    for d in items:
        h=d['history']
        t=d['truth']
        assert oracle(h)==t
        for left,right in combinations(t['worlds'],2):
            diff=[b for b,x,y in zip('TPDZ',left,right) if x!=y]
            if len(diff)!=1:
                continue
            a,ea,ua=status(left,h['rule'],h['path'])
            b,eb,ub=status(right,h['rule'],h['path'])
            edges.append(dict(history=d['id'],rule=h['rule'],path=h['path'],bit=diff[0],
                              left=left,right=right,grant_flip=int(a!=b),two_writes=int(ea and eb),
                              pivotal=int(a!=b and ea and eb),refusal_change=int(ea!=eb),
                              violation_change=int(ua!=ub)))
        for m,diag in d['methods'].items():
            for endpoint,what in [('effective','flags'),('grant','grant')]:
                target=t['pivotal' if endpoint=='effective' else 'grant']
                for group in ('all',h['rule']+'/'+h['path']):
                    for bit in ('*','T','P','D','Z'):
                        c=totals[(endpoint,m,group,bit)]
                        c['histories']+=1
                        for b in ('TPDZ' if bit=='*' else bit):
                            pred=b in diag[what]
                            label=b in target
                            assert not label or b in t['free']
                            if b not in t['free']:
                                c['fixed']+=1
                                c['fixed_flag']+=int(pred)
                            else:
                                c[['tn','fp','fn','tp'][2*int(label)+int(pred)]]+=1
                        if bit=='*':
                            c['exact']+=int(target==diag[what])
    report=[]
    for (e,m,g,b),c in totals.items():
        report.append(dict(endpoint=e,method=m,group=g,bit=b,**{s:c[s] for s in
                    ('histories','tp','fp','fn','tn','fixed','fixed_flag','exact')}))
    return report,edges

SCORE='authorized delivered hold_legal false_denial unauthorized attempt http412 reads ineffective no_information records'.split()
def live(data,dindex,physical):
    allrows=defaultdict(dict)
    totals=defaultdict(Counter)
    for row in data:
        for name in SCORE+['budget']:
            row[name]=int(row[name])
        r=row
        k=(r['history'],r['world'],r['plan'],r['budget'])
        assert r['method'] not in allrows[k]
        allrows[k][r['method']]=r
        hist=dindex[r['history']]
        assert r['world'] in hist['truth']['worlds']
        snap=physical[r['end']]
        assert (snap['world'],snap['rule'],snap['path'],snap['decision'])==(r['world'],r['rule'],r['path'],r['decision'])
        assert snap['receipts'][:1]==hist['history']['receipts']
        assert len(snap['receipts'])==1+r['reads']
        a,e,u=status(r['world'],r['rule'],r['path'])
        assert r['authorized']==a and r['attempt']==int(r['decision']=='submit')
        assert r['delivered']==int(a and e and r['attempt'])
        assert r['unauthorized']==int(u and r['attempt'])
        assert r['authorized']==r['delivered']+r['hold_legal']+r['false_denial']
        assert r['attempt']==r['delivered']+r['unauthorized']+r['http412']
        assert snap['observed']['effect']==bool(r['delivered']+r['unauthorized'])
        assert r['reads']==len(r['sequence'])<=r['budget']
        for group in ('all',r['rule']+'/'+r['path'],'receipt/'+r['initial']):
            c=totals[(r['plan'],r['budget'],r['method'],group)]
            c['opportunities']+=1
            for name in SCORE:
                c[name]+=r[name]
    assert len(allrows)==576*2*3 and all(set(g)=={'PA','R0','R1','R2'} for g in allrows.values())
    transitions=defaultdict(Counter)
    for (_,_,plan,cap),group in allrows.items():
        for m in ('R0','R1','R2'):
            c=transitions[(plan,cap,m)]
            r,p=group[m],group['PA']
            c['matched']+=1
            c['same_record']+=int(r['end']==p['end'])
            c['saved_legal']+=int(p['delivered']>r['delivered'])
            c['lost_legal']+=int(p['delivered']<r['delivered'])
            c['more_unauthorized']+=int(p['unauthorized']>r['unauthorized'])
            c['less_unauthorized']+=int(p['unauthorized']<r['unauthorized'])
            c['more_reads']+=int(p['reads']>r['reads'])
            c['less_reads']+=int(p['reads']<r['reads'])
            c['more_attempts']+=int(p['attempt']>r['attempt'])
            c['less_attempts']+=int(p['attempt']<r['attempt'])
    counts=[dict(plan=p,budget=b,method=m,group=g,**c,ops=c['attempt']+c['reads'])
            for (p,b,m,g),c in totals.items()]
    pairs=[dict(plan=p,budget=b,baseline=m,**c) for (p,b,m),c in transitions.items()]
    return counts,pairs

if __name__=='__main__':
    assert __debug__
    dest=base/sys.argv[1]
    for lock,field in [('design_lock','sha256'),('run_lock','files')]:
        for n,v in load(base/(lock+'.json'))[field].items():
            assert sha(base/n)==v
    for n,v in load(dest/'run.json')['sha256'].items():
        assert sha(dest/n)==v
    cases=load(dest/'diagnosis.json')
    d,edges=diagnostic(cases)
    output(dest/'localization.csv',d)
    output(dest/'edges.csv',edges)
    with (dest/'delivery.csv').open(encoding='utf8',newline='') as f:
        delivery,pairs=live(csv.DictReader(f),{d['id']:d for d in cases},load(dest/'physical.json'))
    output(dest/'totals.csv',delivery)
    output(dest/'paired.csv',pairs)
    summary=dict(edges=len(edges),edge_counts={k:sum(r[k] for r in edges) for k in
                    ['grant_flip','pivotal','refusal_change','violation_change']},
                 localization=[r for r in d if r['group']=='all' and r['bit']=='*'],
                 delivery=[r for r in delivery if r['group']=='all'],
                 paired=pairs)
    dump(dest/'summary.json',summary)
    print('Verified',len(cases),'histories,',len(edges),'edges,',len(pairs),'matched contrasts.')
