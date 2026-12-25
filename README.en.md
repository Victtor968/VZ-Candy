# VZ Candy

[English user manual](docs/manual.en.md) · [Italian documentation](README.md)

VZ Candy is an independent Home Assistant custom integration dedicated to the **Candy CBDO485TWME/1-S** washer-dryer with the **3D_DUAL** interface. Its Home Assistant domain is `vz_candy`. It communicates with the appliance over the local network.

The supported scope is this specific hardware model. Compatibility with other appliances is outside the tested scope.

## Features

- Local monitoring of appliance status, reported cycle phase, remaining time and remote-control availability.
- Program, temperature, spin speed and compatible option selection.
- Washing, drying and combined cycles, including timed drying.
- Delayed start, estimated start time and cancellation.
- Handling of stale telemetry, command rejection and confirmed statistics.
- Protection against a second enabled Candy integration at the same local address in the same Home Assistant instance.

## Requirements

| Requirement | Value |
| --- | --- |
| Home Assistant Core | 2026.12.3 or later |
| Appliance | CBDO485TWME/1-S |
| Interface | 3D_DUAL |
| Connection | Private IPv4 address and local device key |
| Control mode | Valid local JSON program catalog for this model |
| Development Python | 3.14.2 or newer in the 3.14 series |

Version 1.0.0 is the first stable release for the CBDO485TWME/1-S. The minimum Core version and the current stable release are tested independently in Docker. Hardware results are documented separately.

<!-- ha-marketplace:exclude-start -->

## Marketplace installation

Home Assistant 2026.11 introduced the built-in Marketplace. An administrator can use **Settings → Marketplace → Add from link**, enter `https://github.com/Victtor968/VZ-Candy` and choose Integration. Custom repositories require a GitHub connection. Listing in the public catalog requires separate admission. Manual installation is also available.

[Open VZ Candy in your Home Assistant Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Victtor968&repository=VZ-Candy&category=integration).

[Official Marketplace requirements](https://contributors.home-assistant.io/marketplace/guides/catalog/).

## Manual installation

1. Create a verified Home Assistant backup and confirm that the appliance is idle.
2. Copy the [custom component directory](custom_components/vz_candy) into Home Assistant's `custom_components` directory and restart Core.
3. Open Settings → Devices & services → Add integration. Search for VZ Candy CBDO485TWME/1-S.
4. Confirm the model, enter its private IPv4 address and the local key, and start with local controls disabled.
5. Check the first confirmed telemetry. To enable controls, supply the matching [local JSON catalog](docs/catalog.en.md) through the configuration flow.

Keep the appliance on a trusted local network. The local protocol uses HTTP. An enabled Candy entry at the same address must be disabled and unloaded before VZ Candy can be configured. Each install creates its own entities and device registration.

<!-- ha-marketplace:exclude-end -->

## Documentation

The user and technical documentation is available in both languages.

| Document | English | Italiano |
| --- | --- | --- |
| User manual | [English](docs/manual.en.md) | [Italiano](docs/manuale.md) |
| Local JSON catalog | [English](docs/catalog.en.md) | [Italiano](docs/catalogo.md) |
| Hardware validation record | [English](docs/validation.en.md) | [Italiano](docs/collaudo.md) |
| Docker tests and CI | [English](docs/ci.en.md) | [Italiano](docs/ci.md) |
| Code provenance and attribution | [English](docs/provenance.en.md) | [Italiano](docs/provenienza.md) |
| Technical audits and reproducible evidence | [English](docs/audit.en.md) | [Italiano](docs/audit.md) |

The validation record distinguishes the earlier real-appliance tests from every subsequently audited software revision. The CI guide describes the downloadable reports and reproducible parser benchmark.

## License

VZ Candy has its own integration domain and development history. Reused code originated in the local VZ-Candy work, derived from Candy Simply-Fi. The MIT license and original attributions are retained. See [LICENSE.md](LICENSE.md).
