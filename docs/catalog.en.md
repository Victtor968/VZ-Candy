# Local JSON catalog

[Catalogo italiano](catalogo.md) · [English user manual](manual.en.md)

The catalog describes the programs of your Candy CBDO485TWME/1-S with the `3D_DUAL` interface. The component uses this information to display compatible selections and build local commands.

## Before filling in the form

- For monitoring, the catalog can be left blank with **Enable local controls** unchecked.
- To control the appliance, you need a trusted local copy of the exact model's catalog. The integration does not look up the catalog through the cloud.
- Keep the local key in its separate form field and keep account data and credentials out of the JSON. Paste only the catalog relevant to the washer-dryer.

## Structure

The catalog must be a JSON object with a maximum length of 1,000,000 characters. This example shows the minimal structure for read-only mode. The empty program list prevents local controls from being enabled.

```json
{
  "device_model": "CBDO485TWME/1-S",
  "interface_type": "3D_DUAL",
  "simply_fi_programs": [],
  "simply_fi_downloadable_programs": []
}
```

| Field | Purpose |
| --- | --- |
| `device_model` | Model identifier, CBDO485TWME/1-S |
| `interface_type` | `3D_DUAL` interface |
| `simply_fi_programs` | Standard program list. Full control requires at least one valid program |
| `simply_fi_downloadable_programs` | Optional list of additional washing recipes |

### Standard programs

Each program includes `name`, `position` and its parameters. The component accepts the object directly or wrapped in `program`. Parameters can be supplied under `command_parameters` or `parameters`, as a map of keys and values or a list containing `name` and `validation` fields (optionally wrapped in `command_parameter`).

| Catalog information | Use |
| --- | --- |
| `name` | Program identity, used to display the name in the selected language |
| `position` | Catalog position; entries with position 0 are excluded from standard programs |
| `selector_position` | Selector position used by the command. Validation requires a value from 1 to 255 |
| `pr_code` | Code also used to match the program to telemetry |
| `program_type`, `selector_position_dry`, `dry` | Program type (`W`, `D` or `WD` after normalization) and drying compatibility, according to the program-specific data |
| `default_temperature`, `maximum_temperature`, `default_spin_speed`, `maximum_spin_speed` | Temperature and spin defaults and limits. Validation requires a default in the range 0–90 °C or 0–1,400 rpm respectively, or 255 when specified by the firmware |
| `minimum_soil_level`, `maximum_soil_level`, `default_soil_level` | Stain-level range and default |
| `available_options`, `steam`, `steam_type` | Options compatible with the program |
| `default_duration`, `remaining_time_soil_max`, `remaining_time_soil_medium`, `remaining_time_soil_min` | Data used for duration estimates |
| `max_cycle_capacity`, `liquid_detergent_dose`, `powder_detergent_dose` | Catalog metadata used for additional information, when available |

Values must come from the actual catalog for the model. In particular, `position`, `selector_position` and `pr_code` are distinct fields and must be preserved. Selector position and compatibility flags affect commands. Detergent metadata is informational and does not activate autodosing.

### Additional recipes

The optional `simply_fi_downloadable_programs` list retains the `name`, `position`, `temperature`, `parent`, `spin_speed`, `soil_level`, `options` and `steam` attributes present in the catalog. The component matches recognised recipes with a translated name to a standard program for the model. An unrecognised or unmatched recipe may be excluded. Additional recipes are dedicated to washing.

## Configuration and reconfiguration

1. In **Settings → Devices & services**, open the VZ Candy configuration.
2. Confirm the model, enter the local IPv4 address and enter the key in its own field.
3. For full control, select **Enable local controls** and paste the JSON object into **Local JSON catalog**.
4. Verify that the catalog is accepted, wait for a confirmed reading and check that the program list and available selections are consistent with the appliance.
5. During reconfiguration use the same address, enter the key again and paste the JSON again if you want to retain the catalog.

Saving a read-only configuration without JSON removes the catalog from the entry. Some previously registered control entities may remain visible as unavailable.

## If the configuration or an option is rejected

| Check | What to verify |
| --- | --- |
| Model and interface | The catalog belongs exactly to the CBDO485TWME/1-S with the 3D_DUAL interface |
| Document shape | The JSON object is syntactically valid, respects the length limit and lists use the expected format |
| Programs | There is at least one valid standard program for full control, with the actual values from your catalog |
| Connection | The address and key are correct, the washer-dryer responds and another controller is inactive at the same IPv4 address |
| Option unavailable | Check that the catalog supports the option for the selected program. Some programs have fixed temperature or spin speed |
| Recipe absent | Check that it is recognised and can be matched to a standard program in the model's catalog |

Formal catalog validation and successful telemetry verify the input and the local response. The actual provenance of each program depends on the catalog you supply. If you are unsure about its values, use read-only mode and compare the catalog with your appliance. See the [requirements and scope](../README.en.md).
