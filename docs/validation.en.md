# Validation record · VZ Candy CBDO485TWME/1-S

[Registro di collaudo in italiano](collaudo.md) · [User manual](manual.en.md) · [Reproducing the tests](ci.en.md)

## Scope and timeline

This record covers the documented tests for the Candy CBDO485TWME/1-S model with the `3D_DUAL` interface. The results below refer to the validation performed on 25 December 2026 and the revisions identified here. These tests predate release `v1.0.0` and the subsequent development copy. For instructions on the development copy, see the [manual](manual.en.md).

| Evidence from 25 December 2026 | Outcome |
| --- | --- |
| Isolated laboratory | 390 tests passed in each of the two Docker configurations, with 99.72% statement coverage. |
| GitHub Actions, commit `3660731` | Minimum, stable and integration verification passed. |
| Home Assistant installation for the physical appliance, code `87ca433` | Configuration verified and all 32 installed component files matched the validated revision. |
| Delayed start | Special 49′ with Iron Dry, confirmed 120-minute delay and cancellation from the dashboard. |
| Complete cycle | Rapid 30 with 90-minute timed drying, through Finished state and receipt of the iPhone notification. |
| Firmware limitations observed | Ambiguous program identification with code 4, an initial time estimate shorter than the observed duration and rejected statistics preparation. |

## 1. Software verification preceding hardware validation

### Isolated Docker laboratory

| Check | Historical result |
| --- | --- |
| Home Assistant Core 2026.12.3, minimum | 390 passed, 0 failed, 0 skipped |
| Home Assistant Core 2026.12.3, detected stable release | 390 passed, 0 failed, 0 skipped |
| Statement coverage | 99.72%, threshold 99.50% |
| Ruff, formatting, ty and pip check | Passed |
| Hassfest | Passed |
| Official runtime and independent configuration | Passed with a simulated device |

The minimum and stable releases coincided on this date. Additional checks of the protection against duplicate control detected intentional code mutations introduced in temporary copies. The laboratory reproduced software behavior with a simulated device. Instructions for rerunning these checks are in the [CI and Docker guide](ci.en.md).

## 2. Installation and tests on the physical appliance

### Historical hardware validation environment

| Item | Verified configuration |
| --- | --- |
| Integration and version | `vz_candy` 0.1.0 |
| Installed code commit during validation | `87ca433889334466307ed3ba1b654af2d25c0bb6` |
| Host | Raspberry Pi 4 running Home Assistant OS |
| Core and Python | Home Assistant Core 2026.12.3, Python 3.14.10 |
| Program catalog | 21 programs and 73 additional recipes |
| Registration | 32 entities for one device |
| Installation | New independent installation on 25 December 2026 |

The Home Assistant configuration was checked before restarting. All 32 component files installed on that date matched the validated revision.

### Delayed start and cancellation

| Check | Result observed on 25 December 2026 |
| --- | --- |
| Program | Special 49′, wash and dry |
| Temperature and spin | 30 °C and 1,200 rpm |
| Drying | Iron Dry (Pronto stiro) confirmed by the sensor and physical display |
| Delay | 120 minutes, display 02 |
| Estimated cycle duration | 129 minutes reported by the appliance once scheduling was confirmed |
| Scheduled start | 13:02 local time, unchanged across subsequent readings |
| Dashboard cancellation | Idle confirmed, actual delay 0, preview 120 minutes |

The user performed both operations from the new dashboard. After cancellation the appliance returned to Idle. Both automation links were checked by loading them. Before installation, the firmware already rejected statistics preparation and both counter sensors were unknown.

### Complete Rapid 30 cycle with timed drying

On 25 December 2026 at 11:07 CET, the user started Rapid 30, confirming 30 °C, 1,400 rpm, 90 minutes of drying and zero delay. The first confirmed reading reported an initial total of 120 minutes, the Wash phase and target `90_minutes`.

