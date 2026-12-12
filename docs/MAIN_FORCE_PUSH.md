# `main` force-push investigation (read-only)

GitHub's `main` moved from `ed7561b` to `b3227b3` via a force-push, and a new
branch `origin/claude/eloquent-lamport-10u461` appeared. This is a read-only
report (`git fetch origin` + comparisons below); nothing was pushed or
force-pushed as part of writing it.

## What changed

The force-push **rewrote commit identity, not content.** Every commit from
`745c6d7` (`fix(backend): wire simulate_no_response flag to the elder SSE
stream`) through `ed7561b` (`fix(frontend): one shared conversation
controller stops overlapping voices`) reappears on the new `main` with a
**new hash but a byte-identical tree** — confirmed with
`git diff --stat <old> <new>` for every one of the 8 corresponding commit
pairs, each producing empty output:

| old hash (`ed7561b` chain) | new hash (`origin/main`) |
|---|---|
| `745c6d7` | `eb3092a` |
| `6dddfb2` | `ab43179` |
| `9b7ce72` | `9e9bfa1` |
| `8617c83` | `8d63580` |
| `3bc5321` | `d6eaff8` |
| `6643b35` | `8b562ad` |
| `69a2041` | `8267e61` |
| `ed7561b` | `bd36b35` |

`git cat-file -p` on the first pair (`745c6d7` vs `eb3092a`) shows the only
difference is a trailer:
```
Co-Authored-By: Claude Sonnet 5 <noreply@anthropic.com>
```
present on the old commit, **stripped** on the new one. Tree, author,
committer, timestamps and the rest of the message are identical. Every
subsequent pair in the table differs from its counterpart *only* in its
`parent` line, which is the expected cascade once the first commit's hash
changed — there is no other content difference anywhere in the chain. Both
chains share the exact same common ancestor `c7068b2` ("Merge frontend")
going back further (`1555a71`, `f985519`, ... `73bf744`), unchanged.

On top of the rewritten chain, `origin/main` has one new commit,
`b3227b3`, adding 6 lines to `README.md` (a live-demo link). Its commit
message is mildly mangled — `"Enhance README with live demo and resource
linksdocs: add live Smriti Saathi demo link"` looks like two titles run
together — but it's a single, normal commit (one parent, one file changed),
authored directly by `prithvipm412` via GitHub's own noreply email, not a
squash of several commits.

`origin/claude/eloquent-lamport-10u461` is `origin/main` (`b3227b3`) plus
one further commit, `879888d` ("Add finale build plan for Build for Bharat
round 3"), which only adds a new file `FINALE_PLAN.md` (106 lines) — it
doesn't touch `backend/` or `frontend/`. This looks like a separate cloud
Claude session's branch, not yet merged into `main`.

## Was anything from `ed7561b` lost?

**No.** Every commit's tree content survives on `origin/main` under a new
hash; the only textual change anywhere in the history is the removal of the
`Co-Authored-By: Claude ...` trailer from one commit message (and its
unavoidable cascade to descendants' hashes). This reads as a deliberate
history cleanup — likely to drop AI co-author attribution before a judged
submission — not data loss, and not a sign of confusion between branches.
`mob-backend`/`mob-frontend` (this session's work) are unaffected either
way: they both branch from the *old*-hash `ed7561b`/`19ba5c6`, whose content
is identical to what's now on `origin/main`, so merging later will diff
cleanly on content (the stripped trailers mean git won't recognize the
commits as "the same" for fast-forward purposes, but there's nothing to
reconcile beyond that).

## Does `origin/main` still build?

Checked in a disposable, detached `git worktree` (removed immediately after,
nothing in this repo's working tree or branches was touched):

- **Backend:** `pytest` → **60 passed** (this is `origin/main`'s pre-mobile-
  work backend — no auth/pairing/migrations yet, which is expected; those
  only exist on `mob-backend`).
- **Frontend:** `npm install && npm run build` → **succeeds**, `dist/`
  produced with the expected chunk set.

Both build and test cleanly from `origin/main` as it stands.
