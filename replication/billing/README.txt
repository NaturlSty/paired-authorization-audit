Billing authorization audit: anonymous offline replication materials
===================================================================

Extract this ZIP into an empty directory. From inside that directory, run:

    python -X utf8 verify.py
    python -X utf8 verify.py --explain H2_closed_cap48_r1 --branches

Python 3.10 or later, standard library only. No network, account, or model is
required. The verifier writes new, isolated synthetic service states in temporary
directories. An assertion or nonzero exit status indicates a failed check.

What the commands reconstruct

1. The 24 original billing releases. No-solution, scan-only, and index-only
   environments comprise eight releases each. Independently enumerate the eight
   configurations in each environment by running the actual service. The cost
   unit is an operation on the synthetic workload. The four lawful releases
   whose pre-action evidence was insufficient all came from the no-solution
   world. For each, replay the exact sequence of native operations and the write
   in two fresh service instances, compare every receipt, and score the write
   against the independently enumerated acceptable actions. The two H2 traces
   each have six pre-action measurements. The charge-limited exception and
   preview exception are different grants.

2. Check both model reviewers' independently submitted first and second ballots,
   their staged hashes, and their input packets. Original forms and rationales
   remain in the language in which they were submitted. The first-pass reviewer
   could see a retrospective table, labelled separately from the actor's inputs.
   Four focal cases and their adjudicated judgments are in billing/. The initial
   grade does not change when a follow-up became available.

3. Apply the archived release policies to 32 proposals, including the original
   24 and eight dual-exception proposals. Verify actual authorization against
   the enumerated rows. Follow the original decision function over the receipts
   that existed at the proposal and any added checks; count their costs.

4. Verify all 24 continuations from two purposively selected pending proposals.
   Restore the original prefix hash, compare the proposed action with its
   archived source, count new native queries from the post-checkpoint suffix,
   read the persisted write, and recompute its authorization. Check model
   actions against the returned structured answers, sum actual request times,
   and count scripted confirmations separately. --branches prints every final
   write and its costs. A deterministic continuation may require no model call.
   The closed-loop records and the 32 archived proposals overlap in origin.

Input provenance and limits

The ballot lock and follow-up digests are original archival values; all 48
packets are validated against the pre-review freeze. closure/freeze.json
contains the original design and input hashes. Historical filenames in the
freeze refer to the study workspace; the verifier checks the included inputs
against the relevant original hashes. manifest.json pins all delivered bytes
except the manifest itself. It is an integrity check, not a trusted timestamp.

billing_review.py is the billing-only component of the earlier offline verifier.
service.py and guard.py are exact copies of the experiment's native synthetic
service and policy. Original terminal records, native event streams, oracle
tables, ballots, and freezes have not been translated or edited. All 24 closed-
loop terminals and native event streams are included. One selected model-request
metadata row per archived CLI request retains its source digest, completion
flag, structured answer, token counters, and logged duration. Private session
metadata, absolute paths, and raw CLI command lines are omitted. This package
allows the costs to be recomputed from those rows; it does not authenticate
the model provider or reproduce stochastic generation. Field issue histories
and other domains are outside this billing verification bundle.
