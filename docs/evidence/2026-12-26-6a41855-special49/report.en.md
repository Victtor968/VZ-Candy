# Live Special 49′ wash-and-dry validation

**26 December 2026 · Candy CBDO485TWME/1-S · Home Assistant Core 2026.12.3 · revision 6a41855**

The owner scheduled the combined cycle from the Home Assistant dashboard for Special 49′, 30 °C, 1,200 rpm, Iron Dry and a two-hour delay. Both the delay and Iron Dry icon were confirmed on the physical display. The cycle started automatically, transitioned to drying and cooldown, and completed with Finished, End and 0 minutes. The owner also confirmed the physical display and Home Assistant both showed 48 minutes during drying. Home Assistant recorded notification automation activation at the cycle end and its trace finished successfully after 0.510 s at the notification action. The owner subsequently confirmed receipt of the end-of-cycle notification on the iPhone, reporting that it had arrived approximately 20 minutes before their message. The exact delivery timestamp was not measured. The physical dryness outcome remains unconfirmed.

| Observation | Result |
| --- | --- |
| Confirmed delay and cycle estimate | 120 min, 129 min |
| Confirmed scheduled start, held constant | 18:58:20 CET |
| First confirmed Running read | 18:58:04 CET |
| First confirmed Drying read | 19:53:12 CET |
| First confirmed cooldown read | 21:57:48 CET |
| First confirmed Finished / End read | 22:17:15 CET |
| Elapsed time between Running and End | 3 h 19 min 11 s |
| Initially estimated finish, difference | 21:07:20 CET, +1 h 9 min 55 s |

Times are based on the first observed confirmed reads. Automatic start was observed approximately 16 seconds before the estimated time, within the polling granularity. The firmware reported a remaining-time increase from 98 to 99 min during rinse and from 65 to 113 min during drying. The final displayed minute lasted approximately 9 min 48 s. The cycle phase sequence reported by Candy was Wash, Rinse, Last rinse, Wash, Drying, End. The physical meaning of the later Wash phase was not confirmed in this run.

The archive contains 1,270 snapshots of the 32 VZ Candy entities in Home Assistant, 1,263 confirmed observations and 906 distinct confirmed reads. Of these, 788 confirmed Running samples represent 566 distinct reads. The median sampling interval was 15.1 s, with a maximum active-cycle interval of 27.3 s. One active-cycle sample at 19:22:58 was unavailable and the next sample, 15.3 seconds later, showed confirmed Running telemetry again. Six other unconfirmed observations occurred before or during command submission. No monitoring API request failed. The complete file has a 106.6 s sampling gap during delayed standby while the capture method was switched. Other readings observed during that gap are not full snapshots in the archive. Power fields are absent from the initial 13 samples. The appliance counters remained unknown with firmware_rejected status throughout.

The dashboard returned the confirmed schedule and estimated duration with independent labels, the reported program, the drying target and cooldown, and finally Finished with 0 min. The Stop control was available at Finished due to the current implementation. Cancellation was not tested in this run because the owner chose to let the full cycle complete. The independently sampled plug reached 1,450.9 W during Running, observed power was commonly around 900 W during drying, and it returned to 2.9 W at completion.

## Evidence and reproduction

[Full Italian report](report.it.md) · [Telemetry snapshots](telemetry.jsonl.gz) · [Dashboard rendering](dashboard.jsonl) · [Owner and automation observations](observations.jsonl) · [Event table](events.csv) · [Summary](summary.json).

Snapshots contain pseudonymised Home Assistant entity states and their exposed attributes, not direct firmware packets. Run the analyzer with Python 3 in the evidence directory. No external dependencies or network are needed.

```sh
shasum -a 256 -c SHA256SUMS
python3 -B analyze.py.txt
shasum -a 256 -c SHA256SUMS
```

The live results apply to the exact component revision 6a4185595b000836da96e3e00e236249ebfbde6f and the one validated appliance model. No diagnostic command was sent to the appliance or changes made to the production system during the monitoring.
