# data/devices: device registry and cpm factor table

Data: Safecast (CC0 1.0), https://safecast.org. Task T-025 (plan task H-05).
Explanation and the rule for the app: [docs/historical/cpm-conversion.md](../../docs/historical/cpm-conversion.md).

## devices.json

Written by [archive/devices/fetch_devices.py](../../archive/devices/README.md).

| Field | Meaning |
|---|---|
| `source` | the endpoint fetched, `https://api.safecast.org/devices.json` (paged with `?page=N`) |
| `fetched_at` | UTC time of the fetch |
| `pages` | non-empty pages read (the fetch stops at the first empty page) |
| `count` | number of devices; equals `len(devices)` |
| `attribution` | `Data: Safecast (CC0 1.0), https://safecast.org` |
| `devices[]` | `id` (Safecast device id), `manufacturer`, `model`, `sensor`, sorted by `id`; text exactly as published, including test entries |

The registry has no sensitivity or calibration field. Do not infer a conversion factor from
the free-text `sensor` string.

## conversion_factors.csv

One row per distinct constant found in Safecast's own code. **Every factor is unconfirmed**:
`confirmed_by` is empty until Azby Brown or Rob Oudendijk confirm on the issue thread.
Where repositories disagree, every variant is its own row and `notes` says so. Nothing is
invented: the two rows with a computed value (`144.93`, `175.44`) say in `notes` that the
upstream code states a multiplier and we took its reciprocal.

| Column | Meaning |
|---|---|
| `scope` | `device_id`, `sensor_tube` or `device_type`: what `key` identifies |
| `key` | the device id (`NULL` means no device id, which upstream treats as a bGeigie), tube name, or device type |
| `cpm_per_usvh` | counts per minute that equal 1 µSv/h; µSv/h = cpm / this value |
| `radionuclide_assumption` | what the source assumes; `not stated in source` for every row today |
| `applies_from` | first date the constant applies, when the source gives one (ISO date); empty otherwise |
| `source_repo` | upstream repository, `safecast/<name>` |
| `source_path_line` | file and line (or range) in that repository |
| `source_url` | permalink to those lines at the commit we read (safecastapi 6cf3612, safecast-new-map 2f3f8a3, Tilemap d2d81cc) |
| `notes` | what the constant is used for, how it was applied, and which rows it disagrees with |
| `confirmed_by` | who at Safecast confirmed the row; empty = unconfirmed |

Not copied here: the uploader account id behind the `11000` override (it is a people-shaped
identifier; the row cites the source line instead).

Not applied to the database yet: see
[supabase/migrations/20261023000000_devices.sql](../../supabase/migrations/20261023000000_devices.sql).
