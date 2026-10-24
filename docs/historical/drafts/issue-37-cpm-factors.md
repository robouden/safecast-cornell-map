<!-- DRAFT. Do not post. The orchestrator asks Tim first, then posts only through
     safecast_github_issue_comment (the broker appends the signature; do not type one).
     Replace the two handle placeholders with real handles from team_roster at post time. -->

**Draft comment for FRASER-LABS/safecast issue 37**

@AZBY-HANDLE-FROM-team_roster @ROB-HANDLE-FROM-team_roster: for the historical map we convert counts per minute (cpm) to µSv/h only with a sourced factor, and we label every converted value "derived". We found these factors in Safecast's own code (safecastapi, safecast-new-map, Tilemap) and the four places disagree. We have not picked one. Can you confirm or correct each row?

| # | Applies to | Found (cpm per µSv/h) | Where | Your call |
|---|---|---|---|---|
| 1 | bGeigie, device_id empty, from 2016-05-31 | 334 | `dump_measurements_ios.sql` L242 | confirm / correct |
| 2 | bGeigie before 2016-05-31 | 350 | same file, L18 | confirm / correct (and: do we convert pre-2016 data with 350?) |
| 3 | bGeigie, Rails drive export (`BgeigieLog#usv`) | 330 | `bgeigie_log.rb` L21-23 | which is right: 330, 334 or 350? |
| 4 | device_id 5, 15, 16, 17, 18, 22, 69, 89 | 350 | `dump_measurements_ios.sql` L244 | confirm / correct |
| 5 | device_id 6, 7, 11, 13, 23 (LND 712) | 100 | same file, L245 | confirm / correct |
| 6 | device_id 4, 9, 10, 12, 19, 24 | 132 | same file, L246 | confirm / correct |
| 7 | device_id 21 (Ludlum 44-2) | 1750 | same file, L248 | confirm / correct |
| 8 | device_id 21, one uploader account | 11000 (marked TEMPORARY) | same file, L247 | a real sensitivity, or a workaround to drop? |
| 9 | LND 7317 / 7318 realtime | 334 | `safecast-new-map` `conversion.go` L19 | confirm / correct |
| 10 | LND 712 / 7128 EC realtime | 108 | `conversion.go` L26 | 108 or 100 (row 5)? |
| 11 | LND 7318 in one code path | about 145 (stated as ×0.0069) | `tool_sensor_current.go` L196 | drop? |
| 12 | Radnote devices, old map | about 175 (stated as ×0.0057) | Tilemap `rt_viewer.js` L1327 | confirm / correct |
| 13 | all `lnd_*` fields in the device-story chart | 33.4 | `ingest_measurement.rb` L82-134 | looks 10x off vs 334; a bug? |

The full table with file and line links is `data/devices/conversion_factors.csv` (`confirmed_by` is empty for every row until you reply).

One direct question: for each row, which radionuclide and which tube does the factor assume? None of the sources say, and the factor depends on both. If a row is only valid for a specific nuclide (for example caesium-137), tell us and we will show that next to every converted value.

Data: Safecast (CC0 1.0), https://safecast.org
