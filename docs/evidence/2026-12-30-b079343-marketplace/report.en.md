# VZ Candy 1.1.0rc1 Marketplace hardware validation

30 December 2026 · revision `b079343f6c97b76710adedc231b2ae4ff706f0a0` · Home Assistant Core 2026.12.3 on Raspberry Pi 4 · Candy CBDO485TWME/1-S, 3D_DUAL.

## Clean installation and real onboarding

The local Marketplace retained the historical repository ID after the GitHub repository was recreated. Reading the local state and Core implementation identified the mismatch. Reloading Marketplace and re-adding the repository corrected the ID to `1511291627`; it remained resolvable after restarting Core. The owner removed the preceding entry after a verified backup, and the 34 old component files were moved to a reversible location. Configuration checking and a normal restart succeeded.

The owner installed `v1.1.0rc1` directly from Marketplace. All 42 installed component files are byte-identical to the GitHub release and validated commit. The owner confirmed blank IP and key, automatic LAN discovery, local key recovery and direct simply-Fi sign-in within Home Assistant to retrieve the catalog. Model, interface, address and local key match the previous configuration. Full control has 21 programs and 73 recipes. Normalizing the old catalog using the current validator makes both catalog lists **exactly equal**, with matching positions and no changed command parameters. No cloud account credential fields were stored in the new entry.

## Registry and dashboard

The new config entry has 32 entities. Thirty entity IDs matched immediately; two scheduling sensors had newly translated IDs. They were restored through HA entity registry settings. All 32 now match the backup. The dashboard view is byte-identical to its prior configuration. Its single visual card resource URL was changed from the historical local file to `/vz_candy/dashboard/vz-candy-visual-v1.js`. All three modules returned HTTP 200, JavaScript MIME and byte-identical contents. The dashboard rendered in Chrome with existing recovery and energy cards. Both washer automations were enabled. The public Brands service returned the placeholder for this domain; the two packaged brand images exist and the actual device page displays its local icon. Public catalog admission is pending PR #17225.

## Physical delayed start and cancellation

Special 49′ wash and dry, 30 °C, 1,200 rpm, Iron Dry, 120-minute delay. Preview 129 minutes while actual delay was zero; start was withheld while telemetry was unconfirmed. The owner started the delayed cycle from the dashboard and confirmed 02 and Iron Dry on the physical display. Two distinct confirmed readings at 12:05:03 and 12:05:24 CET held start time fixed at 14:05:03, 120-minute delay, target `iron_dry` and 129-minute duration. The real dashboard displayed 14:05 and 2 h 9 min and offered Cancel start. The owner cancelled through the dashboard. The confirmed 12:10:16 CET reading showed Idle and actual delay zero. The dashboard returned to its selected-program preview, with 129 minutes and 120 minutes clearly labelled as a preview. Both statistics counters remained unknown with `firmware_rejected`, a known firmware limit. The inspected Core log contains the normal custom integration warning and no VZ Candy errors.

The washer remained idle with no scheduled cycle. No immediate wash or drying cycle was run. End-of-cycle notification was verified on earlier revisions; it was not re-tested on this release candidate. Offline runtime has been verified in isolated Docker; Internet connectivity on the actual Pi was not interrupted for this test.

[Installation metrics](installation.json) · [Pre-start](before-start.json) · [First confirmation](scheduled-first.json) · [Second confirmation](scheduled-second.json) · [Cancellation](cancelled.json).
