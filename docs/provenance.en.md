# Code provenance and license

[Versione italiana](provenienza.md) · [User manual](manual.en.md)

## Project and scope

VZ Candy is an independent integration for the CBDO485TWME/1-S, with the `vz_candy` domain and its own Git repository. Maintenance, testing and compatibility requirements cover the verified model alone.

## Code history

The technical starting point is local VZ-Candy commit `56ef089191e8a7eafef525b33f9615e07c1cd15b`. VZ-Candy derives from the Candy Simply-Fi project. Both projects are historical sources of the reused code and the protocol work.

- [Historical VZ-Candy](https://github.com/Victtor968/VZ-Candy-Storico)
- [Candy Simply-Fi](https://github.com/bigmoby/home-assistant-candy)

The component manifest points to the independent VZ-Candy repository. The historical repository retains the previous work, including the history of PR #1. Updates to the source projects can be assessed and incorporated following a model-specific review and regression tests. The project maintains its own development cycle.

Setup key recovery and catalog retrieval reuse the known-plaintext XOR technique and CIAM/Simply-Fi sequence from `client/decryption.py` and `client/cloud.py` in the recovered code (`e676655`). LAN discovery reuses the original project’s read-only `http-read.json` request with bounded addresses and concurrency. VZ Candy restricts the flow to the CBDO model, verifies the appliance key match and stores only data needed offline. Original Candy catalogs are obtained from the owner’s account and are not distributed with the code.

## License and attribution

The reused code retains the MIT license and original attribution. See [LICENSE.md](../LICENSE.md), included at the repository root and in the distributed component directory, for the full text and attribution. VZ Candy support requests and compatibility checks concern the `vz_candy` integration and the CBDO485TWME/1-S model.

## Rating plate photograph

The [rating plate photo](images/cbdo485twme-1-s-mod.png) is an original photograph used with the photographer’s permission for the VZ Candy manual. The serial number and QR code have been masked and the metadata removed. The MIT license for the code does not cover this photograph.

The visual card and SVG illustration bundled with version 1.1.0 originate from the custom dashboard developed for the owner’s validation. The artwork is illustrative and uses no product photographs or external resources. The distributed view contains generic entity references resolved locally by the dashboard generator.
