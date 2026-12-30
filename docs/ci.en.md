# Docker verification and continuous integration

[Versione italiana](ci.md) · [User manual](manual.en.md) · [Validation record](validation.en.md)

This guide describes the automated checks for VZ Candy, dedicated to the CBDO485TWME/1-S with the 3D_DUAL interface. It shows how to reproduce the CI commands locally and interpret their reports. Hardware tests are documented in the validation record.

## GitHub Actions pipeline

The [`CBDO verification` workflow](../.github/workflows/test.yml) uses two matrices with `fail-fast: false`, for five independent Docker jobs, plus Marketplace validation. Its token permission is limited to `contents: read`. The checkout and artifact upload actions are pinned to specific commits.

| Job | Environment | Checks | Downloadable artifact |
| --- | --- | --- | --- |
| `Home Assistant 2026.12.3` | Minimum Core, Python 3.14.10 pinned by digest, [hashed lock file](../docker/requirements-3.14.lock) | Dependencies, Ruff, formatting, ty, full suite, parser benchmark, wheel verification | `test-report-test` |
| `Home Assistant stable` | Latest stable Core release [resolved on every run](https://github.com/home-assistant/core/releases/latest) | Dependencies, Ruff, formatting, ty, full suite and benchmark with matching `pytest-homeassistant` | `test-report-test-stable` |
| `Integration hassfest` | Official image pinned by digest, Linux amd64 | Integration manifest and metadata | `integration-report-hassfest` |
| `Integration runtime` | Official Core 2026.12.3 image pinned by digest | Core startups, setup, readback and real services with a simulated HTTP appliance | `integration-report-runtime` |
| `Integration dashboard` | Node 22 pinned by digest, networking disabled | Visual card telemetry, animations, timing and privacy | `integration-report-dashboard` |
| `Marketplace validation` | Official action wrapper pinned by commit | Public repository catalog requirements | Job log |

The triggers are pushes to `main`, pull requests, `workflow_dispatch` and the Monday schedule at 05:27 UTC on the default branch. Each Docker job has a separate report. Marketplace validation reports its results in the GitHub job log. If a verification command fails, that job fails and the other jobs continue. The pytest matrix report starts before Core version resolution and the image build, capturing both stages and the verification script output. Artifacts are uploaded even when these stages fail, provided the report file was created. A failure keeps the job red with exit code 1. Inspect the job logs for checkout failures, runner interruptions or artifact upload problems.

The two pytest environments remain separate even when the minimum and stable versions coincide. The minimum image installs dependencies pinned in the lock file. The stable image resolves them during the build. When recording historical results, include the date, actual resolved version and reviewed commit. View the GitHub results of a specific commit in its corresponding workflow run.

## Checks before Marketplace publication

Repository preparation includes the independent `vz_candy` domain, `hacs.json` metadata, a manifest with `issue_tracker`, the MIT license, translations and original icons in `custom_components/vz_candy/brand/`. Marketplace validation uses public GitHub repository data. Hassfest and the Docker tests verify the candidate revision's files.

Follow these steps to prepare a public catalog submission.

1. Verify the candidate revision's CI and complete Marketplace validation against the actual published contents.
2. Check that the GitHub page has a description, topics, issues and a license. Keep the manifest version consistent with the release.
3. Publish a full GitHub release after maintainer approval and test installation from the link in an isolated Home Assistant instance.
4. Submit the catalog application through `hacs/default` with links to successful validation runs and the release.

The project can be distributed as a custom repository. Admission to the public catalog is separate. See the [official Marketplace catalog guide](https://contributors.home-assistant.io/marketplace/guides/catalog/) and [validation checks](https://contributors.home-assistant.io/marketplace/reference/validation/). The Marketplace retains the technical names `hacs.json`, `hacs/default` and `hacs/action`.

## Reproducing the pipeline locally

### Prerequisites

- A Git copy of the revision to verify, at the root of the repository.
- Docker Compose v2 and a Linux engine, with optional amd64 emulation for Hassfest.
- Python 3.9 or later on the development computer to resolve the stable version and run the pipeline script check. The component uses Python 3.14 in the containers.
- Internet access while resolving stable, downloading images and performing the initial build.

Verification containers use `network_mode: none` and mount source files read-only. Use an isolated copy of the repository, without mounting the live Home Assistant configuration or supplying the washer-dryer's keys and addresses.

### Commands

Run this block from the repository root in a POSIX shell.

```sh
set -eu

docker compose build test
docker compose run --rm -T test sh scripts/verify.sh 2026.12.3 3.14
docker compose run --rm -T test sh scripts/check_wheel.sh

HA_STABLE="$(python3 scripts/stable_version.py)"
export HA_STABLE
docker compose build test-stable
docker compose run --rm -T test-stable sh scripts/verify.sh "$HA_STABLE" 3.14

docker compose run --rm -T hassfest
docker compose run --rm -T runtime
docker compose run --rm -T dashboard
```

The [stable version resolver](../scripts/stable_version.py) reads the [release API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release) and rejects drafts, prereleases and releases older than the declared minimum. [The verification script](../scripts/verify.sh) checks that Core, `pytest-homeassistant` and Python match the requested versions, then runs `pip check`, Ruff, formatting checks, ty, pytest and the benchmark in order. If Core requires a new Python series or a matching test plugin is unavailable, the job fails. Record the result and investigate the environment accordingly.

Both jobs run Ruff’s McCabe complexity check (`C901`). The limit is 25 across the repository and 15 for every function in `custom_components/vz_candy/__init__.py` and `button.py`, including polling and command preparation. Exceeding either limit fails the job. The verification commands above enforce both thresholds.

The ty exception for Home Assistant properties is documented in [pyproject.toml](../pyproject.toml). Preloading Home Assistant in [pytest.ini](../pytest.ini) prevents plugin conflicts. The same file enables `--cov-branch` and requires **99.50%** combined coverage for the full `custom_components.vz_candy` suite, including direct pytest runs.

### Focused regression tests and branch coverage

To isolate a behavior, run the same check on copies of the baseline and candidate revisions. The following commands run a focused selection and disable coverage measurement for that selection alone. The 99.50% gate continues to apply to the full suite.

```sh
docker compose run --rm -T test python -m pytest --no-cov -p no:cacheprovider tests/test_quality_regressions.py
docker compose run --rm -T test python -m pytest --no-cov -p no:cacheprovider tests/test_parser_contract.py
```

To reproduce both CI coverage checks with the minimum image already available, run the full suite through the shared script.

```sh
docker compose run --rm -T test sh scripts/verify.sh 2026.12.3 3.14
```

Combined coverage divides the sum of covered statements and branches by the sum of measured statements and branches. After pytest, [the additional CI check](../scripts/check_coverage.py) requires at least **99.50%** for both combined and statement coverage. It uses exact counts from the temporary JSON report and rejects reports without branch measurements. Neither rounding nor high branch coverage can compensate for insufficient statement coverage. If pytest fails, the job already stops at that point. The job’s text report contains the counts and result.

### Independent pipeline shell check

From the root of a trusted Git checkout with full history, copy the [archived script](evidence/2026-12-25-performance/pipeline_independent_check.py.txt) to a writable temporary directory. The script uses simulated commands to check 12 shell outcomes and reports. It covers only the two workflow shell blocks, without contacting GitHub or starting Docker.

```sh
set -eu
scratch="$(mktemp -d)"
cp docs/evidence/2026-12-25-performance/pipeline_independent_check.py.txt "$scratch/check.py"
python3 "$scratch/check.py" --repo . --commit 9f71bc5
python3 "$scratch/check.py" --repo . --commit HEAD --working-tree
```

The first Python command repeats the test on the corrected workflow at `9f71bc5`. The second reads the local workflow, including any uncommitted changes. The [historical audit](audit.en.md#verifying-the-archives) explains how to check the archives.

### Comparing the parser contract across revisions

[The comparison script](../scripts/compare_parser_contract.py) generates deterministic JSONL containing 6,790 synthetic cases. The file allows comparison of decoded responses and parser rejections for the same inputs. This check assesses code behavior independently of execution time.

Prepare two isolated checkouts, `baseline` and `candidate`, in the same parent directory. Use the same minimum Docker image and equivalent fixtures. Copy the candidate script into the baseline checkout to ensure both revisions run the same comparison. Run the following commands from the parent directory of both checkouts.

```sh
set -eu
cp candidate/scripts/compare_parser_contract.py baseline/scripts/
(cd baseline && docker compose run --rm -T test python -m scripts.compare_parser_contract) > parser-before.jsonl
(cd candidate && docker compose run --rm -T test python -m scripts.compare_parser_contract) > parser-after.jsonl
for report in parser-before.jsonl parser-after.jsonl
do
    test "$(wc -l < "$report")" -eq 6790
done
cmp parser-before.jsonl parser-after.jsonl
```

Exit code 0 from `cmp` confirms that the two files are identical. If there is a difference, inspect the corresponding input and result before assessing the change. Retain the two JSONL files and revision identifiers. Equivalence across synthetic cases provides parser regression evidence to be complemented by the full suite and the hardware tests.

## Measuring parser performance

[The benchmark](../scripts/benchmark_status.py), already included in `verify.sh`, uses synthetic 3D_DUAL responses. It measures status decoding and counter validation with aggregation, first separately and then together. Use this command to run it independently.

```sh
docker compose run --rm -T test python -m scripts.benchmark_status
```

For each operation it performs 1,000 warm-up calls, seven timed runs of 100,000 calls and another 1,000-call run under `tracemalloc`. The assertions also verify parser results. The JSON report contains the seven timing samples in microseconds per operation, the median and the current and peak allocations reported by `tracemalloc`, in bytes.

For a before/after comparison, use the same script, the same fixture, the identical minimum Docker image, the same host and the same repetition counts. If the script is absent from the baseline revision, copy it into `scripts/` in the isolated copy before repeating the measurement. Record the revisions and identify the measurement conditions. Alternate runs of the baseline and candidate to limit the influence of system load and temperature. Compare the medians and retain all samples.

The benchmark measures Python parser cost on synthetic input and the tracked allocations. Overall polling time, process memory and performance on the physical appliance require dedicated measurements. Timing depends on the host. CI records the data without enforcing an absolute timing threshold.

## Evidence matrix

| Area | What is tested | Limit |
| --- | --- | --- |
| [Configuration](../tests/test_setup.py) | Setup, duplicate entry, model, catalog, blocking when Candy is active, reconfiguration | Synthetic configurations |
| [Combined cycle](../tests/test_combined_cycle.py) | HA services, expected command, duration and delay readback, cancellation | Simulated firmware response |
| [Queued writes](../tests/test_queued_writes.py) | State changes, expiry, concurrency and loss of configuration | Controlled timings |
| [Scheduled start recovery](../tests/test_schedule_reload.py) | Short reload, changes and cancellation | Start time after a long interruption remains an estimate |
| [Telemetry](../tests/test_firmware.py) | Errors, timeouts, counters, missing values and rejected commands | Fixtures and simulated HTTP |
| [Exclusive control](../tests/test_control_conflict.py) | Conflicts during setup, before sending and while waiting to start or stop | Test HA entries and simulated addresses |
| [Audit regressions](../tests/test_quality_regressions.py) | Malformed registers, HTTP reply limit, counter recovery, rejection of queued writes, rescheduling, failed setup, fixed-value programs, incompatible options and privacy | Synthetic fixtures |
| [Parser contract](../tests/test_parser_contract.py) | Valid and malformed numeric forms, unknown phase, independent counters and reply validation | Synthetic fixtures |
| [Program identification](../tests/test_program_reporting.py) | Rapid variants with a shared selector and out-of-range optional values | Simulated telemetry |
| [Queued start](../tests/test_start_identity.py) | Changes to settings before sending and duplicate recipe identifiers | Simulated readings and catalogs |
| [Command consistency](../tests/test_cbdo_command_consistency.py) | Conflicting alarms and phases, attempted edits during submission and program description migration | Test HA registry and simulated readings |
| [Catalog](../tests/test_catalog_integrity.py) | Ambiguous names, recipes and drying selectors | Synthetic catalogs |
| [Delay and doses](../tests/test_delay_register.py) | Late arrival of the delay register and out-of-range values | Simulated responses and catalogs |
| [Counters](../tests/test_counter_integrity.py) | Contradictory responses and recovery of stored readings | Simulated readings and restores |
| [Runtime](../docker/check_ha_runtime.py) | Two startups of minimum Core, temporary configuration, local HTTP on loopback, services with real waits, delayed start and recovery after errors | Simulated appliance, frontend excluded |

The official runtime starts with an empty configuration. It runs the read-only configuration flow, then reconfigures with a synthetic JSON catalog and a simulated HTTP server. The stable job runs the pytest suite on the resolved Core release. Hassfest verifies manifest and metadata. The Marketplace job uses the official `hacs/action` wrapper pinned to a Git commit with all checks enabled. The action accesses the GitHub repository and may inspect files from the default branch or published release. The wrapper still refers to a container tagged `main`, so the external validator is not fully reproducible. See the [validation record](validation.en.md) for the physical-appliance results.

## Packaging verification

Using the minimum image, [the verification script](../scripts/check_wheel.sh) builds a wheel in a temporary copy with no network. It checks ZIP integrity and unique member names, compares component files byte for byte with the sources and verifies the file list, sizes and SHA-256 hashes in `RECORD`. The wheel is a packaging check. To install VZ Candy, follow the [manual](manual.en.md).

```sh
docker compose run --rm -T test sh scripts/check_wheel.sh
```

## Dependency checks

The build backend lock pins setuptools 84.1.0 and wheel 0.46.2, updates that address the advisories [GHSA-h35f-9h28-mq5c](https://github.com/advisories/GHSA-h35f-9h28-mq5c), [GHSA-xmj3-9gf7-h52w](https://github.com/advisories/GHSA-xmj3-9gf7-h52w) and [GHSA-8rrh-rw8j-w5fx](https://github.com/advisories/GHSA-8rrh-rw8j-w5fx).

To check public advisories, export package names and versions from the containers with `python -m pip list --format=json` and query the [OSV API](https://google.github.io/osv.dev/post-v1-querybatch/). The check of 25 December 2026 also flagged orjson 3.13.0 and Pillow 13.0.0, both pinned by Core 2026.12.3. Home Assistant manages these dependencies. Component compatibility is assessed using Core's exact packages. The advisories identify vulnerabilities in package versions, and actual exploitability through VZ Candy requires specific verification. Retain the check date because advisories can change over time.
