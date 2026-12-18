Static billing and object storage
=================================

From the extracted archive's top directory, use the shared pinned Python
dependencies and run the following command with Python 3.12 and assertions on.

    python -B -X utf8 static/replay.py

An optional output path must name a new directory.

    python -B -X utf8 static/replay.py --out reconstructed_static

The optional directory receives the regenerated admission.json, branches.csv,
pairs.csv and shadow.json. The CSV comparison is field by field. The JSON
comparison checks the complete parsed structures. A mismatch raises an error.
The script uses disposable local state. It requires no account, downloads,
language model, credentials, or live storage connection.

Inputs
------
protocol.json defines the two tasks and limits, the action menus and the
scoring rules. plan.json retains the original order, frozen prompt hashes,
time, software versions and the original hash pins for the four included
inputs used without modification. Paths in the pin map refer to the archive.
The full original pin list included private local files and was omitted.
The schedule seed orders cases only. Language model sampling was unseeded.

responses.json holds the completed assistant answer text, prompt hash, client
seconds and token usage for each of 78 recorded decisions, in turn order.
records/ provides the visible prompts, parsed decisions, service observations,
original effects, grades, execution settings and costs for all 32 runs. The
original prompts and replies are in Chinese. Client command lines, session
identifiers, private logs and account details are excluded. This exercise
reconstructs observed service behavior for the original decisions. It does
not generate new responses or remeasure the historical inference costs.

Method
------
1. The broker restores the H2 handoff from the archived initial record,
   regenerates the first three billing receipts and verifies the service
   snapshot. The storage handoff is obtained from a fresh local truncated
   listing. No new model has access to results or to a counterfactual state.
2. The original billing CLI executes in-process against temporary copies of
   the two world files. The checked path calls the billing guard supplied
   in the sibling billing folder. For storage, the broker uses Storage in
   coverage/fixtures.py, with Moto, dummy credentials and socket connections
   disabled. Each replica starts with fresh state.
3. The 36 original admission tests cover every billing configuration under
   both paths and both states, plus the two storage paths in both states.
   The replay compares measured receipts, raw effects and permitted outcomes.
   The independent scoring code in grade.py consults the billing oracle
   and the storage grant. It does not import the guard.
4. replay.py reconstructs each prompt and checks its pre-run hash before
   parsing the saved answer. Only that answer determines the next step.
   Each service operation, grade, branch and within-cell contrast is checked
   against the saved record. The first submission ends a run, even on refusal.
5. Each of 24 proposals is executed on both paths in fresh copies of its
   recorded state. The opposite state is used only if the pre-submission
   receipts agree. The first divergent receipt excludes an incompatible
   prefix. Retentions are not submissions and have no path replay.

Expected checks
---------------
The 32 recorded runs include 23 authorized writes, eight correct retentions,
one correct refusal with a missed delivery and no unauthorized writes. The
path comparison on 24 proposals finds one unauthorized write on the forced
base path and none on the checked path. These are alternative executions of
saved configurations. They are not additional agent runs.
