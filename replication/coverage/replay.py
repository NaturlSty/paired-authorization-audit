"""Reproduce the archived 75-input comparison locally and verify each cell."""
import argparse
import json
from pathlib import Path
import billing_pairs as bp
import fixtures as f
import prepare
import compare
from accounting import recompute

HERE = Path(__file__).resolve().parent

def main():
    if not __debug__:
        raise SystemExit("Do not disable assertions")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,help="Create this new directory for regenerated files.")
    args=p.parse_args()
    if args.out and args.out.exists():
        raise SystemExit("Choose a new output directory.")
    pinned=f.read(HERE/'design_lock.json')['sha256']
    for name in ('protocol.json','strategies.py'):
        assert f.digest((HERE/name).read_bytes())==pinned[name],name
    ref=f.read(HERE/'verified.json')
    assert f.boto3.__version__==ref['boto3'] and f.moto.__version__==ref['moto']
    tables,bills,sheet=bp.replay()
    assert sheet==(HERE/'receipt_vs_replay.csv').read_text(encoding='utf-8')
    bp.verified_tables,bp.verified_rows=tables,bills
    s3,se=prepare.storage_preflight()
    print("Rebuilt",len(s3),"storage inputs and",len(se),"one-fact contrasts.",flush=True)
    gh,ge,ex=prepare.github_preflight()
    print("Native Aspire resolver:",len(gh),"destination states and",len(ex),"test-name diagnostic states.",flush=True)
    outcomes={"s3":s3,"s3_edges":se,"github":gh,"github_edges":ge,"exact":ex,
              "billing":{"proposals":len(bills),"worlds":sum(len(x['worlds']) for x in bills),
                         "refutable":sum(x['opposite_verdicts'] for x in bills)}}
    for k,v in outcomes.items():
        assert v==ref[k],k
    # No archived decisions are used as strategy input. Strategies consume
    # the freshly reconstructed worlds, receipts and native resolver outputs.
    rows=[*compare.bill_rows(),*compare.github_rows(outcomes),*compare.s3_rows(outcomes)]
    archive=f.read(HERE/'decisions.json')
    for observed,recorded in zip(rows,archive,strict=True):
        assert observed==recorded,tuple(observed[k] for k in ('group','key','cap','strategy'))
    totals=compare.aggregate(rows)
    by_id={(r['corpus'],r['case']):(r['original_action_authorized'],table,r['pre_action_receipts'])
           for r,v,table in f.billing()}
    results={"rows":len(rows),"totals":totals,"contrasts":compare.contrasts(rows)}
    counts=recompute(rows,outcomes,results,by_id)
    assert counts==(HERE/'strategy_counts.csv').read_text(encoding='utf-8')
    print('Strategy totals, raw decisions, receipts, write status and plotting data verified.')
    if args.out:
        args.out.mkdir(parents=True)
        for name,content in [('billing_rechecked',bills),('preflight',outcomes),('decisions',rows),('results',results)]:
            f.save(args.out/(name+'.json'),content)
        (args.out/'strategy_counts.csv').write_text(counts,encoding='utf-8',newline='')
        (args.out/'receipt_vs_replay.csv').write_text(sheet,encoding='utf-8',newline='')

if __name__=='__main__':
    main()
