# Immutable model package and channel contract (F10a / #112)

**Synthetic local contract only.** This verifier cannot make an artifact
production-eligible. It has no model loader, downloader, publisher, signing
interface, real credential, server route or provider integration. It never
changes the existing setup lock, model catalog, active checkpoints or serving.

## Existing interface inventory

- setup-assets.json v1 pins nine deployed checkpoint/profile files, the 34,311,333
  byte private release ZIP from VoBaLoc2212/aegisub-ai-models, and three upstream
  pretrained cache snapshots by exact revision, size and digest.
- aegisub_ai/setup_workspace.py validates the checked-in lock, ZIP inventory,
  exact member bytes, safe paths and immutable installation. Verified local
  assets are reused; offline installation requires already-staged exact assets.
- aegisub_ai/backend/catalog.py resolves only configured local IDs or succeeded
  local training-job artifacts, not arbitrary client paths. These are distinct
  from an owner-approved model release.
- All those contracts remain unchanged. The synthetic v1 package is a separate
  candidate/registry protocol for #113, not a replacement for setup.bat.

## Immutable package

A package directory contains exactly these entries:

    manifest.json
    manifest.sig.json
    channel.json
    channel.sig.json
    components/

Components are flat portable lowercase ASCII paths under components/. Every
metadata file is compact, sorted-key, exact UTF-8 canonical JSON. Signatures
cover exact canonical bytes; no BOM, duplicate key, extra field, alternate
numeric representation, whitespace or trailing data is accepted. Each
metadata file is limited to 64 KiB and canonical nesting to 32 levels.

The machine-readable structural schema is
[aegisub_ai/model_packages/schema-v1.json](../aegisub_ai/model_packages/schema-v1.json).
The authoritative verifier additionally enforces field relationships, roles,
compatibility, signatures, actual byte inventory and trusted policy.

| Manifest field | Contract |
|---|---|
| schema_version, scope | 1, synthetic_fixture |
| model_family, package_version, kind | Portable family ID, numeric major.minor.patch, model or adapter |
| parent_digest | Exact required parent digest for adapter; null or digest for model |
| tokenizer | Identifier and digest bound to tokenizer component |
| feature_extractor | Identifier, digest, sample rate, frame-hop centiseconds, bound to extractor component |
| minimum_studio_version | Numeric version checked against local capability |
| components | Exactly one role each: model or adapter, tokenizer, feature_extractor, license_receipt and evaluation_receipt; path, byte count and digest |
| license | Synthetic-only status and matching in-package receipt digest |
| evaluation | Synthetic-only status, matching in-package receipt digest and comparator digest |
| storage | Exact installed component bytes; staging and rollback minimums at least installed bytes |

Package identity is sha256:<digest of exact canonical manifest bytes>; a
namespace binding family/kind/version -> digest is immutable across channels.
A new package with changed contents needs a new version. The caller supplies
the durable accepted version registry; verifier returns a proposed binding
only on success, never modifies the registry itself. #113 must persist it
transactionally and not clear it on ordinary cache eviction or rollback.

Every component has exact size and hash verified via streaming reads with a
1 MiB buffer. Component maximum is 8 GiB, package maximum 16 GiB, registry and
revocation lists at most 10,000 entries. The reported conservative free-space
planning budget is installed + staging + rollback bytes. It excludes trusted
existing-package retention beyond the declared minimum, filesystem overhead,
download container sizes and any model runtime memory requirements; #113
must preflight actual disk availability, including the larger previous package.

No relative traversal, absolute drive/UNC path, ADS, nested component path,
Windows device basename, case variant, symlink/junction or hardlinked file
is accepted. Caller supplies the canonical configured workspace root; every
package directory segment is checked within it. Inventory enumeration is
bounded. File identity, size and modification metadata are checked during
verification, and metadata/inventory rechecked afterward. This read-time
receipt is not a permanent guarantee against a malicious concurrent local
writer. A future controller must stage in its own protected directory and
reverify before activation; never load untrusted serialized model bytes.
No archive extraction or runtime deserialization is implemented here.

## Detached channel pointer and trust

The separately signed channel record contains schema_version, scope,
channel, package_digest, sequence, approved and approval_receipt_sha256.
The candidate pointer is private and unapproved; a stable pointer is
independently approved by the stable-channel signer and must include the
approval decision receipt digest. Candidate and stable pointers can reference
the same immutable package without editing its signed manifest. A production
approval would additionally require independently verified evidence and a
real issuer; this fixture only asserts an invented signed decision receipt.

The verifier uses Node 22 built-in node:crypto Ed25519 signature verification.
Three pinned **public test keys** are separated by package/candidate/stable
role. The fixture's ephemeral private keys were used only in memory to
produce the synthetic signatures and were never stored or committed. The
test trust root must never be used for production. The client cannot override
it via manifest or request fields; production trust policy and separately
secured signing credentials require an owner decision. Feedback write
credentials, if later enabled, must have no package-publishing privileges.

Default verification accepts only a stable pointer. A candidate is accepted
only in an explicitly requested candidate context; neither is production
eligible. The requested channel, signature signer role, exact manifest
digest, approval state and minimum accepted channel sequence must agree.
A trusted local revoked-digest policy prevents verification of a revoked
package; no live revocation lookup occurs. #113 must retain trusted local
policy and the last accepted pointer (sequence and digest) to reject older
or conflicting remote pointers, including equal-sequence substitutions.

For explicit offline rollback, the controller may choose a previously
verified retained immutable package, reverify its bytes against original
trusted identity and current revocation policy, and use only its locally
retained approved channel receipt. A rollback never resets remote sequence
high-water marks, version ledger, current revocations or existing stable
assets. If no safe retained package exists, preserve the old legacy serving
fallback. Automatic remote rollback, expiration/key rotation and real
revocation distribution remain outside this synthetic scope.

## Offline interface for #113

Use the standalone Node module:
```js
const {verifyPackage}=require("./aegisub_ai/model_packages/verify.cjs");
const receipt=verifyPackage(packageDirectory,{
  workspaceRoot:configuredWorkspace,
  compatibility:{model_family,parent_digest,tokenizer,feature_extractor,studio_version},
  expectedChannel:"stable",
  policy:{revoked_package_digests:[],minimum_sequence:{candidate:0,stable:0}},
  versionRegistry:{}
});
```

Trusted compatibility, channel, revocations and accepted-version history
come from the local controller, not from untrusted package assertions.
The returned receipt includes package ID/digest, family/version/kind/parent,
channel and sequence, synthetic approval, license/evaluation status, evaluation
receipt digest, version binding, and storage estimate. It is always
production_eligible:false, even when verification is "verified". A failure
throws a bounded code without a path or payload; it never returns a usable
receipt. The receipt is a local verification result, not a signature itself.

The separate verify_cli.cjs entry takes one bounded canonical JSON request
from stdin with exact fields package_root, workspace_root, compatibility,
expected_channel, policy and version_registry. On success, exit zero and
one JSON receipt on stdout. Failure exits one and outputs only a rejected
synthetic receipt with code and production_eligible:false. This enables a
local synthetic #113 controller without adding Node or crypto dependencies
to legacy Python startup. No HTTP endpoints are introduced.

Offline tests materialize only invented .fixture text contents from
[examples/model_packages/v1-synthetic.json](../examples/model_packages/v1-synthetic.json).
No actual model, provider account, media, training or frozen evaluation.

For the separate F10b/CL12 disposable update and recovery harness, see [Reversible model update](REVERSIBLE_MODEL_UPDATE.md). This does not activate a production artifact.
