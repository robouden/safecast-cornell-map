# fetch_slice.R — T-008 step 1: fetch the dev slice from Safecast's public REST
# API and save the EXACT response bytes plus the exact queries used.
#
# LIMITED DEVELOPMENT SLICE: 10 km around 37.42, 141.03 (the prototype's
# "Fukushima" start place), captured 2024-01-15 00:00Z to 2024-01-16 00:00Z.
# Data: Safecast, CC0 — https://safecast.org
#
# Usage (repo root):  Rscript ingest/slice/fetch_slice.R
# Writes:             data/slices/fukushima-10km-2024-01-15/raw/page-001.json ...
#                     data/slices/fukushima-10km-2024-01-15/raw/query.json
#
# Each page is written with `user_id` removed (SPEC §7.6, see redact.R); every
# other byte is as Safecast sent it. The original bytes are hashed in memory
# (`upstream_sha256`) and never written to disk.
#
# Raw is immutable: if raw/ already exists this script stops. To refetch on
# purpose, delete that folder first and say so in the commit — a refetch can
# legitimately return different rows if upstream changed.

suppressPackageStartupMessages({
  library(curl)
  library(jsonlite)
  library(digest)
})
source(file.path("ingest", "slice", "redact.R"))

slice <- list(
  name        = "fukushima-10km-2024-01-15",
  base_url    = "https://api.safecast.org/measurements.json",
  latitude    = 37.42,
  longitude   = 141.03,
  distance_m  = 10000,
  captured_after  = "2024-01-15T00:00:00Z",
  captured_before = "2024-01-16T00:00:00Z",
  per_page    = 1000,
  max_pages   = 20     # 20,000 rows: far above one day here; hitting it is an error
)

out_dir <- file.path("data", "slices", slice$name, "raw")
if (dir.exists(out_dir)) {
  stop("❌ ", out_dir, " already exists. Raw responses are immutable; delete the ",
       "folder deliberately if you mean to refetch.", call. = FALSE)
}
dir.create(out_dir, recursive = TRUE)

page_url <- function(page) {
  paste0(
    slice$base_url,
    "?latitude=", slice$latitude,
    "&longitude=", slice$longitude,
    "&distance=", slice$distance_m,
    "&captured_after=", slice$captured_after,
    "&captured_before=", slice$captured_before,
    "&per_page=", slice$per_page,
    "&page=", page
  )
}

# Safecast's API intermittently answers 500; retry 5xx with backoff, never 4xx.
fetch_page <- function(url, attempts = 5) {
  for (i in seq_len(attempts)) {
    h <- new_handle(timeout = 120, useragent = "safecast-cornell-T-008 (dev slice)")
    r <- tryCatch(curl_fetch_memory(url, handle = h), error = function(e) e)
    if (!inherits(r, "error") && r$status_code == 200) {
      return(list(response = r, attempts = i))
    }
    why <- if (inherits(r, "error")) conditionMessage(r) else paste("HTTP", r$status_code)
    if (!inherits(r, "error") && r$status_code < 500) {
      stop("❌ ", why, " for ", url, call. = FALSE)
    }
    message("⚠️  ", why, " — retry ", i, "/", attempts - 1)
    Sys.sleep(2^i)
  }
  stop("❌ gave up after ", attempts, " attempts: ", url, call. = FALSE)
}

fetched_at <- format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC")
pages <- list()
for (p in seq_len(slice$max_pages)) {
  url <- page_url(p)
  got <- fetch_page(url)
  file <- file.path(out_dir, sprintf("page-%03d.json", p))
  original <- rawToChar(got$response$content)
  redacted <- redact_response(original)
  assert_redaction_exact(original, redacted)
  writeBin(charToRaw(redacted), file)                # upstream bytes minus user_id
  n <- length(fromJSON(redacted, simplifyVector = FALSE))
  pages[[p]] <- list(
    page = p, url = url, http_status = got$response$status_code,
    attempts = got$attempts,
    upstream_bytes = length(got$response$content),
    upstream_sha256 = digest(got$response$content, algo = "sha256", serialize = FALSE),
    redacted_fields = I(redacted_fields),
    bytes = file.size(file),
    sha256 = digest(file, algo = "sha256", file = TRUE),
    records = n, file = file
  )
  message("📄 page ", p, ": ", n, " records")
  if (n < slice$per_page) break
  if (p == slice$max_pages) stop("❌ hit max_pages; the window is bigger than expected", call. = FALSE)
}

query <- list(
  slice = slice$name,
  label = "LIMITED DEVELOPMENT SLICE — not coverage of the Safecast archive",
  attribution = "Data: Safecast, CC0 1.0 — https://safecast.org",
  area = list(center_lat = slice$latitude, center_lon = slice$longitude,
              radius_m = slice$distance_m,
              why = "the 9 October prototype's START_PLACE 'Fukushima' and its LIVE_URL query"),
  captured_after = slice$captured_after,
  captured_before = slice$captured_before,
  fetched_at = fetched_at,
  total_records = sum(vapply(pages, `[[`, integer(1), "records")),
  pages = pages
)
# Written through a binary connection so it is LF on every OS (git keeps it as-is).
con <- file(file.path(out_dir, "query.json"), open = "wb")
writeLines(toJSON(query, auto_unbox = TRUE, pretty = TRUE), con)
close(con)
message("✅ ", query$total_records, " records in ", length(pages), " page(s) -> ", out_dir)
