# VZ Candy — physical appliance onboarding validation

30 December 2026. Base `80b40db`, validated discovery correction `6557d98ccf1a75ac0139b09697dfad4f71c206ac`.

## Physical appliance and cloud setup

The owner powered on the CBDO485TWME/1-S, closed the door and left remote control enabled with the washer idle. Only local status reads were performed. Direct HTTP from the Mac returned 200 and 788 bytes in 1.57–1.66 seconds; the initial discovery timeouts of 1 second total and 0.6 seconds for reading were too short. Direct access from Docker Desktop bridge and host networking failed, so physical checks used an isolated Python environment on macOS with Home Assistant 2026.12.3 and the Mac's directly connected subnet adapter metadata supplied to the discovery function.

The correction increased probe timeout to 4 seconds total, 1 second for connecting and 3.5 seconds for reading, and bounded discovery by 30 seconds. Confirmed candidates are retained at the deadline, outstanding requests are cancelled, and results remain ordered. The first corrected initial scan returned no candidates. A directed local status probe then succeeded. Two subsequent independent scans each found the correct candidate in 8.03 seconds. The automatically recovered XOR key matched the configured key. The washer reported Idle and remote control enabled.

The first authentication attempt failed at `authorize`. The owner entered credentials again in a local terminal with hidden input. The authorized second attempt authenticated, matched the exact model and interface using the locally verified appliance key, retrieved 21 programs and 73 recipes, and successfully validated the catalog for full control. Account details, tokens, the device address and the full catalog are absent from this evidence. No third authentication was attempted.

The catalog counts match the installed catalog. Their hashes differed. Passing the installed catalog through the new normalizer changed eight program rows (eight empty `selector_position_dry` fields and one empty `program_type` field were removed). This may account for the difference; exact catalog equivalence was unverified because the downloaded full catalog was not retained.

## Isolated verification

Both local minimum and stable profiles resolved to Home Assistant 2026.12.3 / Python 3.14.10: 1,033 passed, zero failed, zero skipped each. Statement coverage 3,885/3,885 and combined coverage 4,965/4,965, both 100%. Ruff, C901, formatting, ty, dependency check, benchmark, Hassfest, wheel contents (37 component files and 42 RECORD entries), and nine official runtime checks passed. The official runtime and offline tests used simulated hardware and responses. The physical checks did not install the new integration or exercise cycle commands.

The JSON records here contain only sanitized outcomes. No production configuration was changed and no wash, stop or delayed-start request was sent. See the [CI guide](../../ci.en.md) for reproduction in Docker.
