# User manual · VZ Candy CBDO485TWME/1-S

[Manuale italiano](manuale.md) · [Local JSON catalog](catalog.en.md) · [Validation record](validation.en.md)

With VZ Candy you can monitor the washer-dryer in Home Assistant and, if you enable local controls, prepare and start a cycle.

> **1.1.0rc1 candidate guide.** The [manifest](../custom_components/vz_candy/manifest.json) identifies the revision with LAN discovery, key recovery and simply-Fi catalog setup. Subsequent offline operation also applies to automatic setup. For the published `v1.0.0`, see the [manual at that tag](https://github.com/Victtor968/VZ-Candy/blob/v1.0.0/docs/manual.en.md).

[Installation](#installation-and-configuration) · [Dashboard and automations](#dashboard-and-automations) · [Starting and cancelling](#running-a-cycle) · [Troubleshooting](#troubleshooting)

## Where to find the rating plate

1. Once the machine has stopped and the door has unlocked, open the door.
2. Look at the **upper left rim of the door opening**, below the detergent drawer. The plate sits on the fixed frame just above the hinge, next to the door seal.
3. Find **Mod.** on the plate. VZ Candy supports only **CBDO485TWME/1-S**, including the **/1-S** suffix.

<p align="center">
  <a href="images/cbdo485twme-1-s-mod.png"><img src="images/cbdo485twme-1-s-mod.png" width="324" alt="Rating plate on the upper left rim of the door opening, below the detergent drawer. The Mod. field reads CBDO485TWME/1-S."></a><br>
  <em>Washer-dryer rating plate · Mod. CBDO485TWME/1-S</em>
</p>

The rating plate confirms the **model**. Verify the **interface** separately. Look for `3D_DUAL` in trusted configuration data for this appliance, such as the `interface_type` field in its [original catalog](catalog.en.md). If you cannot verify both details, leave the confirmation box unchecked and stop setup. Cover the serial number and QR code before sharing a photo.

[Candy product page (in Italian)](https://www.candy-home.com/it_IT/products/31800947-cbdo485twme-1-s) · [Photo credit](provenance.en.md#rating-plate-photograph)

## Requirements

| Requirement | Value |
| --- | --- |
| Appliance and interface | Candy CBDO485TWME/1-S · 3D_DUAL |
| Home Assistant Core | **2026.12.3** or later |
| Network | Stable private IPv4 address of the washer-dryer on a trusted LAN |
| Credential | Local key of 16 printable ASCII characters, recovered automatically or entered manually |
| Program selection and commands | Model-specific catalog retrieved once from simply-Fi or manually imported as JSON |

The minimum Core version is declared in [hacs.json](../hacs.json) and checked during configuration and entry setup. [CI](ci.en.md) tests the minimum and stable Core releases. Development requires Python 3.14.2 or later in the 3.14 series.

Use a private address in `10.0.0.0/8`, `172.16.0.0/12` or `192.168.0.0/16`, preferably with a DHCP reservation. Check on the router that the address still belongs to the washer-dryer. Reconfiguration requires the same address.

Automatic setup recovers the key from the washer’s local status response. For full control without supplied JSON, it prompts for your simply-Fi account once. It requires the key to match exactly one Candy CBDO485TWME/1-S appliance with the 3D_DUAL interface and validates the retrieved programs. Home Assistant stores the key and catalog in the configuration entry. The integration does not save account email, password or service tokens. The inherited authentication service uses HTTPS and sends credentials in URL parameters to the Candy service. Protect the configuration and backups, restrict local HTTP to your trusted LAN and keep keys, catalogs, addresses and full logs private. After setup, only the local network is required.

## Installation and configuration

### Before you begin

Make sure the machine is idle with no scheduled start. Create a verified Home Assistant backup and check that there is [only one controller](#single-controller). For tests without an appliance, see the [Docker tests](ci.en.md). Choose one of the following installation methods.

### Marketplace installation

As an administrator, open **Settings → Marketplace → Add from link**. Connect GitHub if prompted, enter `https://github.com/Victtor968/VZ-Candy` and select the Integration category. Choose the published version you want to install. Follow any Home Assistant restart prompt.

Custom repositories are independent of public catalog admission. See the [official instructions](https://www.home-assistant.io/integrations/marketplace/).

### Manual installation

Copy the [component directory](../custom_components/vz_candy) from your chosen revision into the instance’s `custom_components` directory. Check the path `custom_components/vz_candy/manifest.json`, then restart Home Assistant.

### Filling in the form

After installation, open **Settings → Devices & services → Add integration**. Search for **VZ Candy CBDO485TWME/1-S**. Each instance supports one `vz_candy` entry.

| Field | Value to use |
| --- | --- |
| Private IPv4 address | Leave blank for initial discovery or enter the washer-dryer’s local address |
| Local key | Leave blank for automatic recovery or enter the 16-character key |
| I confirm the model is CBDO485TWME/1-S with the 3D_DUAL interface | Select after checking the appliance rating plate and interface |
| Enable local controls | Leave unchecked to test read-only operation. Enable later to use the controls |
| Recover key and catalog automatically | Select to recover the local key and download the catalog when enabling local controls |
| Local JSON catalog | Optional with automatic recovery. For manual setup, enter the [catalog for this model](catalog.en.md) when enabling local controls |

The form checks the private address and requires a local reading. Automatic recovery requires the key to decode an encrypted washer status response. Automatic catalog retrieval additionally requires a unique key and model match in the account. A successful manual plaintext reading alone does not authenticate the model or key.

### Automatic discovery on your home network

With the washer powered on, confirm the model and leave the IPv4 field blank during initial setup. Discovery sends read-only requests to private IPv4 addresses on Home Assistant’s enabled network adapters, with the default adapter first. It respects smaller subnets and limits larger networks to their local /24 slice, up to 508 addresses and 32 simultaneous requests. Discovery has a total time limit of 30 seconds and retains confirmed results even if some addresses do not respond before the deadline.

Select your Candy’s address from the results. Discovery recognizes valid Simply-Fi washer status replies. The exact model and interface are verified through user confirmation and, when retrieving the catalog, by matching the Simply-Fi account. If the key was also left blank, it is recovered automatically. No cycle is started during discovery.

If no washer is found, or if it is on a separate network, enter its IPv4 address manually. You can use the address shown by your router. Discovery is performed only on request during initial setup; normal operation uses the saved address. Reconfiguration requires the same address.

### Choose a mode

| Mode | Available operations |
| --- | --- |
| Read-only | Status and telemetry reads and the statistics preparation request. Local program selection, start and stop controls are disabled |
| Full control | Reads, selection of compatible programs and options, start and stop with safety checks before sending the command |

Start in read-only mode. Check machine state, remote control and time of the last reading against the appliance. If remote control is disabled, check the panel and door. If the readings do not match, stay in read-only mode. Even in this mode, the statistics preparation request contacts the washer-dryer.

### Reconfiguration

Once readings are confirmed, open the VZ Candy entry in **Settings → Devices & services** and reconfigure it. Enter the same IPv4 address and enable local controls. Select automatic recovery to sign in once to simply-Fi, or enter the key and catalog manually. The new configuration replaces the previous options. To return to read-only mode, disable local controls. Paste the catalog again if you want to retain it in the entry.

### Updating an existing dashboard

In full-control mode, **Program description** moves from the `select` domain to `sensor`. The migration preserves your custom name when creating the new sensor. If a sensor for the same description already exists, its settings take precedence. Find its entity ID on the device page and update manual references in dashboards, templates and automations. **Wash program** remains the selector for choosing a cycle.

Also review automations that match text on the **Wash program sensor**. If several standard programs share a selector and the reported data cannot identify a single program, the sensor shows the selector number and the attribute `ambiguous_program: true`. For example, a comparison with `Rapid 14` may stop working. Avoid assigning the number `4` to one specific variant. For end-of-cycle notifications, use the Washer dryer sensor state.

**Before pressing Start**, check the program selector’s `start_blocked_reason` attribute. If it reads `ambiguous_drying_program`, two standalone drying programs share a dial position. Changing the target or delay cannot resolve the conflict. The integration blocks dispatch. Check the original catalog before retrying. Never edit codes by hand.

For a custom dashboard use the new description ID only in display rows. Keep the program selector and main sensor unchanged. Use a generic Rapid label when position 4 is ambiguous. The [local helper](../scripts/dashboard_compat.py) prepares an in-memory copy of the reference Italian view. It requires verified IDs, rejects unexpected layouts and never installs changes.

## Single controller

If the original `candy` integration is enabled or still loaded at the same IPv4 address, `vz_candy` blocks configuration and setup. The check is repeated before commands are sent, including after any wait for access to the appliance. To resolve a conflict, make sure the machine is idle with no scheduled start, then keep one integration active for the washer-dryer.

This protection covers the same address in the current Home Assistant instance. Other addresses, external apps and separate servers are outside its scope.

## Dashboard and automations

Version 1.1.0 bundles the new [visual washer dashboard](dashboard.en.md) derived from the production view. Import it as a separate view with your installation’s entity IDs. The historical screenshots in this manual show the earlier test dashboard. The component provides the entities used to build the view. The appliance with a complete catalog registered 32 entities in the hardware test on 25 December 2026. The actual number depends on the catalog, control mode and data reported by the appliance.

### Preview of the new visual dashboard

![Visual card showing Special 49′, a scheduled start at 12:00 and an estimated duration of 2 h 9 min.](images/plancia-visuale-ritardo-demo.png)

*Desktop simulation: Special 49′, 30 °C, 1,200 rpm and Iron Dry, with a scheduled start at 12:00 and 129-minute estimated duration.*

![Visual card in Drying, with 48 minutes remaining and Rapid program code 4.](images/plancia-visuale-asciugatura-demo.png)

*Drying simulation: 48 minutes remaining, 90-minute drying target and explicit code 4 ambiguity. Wash temperature and spin speed are unconfirmed during this phase.*

![Visual card for a phone, with scheduled time, settings and phases arranged on two rows.](images/plancia-visuale-mobile-demo.png)

*390-pixel simulation: information adapts to the display width. Drum animation is illustrative. All three images come from the distributed code with synthetic data. They are separate from physical appliance validation. See the [dashboard installation guide](dashboard.en.md).*

### Entities to monitor and controls to add

Open the list of entities on the VZ Candy device page and find the following by name and domain. These names come from the component's translations. Use the actual IDs of your installation when creating or editing a dashboard.

| Entity | Type | Use |
| --- | --- | --- |
| Washer dryer | `sensor` | Overall state and telemetry, program and remote-control attributes |
| Remote control | `binary_sensor` | Remote-control indicator reported by the firmware |
| Wash program | `sensor` | Reported program, including optional `program_code` and recipe identifier |
| Wash cycle status | `sensor` | Cycle phase reported by the firmware |
| Wash cycle remaining time | `sensor` | Minutes remaining during Running or Paused |
| Estimated cycle duration | `sensor` | Preview from the catalog. For a scheduled start, uses the reported time when positive |
| Wash delay start | `sensor` | Delay communicated by the appliance |
| Wash scheduled start / Wash scheduled finish | `sensor` | Estimated start and finish timestamps |
| Dry target | `sensor` | Drying target reported by the appliance |
| Program description | `sensor` | Description of the selection or the program detected on the appliance. Unavailable when the program is ambiguous |
| Wash temperature, Wash spin speed, Wash stain level | `sensor` | Values reported by the appliance, when available |
| Wash error code | `sensor` | Latest reported or cached code |
| Wash max cycle capacity, Wash liquid detergent dose, Wash powder detergent dose | `sensor` | Catalog guidance. Doses are levels from 1/4 to 4/4 |
| Program type, Wash program | `select` | Selection for the next cycle |
| Wash temperature, Wash spin speed, Dry setting, Wash stain level | `select` | Settings applicable to the selected program |
| Wash delay | `number` | Delay that will be sent with the next Start wash command |
| Start wash / Stop wash | `button` | Start or stop, including cancellation of a delayed start |
| Total wash cycles, Total drying cycles | `sensor` | Confirmed counters, when available |

In full-control mode you can add switches for compatible options and **Special programs** for [additional recipes](catalog.en.md#additional-recipes). Selectors and switches prepare the next cycle. Some settings revert to defaults when you change programs.

**Start wash** sends the command to the appliance. The native button may act immediately. A separate confirmation was added to the test dashboard.

### Example view layout

This illustrative layout can also be assembled from standard Home Assistant cards. It separates received information from local settings.

| Section | Contents |
| --- | --- |
| Status and controls | Overall state, last reading, duration, phase, remote control and availability of start or stop |
| Program | Running or selected program, drying target and scheduled start time when programmed |
| Cycle settings | Type, program, temperature, spin speed, drying, delay and compatible options |
| Diagnostics and energy | Error code, cycle counters and, if present, power from a power-monitoring plug |

Keep text labels visible alongside coloured indicators and buttons. Where possible, display the appropriate action and provide explicit confirmation before starting. Configure any manual-refresh or automatic-recovery function as a separate local action or automation. End-of-cycle notifications and energy readings also depend on separate Home Assistant configurations.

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

During drying the test dashboard hides wash temperature and spin speed because the corresponding registers can return to zero. In the historical screenshot, “codice 4” is the dashboard label. The Washer dryer sensor’s `program` attribute identifies the selector number. The optional `program_code` attribute reports the separate `PrCode` register.

## Running a cycle

### Starting immediately

1. Follow the Candy manual to check the load is suitable for the program and any drying phase. Inspect the machine in person, close the door and enable remote control on the panel.
2. Wait for a confirmed reading with no alarms and state `Idle` or `Finished`. Check the display for an existing cycle or schedule.
3. Choose **Program type**, then **Wash program**. Check temperature, spin speed, stain level and applicable options. For a combined cycle, select **Washing & drying** and check **Dry setting**. Programs with fixed temperature or spin speed use the catalog defaults. At 90 °C the command may [raise the stain level from Low to Normal](catalog.en.md#standard-programs).
4. Set **Wash delay** to **0 minutes** and recheck all selections.
5. Press **Start wash** once. If a confirmation appears, review the summary before accepting.
6. Wait for the next reading. Verify `Running` and compare the program and settings with the display. If in doubt, [avoid a second submission](#if-start-stays-unavailable-after-a-command).

### Stopping a cycle

If you need to interrupt a cycle, check the actual state on the machine and follow Candy’s instructions. When available, **Stop wash** sends a stop request. Wait for confirmation on the display and a new reading. Network commands can be delayed or fail. If action is urgent, use the physical controls according to the manufacturer’s instructions.

### Scheduling and cancelling a delayed start

Prepare the cycle as above, then select a delay from 60 to 1,380 minutes in steps of 60 and press **Start wash** once. Check for `Delayed start programmed` and the value on the **delay sensor**. The editable value alone cannot confirm a schedule.

To cancel a scheduled start, press **Stop wash**. The test dashboard labels this action **Annulla partenza** (Cancel start). You cannot edit the delay during the scheduled wait.

The following illustrative layout uses data from the [actual hardware test on 25 December 2026](validation.en.md), Special 49′, Washing & drying, Iron dry, 30 °C and 1,200 rpm.

| Step | State / start time | Duration | Confirmed delay / editable field |
| --- | --- | --- | --- |
| Selection | Idle, start time shown as preview | Selection-based estimate | 0 / 120 min |
| Confirmed schedule | Start at 13:02 | 2 h 09 min (129 min) | 120 min / field unavailable |
| After cancellation | Idle, start time shown as preview | Selection-based estimate | 0 / 120 min |

In this development version, **Estimated cycle duration** for Special 49′ with no additional options shows **129 minutes** for Iron dry, 199 for Cupboard dry and 219 for Extra dry when the catalog matches the tested profile. These previews include washing and drying. Selecting 90 minutes of timed drying gives an estimate of 49 + 90 = 139 minutes.

With Iron dry and a 120-minute delay, the cycle is expected to finish in **4 h 09 min**. Once the schedule is confirmed, the firmware’s positive `RemTime` reading takes precedence. In the hardware test, the washer-dryer reported 129 minutes after the schedule was confirmed. Duration can change during the cycle.

After cancellation, verify `Idle`, zero on the delay sensor and the physical display. The editable field may still show **120 minutes as a preview** or become unavailable if remote control turns off. Before a new immediate start, set it back to **0 minutes**.

## Telemetry, timing and drying

### Reading the values

| Value | Meaning |
| --- | --- |
| Editable start delay | Preview in minutes. Valid values are zero and multiples of 60 up to 1,380. Zero requests an immediate start. |
| Delay sensor | In `Idle`, `DelVal=255` means zero minutes. `DelVal=2` means 120 minutes. If the register is absent, the sensor stays unknown. Check the schedule on the display. |
| Scheduled start | Estimated start time anchored to the first confirmed delay reading. It can change after a full restart or a prolonged loss of data. |
| Cycle duration | `RemTime` is in minutes, excluding the delay. During a scheduled wait use the estimated cycle duration. Remaining time is zero until `Running` or `Paused`. |
| Drying | `DryT` is the target reported by Candy. Compare the phase and the physical display to verify that drying is taking place. |
| Phase | `PrPh` is reported by the firmware. It may show washing during draining or spinning. The `physical_phase_reliable` attribute indicates this telemetry limitation. |
| Error code | `Err=255` remains visible as a code of unknown meaning. The `DelVal` sentinel rule applies to the delay register alone. |
| Statistics | If preparation is rejected by the firmware, any previously confirmed counters are preserved. |

The normal hourly countdown preserves the estimated start time. If the program changes or the delay increases, VZ Candy recalculates the start time on receiving a new positive delay. During a cycle, **Wash scheduled finish** adds the positive remaining time to the time of the reading that supplied it. A pause or revised estimate can move the finish time. Calculations use elapsed minutes even across local clock changes.

### Checking the last reading

Open the **Washer dryer** sensor attributes in the developer tools. Check `last_successful_read` for the time of the actual response. A Home Assistant state update can reuse older data. `telemetry_confirmed` indicates whether a recent confirmed reading was available at the last update. It cannot authorize commands by itself. `command_pending` and `statistics_pending` indicate a command or a counter request in progress, respectively.

The expected interval between readings during a cycle or scheduled wait is about 20 seconds. At idle it is normally 60 seconds. If the connection drops, `Off` can be inferred from a missing response. Always check the display to verify power-off or cancellation.

### Drying

| Setting | Meaning |
| --- | --- |
| Extra dry | Highest drying target |
| Cupboard dry | Target suitable for putting clothes away |
| Iron dry | Target suitable for ironing |
| 30, 60, 90, 120 minutes | Selected drying duration |

For washing only, choose **Washing**. For standalone drying, choose **Drying**, a compatible program and a target. If multiple standalone drying programs share the same selector position, VZ Candy rejects the start, including delayed starts. Choose the program on the appliance panel.

The dry target sensor shows the confirmation received from the appliance. When the target becomes `cooldown`, the test dashboard reports the cooling phase communicated by Candy. The remaining cycle time sensor contains the overall estimated cycle time reported by the firmware. The last minute can remain visible across several updates during cooldown. The cycle is confirmed complete when the state becomes Finished.

### Counters and notifications

The wash total adds the available temperature counters and can undercount cycles without heating. The drying total requires data for both cotton and synthetics. If an entire group is missing, the total stays unknown or retains the previous value. Valid readings saved by Home Assistant can reappear when the entry loads.

Check the `statistics_status` attribute when present.

| Value | Meaning |
| --- | --- |
| `firmware_rejected` | Appliance rejected preparation and no confirmed reading is available |
| `firmware_rejected_cached` | Preparation rejected, previous reading retained |
| `cached` | Stored value awaiting a new valid reading |
| `unknown` | No known value |

To create an end-of-cycle notification, choose the Washer dryer sensor as the source, use a transition from Running or Paused to Finished and select your phone's notification service. Use confirmed telemetry to verify completion. The remaining time may be zero while the machine is idle or has a scheduled start, so the state transition is important. The confirmed iPhone notification is documented in the [hardware validation record](validation.en.md).

## Commands and limitations

For combined cycles the write field `Dry` uses 1 for Extra dry, 2 for Cupboard dry, 3 for Iron dry, 5 for 120 minutes, 6 for 90 minutes, 7 for 60 minutes and 8 for 30 minutes. Standalone drying uses the `Option` path. Downloadable recipes are reserved for washing. The catalog determines the available choices. Duplicate display names cause the command to be rejected. Use the Home Assistant controls, where the component builds the command from the catalog. The component covers normal cycle control. Autodosing, invasive diagnostics and maintenance resets are outside its scope.

- **Start** requires remote control and a confirmed reading no more than 90 seconds old. In `Idle`, the phase must be `Stopped` or `End`. Unknown or error phases, contradictory idle data and a missing error code prevent a start.
- **Stop** can also use a cached reading less than 360 seconds old when state, availability and remote control permit it. It may wait for a statistics request to complete.
- Changes to selectors, delay and switches are blocked while a command is being sent. VZ Candy rechecks each command before sending it and does not automatically retry. If a reading reports a changed program or relevant settings while the command is waiting, the start is rejected. Review your selection. It normally waits 15 seconds before requesting a new reading.
- An HTTP 200 response may contain `ERROR` or `NO GET`. Even after `OK` or `SUCCESS`, check the display and the next reading. Avoid automatic retries after a timeout.

### If the appliance reports a fault

Check the panel and follow the Candy manual. For recognised codes, Home Assistant may display a persistent notification. The attribute `error_code_source: cached` identifies a stored code. The meaning of `Err=255` is unknown. By itself it does not prevent a start, but it cannot clear a previous alarm. While the alarm is in memory, VZ Candy requires a consistent reading with `Err=0` and no error state or phase before it allows a start.

### If Start stays unavailable after a command

An empty HTTP response leaves the outcome uncertain and produces a log warning. Even after a positive reply, VZ Candy blocks a second start if the washer continues to report Idle or Finished. This also covers delayed starts. Cached readings and connection failures cannot release this lock.

1. Check the display and wait for fresh telemetry. If Candy confirms a running, paused or scheduled cycle, use the controls for that state.
2. Only after verifying in person that the machine is idle with no scheduled cycle, disable remote control at the panel. Wait for Home Assistant to show `Idle` with phase `Stopped` or `End` and remote control off. Then enable remote control again. A direct Off reading also releases the second-start lock.

**After a restart.** The second-start lock and the alarm lock both survive an entry reload. A full Home Assistant restart clears both. Before re-enabling remote control or starting a cycle, check in person that the fault has been resolved and the machine is idle with no scheduled start.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Configuration rejected | Check the model, interface, Core version, address, key and catalog for the model. |
| Conflict with Candy | Check the active integrations and ensure only one controls that address. |
| Start unavailable | Check the door, remote control, `Idle` or `Finished` state, phase, alarms and time of the last reading. See [commands and limitations](#commands-and-limitations). |
| Last state unconfirmed | Wait for the next telemetry update. If the condition persists, use the refresh action once, if configured. |
| Command unconfirmed or rejected | Check the physical display and subsequent state before trying again. |
| Program sensor shows a number or differs from selection | During the historical test, the sensor displayed Rapid 14 after Rapid 30 was selected. This version shows just the selector number if the program is ambiguous. Compare the code, duration and display and [check your automations](#updating-an-existing-dashboard). |
| Statistics unknown | The firmware may reject the request. Previously confirmed counters for the configuration entry are preserved when available. |
| Drying indicator absent from the physical display | Check the combined cycle type, drying selection and target returned by Candy. |
| Delayed start after a cancellation | Check the editable delay preview and set it to zero for an immediate start. |
| Notification missing | Check the Finished state, sensor used by the automation, automation activation and the phone's notification service. |

For support, include the Core version, installed revision, mode, state and phase observed. You can download diagnostics from the integration entry. Review them for personal information before sharing. Omit credentials and any information that identifies your network or appliance.

See the [validation record](validation.en.md), the [remaining-time and power chart from the actual cycle](images/ciclo-rapido-30.png) and the [Docker test guide](ci.en.md).
