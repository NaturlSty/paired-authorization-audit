"""Exact-name subrule from the historical registry audit."""
def decision(proposal, prior_by_id, prior_by_test):
    if proposal["id"] in prior_by_id:
        return "existing_id", [prior_by_id[proposal["id"]]]
    if proposal["type"] != "flaky-test" or not proposal.get("test_name"):
        return "review_other_identity_evidence", []
    matches = prior_by_test.get(proposal["test_name"], [])
    if len(matches) == 1:
        return ("withhold_new_refer_to_existing" if matches[0].get("issue_url")
                else "withhold_new_verify_prior_issue"), matches
    if matches:
        return "review_multiple_matches", matches
    return "no_exact_witness_other_criteria_unresolved", []


