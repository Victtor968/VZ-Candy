# Technical audit · VZ Candy CBDO485TWME/1-S

[Rapporto italiano](audit.md) · [Hardware validation record](validation.en.md) · [CI and Docker](ci.en.md)

## Scope

25 December 2026 review using HA Code Auditor. The independent `vz_candy` integration is dedicated to the Candy CBDO485TWME/1-S with the 3D_DUAL interface. Home Assistant Core 2026.12.3 is the minimum requirement and was also the stable release at verification time. The reviewed software revision is [`3029921`](https://github.com/Victtor968/VZ-Candy/commit/302992197806afbd425988f478122fda9381a491), compared with `ccccb55`. Component tests ran in containers with read-only source mounts and external networking disabled.

The [historical ccccb55 audit report (Italian)](evidence/2026-12-25-ccccb55/AUDIT_REPORT.md) records the previous **95.15/100** result, with 419 tests, 99.82% statement coverage and supporting evidence. It retains the scope of the original report.

## Optimization results

The optimization decodes and validates the critical registers once. It preserves type, numeric and range checks, command rejection for unknown phases and sentinel handling. Valid enum lookups use a cache bounded by the matching enum members; rejected unknown values are never stored. Statistics parsing aggregates counters in a single pass, preserving strict counter validation before use.

| Synthetic operation | Before (µs) | After (µs) | Reduction |
| --- | ---: | ---: | ---: |
| Status decoding | 5.109 | 2.242 | 56.1% |
| Statistics validation and aggregation | 1.461 | 0.682 | 53.3% |
| Combined | 6.872 | 3.028 | 55.9% |
| Statistics with 38 synthetic registers (including 21 ignored Program counters) | 5.998 | 3.115 | 48.1% |

The comparison used the same Linux ARM64 minimum Docker image and Python 3.14.10, alternating baseline and candidate (two executions each). Each execution included seven samples of 100,000 operations per scenario after 1,000 warm-up calls. Peak traced Python allocation for status changes from 1,680 to 1,704 bytes; statistics drops from 472 to 184 bytes, with zero current traced bytes at completion. These measurements cover the parser; overall response latency and processor usage on the Raspberry Pi require separate measurement. The [supplementary full-counter benchmark](evidence/2026-12-25-performance/benchmark_full_counters.py.txt) follows the same method and includes every recognized counter plus 21 ignored registers. The script is archived as text for copying to a .py file.

The [reproducible benchmark](../scripts/benchmark_status.py), [complete timing samples and median calculation](evidence/2026-12-25-performance/benchmark.json) and [deterministic parser contract comparison](evidence/2026-12-25-performance/parser-contract.json) support repeatable checks. All **6,790 synthetic cases** produce identical results and rejection messages with both parsers, verified byte for byte.

## Software checks and CI

| Check | Result |
| --- | --- |
| Docker Core 2026.12.3, minimum ARM64 | 451 passed, 0 failed, 0 skipped |
| Docker stable Core 2026.12.3, ARM64 | 451 passed, 0 failed, 0 skipped |
| GitHub Actions minimum and stable Core, x86_64 | 451 passed per job |
| Statement coverage | 99.82%, above the 99.50% threshold in both environments |
| Supplementary combined statement/branch coverage | 98.63%, all 451 tests passed; the 99.50% threshold for the combined metric produces exit 1 |
| Ruff, format, ty, pip check | Passed |
| Hassfest and official Core runtime | Passed locally and on GitHub |
| Offline wheel build | 32 component files, including JSON resources and translations |
| Deliberate mutations | 6 of 6 detected by test assertions |
| Offline CI shell failure-path checks | 12 independent simulations passed after the final correction |

All 419 baseline tests remain intact and 32 are added. Mutations cover the drying field, queued commands, regressive counters, HTTP response size, numeric type validation and counter validation. When the numeric check is mutated, the fractional machine state is still blocked by the independent enum check; the fractional program and direct numeric contract tests detect the mutation.

[GitHub Actions run 51822029539](https://github.com/Victtor968/VZ-Candy/actions/runs/51822029539) passed all four jobs (minimum, stable, Hassfest, runtime). All four reports were downloaded and inspected and identify the exact commit. Both test jobs also execute the diagnostic benchmark; runner timing depends on available resources. Integration reports are separate, allowing the other validator to execute even if one fails.

The pipeline now retains resolution and build failures in the report while returning exit 1. The minimum job builds a wheel in a temporary copy and verifies its component contents. The declared build-system versions match the audited build backend lock (setuptools 84.1.0 and wheel 0.46.2). Explicit package and component data selection resolves the previous flat-layout auto-discovery failure. The wheel is a technical build verification in the laboratory and CI.

[Structured results](evidence/2026-12-25-performance/verification.json) · [Reproducing tests](ci.en.md) · [Mutations](evidence/2026-12-25-performance/mutations.txt) · [GitHub minimum](evidence/2026-12-25-performance/github-test-report-test.txt) · [GitHub stable](evidence/2026-12-25-performance/github-test-report-test-stable.txt) · [GitHub Hassfest](evidence/2026-12-25-performance/github-integration-report-hassfest.txt) · [GitHub runtime](evidence/2026-12-25-performance/github-integration-report-runtime.txt).

## Security and dependencies

The exclusive-control safeguards, read-only mode, telemetry freshness checks, checks immediately before writes, response-size limits, ERROR/NO GET handling, counter retention and sanitized diagnostics remain in place. The OSV dependency check on 25 December queried 153 public package name/version pairs. The remaining advisories concern orjson 3.13.0 and Pillow 13.0.0, both pinned by Core 2026.12.3. The integration uses standard JSON. The Core packages require monitoring for updates; exploitability through VZ Candy has not been demonstrated.

See the [OSV scan](evidence/2026-12-25-performance/osv.txt), [minimum package inventory](evidence/2026-12-25-performance/minimum-packages.json) and [stable package inventory](evidence/2026-12-25-performance/stable-packages.json). The local HTTP protocol and firmware granularity remain limitations. At the time of this audit, remote Marketplace validation was separate from the local manifest and metadata checks.

## Controlled installation and physical tests

The candidate was installed on the Raspberry Pi after a full verified backup and a separate verified copy of the component. Eight differing source files were replaced and all 32 installed files match the reviewed software revision. Configuration verification and restart completed, preserving the 32 entity identifiers and the device. Confirmed telemetry resumed with no integration errors reported during loading.

Special 49′, wash and Iron Dry, 30 °C and 1,200 rpm: confirmed 120-minute delay, 129-minute estimated duration, a fixed local start time of 20:34 across distinct readings and the user's physical confirmation of 02 and the Iron Dry icon. Cancellation from the dashboard returned the appliance to Idle, confirmed delay zero and scheduled start unavailable. Firmware subsequently reported remote control disabled, so the editable preview was temporarily unavailable too.

### Physical Rapid 14 cycle

The user started Rapid 14 from the dashboard, wash only, 30 °C, 800 rpm, delay zero and drying target `no_dry`. The first confirmed Running read occurred at 18:38:25 CET; the Finished read, End phase, zero remaining time and notification automation trigger occurred at 18:59:46 CET. The measured interval was **21 min 20.9 s** compared with the firmware's initial estimate of 14 minutes. The user confirmed receipt of the notification.

There were 76 observations overall, 64 during the cycle and 61 distinct confirmed reads, with no API failures or unconfirmed cycle observations. The median sampled interval between distinct reads was about 21 s (maximum 41.9 s). The reported sequence was Wash, Rinse, Last rinse, Wash and End. The user confirmed that the phase subsequently labelled Wash physically corresponded to draining and load distribution. Remaining time recalculated from 4 to 6 minutes, and the last minute lasted approximately 3 min 09 s. Telemetry accurately reflects the Candy firmware. Code 255 remained available as a code of unverified meaning. Both counters remained unknown with `firmware_rejected` status. No integration errors were reported after the cycle.

The [telemetry sample record](evidence/2026-12-25-performance/hardware-samples.jsonl) gives times relative to the first Running read and appliance values without entity identifiers or other household information. Integration setup on the Pi took 3.85 s excluding import waits (16.85 s including 13 s of waits). The dashboard's code 4 informational note explains the previously documented firmware discrepancy; the actual selection was Rapid 14 and `DryT` indicated no drying.


[Structured hardware results](evidence/2026-12-25-performance/hardware.json). The earlier full drying cycle and confirmed iPhone notification are recorded in the [hardware validation record](validation.en.md).

## Documentation and references

The user and technical documentation has been reorganized into five Italian/English pairs. The user manual covers safe onboarding, the catalog, entity mapping, dashboard layout, actual screenshot with accessible captions, scheduling and cancellation, counters, notifications and troubleshooting. Three separate specialist reviewers examined the user documentation, technical guides and historical hardware record. An independent pipeline review also verified 12 shell exit paths using synthetic commands, identifying the build backend inconsistency, report retention before the build and POSIX shell diagnostic redirection. Revision 3029921 passed 11 of 12 cases and still propagated the failure code in the remaining case. The final correction passes all 12. [Evidence and script](evidence/2026-12-25-performance/pipeline-independent-corrected.txt).

Official references include the [Home Assistant Quality Scale](https://contributors.home-assistant.io/core/quality-scale/rules/), [config entries](https://contributors.home-assistant.io/core/integrations/config-entries/), [data fetching](https://contributors.home-assistant.io/core/integrations/fetching-data/) and [OSV](https://google.github.io/osv.dev/post-v1-querybatch/).

## Weighted assessment

The weighted HA Code Auditor technical score increases from **95.15/100 to 96.85/100** (1.70 points). The weights and rating scale are the same as in the previous audit.

| Category | Weight | Before | Candidate | Evidence and limitations |
| --- | ---: | ---: | ---: | --- |
| Architecture | 10% | 9.5 | 9.5 | Previously validated single-model scope, separated responsibilities and explicit package discovery. |
| Code quality | 10% | 9.5 | 9.7 | Single-pass decoding, retained contract, fixed metadata and wheel build, green Ruff and ty. |
| Functionality | 15% | 9.6 | 9.8 | Candidate's delayed combined scheduling and physical cycle, alongside earlier full drying tests. |
| Reliability | 15% | 9.6 | 9.7 | Equivalent contract, preserved 32 entities, startup and recovery; firmware ambiguities remain. |
| Security | 15% | 9.2 | 9.4 | Retained safeguards, aligned build backends and renewed OSV check; two Core-pinned dependencies remain. |
| Test quality | 15% | 9.8 | 9.9 | 451 tests per environment, 6,790 equivalent cases, six mutations, independent shell checks, Core and CI; supplementary branch coverage remains below its threshold. |
| HA compliance | 10% | 9.5 | 9.7 | Official Core, Hassfest, real installation, config check, four CI jobs and verified registries; Remote Marketplace validation was still separate at the time of the audit. |
| Performance | 5% | 9.1 | 9.6 | Combined parsing −55.9%, full counters −48.1%, physical Pi test; dedicated Pi parser CPU profiling remains outstanding. |
| Documentation | 5% | 9.6 | 9.9 | Complete bilingual manuals and guides, accessible actual examples, versioned audits and verified links. |

The [justified ratings](evidence/2026-12-25-performance/ratings.json) and [calculation result](evidence/2026-12-25-performance/score.json) use the HA Code Auditor skill's scoring script. All categories are rated with the stated limitations included.

The candidate code has been verified in the laboratory and on the physical appliance. Remaining limitations are the Core dependency advisories, firmware ambiguities, remote Marketplace validation and dedicated Raspberry Pi CPU profiling. Hardware evidence covers the programs actually tested on the declared appliance model. The review branch retains the evidence without merging the default branch or publishing tags or releases.

