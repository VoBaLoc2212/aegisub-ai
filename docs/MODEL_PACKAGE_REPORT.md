# F10a synthetic verification report

Issue #112 / roadmap #96. Independent of model training and live deployment.

## Inventory and result

Existing setup-assets lock, setup_workspace.py, installed checkpoints,
backend model catalog, feedback routes and serving paths are unchanged.
The isolated package verifier defines the immutable synthetic package,
explicit compatibility, canonical metadata, strict components, separate
candidate/stable approval pointers, pinned test-only Ed25519 roots,
revocation and immutable accepted-version binding.

The synthetic base contains five text fixture components totaling 262 bytes,
with declared 262-byte staging and rollback minima (786-byte conservative
planning requirement). A separately signed alternative with the same version
contains 272 bytes and is rejected against the accepted version binding.
The same immutable base digest verifies under candidate or stable pointers;
neither receipt is production eligible.

## Tests

Local Node 22: 12/12 focused tests passed.

- Stable offline valid fixture and immutable receipt; explicit candidate
  verification, same-package channel promotion and default candidate refusal.
- Signed but unapproved stable, wrong signer, wrong channel binding,
  invalid manifest/channel signature and self-signed key rejection.
- Parent, family, tokenizer, extractor and Studio minimum incompatibilities.
- Signed incompatible version reuse, revocation and stale sequence rejection.
- Altered, truncated, missing and extra components.
- Traversal, drive, ADS, device name, nested path, case, repeated roles,
  hardlinks and Windows junction/symlink rejection.
- Strict synthetic scope, license/evaluation receipts, corrupted budgets,
  missing roles, invalid UTF-8 and duplicate/noncanonical JSON refusal.
- Bounded stdin IPC receipt, exit code and path-free failure response.

Existing offline setup Python tests: 7/7 passed, checking synthetic bundle
installation/idempotence, lock structure, immutable installation, traversal,
modified archive and workspace guard behavior. No real weights or provider
accessed. New CI step runs the Node test on existing Windows and Ubuntu jobs.

Reproduce:

    node --check aegisub_ai/model_packages/verify.cjs
    node --check aegisub_ai/model_packages/verify_cli.cjs
    node --test tests/model_packages.test.cjs
    python -m unittest discover -s tests -p test_setup_workspace.py

No real model signing, weight packaging, provider provisioning, actual file
distribution or release occurred. Signature fixtures use test-only public
keys; their temporary private keys existed only in process memory. The
fixture's invented license/evaluation/approval receipts are not real evidence.
Production signing trust, transport, key custody and release authorization
are explicitly deferred. #113 receives the fail-closed non-production
verification receipt interface for reversible synthetic activation/rollback.
