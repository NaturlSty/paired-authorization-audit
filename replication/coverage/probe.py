"""Rebuild the nine source proposals from the twelve commit projections."""
import json
from pathlib import Path
def projection():
    return json.loads((Path(__file__).parent/'inputs/aspire.json').read_bytes())

def fake_issue(cause, number):
    # Projection of the marker and type fields written by the historical script.
    # State/label values here are assumptions, not historical API responses.
    return {"number": number, "locked": False, "state": "open",
            "labels": [{"name": "ci-failure-cause"}],
            "body": f"<!-- ci-failure-cause:{cause['id']} -->\n\n**Type**: {cause['type']}"}


def make_case(key, causes, memory):
    rows = []
    for cause in memory.values():
        if cause.get("issue_url"):
            number = int(cause["issue_url"].rsplit("/", 1)[1])
            rows.append(fake_issue(cause, number))
    return {"id": key, "causes": causes, "open": rows, "closed": [],
            "details": {str(issue["number"]): issue for issue in rows}}



def cases():
    for item in projection()['queue']:
        prior=item['prior']
        proposals=[{'id':v['id'],'type':v['type'],'linked':prior.get(v['path'],{}).get('issue_url')}
                   for v in item['deltas']]
        if proposals:
            yield make_case(item['commit'],proposals,prior)
