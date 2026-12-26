# User manual · VZ Candy CBDO485TWME/1-S

[Manuale italiano](manuale.md) · [Local JSON catalog](catalog.en.md) · [Validation record](validation.en.md)

VZ Candy adds this washer-dryer to Home Assistant for monitoring, program selection and, when enabled, local control.

## Where to find the rating plate

1. Once the machine has stopped and the door has unlocked, open the door.
2. Look at the **upper left rim of the door opening**, below the detergent drawer. The plate sits on the fixed frame just above the hinge, next to the door seal.
3. Find **Mod.** on the plate. VZ Candy supports only **CBDO485TWME/1-S**, including the **/1-S** suffix.

<p align="center">
  <a href="images/cbdo485twme-1-s-mod.png"><img src="images/cbdo485twme-1-s-mod.png" width="324" alt="Rating plate on the upper left rim of the door opening, below the detergent drawer. The Mod. field reads CBDO485TWME/1-S."></a><br>
  <em>Washer-dryer rating plate · Mod. CBDO485TWME/1-S</em>
</p>

The model number is all you need to check compatibility. If you share a photo, cover the serial number and QR code.

[Candy product page (in Italian)](https://www.candy-home.com/it_IT/products/31800947-cbdo485twme-1-s) · [Photo credit](provenance.en.md#rating-plate-photograph)

## Requirements

| Requirement | Value |
| --- | --- |
| Appliance and interface | Candy CBDO485TWME/1-S · 3D_DUAL |
| Home Assistant Core | **2026.12.3** or later |
| Network | Stable private IPv4 address of the washer-dryer on a trusted LAN |
| Credential | Existing local key of 16 printable ASCII characters |
| Program selection and commands | Model-specific local JSON catalog |

The component version is 1.0.0. The Core requirement is declared in [hacs.json](../hacs.json) and the project metadata. The integration checks the Core version during configuration and entry setup. The built-in Marketplace uses `hacs.json` for compatibility metadata.

The development environment requires Python 3.14.2 or later in the 3.14 series. The [CI workflow](ci.en.md) tests the minimum Core version and resolves its official stable release on every run. The two environments can use the same release. A newer Core release is considered verified once the tests have been run on that particular version.

## Installation and configuration

### Before you begin

To verify the software with no appliance connected, use the [Docker tests](ci.en.md). First create a verified Home Assistant backup and make sure the washer-dryer is idle with no scheduled start. For manual installation, copy the [component directory](../custom_components/vz_candy) into the instance's `custom_components` directory so that its path is `custom_components/vz_candy`. After restarting Home Assistant, go to **Settings → Devices & services → Add integration** and search for **VZ Candy CBDO485TWME/1-S**.

### Marketplace installation

Open **Settings → Marketplace → Add from link** as an administrator. Connect GitHub if prompted, enter `https://github.com/Victtor968/VZ-Candy` and select the Integration category. Choose the version and confirm installation. Configure the integration under Devices & services. For updates to an already loaded integration, follow Home Assistant's restart prompt.

The repository can be added as a custom repository before admission to the public catalog. See the [official instructions](https://www.home-assistant.io/integrations/marketplace/).

### Filling in the form

| Field | Value to use |
| --- | --- |
| Private IPv4 address | The local address of your washer-dryer |
| Local key | The existing 16-character key |
| I confirm the model is CBDO485TWME/1-S with the 3D_DUAL interface | Select after checking the appliance rating plate and interface |
| Enable local controls | Leave unchecked to test read-only operation. Enable later to use the controls |
| Local JSON catalog | Enter the [catalog for this model](catalog.en.md) when enabling local controls |

The local response identifies the appliance family. The configuration flow requires explicit confirmation of the model on the rating plate. The key is stored in the Home Assistant configuration entry. Protect both configuration and backups, keep the appliance on a trusted local network and prevent access from the Internet to its HTTP endpoint. VZ Candy communicates over the LAN.

### Choose a mode

| Mode | Available operations |
| --- | --- |
| Read-only | Status and telemetry reads and the statistics preparation request. Local program selection, start and stop controls are disabled |
| Full control | Reads, selection of compatible programs and options, start and stop with safety checks before sending the command |

Start in read-only mode. With the appliance idle, check remote-control status, machine state and the time of the last confirmed reading. If remote control is disabled, check the door and the physical control panel. Several appliance conditions can disable remote control.

### Reconfiguration

Once the readings are confirmed and you have the exact catalog, open the VZ Candy entry in **Settings → Devices & services** and reconfigure it. Enter the key and the same IPv4 address again, enable local controls and paste the catalog. The new configuration replaces the previous options. To return to read-only mode, disable local controls. Paste the catalog again if you want to retain it in the entry.

In a new installation, Home Assistant registers entity IDs for `vz_candy`. Use these IDs in dashboards and automations.

## Single controller

If the original `candy` integration is enabled or still loaded at the same IPv4 address, `vz_candy` blocks configuration and setup. The check is repeated before commands are sent, including after any wait for access to the appliance. To resolve a conflict, make sure the machine is idle with no scheduled start, then keep one integration active for the washer-dryer.

This protection covers the same address in the current Home Assistant instance. Other addresses, external apps and separate servers are outside its scope.

## Dashboard and automations

The **Washer** dashboard in the screenshots is a separate Home Assistant configuration. The component provides the entities used to build the view. The appliance with a complete catalog registered 32 entities in the hardware test on 25 December 2026. The actual number depends on the catalog, control mode and data reported by the appliance.

### Entities to monitor and controls to add

Open the list of entities on the VZ Candy device page and find the following by name and domain. These names come from the component's translations. Use the actual IDs of your installation when creating or editing a dashboard.

| Entity | Type | Use |
| --- | --- | --- |
| Washer dryer | `sensor` | Overall state and telemetry, program and remote-control attributes |
| Remote control | `binary_sensor` | Remote-control indicator reported by the firmware |
| Wash program | `sensor` | Reported program, including optional `program_code` and recipe identifier |
| Wash cycle status | `sensor` | Cycle phase reported by the firmware |
| Wash cycle remaining time | `sensor` | Minutes remaining during Running or Paused |
| Estimated cycle duration | `sensor` | Preview duration; during a scheduled start, uses the reported minutes when positive |
| Wash delay start | `sensor` | Delay communicated by the appliance |
| Wash scheduled start / Wash scheduled finish | `sensor` | Estimated start and finish timestamps |
| Dry target | `sensor` | Drying target reported by the appliance |
| Program type, Wash program | `select` | Selection for the next cycle |
| Wash temperature, Wash spin speed, Dry setting, Wash stain level | `select` | Settings applicable to the selected program |
| Wash delay | `number` | Delay that will be sent with the next Start wash command |
| Start wash / Stop wash | `button` | Start or stop, including cancellation of a delayed start |
| Total wash cycles, Total drying cycles | `sensor` | Confirmed counters, when available |

In full-control mode you can also add switches for the catalog-supported options, including the special-programs switch. Selectors and switches prepare the settings for the next cycle. The start button submits the command to the appliance. Home Assistant's native interface may send the action immediately when a button is pressed. The test dashboard was configured with a separate confirmation step before sending commands.

### Example view layout

This illustrative layout can also be assembled from standard Home Assistant cards. It separates received information from local settings.

| Section | Contents |
| --- | --- |
| Status and controls | Overall state, last reading, duration, phase, remote control and availability of start or stop |
| Program | Running or selected program, drying target and scheduled start time when programmed |
| Cycle settings | Type, program, temperature, spin speed, drying, delay and compatible options |
| Diagnostics and energy | Error code, cycle counters and, if present, power from a power-monitoring plug |

Keep text labels visible alongside coloured indicators and buttons. Where possible, display the appropriate action and provide explicit confirmation before starting. Configure any manual-refresh or automatic-recovery function as a separate local action or automation. Notifications and energy readings also depend on separate Home Assistant configurations.

### Actual example during drying

![Washer dashboard on 25 December 2026. Shows Running with 60 minutes remaining and Drying, remote control active, start unavailable and stop available. Rapid program firmware code 4 and drying target 90 minutes.](images/plancia-asciugatura.jpg)

*Actual test-dashboard screenshot captured on 25 December 2026 during timed drying, with the original Italian labels.*

| Indication in the screenshot | Meaning in English |
| --- | --- |
| In corso · 60 min | Running, with 60 minutes remaining as communicated by the appliance |
| Fase comunicata da Candy · Asciugatura | Reported cycle phase, Drying |
| Controllo remoto · Attivo, ultima lettura reale 12:15:14 | Reported remote control active, last actual reading 12:15:14 |
| Rapido · codice 4 | The firmware returned an ambiguous rapid-program code. Rapid 30 had been selected during the test |
| Asciugatura · 90 min | Confirmed timed drying target of 90 minutes, separate from the 60 minutes remaining above |
| Ferma lavaggio | Stop wash, available in the observed state |
| Aggiorna dati / Recupero auto | Refresh data / Automatic recovery, controls configured separately on the test dashboard |

During drying the test dashboard hides wash temperature and spin speed because the corresponding registers can return to zero. The dashboard displays the program code to avoid assigning an unsupported interpretation to the reported data.

## Running a cycle

### Starting immediately

1. Switch on the washer-dryer, close the door and enable remote control on its physical panel.
2. Wait for a confirmed reading and verify that the machine is ready, in Idle or Finished state.
3. Select the program type, program, temperature, spin speed and, for drying or a combined cycle, the desired drying target. If the catalog defines a fixed temperature or spin speed, its corresponding selector is unavailable and the start command uses the catalog default. Incompatible options are rejected.
4. Set the delay to **0 minutes** and check the selected settings.
5. Press **Start wash**. If the dashboard provides a confirmation message, confirm it once.
6. Wait for the next actual reading. Check the program and settings on the appliance display and verify the Running state for an immediate start.

### Scheduling and cancelling a delayed start

Select a delay in multiples of 60 minutes (from 60 to 1380), recheck the program and press Start once. When Candy confirms the schedule, verify that the delay sensor shows the programmed value and that the state is Delayed start programmed. The **Stop wash** button also cancels a scheduled start; the test dashboard labels this action **Annulla partenza** (Cancel start).

The following illustrative layout uses data from the [actual hardware test on 25 December 2026](validation.en.md), Special 49′, Washing & drying, Iron Dry, 30 °C and 1,200 rpm.

| Step | State / start time | Duration | Confirmed delay / editable field |
| --- | --- | --- | --- |
| Selection | Idle, start time shown as preview | Selection-based estimate | 0 / 120 min |
| Confirmed schedule | Start at 13:02 | 2 h 09 min (129 min) | 120 min / local setting 120 min |
| After cancellation | Idle, start time shown as preview | Selection-based estimate | 0 / 120 min |

Before starting, the estimated duration sensor uses the local catalog and initial estimates observed on the CBDO485TWME/1-S. For Special 49′ with Iron Dry, the initial **129 minutes** cover both washing and drying. The delay is added only when estimating the finish time. With a 120-minute delay, the cycle is expected to finish in 4 h 09 min. Once Candy confirms the schedule, the sensor uses the appliance’s `RemTime` reading. The duration can change during the cycle.

After cancellation, verify that the machine is idle and that the delay sensor returns to zero. The editable field keeps **120 minutes as a preview**. Before requesting a new immediate start, set it back to **0 minutes**.

## Telemetry, timing and drying

### Reading the values

| Value | Meaning |
| --- | --- |
| Editable start delay | Preview in minutes. Valid values are zero and multiples of 60 up to 1380. Zero requests an immediate start. |
| Delay sensor | Value read from the appliance. In idle state, `DelVal=255` represents zero minutes. `DelVal=2` represents 120 minutes. |
| Scheduled start | Estimated start time anchored to the first confirmed delay reading. It can change after a full restart or a prolonged loss of data. |
| Cycle duration | `RemTime` is in minutes, with the delay handled separately. For example, 129 minutes represents a cycle duration of 2 h 09 min. During a scheduled wait use the estimated cycle duration sensor; the remaining time sensor is zero until Running or Paused. |
| Drying | `DryT` is the target reported by Candy. Compare the phase and the physical display to verify that drying is taking place. |
| Phase | `PrPh` is reported by the firmware. It may show washing during draining or spinning. The `physical_phase_reliable` attribute indicates this telemetry limitation. |
| Error code | `Err=255` remains visible as a code of unknown meaning. The `DelVal` sentinel rule applies to the delay register alone. |
| Statistics | If preparation is rejected by the firmware, any previously confirmed counters are preserved. |

When Candy reports a different program or an increased delay during scheduling, the estimated start time is recalculated from the new reading. The normal hourly countdown retains the previously confirmed estimate. The estimated finish time can change according to the actual cycle duration.

To check the freshness of the readings, inspect the Washer dryer sensor attributes in Home Assistant's developer tools. `last_successful_read` and `telemetry_confirmed` describe respectively the last successful reading and the current validity of the telemetry for commands. `command_pending` and `statistics_pending` indicate their respective operations in progress. The time of the last actual reading is distinct from Home Assistant's state-update time.

### Drying

| Setting | Meaning |
| --- | --- |
| Extra Dry | Highest drying target |
| Cupboard Dry | Target suitable for putting clothes away |
| Iron Dry | Target suitable for ironing |
| 30, 60, 90, 120 minutes | Selected drying duration |

Combined cycles offer these selections when supported by the catalog. For a wash-only cycle, choose Washing as the program type. For standalone drying, choose Drying and a compatible program.

The dry target sensor shows the confirmation received from the appliance. When the target becomes `cooldown`, the test dashboard reports the cooling phase communicated by Candy. The remaining cycle time sensor contains the overall estimated cycle time reported by the firmware. The last minute can remain visible across several updates during cooldown. The cycle is confirmed complete when the state becomes Finished.

### Counters and notifications

For the cycle counters, inspect the `statistics_status` attribute when present. `firmware_rejected` indicates a rejected statistics preparation with no confirmed value available. `firmware_rejected_cached` indicates a rejection with the previous confirmed value retained. `cached` and `unknown` distinguish respectively a retained reading and an unknown value. Unknown counters require a successful appliance reading.

To create an end-of-cycle notification, choose the Washer dryer sensor as the source, use a transition from Running or Paused to Finished and select your phone's notification service. Use confirmed telemetry to verify completion. The remaining time may be zero while the machine is idle or has a scheduled start, so the state transition is important. The confirmed iPhone notification is documented in the [hardware validation record](validation.en.md).

## Commands and limitations

For combined cycles the write field `Dry` uses 1 for Extra Dry, 2 for Cupboard Dry, 3 for Iron Dry, 5 for 120 minutes, 6 for 90 minutes, 7 for 60 minutes and 8 for 30 minutes. Standalone drying uses the `Option` path. Downloadable recipes are reserved for washing. The catalog determines the available choices. Duplicate display names cause the command to be rejected. Use the Home Assistant controls, where the component builds the command from the catalog. The component covers normal cycle control; autodosing, invasive diagnostics and maintenance resets are outside its scope.

Start commands require telemetry confirmed within the last 90 seconds. Stop commands can use a recent reading that is less than 360 seconds old when state, availability and remote control permit it. The integration checks a write again immediately before sending it. The client sends each write once. After a timeout, check the actual appliance state before another attempt. An HTTP 200 response may contain `ERROR` or `NO GET`. Always verify the subsequent telemetry, including when a request receives no explicit rejection.

### If Start stays unavailable after a command

An empty HTTP response leaves the outcome uncertain and produces a log warning. Even after a positive reply, VZ Candy blocks a second start if the washer continues to report Idle or Finished. This also covers delayed starts. Cached readings and connection failures cannot release this lock.

Check the display and wait for fresh telemetry. When Candy reports a running, paused or scheduled cycle, the usual controls for that state remain available. If you have verified that the machine is idle with no scheduled cycle, disable remote control at the panel, wait for Home Assistant to show Idle with remote control off, then enable it again. A direct Off reading also clears the lock. The in-memory lock survives an integration reload but expires on a full Home Assistant restart. Always check the appliance after a restart.

If the entire cotton or synthetic counter group is missing, the drying total stays unknown or retains its last confirmed value. A zero total requires explicit readings from both groups.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Configuration rejected | Check the model, Core version, address, key and catalog for the model. |
| Conflict with Candy | Check the active integrations and ensure only one controls that address. |
| Start unavailable | Check the door, remote control, Idle or Finished state and the time of the last confirmed reading. |
| Last state unconfirmed | Wait for the next telemetry update. If the condition persists, use the refresh action once, if configured. |
| Command unconfirmed or rejected | Check the physical display and subsequent state before trying again. |
| Displayed program differs from selection | Compare the firmware code, duration and physical display. During hardware testing, Rapid 30 returned firmware code 4, which the sensor interpreted as Rapid 14. The test dashboard displays “Rapid · code 4” with an explanation of the discrepancy. |
| Statistics unknown | The firmware may reject the request. Previously confirmed counters for the configuration entry are preserved when available. |
| Drying indicator absent from the physical display | Check the combined cycle type, drying selection and target returned by Candy. |
| Delayed start after a cancellation | Check the editable delay preview and set it to zero for an immediate start. |
| Notification missing | Check the Finished state, sensor used by the automation, automation activation and the phone's notification service. |

For the verified hardware results, see the [validation record](validation.en.md), which includes the [remaining-time and power chart from the actual cycle](images/ciclo-rapido-30.png). For reproducible engineering checks, see the [CI and Docker test guide](ci.en.md).
