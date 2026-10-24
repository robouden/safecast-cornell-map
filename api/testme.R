# testme.R — source R/ and assert the health payload. No server, no port.
#
# posit-dlc GATE 1: this must run clean before any deploy, local or CI.
# Usage: Rscript api/testme.R

api_dir <- if (dir.exists("api")) "api" else "."
source(file.path(api_dir, "R", "health.R"))
source(file.path(api_dir, "R", "measurements.R"))
source(file.path(api_dir, "R", "measurements_storage.R"))

failures <- 0L
`%||%` <- function(a, b) if (is.null(a)) b else a
check <- function(label, ok) {
  if (isTRUE(ok)) {
    cat("  ok   ", label, "\n", sep = "")
  } else {
    cat("  FAIL ", label, "\n", sep = "")
    failures <<- failures + 1L
  }
}

cat("safecast-api tests\n")

p <- health_payload(now = as.POSIXct("2026-01-02 03:04:05", tz = "UTC"))
check("health_payload has exactly the documented keys",
      identical(sort(names(p)), sort(c("status", "time", "r_version", "deps"))))
check("health_payload status is 'ok'", identical(p$status, "ok"))
check("health_payload time is ISO-8601 UTC", identical(p$time, "2026-01-02T03:04:05Z"))
check("health_payload r_version looks like X.Y.Z",
      grepl("^[0-9]+[.][0-9]+", p$r_version))
check("health_payload deps is a character vector", is.character(p$deps))
check("health_deps reports on plumber and jsonlite",
      identical(sort(names(health_deps())), c("jsonlite", "plumber")))

v <- version_payload()
check("version_payload names the app", identical(v$app, "safecast-api"))
check("version_payload carries a version", nzchar(v$version))

# --- GET /measurements (T-008) — offline: a stub stands in for Supabase -----
ok_q <- function(...) {
  args <- modifyList(list(min_lat = "37.3", min_lon = "140.9", max_lat = "37.6",
                          max_lon = "141.2", start = "2024-01-15", end = "2024-01-16"),
                     list(...))
  do.call(parse_measurements_query, args)
}
check("valid query parses", isTRUE(ok_q()$ok))
check("date-only start is 00:00Z", identical(format_utc(ok_q()$query$start), "2024-01-15T00:00:00Z"))
check("default limit is 500", identical(ok_q()$query$limit, 500L))
check("missing bbox is a 400", !ok_q(min_lat = NULL)$ok)
check("non-numeric bbox is a 400", !ok_q(min_lat = "abc")$ok)
check("inverted bbox is a 400", !ok_q(min_lat = "38", max_lat = "37")$ok)
check("out-of-range latitude is a 400", !ok_q(max_lat = "91")$ok)
check("bbox over 5 degrees is a 400", !ok_q(max_lon = "146.0")$ok)
check("end before start is a 400", !ok_q(start = "2024-01-16", end = "2024-01-15")$ok)
check("range over 366 days is a 400", !ok_q(start = "2022-01-01", end = "2024-01-16")$ok)
check("garbage date is a 400", !ok_q(start = "yesterday")$ok)
check("limit 0 is a 400", !ok_q(limit = "0")$ok)
check("limit 5001 is a 400", !ok_q(limit = "5001")$ok)
check("unit defaults to cpm", identical(ok_q()$query$unit, "cpm"))
check("unit=usv is accepted, as published", identical(ok_q(unit = "usv")$query$unit, "usv"))
check("unit=status is refused (not radiation)", identical(ok_q(unit = "status")$code, "unsupported_unit"))
check("unit=celcius is refused", identical(ok_q(unit = "celcius")$code, "unsupported_unit"))
check("unit with SQL-ish characters is refused", identical(ok_q(unit = "cpm'; drop")$code, "unsupported_unit"))
check("bad bbox carries code invalid_query", identical(ok_q(min_lat = "abc")$code, "invalid_query"))
check("ISO datetime accepted", isTRUE(ok_q(start = "2024-01-15T06:00:00Z")$ok))

# Exact-match date parsing: a matching PREFIX is not enough.
check("ISO datetime keeps its time", identical(format_utc(ok_q(start = "2024-01-15T06:00:00Z")$query$start),
                                               "2024-01-15T06:00:00Z"))
