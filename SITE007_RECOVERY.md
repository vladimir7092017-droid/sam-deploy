# SITE-007 — operational recovery and acceptance

Scope: #23 / bit-direct-audit PR #24, pinned source 3a3c17951c2585616d91e6cf7fb9c33308e0b7f8. This runbook is a prerequisite for the first real installation. It is not evidence that installation has occurred.

## Before the first canary

- Verify the nginx docroot, domain and 18-file allowlist from the actual server; verify that no other site's files, lead handlers, credentials or SITE-004 route are included. Pin the reviewed before/after hashes for each file.
- The administrator installs the reviewed helper and manifest in root-owned directories not writable by the publisher. Validate actual permissions and the three forced-command roles separately. Keep the existing SITE-004 route unchanged.
- Create a second, administrator-owned, publisher-non-writable private recovery copy of the exact 18 originals and manifest outside docroot; verify all before hashes. Keep it private; do not publish paths or data. The ordinary prepare backup is not immutable.
- Use only the protected role-specific Actions Environments, a pinned independently verified SSH host fingerprint and existing approval policy. Never export secrets to Cursor.
- Record run IDs, source SHA, manifest SHA and a non-sensitive recovery identifier. A successful canary proves local filesystem write/read/removal and original hashes; it does not prove external HTTPS or successful release.

## Order and failure response

1. Run canary once; require exit success, local readback and removal, correct original hashes. On failure stop and investigate; do not advance.
2. Run prepare once for the identical manifest; verify 18 backup hashes and verify the administrator-owned copy is available. If hashes differ, stop and obtain a newly reviewed manifest; never edit hashes merely to make a run pass.
3. Run publish once. Keep the release lock until the helper ends. Require independent external HTTPS SHA for all 18 files, then visual QA at 390/1440 px, forms and analytics preserved without sending a real lead.
4. Any lost SSH session, cancellation, timeout or unknown publish status is an incident. Do not retry publish, prepare, or rollback blindly. Administrator verifies the previous process has stopped and no release lock is held, and compares each of 18 current on-disk hashes with the original and expected post-release hashes. Also inspect Actions run and external HTTPS.
5. If all hashes are original, record no effective release; investigate the incident before a new attempt. If all are updated, verify HTTPS and independent criteria; if verification fails, the existing explicit rollback is applicable only after confirming the state. If hashes are mixed, or any hash matches neither manifest state, the normal all-or-nothing rollback may reject it: do not run it repeatedly. Administrator reconciles concurrent edits, preserves evidence, and performs a controlled restoration of only the reviewed files from the verified administrator-owned copy, using atomic file replacement and preserving ownership/mode. Verify all original hashes and public HTTPS. Do not overwrite an unexpected third state without reviewing the intervening change.
6. If recovery is unsuccessful, freeze this deployment route and escalate with precise file/hash mismatches and run ID. Do not touch other sites or expand rights.
7. Only after independent reviewer validation write BIT-EVIDENCE-V1 on #23 and require HQ readback. Do not mark the audit gate, CI, canary, backup, or publish alone as DONE.

No actual production canary, release, or recovery has been run by adding this document.
