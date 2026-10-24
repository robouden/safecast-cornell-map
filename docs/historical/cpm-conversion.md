# Converting cpm to µSv/h: what we know, what we do not, and the rule

Task T-025 (plan task H-05). The factor table is
[data/devices/conversion_factors.csv](../../data/devices/conversion_factors.csv); the device
registry is [data/devices/devices.json](../../data/devices/devices.json). **Every factor here
is UNCONFIRMED** until Azby Brown or Rob Oudendijk (Safecast) confirms it
(`confirmed_by` is empty for every row). Data: Safecast (CC0 1.0), https://safecast.org.

## The plain-English version

- **cpm** (counts per minute) is how many times a Geiger tube clicked in a minute. It is a
  count of detector events, not a dose.
- **µSv/h** (microsieverts per hour) is a dose rate: how much radiation a person standing
  there would absorb per hour.
- To go from one to the other you need a **factor in cpm per µSv/h**: the number of clicks
  per minute that correspond to 1 µSv/h. Divide cpm by the factor.
- The factor is **not universal**. It depends on the detector (tube type, size, shielding,
  whether it is a pancake or a compensated tube) and on the **predominant radionuclide** it
  was calibrated against (for example, a tube calibrated on caesium-137 reads differently
  for other gamma energies). Azby's point is that this must be shown to the reader, not
  hidden in a constant.
- None of the upstream sources state which radionuclide their constant assumes. The CSV
  column `radionuclide_assumption` says "not stated in source" for every row; we do not
  guess one.

Safecast's own code stores the factor nowhere in the database. It lives as hard-coded
constants in four places that **disagree** (see below), which is why this table exists.

## The factors found upstream

Factor = cpm per µSv/h. Sources are in `safecast/safecastapi` (SQL export, Rails),
`safecast/safecast-new-map` (Go) and `safecast/Tilemap` (JavaScript), at the commits
recorded in each row's `source_url`. Full notes per row are in the CSV (33 rows).

| Scope and key | cpm per µSv/h | Source (file:line) |
|---|---|---|
| device_id NULL (bGeigie, LND 7317), since 2016-05-31 | 334 | safecastapi `cron/dump_measurements_ios.sql`:242 |
| device_id NULL, before 2016-05-31 | 350 | same file:18 |
| device_id 5, 15, 16, 17, 18, 22, 69, 89 | 350 | same file:244 |
| device_id 6, 7, 11, 13, 23 | 100 | same file:245 |
| device_id 4, 9, 10, 12, 19, 24 | 132 | same file:246 |
| device_id 21 | 1750 | same file:248 |
| device_id 21, one uploader account (marked TEMPORARY upstream) | 11000 | same file:247 |
| tube LND 7317 / 7318 (realtime) | 334 | new-map `pkg/safecast-realtime/conversion.go`:19 |
| tube LND 712 / 7128 EC (realtime) | 108 | new-map `conversion.go`:26 |
| bGeigie drive-log parser | 334 | new-map `cmd/unified-server/file_parsers.go`:38 |
| bGeigie drive-log viewer | 334 | Tilemap `bgeigie_viewer_worker.js`:434-437 |
| bGeigie in Rails `BgeigieLog#usv` | 330 | safecastapi `app/models/bgeigie_log.rb`:21-23 |
| bGeigie in Tilemap methodology text | 350 | Tilemap `methodology.html`:104 |
| all `lnd_*` chart fields (µSv aggregation) | 33.4 | safecastapi `app/models/ingest_measurement.rb`:82-134 |
| LND 7318 in an AI tool (stated as ×0.0069) | 144.93 (1/0.0069, computed here) | new-map `cmd/unified-server/tool_sensor_current.go`:196 |
| Radnote in the old map (stated as ×0.0057) | 175.44 (1/0.0057, computed here) | Tilemap `rt_viewer.js`:1327-1330 |
| generic prose "about 100 cpm = 1 µSv/h" | 100 | new-map `cmd/unified-server/reference_data.go`:14 |

The CSV has one `device_id` row per id in the three device groups (so a join on the
registry works), which is why it has 33 rows rather than 16.

## The disagreements (each variant is its own row; none is picked)

1. **bGeigie: 330 vs 334 vs 350.** The SQL export moved from 350 to 334 on 2016-05-31 "per
   Pieter"; the new map and the Tilemap viewer use 334; the Rails model uses 330; the
   Tilemap methodology page still says 350. Same instrument, three answers.
2. **LND 7318: 334 vs about 145 vs 33.4.** `conversion.go` uses 334; an AI-tool snippet in
   the same repo uses about 145; the device-story chart query uses 33.4, which is 10x off
   (its millirem sibling fields use 3340, consistent with 334 per µSv/h).
3. **LND 712: 108 vs 100.** The new map uses 108 for LND 712 / 7128 EC; the export SQL uses
   100 for device_ids 6, 7, 11, 13, 23, which the registry lists with an LND 712 tube.
4. **The 11000 override** for one uploader account on device 21 is marked TEMPORARY
   upstream and is probably a data-quality workaround, not a sensitivity.
5. **`lnd_712u` values pass through unconverted** in the new map: they already arrive in
   µSv/h, so no cpm factor applies to them.

The registry (`GET /devices.json`) holds manufacturer, model and sensor text only. It has no
sensitivity column, and its sensor strings are free text ("LND 7317", "LND7317", "7317", ...),
so a device is mapped to a factor by `device_id`, never by parsing the sensor string.

## The rule for the app

1. **The API returns the factor and the word `derived` next to any converted value.** A
   converted value is never a raw Safecast reading. The response carries the original cpm,
   the factor used, the table row's `source_url`, whether `confirmed_by` is empty, and
   `derived: true`.
2. **The SPA shows both**: the original cpm and the converted µSv/h, labelled as derived,
   with the factor visible (for example "about 0.7 µSv/h, derived from 220 cpm at 334 cpm
   per µSv/h, unconfirmed"; **FAKE DATA**, illustration only).
3. **cpm from an unknown device is never converted.** No `device_id`, or a `device_id` with
   no `device_id`-scoped row, means the value stays in cpm. The one exception upstream makes
   (NULL device_id means a bGeigie) is a recorded row with its own source, applied only as
   that row says, and shown as such.
4. **Nothing in the app holds a conversion constant in code.** The factor is read from
   `public.conversion_factors`; changing a factor is a new row with a source.
5. **Disagreeing rows are not averaged or silently chosen.** Where two rows share a scope
   and key (the two NULL device_id rows: 334 from 2016-05-31, 350 before), the table has no
   end-date column yet, so the API must not pick one by guesswork; it applies the 334 row
   only to measurements captured on or after its `applies_from`, leaves earlier NULL-device
   cpm unconverted, and says which row it used. Adding an end date is a question for
   Azby and Rob (see the issue-37 draft).
6. Values already in µSv/h (`usv`, `microsievert`) are never run through this table.