for (bad in c("2024-01-15T06:00:00+09:00",   # timezone offset — would have become 00:00Z
              "2024-01-15T06:00:00-05:00",
              "2024-01-15T06:00:00+0900",
              "2024-01-15T06:00:00",          # no Z: zone unknown
              "2024-01-15junk",               # trailing junk after a date
              "2024-01-15T06:00:00Zjunk",     # trailing junk after a datetime
              "2024-01-15 ",                  # trailing space
              " 2024-01-15",                  # leading space
              "2024-01-15T06:00:00.5Z",       # fractional seconds
              "2024-01-15T06:00Z",            # no seconds
              "2024-1-15",                    # unpadded
              "2024-02-30",                   # impossible date
              "2024-01-15T25:00:00Z",         # impossible hour
              "20240115")) {
  # Assert the FORMAT error, not just any 400: a prefix-parsed end date can
  # also fail "start before end", which would hide the bug.
  check(sprintf("start %s is refused as a bad format", deparse(bad)),
        grepl("exactly YYYY-MM-DD", ok_q(start = bad)$error %||% ""))
  check(sprintf("end %s is refused as a bad format", deparse(bad)),
        grepl("exactly YYYY-MM-DD", ok_q(start = "2024-01-01", end = bad)$error %||% ""))
}
check("leap day 2024-02-29 accepted", isTRUE(ok_q(start = "2024-02-29", end = "2024-03-01")$ok))

# Digits-only limits: nothing is coerced.
check("limit 25 accepted", identical(ok_q(limit = "25")$query$limit, 25L))
check("limit 5000 accepted", identical(ok_q(limit = "5000")$query$limit, 5000L))
for (bad in c("1.5", "10.0", "1e3", "1E3", "+5", "-5", " 10", "10 ", "10abc", "0x10",
              "99999999999", "Inf", "NaN")) {
  check(sprintf("limit %s is refused as non-digits", deparse(bad)),
        grepl("whole number written in digits", ok_q(limit = bad)$error %||% ""))
}

check("timestamptz +00:00 parses to UTC",
      identical(format_utc(parse_pg_timestamptz("2024-01-15T00:00:29+00:00")), "2024-01-15T00:00:29Z"))
check("timestamptz +09:00 offset is applied, not dropped",
      identical(format_utc(parse_pg_timestamptz("2024-01-15T09:00:29+09:00")), "2024-01-15T00:00:29Z"))

stub_rows <- list(
  list(id = 1, captured_at = "2024-01-15T00:00:29+00:00", latitude = 37.496139,
       longitude = 140.986419, value = 149, unit = "cpm", device_id = 100201, height = 10),
  list(id = 2, captured_at = "2024-01-15T00:01:00+00:00", latitude = 37.4, longitude = 141.0,
       value = 0.13, unit = "usv", device_id = NULL, height = NULL),
  list(id = 3, captured_at = "2024-01-15T00:02:00+00:00", latitude = 37.41, longitude = 141.01,
       value = 1, unit = "status", device_id = 7, height = NULL)
)
seen_args <- NULL
stub_rpc <- function(fn, args) {
  seen_args <<- c(list(fn = fn), args)
  rows <- Filter(function(r) identical(r$unit, args$p_unit), stub_rows)
  rows[seq_len(min(length(rows), args$p_limit))]
}
stub_rows <- c(stub_rows, list(
  list(id = 4, captured_at = "2024-01-15T00:03:00+00:00", latitude = 37.42, longitude = 141.02,
       value = 30, unit = "cpm", device_id = 9, height = NULL)))

pl <- measurements_payload(ok_q(limit = "1")$query, rpc = stub_rpc)
check("payload calls measurements_slice_query", identical(seen_args$fn, "measurements_slice_query"))
check("payload asks Supabase for limit + 1 rows", identical(seen_args$p_limit, 2L))
check("payload always sends an explicit unit (cpm by default)", identical(seen_args$p_unit, "cpm"))
check("payload passes UTC bounds", identical(seen_args$p_start, "2024-01-15T00:00:00Z") &&
                                   identical(seen_args$p_end, "2024-01-16T00:00:00Z"))
check("payload says source = supabase", identical(pl$source, "supabase"))
check("payload truncates to limit and says so", pl$count == 1L && isTRUE(pl$truncated))
check("payload states its single unit", identical(pl$unit, "cpm"))
check("payload names Safecast and links it", grepl("https://safecast.org", pl$attribution, fixed = TRUE))
check("payload is labelled a limited development slice", grepl("LIMITED DEVELOPMENT SLICE", pl$label))
check("each measurement has exactly the documented fields (no user_id, SPEC 7.6)",
      identical(names(pl$measurements[[1]]),
                c("id", "captured_at", "latitude", "longitude", "value", "unit", "device_id", "height")))

