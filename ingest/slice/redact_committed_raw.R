# redact_committed_raw.R — ONE-TIME fix (2026-10-09) for SPEC §7.6.
#
# The first fetch wrote Safecast's response byte-for-byte, user_id included.
# This rewrites that page in place with user_id removed (same redact.R the
# fetch now uses) and records both hashes in query.json. It refuses to run
# unless the page is still the original upstream bytes, so it is safe to
# re-run: the second time it stops without changing anything.
#
# Usage (repo root):  Rscript ingest/slice/redact_committed_raw.R

suppressPackageStartupMessages({
  library(jsonlite)
  library(digest)
})
source(file.path("ingest", "slice", "redact.R"))

query_path <- file.path("data", "slices", "fukushima-10km-2024-01-15", "raw", "query.json")
query <- fromJSON(query_path, simplifyVector = FALSE)

for (i in seq_along(query$pages)) {
  pg <- query$pages[[i]]
  if (!is.null(pg$upstream_sha256)) {
    message("ℹ️  page ", pg$page, " already redacted; nothing to do")
    next
  }
  if (!identical(digest(pg$file, algo = "sha256", file = TRUE), pg$sha256)) {
    stop("❌ ", pg$file, " is not the recorded upstream bytes; refusing to redact", call. = FALSE)
  }
  original <- rawToChar(readBin(pg$file, "raw", file.size(pg$file)))
  redacted <- redact_response(original)
  assert_redaction_exact(original, redacted)
  writeBin(charToRaw(redacted), pg$file)

  query$pages[[i]] <- list(
    page = pg$page, url = pg$url, http_status = pg$http_status, attempts = pg$attempts,
    upstream_bytes = pg$bytes, upstream_sha256 = pg$sha256,
    redacted_fields = I(redacted_fields),
    redaction = "one-time, 2026-10-09, ingest/slice/redact_committed_raw.R (SPEC 7.6)",
    bytes = file.size(pg$file), sha256 = digest(pg$file, algo = "sha256", file = TRUE),
    records = pg$records, file = pg$file
  )
  message("✅ page ", pg$page, ": ", pg$bytes, " -> ", file.size(pg$file), " bytes, ",
          length(fromJSON(redacted, simplifyVector = FALSE)), " records")
}

con <- file(query_path, open = "wb")
writeLines(toJSON(query, auto_unbox = TRUE, pretty = TRUE), con)
close(con)
