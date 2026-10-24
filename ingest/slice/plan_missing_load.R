# plan_missing_load.R — T-008: build the next load batch for the rows that are
# NOT yet in public.measurements_slice, as plain INSERT ... VALUES.
#
# Why this exists: the broker's safecast_execute refuses the committed
# load/insert-*.sql files because they end in ON CONFLICT (id) DO NOTHING
# (2026-10-20: the same INSERT without that clause reached Postgres; with it,
# "write tool: DDL is not permitted"). So idempotency moves from the database
# to this script: read what is already loaded, check it, emit only what is
# missing. A second run against a complete table emits nothing.
#
# Rows are copied BYTE FOR BYTE from the committed load/insert-*.sql files
# (which check_sql_matches_raw.R ties to the raw Safecast page); only the
# ON CONFLICT clause is absent and batches are smaller.
#
# Usage (repo root):
#   Rscript ingest/slice/plan_missing_load.R <state.json> [batch_size] [out_dir]
#
# <state.json> is the reader-token answer to the query printed by
# `Rscript ingest/slice/plan_missing_load.R --state-sql`:
#   {"ids": "id1,id2,...", "n": <count>, "fp": "<md5>"}
#
# Each written batch also gets <batch>.state-after.json: the expected state
# after it, to be used as the next <state.json> only once a reader query
# returns the same n and fp.
#
# Exit status: 0 = batch written or nothing missing; 1 = stop (the table holds
# a row that is not in this slice, or a loaded row differs from the slice).
#
# SLICE-SPECIFIC: the slice directory, table, columns, row text and fingerprint
# SQL are hardcoded for data/slices/fukushima-10km-2024-01-15 and
# public.measurements_slice. Do not run it for another dataset; copy and adapt.
# Generic method: docs/broker-postgres-load.md
#
# Data: Safecast, CC0 1.0 — https://safecast.org

suppressPackageStartupMessages(library(jsonlite))

slice_dir <- file.path("data", "slices", "fukushima-10km-2024-01-15")
query <- fromJSON(file.path(slice_dir, "raw", "query.json"), simplifyVector = FALSE)

# Canonical row text for fingerprints; the SQL below computes the same string
# in Postgres. Floats: shortest round-trip text (R's as.character on these
# values, checked against Postgres float8out on 2026-10-20).
row_text <- function(r, pg) {
  opt <- function(x) if (is.null(x)) "" else as.character(x)
  ms  <- function(t) format(round(as.numeric(as.POSIXct(t, format = "%Y-%m-%dT%H:%M:%OSZ", tz = "UTC")) * 1000), scientific = FALSE)
  paste(c(format(r$id, scientific = FALSE), ms(r$captured_at), as.character(r$latitude), as.character(r$longitude),
          as.character(r$value), r$unit, opt(r$device_id), opt(r$height), opt(r$location_name),
          opt(r$measurement_import_id), "api", pg$url, pg$file, ms(query$fetched_at)), collapse = "|")
}
state_sql <- paste(
  "select coalesce(string_agg(id::text, ',' order by id), '') as ids, count(*) as n,",
  "md5(coalesce(string_agg(concat_ws('|', id, (extract(epoch from captured_at) * 1000)::bigint,",
  "latitude, longitude, value, unit, coalesce(device_id::text, ''), coalesce(height::text, ''),",
  "coalesce(location_name, ''), coalesce(measurement_import_id::text, ''), source, fetch_query,",
  "raw_file, (extract(epoch from fetched_at) * 1000)::bigint), E'\\n' order by id), '')) as fp",
  "from public.measurements_slice")

args <- commandArgs(trailingOnly = TRUE)
if (length(args) >= 1 && args[1] == "--state-sql") { cat(state_sql, "\n"); quit(status = 0) }
if (length(args) < 1) stop("usage: Rscript ingest/slice/plan_missing_load.R <state.json> [batch_size] [out_dir]", call. = FALSE)
batch_size <- if (length(args) >= 2) as.integer(args[2]) else 50L
out_dir <- if (length(args) >= 3) args[3] else tempdir()
if (is.na(batch_size) || batch_size < 1 || batch_size > 200) stop("batch_size must be 1-200", call. = FALSE)