pl_all <- measurements_payload(ok_q()$query, rpc = stub_rpc)
check("not truncated when under the limit", pl_all$count == 2L && !pl_all$truncated)
check("default response has no status rows",
      all(vapply(pl_all$measurements, `[[`, "", "unit") == "cpm"))
pl_usv <- measurements_payload(ok_q(unit = "usv")$query, rpc = stub_rpc)
check("usv rows come back unconverted",
      pl_usv$count == 1L && identical(pl_usv$measurements[[1]]$value, 0.13) &&
      identical(pl_usv$measurements[[1]]$unit, "usv"))
leaky_rpc <- function(fn, args) stub_rows   # ignores p_unit: a broken backend
leak <- tryCatch(measurements_payload(ok_q()$query, rpc = leaky_rpc),
                 supabase_error = function(e) "refused")
check("a mixed-unit answer from Supabase is refused, not served", identical(leak, "refused"))

js <- jsonlite::toJSON(pl_all, auto_unbox = TRUE, digits = NA, null = "null", na = "null")
back <- jsonlite::fromJSON(js, simplifyVector = FALSE)
check("JSON keeps full coordinate precision", identical(back$measurements[[1]]$latitude, 37.496139))
back_usv <- jsonlite::fromJSON(jsonlite::toJSON(pl_usv, auto_unbox = TRUE, digits = NA, null = "null", na = "null"),
                               simplifyVector = FALSE)
check("JSON null device_id stays null", is.null(back_usv$measurements[[1]]$device_id))

no_cfg <- tryCatch(supabase_rpc("measurements_slice_query", list(), config = NULL),
                   supabase_error = function(e) "supabase_error")
check("unconfigured Supabase raises supabase_error (route turns it into 503)",
      identical(no_cfg, "supabase_error"))

# ---- Source selection (SPEC 6.1 proposal) ----------------------------------
env_of <- function(...) { v <- c(...); function(n) if (n %in% names(v)) v[[n]] else "" }
check("unset MEASUREMENTS_SOURCE keeps the database source", identical(measurements_source(env_of()), "supabase_db"))
check("MEASUREMENTS_SOURCE=supabase_storage selects Storage",
      identical(measurements_source(env_of(MEASUREMENTS_SOURCE = "supabase_storage")), "supabase_storage"))
check("unknown MEASUREMENTS_SOURCE is not guessed",
      is.na(measurements_source(env_of(MEASUREMENTS_SOURCE = "safecast_api"))))
bad_src <- measurements_dispatch(ok_q()$query, source = NA_character_)
check("unknown source answers 503 source_misconfigured",
      bad_src$status == 503L && identical(bad_src$body$code, "source_misconfigured"))
db_down <- measurements_dispatch(ok_q()$query, source = "supabase_db",
                                 rpc = function(fn, args) supabase_rpc(fn, args, config = NULL),
                                 storage = function(q) stop("storage must not be called"))
check("database source failing is 503 supabase_unavailable, Storage never consulted",
      db_down$status == 503L && identical(db_down$body$code, "supabase_unavailable"))
st_down <- measurements_dispatch(ok_q()$query, source = "supabase_storage",
                                 rpc = function(fn, args) stop("database must not be called"),
                                 storage = function(q) storage_error("storage_unavailable", "down"))
check("Storage source failing is 503 storage_unavailable, database never consulted",
      st_down$status == 503L && identical(st_down$body$code, "storage_unavailable"))

# ---- Storage config ----------------------------------------------------------
cfg_env <- function(...) env_of(SUPABASE_URL = "https://example.invalid", SUPABASE_PUBLISHABLE_KEY = "k",
                                SUPABASE_STORAGE_BUCKET = "safecast", ...)
cfg_err <- function(env) tryCatch({ storage_config(env); "ok" }, storage_error = function(e) e$code)
check("Storage with no key is storage_unavailable (checked before any cache)",
      identical(cfg_err(env_of(SUPABASE_URL = "https://example.invalid", SUPABASE_STORAGE_BUCKET = "safecast",
                               SUPABASE_STORAGE_PREFIX = "p")), "storage_unavailable"))
