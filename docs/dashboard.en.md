# Washer dashboard bundled with VZ Candy 1.1.0

[Italian instructions](plancia.md) · [User manual](manual.en.md)

The distributed view comes from the production dashboard of the Candy CBDO485TWME/1-S. It includes the original illustrated washer, phase-based drum animation, state and controls, program settings, additional options, and confirmation for starting or cancelling. The visual card reports firmware telemetry without sending commands. Native buttons retain the integration's safeguards.

The dashboard is an opt-in view for full-control installations. JavaScript resources ship with the integration and are served locally by Home Assistant. The integration does not automatically alter existing views, automations or Lovelace resources. Drum animation illustrates the confirmed phase and does not measure physical drum movement.

![VZ Candy visual dashboard — simulated delayed start](images/plancia-visuale-ritardo-demo.png)

*Simulated desktop preview. See drying and mobile examples in the [user manual](manual.en.md#preview-of-the-new-visual-dashboard).*

## Installing the view

1. Install VZ Candy 1.1.0, configure the exact model in full-control mode, and verify entity availability.
2. Enable advanced mode in your Home Assistant profile. Open **Settings → Dashboards → Resources**, and add `/vz_candy/dashboard/vz-candy-visual-v1.js` as a JavaScript module. If an earlier local version of the visual card is registered, replace its resource to avoid loading two modules for the same card type.
3. Generate the view JSON from the destination installation's entity registry. Use Python 3 on a computer with access to the Home Assistant configuration folder or in a terminal on that system. Replace `/config` with the actual mounted configuration directory.

   ```sh
   python3 /config/custom_components/vz_candy/dashboard/render.py \
     --registry /config/.storage/core.entity_registry > washer.json
   ```

   The script only reads the local registry and writes JSON (also valid YAML) to standard output. It resolves VZ Candy entities using their unique IDs, including renamed entities. It requires exactly one VZ Candy entry and checks that full-control entities are present. Keep the registry and generated file local.

4. Create an empty dashboard or add a view to an existing one. In **Edit dashboard → Raw configuration editor**, paste the complete `washer.json` for an empty dashboard. For an existing dashboard, add only the object under `views` and preserve the other views. Ensure that the `vz-candy` path is unique. Save and reload the page.
5. With the washer idle, check rendering, entity availability and button confirmation. For a delayed-start test, check the start time and estimated duration, then cancel the scheduled start.

The [view template](../custom_components/vz_candy/dashboard/view.it.json) contains placeholder IDs. Use the generator to resolve actual IDs. The bundled dashboard labels are Italian.

Module registration follows the [official Home Assistant resource documentation](https://contributors.home-assistant.io/frontend/custom-ui/resources/).

## Optional energy and recovery cards

The production test view also uses a local recovery automation and power-metering sensors from a smart plug. These are optional household-specific components, created independently of VZ Candy. The default generated view omits them. If you have configured them, pass the corresponding registered entity IDs to the generator, for example:

```sh
python3 /config/custom_components/vz_candy/dashboard/render.py \
  --registry /config/.storage/core.entity_registry \
  --recovery automation.example_recovery \
  --power sensor.example_power \
  --power-state sensor.example_power_state \
  --energy-today sensor.example_energy_today \
  --energy-month sensor.example_energy_month > washer.json
```

Each option is independent. The generator rejects missing entities or entities from the wrong domain. Energy cards and the power chart appear only for the supplied entities. Recovery behavior and energy readings depend on the local configurations selected here.

## Verification

Python tests cover registry binding, the absence of personal references, resource availability and Home Assistant templates. The `dashboard` Docker service tests JavaScript telemetry using simulated data, including delayed start, duration, drying, Rapid program ambiguity and unconfirmed telemetry. See the [CI guide](ci.en.md) for reproduction commands.

Reproduce the manual screenshots from the repository with `python3 -m http.server 8898 --bind 127.0.0.1` and open `http://127.0.0.1:8898/tests/dashboard/preview.html` in a browser. Append `?sample=drying` for the drying scene. The preview uses a synthetic clock and telemetry. Stop the local server when finished.

The [revision validation report](evidence/2026-12-30-8d2bab2-dashboard/report.en.md) records test counts and image hashes.

### Updating an existing installation

If the card still shows Wash instead of Spin after updating, reload the dashboard and refresh the Companion App frontend cache if necessary. Do not remove the integration configuration or Home Assistant data. Spin is inferred from the phase sequence, not measured; a power-meter plug is optional.
