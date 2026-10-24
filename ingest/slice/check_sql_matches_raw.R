# check_sql_matches_raw.R — T-008 offline check: every generated INSERT row
# carries exactly the id, captured_at, coordinates, value, unit and device_id
# that Safecast published in the committed raw response. No network.
#
# Usage (repo root):  Rscript ingest/slice/check_sql_matches_raw.R

suppressPackageStartupMessages(library(jsonlite))

slice_dir <- file.path("data", "slices", "fukushima-10km-2024-01-15")
query <- fromJSON(file.path(slice_dir, "raw", "query.json"), simplifyVector = FALSE)
raw <- do.call(rbind, lapply(query$pages, function(p) {
  fromJSON(p$file)[, c("id", "captured_at", "latitude", "longitude", "value", "unit", "device_id")]
}))

sql_files <- list.files(file.path(slice_dir, "load"), "^insert-[0-9]+[.]sql$", full.names = TRUE)
lines <- unlist(lapply(sql_files, readLines, encoding = "UTF-8"))
rows  <- lines[grepl("^  [(][0-9]", lines)]   # value tuples only, not the column list

# Split each VALUES tuple on top-level commas; quoted text here has no commas
# except inside the fetch URL, which is after the fields we check.
fields <- lapply(rows, function(r) trimws(strsplit(sub("^  [(]", "", r), ", ", fixed = TRUE)[[1]]))
unq <- function(x) gsub("^'|'(::timestamptz)?$", "", x)
sql <- data.frame(
  id          = as.numeric(vapply(fields, `[`, "", 1)),
  captured_at = unq(vapply(fields, `[`, "", 2)),
  latitude    = as.numeric(vapply(fields, `[`, "", 3)),
  longitude   = as.numeric(vapply(fields, `[`, "", 4)),
  value       = as.numeric(vapply(fields, `[`, "", 5)),
  unit        = unq(vapply(fields, `[`, "", 6)),
  device_id   = suppressWarnings(as.numeric(vapply(fields, `[`, "", 7)))
)

m <- merge(raw, sql, by = "id", suffixes = c(".raw", ".sql"))
raw_text <- paste(unlist(lapply(query$pages, function(p) readLines(p$file, warn = FALSE))), collapse = "")
same <- function(a, b) all((is.na(a) & is.na(b)) | (!is.na(a) & !is.na(b) & a == b))
checks <- c(
  "row counts equal"        = nrow(raw) == nrow(sql) && nrow(m) == nrow(raw),
  "ids unique"              = !anyDuplicated(sql$id),
  "captured_at identical"   = same(m$captured_at.raw, m$captured_at.sql),
  "latitude identical"      = same(m$latitude.raw, m$latitude.sql),
  "longitude identical"     = same(m$longitude.raw, m$longitude.sql),
  "value identical"         = same(m$value.raw, m$value.sql),
  "unit identical"          = same(m$unit.raw, m$unit.sql),
  "device_id identical"     = same(m$device_id.raw, m$device_id.sql),
  "no user_id in raw file (SPEC 7.6)"    = !grepl('"user_id"', raw_text, fixed = TRUE),
  "no user_id in SQL (SPEC 7.6)"         = !any(grepl("user_id", lines, fixed = TRUE)),
  "raw file sha256 matches query.json"   = all(vapply(query$pages, function(p)
    identical(digest::digest(p$file, algo = "sha256", file = TRUE), p$sha256), logical(1)))
)
cat(sprintf("raw rows %d | sql rows %d | matched by id %d\n", nrow(raw), nrow(sql), nrow(m)))
for (k in names(checks)) cat(if (checks[[k]]) "  ok   " else "  FAIL ", k, "\n", sep = "")
if (!all(checks)) quit(status = 1L)
cat("ALL PASS\n")
