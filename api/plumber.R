# safecast-api — Plumber API.
#
# Thin routing shell only. The logic lives in R/*.R as plain functions so
# testme.R can exercise it without starting a server. Add a route here, add the
# function in R/, and REGENERATE THE MANIFEST (Rscript api/manifestme.R): a
# manifest missing an R/ helper deploys green and then 500s on every endpoint
# that sources it. CI checks the manifest against R/ on disk for exactly this.

library(plumber)
library(jsonlite)

# Works whether the process starts in api/ (Connect) or the repo root (local).
api_dir <- if (dir.exists("R")) "." else "api"
source(file.path(api_dir, "R", "health.R"))
source(file.path(api_dir, "R", "measurements.R"))
source(file.path(api_dir, "R", "measurements_storage.R"))

#* @apiTitle safecast-api
#* @apiDescription Minimal Plumber API behind the Safecast SPA.

#* Liveness + environment fingerprint.
#* @get /health
#* @serializer unboxedJSON
function() {
  health_payload()
}

#* App and R version.
#* @get /version
#* @serializer unboxedJSON
function() {
  version_payload()
}

#* Safecast measurements in a bounding box and UTC date range (end exclusive).
#* T-008 LIMITED DEVELOPMENT SLICE — see api/README.md. MEASUREMENTS_SOURCE
#* picks the source: supabase_db (default) or supabase_storage (SPEC 6.1
#* proposal). Answers 503, never a fallback, when the source cannot answer.
#* @param min_lat:dbl south edge, decimal degrees
#* @param min_lon:dbl west edge, decimal degrees
#* @param max_lat:dbl north edge, decimal degrees
#* @param max_lon:dbl east edge, decimal degrees
#* @param start:str YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ (UTC, inclusive)
#* @param end:str   YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ (UTC, exclusive)
#* @param unit:str  cpm (default) or usv, as published; never converted. Other units -> 400
#* @param limit:int optional, 1-5000, default 500
#* @get /measurements
#* @serializer unboxedJSON list(digits = NA, null = "null", na = "null")
function(res, min_lat = "", min_lon = "", max_lat = "", max_lon = "",
         start = "", end = "", unit = "", limit = "") {
  parsed <- parse_measurements_query(min_lat, min_lon, max_lat, max_lon,
                                     start, end, unit, limit)
  if (!parsed$ok) {
    res$status <- 400
    return(list(code = parsed$code, error = parsed$error))
  }
  out <- measurements_dispatch(parsed$query)
  res$status <- out$status
  out$body
}