# Official records and their canonical text, keyed by id.
recs <- unlist(lapply(query$pages, function(pg) {
  lapply(fromJSON(pg$file, simplifyVector = FALSE), function(r) list(id = r$id, text = row_text(r, pg)))
}), recursive = FALSE)
slice_text <- setNames(vapply(recs, `[[`, "", "text"), vapply(recs, function(r) format(r$id, scientific = FALSE), ""))
fp_of <- function(ids) digest_md5(paste(slice_text[as.character(sort(as.numeric(ids)))], collapse = "\n"))
digest_md5 <- function(s) {
  f <- tempfile(); con <- file(f, "wb"); writeBin(charToRaw(s), con); close(con)
  unname(tools::md5sum(f))
}

# Committed row literals, keyed by id, copied verbatim.
sql_files <- sort(list.files(file.path(slice_dir, "load"), pattern = "^insert-[0-9]+[.]sql$", full.names = TRUE))
lines <- unlist(lapply(sql_files, readLines, encoding = "UTF-8"))
rows <- grep("^  \\([0-9]", lines, value = TRUE)   # data rows; the column list also starts with "  ("
rows <- sub(",$", "", rows)
row_id <- sub("^  \\(([0-9]+),.*$", "\\1", rows)
if (!setequal(row_id, names(slice_text)) || anyDuplicated(row_id)) stop("committed SQL rows do not match the raw slice", call. = FALSE)
names(rows) <- row_id

# What is already loaded.
state <- fromJSON(args[1], simplifyVector = TRUE)
loaded <- if (nzchar(state$ids)) strsplit(state$ids, ",", fixed = TRUE)[[1]] else character()
if (length(loaded) != state$n) { message("❌ state.json: ", length(loaded), " ids but n = ", state$n); quit(status = 1) }
foreign <- setdiff(loaded, names(slice_text))
if (length(foreign)) { message("❌ the table holds ", length(foreign), " id(s) not in this slice: ", paste(head(foreign, 5), collapse = ", ")); quit(status = 1) }
want_fp <- if (length(loaded)) fp_of(loaded) else digest_md5("")
if (!identical(want_fp, state$fp)) {
  message("❌ the ", length(loaded), " loaded rows differ from the slice (fingerprint ", state$fp, ", expected ", want_fp, ")")
  quit(status = 1)
}
message("✅ ", length(loaded), " loaded row(s) match the slice field for field (fingerprint ", want_fp, ")")

missing <- setdiff(names(slice_text), loaded)
missing <- missing[order(as.numeric(missing))]
if (!length(missing)) { message("✅ nothing missing: all ", length(slice_text), " rows are loaded; no SQL written"); quit(status = 0) }

batch <- head(missing, batch_size)
sql <- c(
  "insert into public.measurements_slice",
  "  (id, captured_at, latitude, longitude, value, unit, device_id, height,",
  "   location_name, measurement_import_id, source, fetch_query, raw_file, fetched_at)",
  "values",
  paste0(rows[batch], collapse = ",\n"),
  ";")
sql <- paste0(paste(sql[-length(sql)], collapse = "\n"), ";\n")
dir.create(out_dir, showWarnings = FALSE, recursive = TRUE)
out <- file.path(out_dir, sprintf("missing-%s-%s.sql", batch[1], batch[length(batch)]))
con <- file(out, "wb"); writeBin(charToRaw(sql), con); close(con)

after <- c(loaded, batch)
# The state the table must be in once this batch is written. Use it as the
# next <state.json> ONLY after a reader query returns exactly this n and fp
# (the fingerprint covers every id and field, so equal n and fp means the
# table holds exactly these rows).
after_sorted <- after[order(as.numeric(after))]
after_file <- sub("[.]sql$", ".state-after.json", out)
writeLines(toJSON(list(ids = paste(after_sorted, collapse = ","), n = length(after_sorted),
                       fp = fp_of(after_sorted)), auto_unbox = TRUE), after_file)
message("📄 ", length(batch), " of ", length(missing), " missing row(s) -> ", out)
cat(toJSON(list(file = out, rows = length(batch), first_id = batch[1], last_id = batch[length(batch)],
                batch_fp = fp_of(batch), expect_n_after = length(after), expect_fp_after = fp_of(after),
                full_slice_fp = fp_of(names(slice_text))), auto_unbox = TRUE, pretty = TRUE), "\n")