check("Storage needs exactly one of OBJECTS / PREFIX (neither)", identical(cfg_err(cfg_env()), "source_misconfigured"))
check("Storage needs exactly one of OBJECTS / PREFIX (both)",
      identical(cfg_err(cfg_env(SUPABASE_STORAGE_OBJECTS = "a.csv", SUPABASE_STORAGE_PREFIX = "p")), "source_misconfigured"))
check("Storage refuses '..' in an object path",
      identical(cfg_err(cfg_env(SUPABASE_STORAGE_OBJECTS = "a/../b.csv")), "source_misconfigured"))
check("Storage refuses more configured objects than the limit",
      identical(cfg_err(cfg_env(SUPABASE_STORAGE_OBJECTS = "a.csv,b.csv,c.csv", SUPABASE_STORAGE_MAX_OBJECTS = "2")),
                "storage_scope_too_large"))
check("Storage max objects above the hard cap is refused",
      identical(cfg_err(cfg_env(SUPABASE_STORAGE_PREFIX = "p", SUPABASE_STORAGE_MAX_OBJECTS = "201")), "source_misconfigured"))
check("Storage prefix is normalised", identical(storage_config(cfg_env(SUPABASE_STORAGE_PREFIX = "/x/realtime/"))$prefix,
                                                "x/realtime"))

# ---- Storage parsing ----------------------------------------------------------
check("strict time: Safecast millisecond Z format",
      identical(storage_parse_time("2026-10-16T05:02:42.000Z"),
                as.numeric(as.POSIXct("2026-10-16 05:02:42", tz = "UTC"))))
check("strict time: +09:00 offset applied",
      identical(storage_parse_time("2026-10-16T14:02:42+09:00"),
                as.numeric(as.POSIXct("2026-10-16 05:02:42", tz = "UTC"))))
check("strict time: no zone, junk and impossible dates are NA",
      all(is.na(storage_parse_time(c("2026-10-16T05:02:42", "2026-10-16T05:02:42Zx", "2026-02-30T00:00:00Z", "")))))

# FAKE DATA — synthetic Storage objects for offline tests. Not Safecast readings.
csv_head <- "id,user_id,value,unit,location_name,device_id,original_id,measurement_import_id,captured_at,height,devicetype_id,sensor_id,station_id,channel_id,latitude,longitude,ingested_at,source"
csv_row <- function(id, value, unit, captured, lat, lon, device = "7", height = "10", user = "999")
  sprintf("%s,%s,%s,%s,,%s,%s,,%s,%s,,,,,%s,%s,2026-10-16T06:00:00Z,api.safecast.org/measurements.json",
          id, user, value, unit, device, id, captured, height, lat, lon)