During the cycle, the program sensor displayed Rapid 14 with firmware code 4, while the selection before starting was Rapid 30. The test dashboard was updated to show “Rapid · code 4” and identify the discrepancy. During Drying, the temperature and spin registers returned to zero, so the dashboard was updated to omit those two values. The rendering was verified with 65 minutes remaining and the user supplied the following screenshot at 60 minutes. The buttons and other cards were left intact.

![Washer dashboard during drying with 60 minutes remaining, remote control active, start unavailable and stop available. The program is identified as Rapid with firmware code 4 and the drying target is 90 minutes.](images/plancia-asciugatura.jpg)

*Figure 1. Actual Italian-language dashboard from the 25 December 2026 validation. A cycle is running and Candy reports the Drying phase. Code 4 is shown explicitly because the Rapid 14 name reported by the sensor differs from the Rapid 30 selection made by the user.*

### Cycle timeline and results

| Check | Result |
| --- | --- |
| First Running reading | 11:07:09 CET |
| First Drying reading | 11:43:17 CET, 90 minutes remaining |
| Cooldown | 13:07:37 CET, target `cooldown` and 11 minutes remaining |
| End of cycle | Detected by HA at 13:22:50 CET, first Finished sample at 13:23:01 |
| Observed duration | 2 h 15 min 52 s between the first Running and Finished samples, approximately 16 min beyond the initial estimate of 120 min |
| Final remaining time | 0 minutes, Finished state |
| Power draw | Recorded peak of 1,537.1 W during washing, approximately 3 W at the end |
| Telemetry | 415 total samples, 407 from beginning to end, no API access errors or unconfirmed samples during the cycle |
| Physical display | The user confirmed the 90-minute drying indicator and matching time, including 1 h 53 min |
| Notification automation | Triggered by HA at 13:22:50 CET, receipt on the iPhone subsequently confirmed by the user |
| Counters | Both unknown with `firmware_rejected`, including after cycle completion |

![Chart of Rapid 30 with 90-minute drying. The remaining time falls from 120 to 0 minutes over approximately 136 elapsed minutes. Power draw reaches roughly 1,500 W during washing, alternates between approximately 950 W and pauses during drying, then falls during final cooldown.](images/ciclo-rapido-30.png)

*Figure 2. Remaining time reported by Candy (top) and power measured by the smart plug (bottom), from cycle start to finish. The dashed vertical line marks the 120-minute point relative to the initial estimate. The cycle continued through cooldown until completion. The chart labels are in Italian.*

Samples were taken approximately every 20 seconds. The chart bands show phases reported by the firmware, with cooldown identified from the target. After Last Rinse, the firmware reported Wash again, a discrepancy previously observed. During drying, power draw alternated between around 950 W and lower-power pauses. During cooldown, the remaining time stayed at one minute for several minutes before Finished.

After cooldown began, the dashboard card was updated to show the `cooldown` target as cooldown reported by Candy. Rendering was verified during the cycle. Both program duration and phase come from firmware data. The initial value is consequently an estimate, and the reported phase sequence may differ from the physical activity.

The combined cycle, countdown, transition to drying, cooldown, end of cycle, automation trigger and receipt of the iPhone notification were verified. Statistics retrieval remains an observed firmware limitation. The raw hardware validation data is retained locally.

## 3. First public GitHub Actions verification

