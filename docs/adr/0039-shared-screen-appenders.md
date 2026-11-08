# ADR-0039: share one screen between additive helpers

Status: local development candidate, 2026-11-09. Narrows the duplicate-target
restriction of ADR-0033 without composing source edits or changing SDK schemas.

Ground Front's production-target map and Island Airfields need the same vehicle
control screen. Allow several owners' already validated additive helpers when
at most one owner supplies source profiles. Preserve that owner's hash/offset
edits exactly. Two profiled owners still fail closed with their participants.

Emit one SDK descriptor entry with a generated helper containing each original
source in its own immediately invoked vararg function, in selected mod order.
Explicit statement separators prevent adjacent calls from chaining. Local
variables and top-level returns remain isolated. Validate the generated Lua
with syntax-only luac; do not execute source mod helpers in development checks.
Original owner-namespaced bytes and hashes remain in output provenance. Record
the composed source hash and every contributing source hash separately.

Enforce the existing 256 KiB chunk and 4 MiB referenced-source budgets including
wrapper bytes, plus unchanged manifest/entry/profile/path/native limits.
Unknown in-memory screen hashes continue to skip the profiled shared entry.
No profile union, offset adjustment, source guessing or DLL merge is allowed.
GUI activation, running-game deferral, Undo and 14 offline catalogs are unchanged.
