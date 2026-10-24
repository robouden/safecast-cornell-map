"""Cornell Safecast Aggregator API: thin routes over the bundled export files (the logic is in store.py).

PROPOSAL / prototype, not part of the ratified Safecast system. Read-only: GET only, no credentials,
no database, no bucket. Run it locally with:

    aggregator\\.venv\\Scripts\\python -m uvicorn app:app --app-dir aggregator\\api --host 127.0.0.1 --port 8010

then open http://127.0.0.1:8010/docs

Data from Safecast (CC0 1.0), https://safecast.org
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

import models
import store

TITLE = "Cornell Safecast Aggregator API"
DESCRIPTION = """
Recent radiation readings from a few Safecast devices near Aizuwakamatsu, Fukushima, summarized per device.
**Data from [Safecast](https://safecast.org) (CC0 1.0).**

**Rules every response follows**

* **Every value carries its unit and its time window.** The unit is always `cpm` (counts per minute), a raw
  detector count, **not a dose and not a health measure**.
* **Devices are never compared with each other.** A percentile only ever compares a device's newest reading with
  that same device's own earlier readings. Nothing here ranks, totals or averages across devices, and two devices at
  one site are different detectors whose counts are not comparable.
* **"Not enough data here"**: when `is_reliable` is `false` the number fields are `null`. Show those words, never a
  zero or a guess.
* Place names are hand-written, **approximate** readings of each device's coordinates, and always say "(approx.)".
* Times are UTC.

**Version 1 serves a saved snapshot** bundled inside this folder. It is not a live feed; `/health` says when the
snapshot was made. No credentials are needed and none are used.
"""


def create_app(data_dir: str | Path | None = None, cors_origins: list[str] | None = None) -> FastAPI:
    data_dir = Path(data_dir or os.environ.get("API_DATA_DIR") or Path(__file__).resolve().parent / "data")
    if cors_origins is None:
        cors_origins = [o.strip() for o in os.environ.get("API_CORS_ORIGINS", "*").split(",") if o.strip()] or ["*"]
    st = store.Store(data_dir)

    app = FastAPI(title=TITLE, version=store.__version__, description=DESCRIPTION, docs_url=None, redoc_url=None)
    # Public, read-only data with no cookies or logins, so any page (including the HTML prototype opened from a file) may read it.
    app.add_middleware(CORSMiddleware, allow_origins=cors_origins, allow_methods=["GET"], allow_headers=["*"], allow_credentials=False)
    app.state.store = st

    def bundle() -> store.Bundle:
        if st.bundle is None:
            raise HTTPException(status_code=503, detail=f"Data not available: {st.error}")
        return st.bundle

    # Behind Posit Connect the app lives under a path prefix (/content/<id>/), which the app never sees. So "/" redirects
    # to the RELATIVE address "docs" (not "/docs"), and the docs page loads "openapi.json" relatively too; both then stay
    # under whatever prefix the browser used.
    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("docs")

    @app.get("/docs", include_in_schema=False)
    def docs() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url="openapi.json", title=f"{TITLE} - docs")

    @app.get("/health", response_model=models.Health, tags=["status"], summary="Status and the time of the data snapshot")
    def health():
        if st.bundle is None:
            return JSONResponse(status_code=503, content={"status": "error", "version": store.__version__, "detail": st.error})
        return st.bundle.health()

    @app.get("/sites", response_model=models.SitesResponse, tags=["data"],
             summary="Sites, with approximate place names")
    def sites():
        return bundle().sites()

    @app.get("/latest", response_model=models.LatestResponse, tags=["data"],
             summary="Newest reading per device, with its percentile against that device's own last 7 and 30 days")
    def latest():
        return bundle().latest_view()

    def _series(device_id: int, kind: str):
        b = bundle()
        doc = b.series(device_id, kind)
        if doc is None:
            raise HTTPException(status_code=404, detail=f"Unknown device_id {device_id}. Known device ids: {b.device_ids}")
        return doc

    @app.get("/devices/{device_id}/hourly", response_model=models.HourlySeries, tags=["data"],
             summary="Hourly typical (median) values for one device, last 7 days")
    def hourly(device_id: int = PathParam(ge=1, description="A Safecast device id, for example 100361")):
        return _series(device_id, "hourly")

    @app.get("/devices/{device_id}/daily", response_model=models.DailySeries, tags=["data"],
             summary="Daily typical (median), lowest and highest values for one device, last 30 days")
    def daily(device_id: int = PathParam(ge=1, description="A Safecast device id, for example 100361")):
        return _series(device_id, "daily")

    return app


app = create_app()
