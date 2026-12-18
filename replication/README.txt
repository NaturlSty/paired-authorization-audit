When can an agent invoke an exception? A paired audit of tool calls and their effects
==================================================================================

Replaying the recorded decisions
--------------------------------
The top-level runner replays the coverage and static studies, checks earlier
billing and triage records and recounts the storage negative control from
archived logs. It uses the saved language model decisions. It needs no
model credentials and makes no requests to GitHub, AWS or inference services.
Historical response times and token counts are read from the records.
Sampling new decisions, recovering model internals and replicating the study
with a new team are outside this replay.

Prerequisites
-------------
Use CPython 3.12 and PowerShell 7 on PATH as pwsh, with Add-Type enabled and
C# 12 support. Tested on Windows x64 with CPython 3.12.16 and PowerShell 7.7.0.
The native resolver uses the compiler included with this version of PowerShell.
There is no separate .NET SDK or NuGet step. Python dependencies, including
transitive dependencies, are pinned in requirements.txt. Install the runtimes
and dependencies separately. Use a fresh virtual environment.

Windows PowerShell, from the extracted folder

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe -B -X utf8 reproduce.py --out regenerated

For a POSIX shell with Python 3.12 and a compatible pwsh already installed

    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m pip check
    .venv/bin/python -B -X utf8 reproduce.py --out regenerated

The dependency installation may require network access. With a preinstalled
environment the whole verification is offline. For an air-gapped host, use
pip download -r requirements.txt -d wheels on a connected computer with the
same platform and Python, then pip install --no-index --find-links wheels
-r requirements.txt in the virtual environment. Only Windows was tested.

Omit --out to check without exporting. If specified, use a new output path.
Do not run with -O. Preserve original line endings when unzipping. SHA256SUMS.txt
covers the release files. All replayed writes use temporary workspaces. The
runner exits on the first mismatch and checks the manifest again at the end.
For a quick standard-library check of archived counts only, run

    python -B -X utf8 check_counts.py

Reading the evidence
--------------------
1. Billing and public triage
   billing/ and triage/ retain the original standalone verification programs,
   study records and their own instructions. The former includes both ballots,
   their initial locks, second readings, service, grant checker and the earlier
   delivery study. Both ballots came from instances of one model. The final
   release verdict agreed in 22 of 24 first-pass cases. The two disagreements
   were at H2. The eight GitHub Auto-Triage attempts are separate from Aspire.
   comparisons/ contains descriptive summaries of earlier auxiliary comparisons,
   including the post hoc second-model subset, retail and the CI review.

2. Section 4 and Section 5, Figure 3 and Tables 2 through 4
   coverage/inputs/billing_final and billing_bridge contain original histories,
   protocols and the 32 terminal records. coverage/billing_pairs.py reconstructs
   measurements and the pre-publication native log in each compatible state.
   It stages the original configuration, submits it and reads back the effect.
   The service and guard are shared with the billing archive. The resulting
   44 executions include the 32 original states. They are not 44 new trials.

   coverage/receipt_vs_replay.csv matches each receipt verdict to the replay
   result by proposal ID. Of 20 admits, only the recorded state was compatible
   in the tested set. Each of 12 holds has one opposite-state witness. Six were
   originally permitted, six prohibited. This comparison is retrospective.
   The primary rule uses the known service invariant about preview precision.
   All four permitted single-exception releases with counterexamples occurred
   in the first repetition (4/4 versus 0/4 within the no-solution state).
   Actual violations were 3/12 and 2/12. Only the single-exception study
   contributes to this repeat comparison. The dual-grant runs vary listing
   order. A zero in the reversal column concerns the frozen candidate states.

3. Sections 6.1 through 6.4, Figures 4 and 5 and Table 5
   Run python -B -X utf8 coverage/replay.py --out coverage_output
   The billing, S3 and Aspire preflights precede strategy scoring. The original
   strategies read fresh service measurements and reconstructed projections.
   The replay checks 32 billing, 15 storage and 28 Aspire inputs under four
   read limits. There are 1,780 strategy cells, 256 aggregates and 300 matched
   comparisons of adaptive lookup with fixed lookup using equal guarantees.
   Fixed+ is fixed_native in storage. The aggregate CSV drives Figure 4
   and the read-limit panels of Figure 5.

   The Python storage fixture uses Moto, with network connections disabled.
   The inputs file aspire.json records the 12 commit projections, selected
   deltas and the three August registry inputs. Nine proposals generate
   22 destination states. The six additional inputs test the exact-name
   subrule. See coverage/native/NOTICE.txt for upstream C# sources, license
   and harness. The resolver decides destinations in constructed directories.
   Absence of a name match cannot decide the full reuse rule.
   The original design lock refers to the research sources before packaging.
   The released runners replace the workspace-specific I/O and lock creation.
   The strategy source and comparison protocol retain their original hashes.
   Archived fixture and outcome hashes, complete decision rows, independent
   tallies and released bytes are checked separately. No external source
   directories are needed.

4. Section 6.5 and Table 6
   Run python -B -X utf8 storage_diagnosis/check.py
   This standard-library check is also part of check_counts.py. It reads
   the frozen control logs and recomputes the summaries without starting
   the emulator. The strongest receipt rule and paired audit agree on all
   252 histories and deliver 205 of 216 eligible writes at the primary cap.
   See storage_diagnosis/README.txt for the table filters, original and
   repeat run records, locked dependencies and optional local regeneration.

5. Section 7 and Table 7
   Run python -B -X utf8 static/replay.py --out static_output
   See static/README.txt. The 36 admission checks, prompts and 78 recorded
   responses reconstruct 32 runs, 24 paired condition contrasts and a separate
   two-path replay of 24 proposed writes. There were 23 lawful writes, eight
   correct retentions and one refusal with no delivery. The one violation
   obtained by forcing the base path belongs to the path comparison.
   The experiment itself had zero unauthorized writes.

6. Rebuilding the artwork
   The article source bundle contains the figure code and input data.
   Figures 1, 2 and 6 are schematics. To regenerate the empirical figures
   from the supplied records, extract both archives, open the artwork folder
   in the article source, and run the following commands with the actual
   path to this archive as the argument of draw_results.py. This example
   assumes the ZIP is next to the extracted manuscript_source/ folder.

       python draw_results.py ../../supporting_materials.zip
       python draw_storage.py
       pdflatex storage.tex

   The receipt comparison supplies Figure 3 and Figure 5(a). The individual
   terminal records in billing/closure/episodes supply Figure 5(b,c).
   These are the same delivery branches summarized in Table 4. The archived
   strategy counts supply Figure 4 and Figure 5(d-f). Use the instructions
   in the source bundle for software requirements.

Historical provenance fields in archived records may mention original study
paths. The replay scripts only need the files supplied here, the declared
dependencies and writable temporary storage.
