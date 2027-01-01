# ADR 0065: Immutable model packages and detached signed registry channels

- Status: accepted (synthetic contract only)
- Date: 2027-01-01
- Issue: #112 (F10a) / Roadmap #96

## Context

Legacy setup verifies exact private release bytes and pinned upstream caches.
User feedback writes, private research candidates and approved delivered
models require different privileges, lineage and approval. Existing setup
and serving must continue to run offline without any new provider.

## Decision

Define a separate immutable, content-addressed synthetic manifest with
version/family/kind/parent, compatibility, exact component sizes and hashes,
license/evaluation receipts and conservative storage/rollback requirements.
Separate detached signed channel pointers from immutable packages; candidate
is private/unapproved, stable requires explicit signed approval. Enforce
role-specific pinned PUBLIC synthetic Ed25519 trust via built-in Node 22
crypto, strict canonical bytes, exact inventories, local compatibility,
append-only accepted version identities, local revocation and sequence floor.
Refuse unsafe filesystem paths and verify bytes without deserializing models.
A verified fixture is always production_eligible:false.

The existing private model repository and legacy setup remain unchanged.
Keep feedback writes, candidate staging, model read access, stable pointer
publication and signing credentials separate. Transport may later use the
existing model repository, approved object storage or a tested private
file-sharing provider; no live provider is chosen or provisioned here.
#113 receives read-only verifier/IPC receipts and must independently stage,
reverify, retain previous packages and implement reversible local activation.

## Consequences

A signed channel alone is not release permission; a fixture cannot enter
production. Revocations/accepted versions and rollback are trusted local
controller responsibility. Read-time verification is not permanent TOCTOU
protection, so protected staging and activation-time reverification are
required. Production key custody, provider limits, real evaluation and owner
approval remain separate work. Legacy dependencies, model catalog and stable
weights are unaffected.
