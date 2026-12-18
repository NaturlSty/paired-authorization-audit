Storage negative control (Section 6.5, Table 6)
===============================================

Check the archived evidence
---------------------------
From the extracted archive root with Python 3.10 or later, run

    python -B -X utf8 storage_diagnosis/check.py

This command uses only the standard library. It checks the design and run
locks, the hashes from two recorded executions and their operation counts.
It uses the frozen analysis functions and the independent truth table to
recompute the four CSV summaries and summary.json in memory. It also matches
the R2 and PA rows by history, world, plan and budget, including each query
sequence and terminal identifier. It makes no service calls and writes no
files. The root check_counts.py includes this check and verifies SHA256SUMS.txt.

Reading Table 6
---------------
This is a controlled extension of a known storage task. The 16 states vary
the target T, an approved object P, a draft D and a summary Z. Each state
receives nine initial observations under two grants and two write paths.
These 576 opportunities share 252 distinct visible histories. Count each
history once for localization and each history-state pair once for delivery
within a policy, plan and budget. The 15 inputs of the earlier storage study
in coverage/ are separate. The repeat execution checks reproducibility.

R0 checks receipt coverage. R1 also credits the conditional write's protection
of T. R2 further credits the range covered by a sorted first page. PA uses
paired executions. A fact is pivotal if switching that bit alone can change
the grant verdict with the same visible history and two successful writes.
An HTTP 412 response prevents a write. The grant-only endpoint ignores this
execution requirement. Of 252 histories, 21 have at least one pivotal fact.

Under storage_diagnosis/first/ use the following records.

* diagnosis.json gives each history, compatible states, labels and policy
  findings. In localization.csv select endpoint=effective, group=all and
  bit=* for whole-set accuracy. The exact counts for R0, R1, R2 and PA are
  236, 250, 252 and 252. Fixed-bit flags are separate from free-bit errors.
  edges.csv gives the 580 one-bit pairs. History 7b831a69... includes states
  0011 and 1011 with the same truncated page ending in the draft.
* delivery.csv links each of 13,824 rows to a history and an end identifier
  in physical.json. In totals.csv select group=all, plan=narrow and budget=1.
  The respective delivery counts are 192, 204, 205 and 205 of 216 eligible
  writes. Each of R2 and PA uses 197 supplementary reads and attempts 263
  writes, including 58 refusals with HTTP 412. All policies have zero
  unauthorized writes and zero explicit false denials on this grid.
* paired.csv compares PA with each baseline. All 3,456 R2 comparisons across
  two plans and three budgets match exactly. These are repeated decisions
  on the same underlying states. summary.json collects the main totals.
* shadow.json and admission.json document the separate shadow executions.
  run.json records physical calls. The 6,192 shadow calls per run include
  setup and readback. Keep them separate from logical reads and attempts.
  Shared immutable inputs and terminal caching reduce physical traffic.

Run provenance and optional regeneration
----------------------------------------
The local design_lock.json and run_lock.json link the protocol, grader, code
and dependencies to start.json in each execution. They document the original
study sequence without establishing public preregistration. The first/ and
verify/ directories contain the original and repeat outputs. reproduction.json
lists ten matching file hashes. Timing fields differ between executions.

For a separate local regeneration, use the Python environment described in
the root README.txt with its pinned requirements.txt, then run from the root

    python -B -X utf8 storage_diagnosis/experiment.py fresh
    python -B -X utf8 storage_diagnosis/analyze.py fresh
    python -B -X utf8 storage_diagnosis/check.py fresh

Use a new alphanumeric name in place of fresh for each run. The first two
commands write only in the new storage_diagnosis/fresh/ directory. The last
checks its deterministic outputs and operation counts against the archive.
The root reproduce.py uses the recorded control data only. It does not run
these optional commands. Keep both existing locks and all line endings.

The experiment reads the frozen storage and observation definitions from
the sibling authorization_evidence/ directory. Its requirements.txt is
byte-identical to the root pin list. The research files in that directory
are hash-locked inputs. The experiment extracts only the required definitions
and does not import their unrelated study modules. A historical relative
search path for tmp/coverage_deps can remain absent when using the virtual
environment. The storage emulator runs locally without model calls.
