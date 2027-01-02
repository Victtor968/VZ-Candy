# VZ Candy

[English user manual](docs/manual.en.md) · [Italian documentation](README.md)

VZ Candy is an independent Home Assistant custom integration dedicated to the **Candy CBDO485TWME/1-S** washer-dryer with the **3D_DUAL** interface. Its Home Assistant domain is `vz_candy`. It communicates with the appliance over the local network after setup. The catalog can be retrieved from simply-Fi once during configuration.

Before setup, check the [model on the rating plate](docs/manual.en.md#where-to-find-the-rating-plate) and verify the interface separately. Only this model is supported.

> **1.1.0 stable release.** This [manifest](custom_components/vz_candy/manifest.json) revision adds LAN discovery, key recovery and one-time simply-Fi catalog setup, followed by local operation. It includes fixes made after [release v1.0.0](https://github.com/Victtor968/VZ-Candy/tree/v1.0.0). For the previous stable version, see the [manual at that tag](https://github.com/Victtor968/VZ-Candy/blob/v1.0.0/docs/manual.en.md).

## Features

- Spin recognition after the final rinse and in the dedicated program (drain if spin is disabled); raw firmware state remains available. No power-meter plug required.

- [Bundled visual washer dashboard](docs/dashboard.en.md), configurable with local entities.

- Local monitoring of appliance status, reported cycle phase, remaining time and remote-control availability.
- Program, temperature, spin speed and compatible option selection.
- Washing, drying and combined cycles, including timed drying.
- Delayed start, estimated start time and cancellation.
- Handling of stale telemetry, command rejection and confirmed statistics.
- Conflict detection for a `candy` entry enabled or loaded at the same IPv4 address in the same Home Assistant instance.

## Requirements

| Requirement | Value |
| --- | --- |
| Home Assistant Core | 2026.12.3 or later |
| Appliance | CBDO485TWME/1-S |
| Interface | 3D_DUAL |
| Connection | Stable private IPv4 address and local key recovered automatically or entered manually |
| Control mode | Valid program catalog for this model, retrieved once from simply-Fi or manually imported as JSON |
| Development Python | 3.14.2 or newer in the 3.14 series |

[CI](docs/ci.en.md) tests the minimum and stable Core releases in Docker. The [hardware test record](docs/validation.en.md) covers only the revisions and programs listed there.

<!-- ha-marketplace:exclude-start -->

## Marketplace installation

As an administrator, open **Settings → Marketplace → Add from link**, connect GitHub, enter `https://github.com/Victtor968/VZ-Candy` and choose Integration. Select the published version you want to install. Listing in the public catalog requires separate admission.

[Open VZ Candy in your Home Assistant Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Victtor968&repository=VZ-Candy&category=integration).

[Official Marketplace requirements](https://contributors.home-assistant.io/marketplace/guides/catalog/).

## Manual installation

1. Create a verified Home Assistant backup and confirm that the appliance is idle with no scheduled start.
2. Copy the [component directory](custom_components/vz_candy) from your chosen revision into Home Assistant's `custom_components` directory and restart Core.
3. Open Settings → Devices & services → Add integration. Search for VZ Candy CBDO485TWME/1-S.
4. Confirm the model and interface, leave the address and key blank to discover the washer on the LAN, select the discovered address and start with local controls disabled. Alternatively enter the key manually.
5. Compare the first reading with the display. To enable controls, use **Reconfigure**, enable controls and automatic recovery, then sign in once to simply-Fi. You can also import the matching [local JSON catalog](docs/catalog.en.md) manually. After saving, appliance control requires no Internet access.

Keep the appliance on a trusted local network. The local protocol uses HTTP. Disable and unload any `candy` entry at the same address before configuring VZ Candy.

<!-- ha-marketplace:exclude-end -->

## Documentation

The user and technical documentation is available in both languages.

| Document | English | Italiano |
| --- | --- | --- |
| User manual | [English](docs/manual.en.md) | [Italiano](docs/manuale.md) |
| Bundled visual dashboard | [English](docs/dashboard.en.md) | [Italiano](docs/plancia.md) |
| Local JSON catalog | [English](docs/catalog.en.md) | [Italiano](docs/catalogo.md) |
| Hardware validation record | [English](docs/validation.en.md) | [Italiano](docs/collaudo.md) |
| Docker tests and CI | [English](docs/ci.en.md) | [Italiano](docs/ci.md) |
| Code provenance and attribution | [English](docs/provenance.en.md) | [Italiano](docs/provenienza.md) |
| Technical audits and reproducible evidence | [English](docs/audit.en.md) | [Italiano](docs/audit.md) |

The validation record distinguishes the earlier real-appliance tests from every subsequently audited software revision. The CI guide describes the downloadable reports and reproducible parser benchmark.

## License

VZ Candy has its own integration domain and development history. Reused code originated in the local VZ-Candy work, derived from Candy Simply-Fi. The MIT license and original attributions are retained. See [LICENSE.md](LICENSE.md).
