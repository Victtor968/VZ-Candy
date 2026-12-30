# Local JSON catalog

[Catalogo italiano](catalogo.md) · [English user manual](manual.en.md)

This guide covers the [development version](../README.en.md). The catalog for the Candy CBDO485TWME/1-S with the `3D_DUAL` interface determines the available choices and local commands.

## Before filling in the form

- For monitoring, the catalog can be left blank with **Enable local controls** unchecked.
- To control the appliance, you need the exact model’s catalog. Automatic recovery retrieves it from simply-Fi by matching the verified local key during setup. For manual import, use configuration data you already have. The included translations and test files cannot replace the original data.
- Keep the local key in its separate form field and keep account data and credentials out of the JSON. Paste only the catalog relevant to the washer-dryer.

## Structure

Paste a single JSON object up to 1,000,000 characters long. Each key must be unique within its object, including nested objects. The example below is valid in read-only mode. The empty lists prevent local controls from being enabled.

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

Each program includes `name`, `position` and its parameters. The component accepts the object directly or wrapped in `program`. Use just one field for the parameters, either `command_parameters` or `parameters`. Provide a map of keys and values or a list containing `name` and `validation` fields (optionally wrapped in `command_parameter`).

| Catalog information | Use |
| --- | --- |
| `name` | Original identifier used for translation. The display name must be nonempty and at most 255 characters long. Nonprintable characters and the reserved values `unknown` and `unavailable` are rejected |
| `position` | Catalog position. Entries at position 0 are excluded from selection |
| `selector_position` | Selector position used by the command. Validation requires a value from 1 to 255 |
| `pr_code` | Code from 0 to 255 used to match the program to telemetry |
| `program_type`, `selector_position_dry`, `dry` | Program type (`W`, `D` or `WD`) and drying compatibility. The drying selector uses positions 1 to 255. A missing field, an empty string or 0 means no position is specified |
| `default_temperature`, `maximum_temperature`, `default_spin_speed`, `maximum_spin_speed` | Defaults and maxima. Temperature in whole degrees from 0 to 90 °C and spin speed from 0 to 1,400 rpm in steps of 100. The default must stay within the maximum. The special code 255 is exempt. Preserve it only where present in the original |
| `minimum_soil_level`, `maximum_soil_level`, `default_soil_level` | Ordered minimum and maximum from 0 to 3. The default must be within that range or use the special value 9 or 255. If both limits are 255, the default must also be 255 and the control is absent |
| `available_options`, `steam`, `steam_type` | Options compatible with the program |
| `default_duration`, `remaining_time_soil_max`, `remaining_time_soil_medium`, `remaining_time_soil_min` | Data used for duration estimates |
| `max_cycle_capacity`, `liquid_detergent_dose`, `powder_detergent_dose` | Program capacity and indicative detergent levels from 1/4 to 4/4. Doses above 4 remain unknown |

Values must come from the actual catalog for the model. In particular, `position`, `selector_position` and `pr_code` are distinct fields and must be preserved. Avoid duplicate parameters. For numeric command fields, use the catalog’s integers or strings of decimal digits. Fractions and booleans are invalid. Detergent levels do not activate autodosing.

The program determines the available settings. The temperature selector offers 0, 20, 30, 40, 60 and 90 °C up to the program maximum. The spin selector offers a subset of valid speeds. A maximum of 255 makes the corresponding selector unavailable. Stain levels 1, 2 and 3 correspond to Low, Normal and High. You can only select levels within the program’s adjustable range.

**Stain level at 90 °C.** If Low is the default, it stays unchanged. If you select Low instead of a different default, both the command and the duration estimate use Normal. If the program excludes Normal, the integration rejects this override and shows the duration as unknown.

### Additional recipes

The optional `simply_fi_downloadable_programs` list retains the `name`, `position`, `temperature`, `parent`, `spin_speed`, `soil_level`, `options` and `steam` attributes present in the catalog. The `parent` field identifies a group in the [mapping table](../custom_components/vz_candy/client/parent_to_program.json). Preserve its original value even if it differs from the program position. Recognised recipes require a position from 1 to 255, temperature from 0 to 90 °C and stain level from 0 to 3. Spin speed accepts multiples of 100 from 0 to 1,400 rpm or `MAX` for the base program’s maximum.

Each recognised recipe matched to a base needs a unique `position`. For example, `56` and `"056"` identify the same position. Duplicate positions prevent import for full control. If a previously saved catalog contains duplicates, the affected recipes cannot be started.

To see recipes, select **Washing**, turn on **Special programs** and open **Wash program**. Recipes need a translation and a compatible `W` washing base.

When you enable controls, a recipe that resolves to a drying (`D`) or combined (`WD`) base causes the import to fail. For previously saved entries, such recipes are hidden. The recipe fixes the temperature. The recipe and base determine spin speed and stain level. If you turn the filter off, recheck the selected program and settings before starting.

## Configuration and reconfiguration

1. In **Settings → Devices & services**, open the VZ Candy configuration.
2. Confirm the model and interface, enter the local IPv4 address and enter the key in its own field.
3. For full control, select **Enable local controls** and paste the JSON object into **Local JSON catalog**. For automatic recovery instead, leave JSON blank, select automatic recovery and sign in to your simply-Fi account when prompted.
4. Verify that the catalog is accepted, wait for a confirmed reading and check that the program list and available selections are consistent with the appliance.
5. During reconfiguration use the same address, enter the key again and paste the JSON again if you want to retain the catalog.

Saving a read-only configuration without JSON removes the catalog from the entry. Some previously registered control entities may remain visible as unavailable.

## If the configuration or an option is rejected

| Check | What to verify |
| --- | --- |
| Model and interface | The catalog belongs exactly to the CBDO485TWME/1-S with the 3D_DUAL interface |
| Document shape | The JSON object is syntactically valid, respects the length limit and lists use the expected format |
| Programs | There is at least one valid standard program for full control, with the actual values from your catalog |
| Connection | The address and key are correct, the washer-dryer responds and no other controller is active at the same IPv4 address |
| Option unavailable | Check that the catalog supports the option for the selected program. Some programs have fixed temperature or spin speed |
| Recipe absent | Check the Washing type, Special programs switch and availability of a compatible base |
| Start rejected due to ambiguity | Check for identical display names, duplicate recipe bases or positions, or standalone drying programs sharing one `selector_position`. Choose a program you can identify unambiguously |

A valid format and successful local response cannot establish the catalog’s origin. If you are unsure about its values, use read-only mode and compare the catalog with your appliance. See the [requirements and scope](../README.en.md).
