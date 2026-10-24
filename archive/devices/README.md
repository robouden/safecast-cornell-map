# archive/devices

`fetch_devices.py` downloads the Safecast device registry (`GET https://api.safecast.org/devices.json?page=N`, fields
`id`, `manufacturer`, `model`, `sensor`) into [data/devices/devices.json](../../data/devices/README.md).

```
python -I archive/devices/fetch_devices.py
```

- Standard library only; run from anywhere (the output path is relative to the script).
- Reads pages from 1 and stops at the first empty page; sleeps 0.5 s between pages; retries a failed page 3 times.
- Refuses to write a partial file: if it hits the 500-page safety cap without an empty page, or a page fails after retries, it exits non-zero and leaves the previous file alone.
- Sorted by `id`, de-duplicated by `id`. Re-running overwrites the file with a fresh `fetched_at`.

Data: Safecast (CC0 1.0), https://safecast.org