The [public workflow run for commit `3660731`](https://github.com/Victtor968/VZ-Candy/actions/runs/51776967723) ran on 25 December 2026. The Home Assistant 2026.12.3, Home Assistant stable and integration jobs all succeeded in that run. Both downloadable test reports show 390 tests passed with 99.72% coverage on Linux x86_64 with Core 2026.12.3. The integration job included Hassfest and the simulated runtime.

## 4. Hardware validation of the optimized revision

On 25 December, the optimized candidate 3029921 was installed with a verified backup and 32 preserved entities. The Special 49′ test with Iron Dry and a two-hour delay confirmed 129 minutes, a fixed start time and cancellation.

### Physical Rapid 14 cycle

The user started Rapid 14 from the dashboard, wash only, 30 °C, 800 rpm, delay zero and drying target `no_dry`. The first confirmed Running read occurred at 18:38:25 CET. The Finished read, End phase, zero remaining time and notification automation trigger occurred at 18:59:46 CET. The measured interval was **21 min 20.9 s** compared with the firmware's initial estimate of 14 minutes. The user confirmed receipt of the notification.

There were 76 observations overall, 64 during the cycle and 61 distinct confirmed reads, with no API failures or unconfirmed cycle observations. The median sampled interval between distinct reads was about 21 s (maximum 41.9 s). The reported sequence was Wash, Rinse, Last rinse, Wash and End. The user confirmed that the phase subsequently labelled Wash physically corresponded to draining and load distribution. Remaining time recalculated from 4 to 6 minutes, and the last minute lasted approximately 3 min 09 s. Telemetry accurately reflects the Candy firmware. Code 255 remained available as a code of unverified meaning. Both counters remained unknown with `firmware_rejected` status. No integration errors were reported after the cycle.

The [telemetry sample record](evidence/2026-12-25-performance/hardware-samples.jsonl) gives times relative to the first Running read and appliance values without entity identifiers or other household information. Integration setup on the Pi took 3.85 s excluding import waits (16.85 s including 13 s of waits). The dashboard's code 4 informational note explains the previously documented firmware discrepancy. The actual selection was Rapid 14 and `DryT` indicated no drying.

[Full audit of candidate 3029921](audit.en.md).

## 5. Special 49′ delayed start and Iron Dry cycle

On 26 December 2026, revision 6a41855 was tested on the CBDO485TWME/1-S with Special 49′ wash and dry, 30 °C, 1,200 rpm, Iron Dry and a two-hour delay. The appliance confirmed a 129-minute estimate and a scheduled start at 18:58, held constant during the delay. The owner confirmed 02 and Iron Dry on the physical display. Automatic start was observed at 18:58 and completion at 22:17. During drying the firmware recalculated the remaining time from 65 to 113 minutes. The physical display subsequently confirmed the 48-minute remaining time in Home Assistant. Cooldown and cycle completion were observed. The notification automation trace finished successfully and the owner subsequently confirmed receipt on the iPhone. One unavailable telemetry sample during washing recovered at the next observation.

The [detailed validation report](evidence/2026-12-26-6a41855-special49/report.en.md) includes the timeline, 1,270 snapshots of the 32 entities, 906 distinct confirmed reads, 76 dashboard observations, limitations and reproducible evidence.

## 6. Automatic configuration on the physical washer

On 30 December 2026, revision `6557d98` found the washer in two subsequent LAN scans, recovered the configured key, and retrieved and validated the simply-Fi catalog (21 programs, 73 recipes) on the second authentication attempt. Physical validation used read-only requests from the Mac. Docker checks passed 1,033 tests per profile with 100% combined coverage. The [report and evidence](evidence/2026-12-30-6557d98-onboarding/report.en.md) distinguish physical observations, limitations and simulated tests.

## 7. Spin recognition (2 January 2027, version 1.1.0)

The candidate was tested on a Candy CBDO485TWME/1-S with Home Assistant 2026.12.4. During a cold Rapid 14 cycle, 1,000 rpm selected and no drying, the firmware reported Last rinse (4), Wash (2), End (5). The integration inferred spin, correctly displayed on Mac and iPhone after refreshing the app cache. The user physically observed spin, cycle completion and notification receipt. Raw firmware states are retained; actual motor speed is not measured. A preceding Special 49′ wash-and-dry cycle confirmed the same firmware sequence before the candidate was installed. Dedicated drain/spin and drain-only recognition are verified in software tests.
