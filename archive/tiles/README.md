# archive/tiles: H3 tile builder (T-036, plan unit S-03)

`build_h3_tiles.py` turns the local Parquet archive into the `tiles/h3/v1` JSON objects of
[archive-spec.md section 5](../../docs/historical/archive-spec.md). Local files only; the uploader
is `archive/local/upload.py`.

```
archive/.venv/Scripts/python archive/tiles/build_h3_tiles.py --bbox 24,122,46,146 --windows all   # Japan
archive/.venv/Scripts/python archive/tiles/build_h3_tiles.py                                       # world, D7 windows
```

| Flag | Default |
|---|---|
| `--archive` | `%LOCALAPPDATA%\safecast-data\archive` (reads `archive\v1\year=*\*.parquet`) |
| `--out` | `%LOCALAPPDATA%\safecast-data\tiles` |
| `--run-id` | UTC now, `^[0-9]{8}T[0-9]{6}Z$` |
| `--manifest-run-id` | `run_id` in `<archive>\build-log.json` |
| `--bbox` | none; `minlat,minlon,maxlat,maxlon` |
| `--windows` | `all`, `y2011`..`y<now>`, `recent5y` |
| `--res` | `2,4,6,8` (res 8 only for `all` and `recent5y`, decision D7a; `--allow-res8-all-windows` overrides) |

## Layout

`--out` stands for the bucket prefix `tiles/`, so objects land at
`<out>\h3\v1\b<run_id>\r{res}\{window}\{parent}.json` (res 2: `all-cells.json`) and
`<out>\h3\v1\index.json`, written last. Paths inside `index.json` keep the full
`tiles/h3/v1/b<run_id>/...` form the schema requires. A per-run summary goes to
`<out>\logs\build-<run_id>.json` (outside the tile tree, so it is never uploaded by accident).
An existing index's `current_build` becomes the new `previous_build`.

## Statistics

Each (cell, unit) record is computed from the raw rows of that cell, never from children:
`n`, `n_devices` (distinct non-NULL `device_id`), `n_device_null`, `mean`, `p50`, `p95`
(`quantile_cont`), `min`, `max`, `last_captured_at`. Numbers are rounded to 6 decimals; whole
numbers are written without a decimal point. Rows flagged `negative_value`, or with a negative
normalised value, are excluded. `recent5y` = `captured_at` in `[build start - 1,826 days, build start]`.

Memory: work is chunked by res-0 cell with an `h3_r10` range predicate (Parquet row-group pruning).
If a chunk hits the DuckDB memory limit it is split into child cells down to the output
resolution; only a single output cell that still does not fit falls back to `approx_quantile`,
logged and recorded in the summary under `p50_method`.

## Unit normalisation (D8a)

| Archived spelling | Tile unit | Value |
|---|---|---|
| `lower(trim(unit)) = 'cpm'` | `cpm` | as is |
| `usv` (exact), `microsievert`, `uSv/h`, `usv/hr`, `uSv/hr` (case-insensitive) | `usv` | as is |
| `nSv/h` (case-insensitive) | `usv` | value / 1000 |
| bare `uSv`, every other unit | excluded | |

The archive keeps the original spelling. `tile.schema.json` forbids extra record fields, so the
"normalised" label is carried in the object's `note` (an extra sentence on every object that
holds `usv` records), not as a per-record field.

## Tests

`pytest archive/tiles` builds a small synthetic Parquet (FAKE DATA) and checks record fields,
hex ids, the normalisation map, windows, bbox, the over-budget flag, index hashes and write-once.
The archive venv has no pytest or jsonschema; run it with the venv python after adding the
system site-packages to `sys.path`.

Data attribution: tiles are derived statistics of Safecast (CC0) readings, https://safecast.org.
