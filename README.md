# Paired audit of conditional authorization

Data and verification code for *When can an agent invoke an exception? A paired audit of tool calls and their effects*.

The audit tests whether the same observations could support opposite authorization
decisions for a fixed tool call. The archive includes the billing study, the public
issue records, the static service comparisons and the storage control. The latter
retains the cases where a receipt rule and replay reached identical decisions.

## Check the archived counts

Use the [replication directory](replication/) or extract [supporting_materials.zip](supporting_materials.zip) in a fresh directory. Both contain the same bytes.
Inside that directory, run the following with Python 3.10 or later and assertions enabled.

```sh
python -B -X utf8 check_counts.py
```

The check uses the standard library. It verifies the manifest and recounts saved
records. The [full instructions](replication/README.txt) give the pinned dependencies
for replaying the saved decisions against local services. Replay requires no model
credentials. It does not sample new agent decisions.

## Evidence and integrity

- [Billing records](replication/billing/) include the initial ratings of two instances of the same model.
- [Receipt and replay comparison](replication/coverage/receipt_vs_replay.csv) links decisions by proposal.
- [Storage control](replication/storage_diagnosis/) includes the protocol and per-history evaluations.
- [Source notices](replication/THIRD_PARTY_NOTICES.txt) and [resolver provenance](replication/coverage/native/NOTICE.txt) identify upstream materials.
- [File checksums](replication/SHA256SUMS.txt) cover all 341 payload files. Preserve the original line endings.

SHA-256 of the complete ZIP

```text
7cf1fbcf6e2729e954628dda40b60db20d4b2092c322cc39804c39f4a589c6e0
```