fake_bucket <- list(                                                     # FAKE DATA
  "root/realtime/2026-10-15/20261015T235900Z.csv" = c(csv_head,
    csv_row(1, "30.0", "cpm", "2026-10-15T23:30:00.000Z", 37.40, 141.00),
    csv_row(2, "31.0", "cpm", "2026-10-16T00:10:00.000Z", 37.41, 141.01),   # captured AFTER its folder date
    csv_row(3, "0.11", "usv", "2026-10-16T00:20:00.000Z", 37.42, 141.02, height = "")),
  "root/realtime/2026-10-16/20261016T001500Z.csv" = c(csv_head,
    csv_row(2, "31.0", "cpm", "2026-10-16T00:10:00.000Z", 37.41, 141.01),   # identical duplicate of id 2
    csv_row(4, "40.0", "cpm", "2026-10-16T00:05:00.000Z", 37.43, 141.03),
    csv_row(5, "50.0", "cpm", "2026-10-16T00:12:00.000Z", 37.44, 141.04),
    csv_row(6, "1",    "status", "2026-10-16T00:13:00.000Z", 37.44, 141.04)),
  "root/realtime/2026-10-17/20261017T000100Z.csv" = c(csv_head,
    csv_row(5, "55.0", "cpm", "2026-10-16T00:12:00.000Z", 37.44, 141.04),   # CONFLICT: same id, other value
    csv_row(7, "70.0", "cpm", "2026-10-16T00:12:00.000Z", 37.45, 141.05),   # same time as id 5 -> id breaks tie
    csv_row(8, "abc",  "cpm", "2026-10-16T00:14:00.000Z", 37.45, 141.05),   # rejected: value
    csv_row(9, "60.0", "cpm", "2026-10-16T00:14:00+09:00", 37.45, 141.05)), # offset applied -> 15 Oct 15:14Z
  "root/realtime/2026-10-17/notes.txt" = "not a csv"
)
calls <- new.env(); calls$list <- 0L; calls$get <- character(0); calls$auth <- character(0)
fake_http <- function(method, url, config, body = NULL, timeout = 15, max_bytes = 0) {
  calls$auth <- c(calls$auth, config$key)
  if (method == "POST") {                                # list: one level, paginated
    calls$list <- calls$list + 1L
    pre <- body$prefix; names_all <- names(fake_bucket)
    under <- substring(names_all[startsWith(names_all, pre)], nchar(pre) + 1)
    first <- sort(unique(sub("/.*", "", under)))
    entries <- lapply(first, function(n) if (any(startsWith(under, paste0(n, "/"))))
      list(name = n, id = NULL) else
      list(name = n, id = "x", updated_at = "2026-10-17T00:00:00Z",
           metadata = list(size = nchar(paste(fake_bucket[[paste0(pre, n)]], collapse = "\n")), eTag = n)))
    page <- entries[seq_along(entries) > body$offset][seq_len(min(body$limit, max(0, length(entries) - body$offset)))]
    return(list(status = 200L, content = charToRaw(jsonlite::toJSON(page, auto_unbox = TRUE, null = "null"))))
  }
  path <- curl::curl_unescape(sub(".*/object/authenticated/safecast/", "", url))
  calls$get <- c(calls$get, path)
  if (is.null(fake_bucket[[path]])) {
    return(list(status = 400L, content = charToRaw('{"statusCode":"404","error":"not_found","message":"Object not found"}')))
  }
  list(status = 200L, content = charToRaw(paste(fake_bucket[[path]], collapse = "\n")))
}
fake_cfg <- storage_config(cfg_env(SUPABASE_STORAGE_PREFIX = "root/realtime"))
fake_cfg$list_page_size <- 2L                     # force several pages from the fake server
q_day <- function(...) ok_q(start = "2026-10-16", end = "2026-10-17", ...)$query
storage_cache_clear()
sp <- measurements_storage_payload(q_day(), config = fake_cfg, http = fake_http)
ids <- vapply(sp$measurements, function(m) m$id, 0)
check("Storage: listing follows pagination and folders (3 CSVs found)", sp$coverage$objects_searched == 3L &&
      calls$list >= 4L)
check("Storage: non-CSV objects are not read", !"root/realtime/2026-10-17/notes.txt" %in% calls$get)
check("Storage: filters on captured_at, not folder date (id 2 from the 15 Oct folder is in)", 2 %in% ids)
check("Storage: a later ingestion folder is still searched (id 7 from 17 Oct is in)", 7 %in% ids)
check("Storage: before-window reading excluded (id 1, and id 9 after its +09:00 offset)", !any(c(1, 9) %in% ids))
check("Storage: identical duplicate served once", sum(ids == 2) == 1L && sp$coverage$duplicate_rows_merged == 1L)
check("Storage: conflicting id is not served", !5 %in% ids)
check("Storage: conflict reported with both variants and their objects",
      sp$coverage$conflicting_ids_matching_query == 1L && sp$coverage$conflicts[[1]]$id == 5 &&
      setequal(vapply(sp$coverage$conflicts[[1]]$variants, function(v) v$value, 0), c(50, 55)) &&
      length(unique(vapply(sp$coverage$conflicts[[1]]$variants, function(v) v$object, ""))) == 2L)
check("Storage: deterministic order by captured_at then id", identical(ids, c(4, 2, 7)))
check("Storage: unit filter, status never served", all(vapply(sp$measurements, function(m) m$unit, "") == "cpm"))
check("Storage: rejected row counted by reason, never repaired",
      sp$coverage$rows_rejected == 1L && identical(sp$coverage$rows_rejected_by_reason$value, 1L))
check("Storage: complete_for_scope is false when conflicts or rejects exist", identical(sp$coverage$complete_for_scope, FALSE))
check("Storage: same 8 output fields, no user_id",
      all(vapply(sp$measurements, function(m) identical(names(m), storage_output_fields), TRUE)))
check("Storage: values as published (31.0 cpm stays 31, unit cpm)",
      identical(sp$measurements[[2]]$value, 31) && identical(sp$measurements[[2]]$unit, "cpm"))
check("Storage: device_id and height preserved", identical(sp$measurements[[1]]$device_id, 7) &&
      identical(sp$measurements[[1]]$height, 10))
check("Storage: response says source, null table, coverage statement",
      identical(sp$source, "supabase_storage") && is.null(sp$table) && "table" %in% names(sp) &&
      grepl("not complete coverage", sp$coverage$statement) && grepl("ONLY the objects", sp$label))
