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
