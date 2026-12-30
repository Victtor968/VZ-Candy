# Distributed dashboard validation

Revision `8d2bab2f89f67c29eefb641ec1267afb12b38518`, 30 December 2026.

The new production view was read without modification. All 24 references to Candy entities exist in the registry. With the optional local mappings, the generator reproduced the three sections with 4, 2 and 8 cards. The distributed template replaces household entity IDs with placeholders, and recovery and energy cards are optional. The runtime test fetched the three static JavaScript modules from Core over loopback and confirmed that the configuration template is excluded from that route.

Both Docker suites (Core 2026.12.3 and 2026.12.4) passed 1,050 tests with no failures or skips and 100% statement and combined coverage. Ruff, C901, formatting, ty, benchmark, Hassfest, wheel and official runtime checks passed. Node 22 passed seven JavaScript tests. The manual's new screenshots use simulated telemetry and the real card code, tested at 900 and 390 pixels without horizontal overflow or JavaScript exceptions.

[Metrics and image hashes](verification.json) · [Dashboard guide](../../dashboard.en.md) · [Docker reproduction](../../ci.en.md). Installing the new version through the Marketplace on the physical appliance's Home Assistant remains to be tested.