js_sp <- jsonlite::toJSON(sp, auto_unbox = TRUE, digits = NA, null = "null", na = "null")
check("Storage: serialised JSON contains no user_id", !grepl("user_id", js_sp, fixed = TRUE) && !grepl("999", js_sp))
check("Storage: JSON table is null and objects is an array",
      grepl('"table":null', js_sp, fixed = TRUE) && grepl('"objects":[', js_sp, fixed = TRUE))
sp_usv <- measurements_storage_payload(q_day(unit = "usv"), config = fake_cfg, http = fake_http)
check("Storage: usv served unconverted, empty height is null",
      sp_usv$count == 1L && identical(sp_usv$measurements[[1]]$value, 0.11) && is.null(sp_usv$measurements[[1]]$height))
sp_lim <- measurements_storage_payload(q_day(limit = "2"), config = fake_cfg, http = fake_http)
check("Storage: limit truncates and says so", sp_lim$count == 2L && isTRUE(sp_lim$truncated))
n_get <- length(calls$get)
invisible(measurements_storage_payload(q_day(), config = fake_cfg, http = fake_http))
check("Storage: unchanged objects come from cache, not re-downloaded", length(calls$get) == n_get)
check("Storage: the publishable key is the only credential used", all(calls$auth == "k"))

storage_cache_clear()
small_cfg <- fake_cfg; small_cfg$max_objects <- 2L
too_many <- tryCatch(measurements_storage_payload(q_day(), config = small_cfg, http = fake_http),
                     storage_error = function(e) e$code)
check("Storage: more objects than the bound is an error, not a partial answer",
      identical(too_many, "storage_scope_too_large"))
storage_cache_clear()
big_http <- function(method, url, config, body = NULL, ...) {
  r <- fake_http(method, url, config, body, ...)
  if (method == "POST") {
    p <- jsonlite::fromJSON(rawToChar(r$content), simplifyVector = FALSE)
    p <- lapply(p, function(e) { if (!is.null(e$metadata)) e$metadata$size <- 11 * 1024^2; e })
    r$content <- charToRaw(jsonlite::toJSON(p, auto_unbox = TRUE, null = "null"))
  }
  r
}
too_big <- tryCatch(measurements_storage_payload(q_day(), config = fake_cfg, http = big_http),
                    storage_error = function(e) e$code)
check("Storage: an object over 10 MB is refused before download", identical(too_big, "storage_scope_too_large"))
storage_cache_clear()
slow <- tryCatch(measurements_storage_payload(q_day(), config = fake_cfg, http = fake_http, budget_s = -1),
                 storage_error = function(e) e$code)
check("Storage: exhausted time budget is an error", identical(slow, "storage_unavailable"))
storage_cache_clear()
obj_cfg <- storage_config(cfg_env(SUPABASE_STORAGE_OBJECTS =
  "root/realtime/2026-10-16/20261016T001500Z.csv,root/realtime/2026-10-16/missing.csv"))
missing <- tryCatch(measurements_storage_payload(q_day(), config = obj_cfg, http = fake_http),
                    storage_error = function(e) conditionMessage(e))
check("Storage: a missing configured object fails the request (no partial answer)",
      grepl("missing.csv", missing) && grepl("HTTP 400", missing))
storage_cache_clear()
one_cfg <- storage_config(cfg_env(SUPABASE_STORAGE_OBJECTS = "root/realtime/2026-10-16/20261016T001500Z.csv"))
calls$list <- 0L
one <- measurements_storage_payload(q_day(), config = one_cfg, http = fake_http)
check("Storage: explicit object list does no listing and names its scope",
      calls$list == 0L && identical(one$coverage$scope, "configured_objects") && one$coverage$objects_searched == 1L &&
      isTRUE(one$coverage$complete_for_scope))
bad_csv_http <- function(method, url, config, ...) list(status = 200L, content = charToRaw("a,b\n1,2"))
storage_cache_clear()
bad_shape <- tryCatch(measurements_storage_payload(q_day(), config = one_cfg, http = bad_csv_http),
                      storage_error = function(e) e$code)
check("Storage: an object without the required columns fails loudly", identical(bad_shape, "storage_unavailable"))
storage_cache_clear()

if (failures > 0L) {
  cat(failures, "FAILURE(S)\n")
  quit(status = 1L)
}
cat("ALL PASS\n")
