# Roadmap #226 — Final CodeQL security remediation audit (SEC08)

Issue #234. Evidence cut: 2027-01-02 14:42 ICT, analyzed main `987ae21d209349b016422d1ed45cb0d593185485`. Baseline `d8d3df23257bd8ed6fd23129b822752807744b46`. This report records the **pre-audit-document PR** state: all 40 original default-branch CodeQL findings individually fixed, zero open, zero dismissed, zero new main findings. Engineering completion is contingent on this final documentation PR's exact-head checks and fresh postmerge confirmation; its detached issue comment will contain that final evidence rather than predicting future run IDs.

## 1. Per-alert reconciliation

Baseline inventory: 40 Open / 0 Closed, 1 Critical, 25 High, 14 Medium. The owner-authorized protected alert UI was revisited after the support merge and fresh dynamic CodeQL analysis. All 40 individual detail pages explicitly showed Fixed on branch main, with the same fixing commit. The audit independently verified the saved aggregate observation ledger hash and complete disjoint ID coverage. No raw traces, exploit payloads or private files are published. Links require appropriate repository authorization.

| Alert | Severity | Remediation issue | PR | Observed state | Fixing commit |
| --- | --- | --- | --- | --- | --- |
| [#1](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/1) | High | #230 | #236 | Fixed on main | `745af59c74098b4110a86c20f310ad78b50411c4` |
| [#2](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/2) | High | #230 | #236 | Fixed on main | `745af59c74098b4110a86c20f310ad78b50411c4` |
| [#3](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/3) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#4](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/4) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#5](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/5) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#6](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/6) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#7](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/7) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#8](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/8) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#9](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/9) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#10](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/10) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#11](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/11) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#12](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/12) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#13](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/13) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#14](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/14) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#15](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/15) | Medium | #232 | #239 | Fixed on main | `8c43d82f111be6f549a03906a65b187b210c0e9d` |
| [#16](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/16) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#17](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/17) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#18](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/18) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#19](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/19) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#20](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/20) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#21](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/21) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#22](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/22) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#23](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/23) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#24](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/24) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#25](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/25) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#26](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/26) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#27](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/27) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#28](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/28) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#29](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/29) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#30](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/30) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#31](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/31) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#32](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/32) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#33](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/33) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#34](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/34) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#35](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/35) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#36](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/36) | High | #229 | #237 | Fixed on main | `8aeb727933b0a78fc1023d76060396896180c38d` |
| [#37](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/37) | Medium | #233 | #240 | Fixed on main | `331ac742061cc45d2b94d2c21fd2c65c7c26609a` |
| [#38](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/38) | High | #231 | #238 | Fixed on main | `b9c87fa6fa26cf5078c6407c66b8068364c173eb` |
| [#39](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/39) | High | #231 | #238 | Fixed on main | `b9c87fa6fa26cf5078c6407c66b8068364c173eb` |
| [#40](https://github.com/VoBaLoc2212/auto-subtitle-timing/security/code-scanning/40) | Critical | #228 | #235 | Fixed on main | `61b6932574bc7bbdf264e1bb0e6a30464a914cd8` |

**40/40 Fixed, 0 Open, 40 Closed, 0 Dismissed, 0 new main.** Evidence ledger SHA-256 `FE5933B25269FAC4D893027E1F5E730CDAFAD424A6E76FCE6F3A0210CBFAEBD2` (local aggregate receipt, not published as raw protected data). PR-only findings #41 (prior roadmap) and #42 (SEC04 initial smoke launcher) have Fixed activity on their respective PR refs; historic PR-only detail headers may still show Open. Neither was a baseline/default-branch finding and neither is counted as an additional main fix or a current main open finding. #42 was corrected by actual direct argv change; no dismissal.

## 2. Remediation and verification chain

| PR | Final head | Main squash | PR Tests | Main push Tests | Dynamic PR / main CodeQL | Inline threads |
| --- | --- | --- | --- | --- | --- | --- |
| #235 | `0598e5e17b9848811847d36ce71f458f373a7e2f` | `61b6932574bc7bbdf264e1bb0e6a30464a914cd8` | 53259547937 success | 53259953837 success | 53259545266 / 53259953298 | 0 resolved, 0 unresolved |
| #236 | `46d63ae31a9333400fa946a089b43c897676618d` | `745af59c74098b4110a86c20f310ad78b50411c4` | 53260634528 success | 53261073743 success | 53260628984 / 53261073159 | 1 resolved, 0 unresolved |
| #237 | `d5b343c264fd91ecb03a71bd037631e2c9bc18aa` | `8aeb727933b0a78fc1023d76060396896180c38d` | 53262470815 success | 53263411921 success | 53262465577 / 53263411001 | 0 resolved, 0 unresolved |
| #238 | `be0ee53d2d877fa3f2da10ec5441828166f578a5` | `b9c87fa6fa26cf5078c6407c66b8068364c173eb` | 53261163541 success | 53261613261 success | 53261160659 / 53261612745 | 0 resolved, 0 unresolved |
| #239 | `e19663563a9bc55f90385a298ac2c84645adee92` | `8c43d82f111be6f549a03906a65b187b210c0e9d` | 53263475728 success | 53264728317 failure | 53263472181 / 53264727992 | 0 resolved, 0 unresolved |
| #240 | `ac0a74770dcc69181f16532c693c2e29b6e0f9ad` | `331ac742061cc45d2b94d2c21fd2c65c7c26609a` | 53264773157 success | 53265687524 success | 53264771172 / 53265686691 | 0 resolved, 0 unresolved |
| #242 | `6d944bc94c58e9827b2f7dfcbab3c217277b3b5e` | `987ae21d209349b016422d1ed45cb0d593185485` | 53265983762 success | 53266445124 success | 53265980942 / 53266444608 | 0 resolved, 0 unresolved |

Independent GitHub PR metadata, exact commit-event CI runs and job lists confirm all seven merged PRs. First-parent order #235 → #236 → #238 → #237 → #239 → #240 → #242 preserves Critical, then High, then Medium fixes (support is an additional integration follow-up). Every final PR Tests run succeeds on Windows and Ubuntu plus ADR/privacy validation. Main Tests runs include both OS jobs; ADR remains intentionally skipped on push by existing PR-only condition. The SEC06 historical push failure is retained below. All 14 listed dynamic CodeQL runs had all 3 language jobs successful (42 jobs). Inline reviews: one #236 thread resolved, zero unresolved in all seven. These are not claims of seven independent pentests or complete separate Codex reviews.

### Changes and focused local verification

- SEC02 #228 / PR #235: finite strict FFmpeg stream-index choices, absolute installed executable and structured argv, non-shell process. 11/11 local synthetic regressions.
- SEC04 #230 / PR #236: safe media MIME and text DOM boundaries; 182/182 Node and 6/6 Chrome initially, then 12/12 focused preview and 6/6 Chrome follow-up.
- SEC05 #231 / PR #238: bounded ASS time parsing and linear Romaji scanner, compatible normal Unicode semantics; 39/39 focused tests, 84,241 synthetic differential comparisons.
- SEC03 #229 / PR #237: authorize filesystem operations at capability boundaries with canonical paths and link/reparse controls; 98/101 local tests passed, 3 explicit host symlink privilege skips.
- SEC06 #232 / PR #239: guarded direct argv smoke launchers; 13/13 Chrome runs, 131 assertions, 6 helper tests.
- SEC07 #233 / PR #240: safe client errors without leaking internals; 15/15 focused tests.
- Support SEC03-FU #241 / PR #242: narrowly scoped SQLite fixed-sidecar transition handling, preserves other canonical path checks and rejects unsafe aliases, links, wrong types and inconsistent bounded observations. 16/16 final focused tests (8 deterministic, 8 actual synthetic worker repetitions); earlier 86 passed / 3 explicit symlink skips and 28/28 specialized (20 repetitions). A disconnected job without terminal receipt is not counted.

### Historical failures and actual corrective changes

- SEC04 #236 initial head `081fab99d2d574f630bd76408155aafd6ce7fc57`: PR Tests 53260005820 failed ADR/private-artifact validation; Windows and Ubuntu succeeded. Initial PR-only Medium #42 from synthetic launcher and its thread resolved by actual direct argv/ADR heading follow-up `46d63ae`, not a baseline main alert and not an extra main fix; historical PR-only alert header may still say Open (issue #230 receipt records fixed activity on PR ref). Final head and main analyses all green.
- SEC03 #237 initial head `30a10797151b4353a0f1270682d08c19e847ae9a`: PR Tests 53260777180 and branch push Tests 53260755460 failed Windows unittest; Ubuntu succeeded and PR ADR succeeded. Canonical synthetic catalog registration fix `6bf4aec73eba5e581c174a26ad59705c60f6c67f`, PR Tests 53261422015 all three successful. Final exact `d5b343c` after normal merge latest main also passed.
- SEC06 #239 merged-main Tests 53264728317 failed Windows unittest job 164951482471 (Ubuntu green, ADR event skip): one failure among 1090 tests in synthetic worker lifecycle, noncanonical path from earlier path guard/SQLite optional sidecar checks. Exact hosted filesystem timing was not recorded; local deterministic reproduction demonstrated legitimate fixed sidecar appearance/disappearance. #240 merged-main Tests later passed but did not erase this failure. Support #241 introduced a code and regression-test change (not rerun alone); PR #242 merged exact head 6d944bc at 987ae21 with green full PR/push tests and fresh main CodeQL. #232 and #241 closed after support verification.

### Integrated support gate (verified live CI job summaries)

PR Tests 53265983762, branch push Tests 53265957269 and dynamic CodeQL 53265980942 successful; merged-main Tests 53266445124 and dynamic CodeQL 53266444608 successful. The exact hosted logs confirm all eight new deterministic sidecar cases pass in both OS jobs on PR and main. The full Node summaries total 234 passed, zero failure/skip per OS job; Python main Windows job 164956925010 reports **1110 ran, 1110 passed**, Ubuntu job 164956925265 reports **1110 ran, 1108 passed, 2 explicit skips**; same totals at PR jobs 164955429614 and 164955429855. No test failure masked, no gate bypass or changes to production guard for a fixture. A remaining OS race boundary is documented in ADR0241; this is not comprehensive filesystem sandboxing.

## 3. Analysis coverage preserved

Compared saved aggregate query lists from setup run 53248006688 and baseline d8d3df2 run 53255605107 against pre-support main 331ac74 run 53265686691 and post-support main 987ae21 run 53266444608. Independent exact sorted-name comparison returned zero missing/extra loaded or evaluated queries in each language against both baselines (not just equal counts). Same CLI 2.27.7, build mode none, skip-queries false, language categories, dynamic/github-code-scanning/codeql:analyze key, default-branch analysis and successful SARIF upload. Receipt SHA-256 `9DC1C1210D81FC3A742915D700CDC2FB10667FC70255E300B21E99F5C4AE3D74`.

| Language | Pre-support job | Post-support job | Loaded | Evaluated | Query-name difference |
| --- | --- | --- | ---: | ---: | ---: |
| actions | 164954486274 | 164956929938 | 18 | 18 | 0 |
| python | 164954486605 | 164956930156 | 45 | 45 | 0 |
| javascript-typescript | 164954486535 | 164956930191 | 89 | 89 | 0 |

This establishes unchanged observed default query suite, not absence of false negatives or exhaustive attack surface coverage. No raw logs persisted in this audit. Revalidate final audit-document merge via detached issue receipt.

## 4. Local parity, scope and operational limits

Local tracked HEAD, origin/main and observed remote main all matched 987ae21; owner untracked .ai-bridge/ preserved and uninspected (not wholly clean). Main readiness and Studio endpoints returned HTTP 200 in the root's check. Active Python process was not restarted, so service health does **not** prove new code loaded into an already-running interpreter; restart normally when safe before claiming deployed runtime version. No heavy local integrated suite re-run by this independent documentation audit.

Baseline-to-post-support diff contains 62 tracked paths, all source, tests or documentation/ADR. No changed tracked model weights, corpus, datasets, build/cache outputs, private assets or frozen artifacts. Only workflow change is an added Node helper test in .github/workflows/tests.yml; existing tests, trigger/event condition, security analysis settings and source coverage exclusions remain unweakened. Git diff check passes. This audit did not read actual media, lyrics, skipped corpus, weights or frozen data; no model inference, fitting, training, data expansion or release. Holdout and stable model retained.

## 5. Disposition and next gate

The 40 original CodeQL findings are individually fixed on analyzed main 987ae21 and integrated production-code support gates are green. All prerequisite issues (#227–233 and #241) closed; 8/9 NEXORA tasks done as recorded by root, pending final audit #234. Scope is the original CodeQL inventory, not all possible security vulnerabilities; no dependency/secret sweep, independent penetration test, new roadmap, or model-quality claim. Do not weaken policies or dismiss alerts to reach zero.

Final audit PR adds documentation and ADR only. Its required exact-head CI/ADR and dynamic CodeQL, merge, fresh main CI and all 40 alert rechecks, local/remote parity, and task/issue closure belong in detached #234/#226 comments after completion. This avoids committing a circular receipt for the commit containing the receipt. Until those checks occur this document records verified support-main status only, not final administrative closure.
