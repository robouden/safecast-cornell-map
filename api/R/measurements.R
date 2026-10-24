# R/measurements.R — GET /measurements, as plain functions (no plumber import).
#
# T-008 dev slice: reads public.measurements_slice in Supabase through its one
# public path, the bounded function measurements_slice_query(), using the
# PUBLISHABLE key. That key is public by design; RLS plus the function's own
# bounds are the security boundary. No service-role key, no database password.
#
# There is deliberately NO fallback to a local file: if Supabase cannot answer,
# the route answers 503. A 200 from this route therefore came from Supabase.
# Values and units are returned as published — never converted.

# Radiation units this route serves, as Safecast publishes them. One unit per
# response, never converted. Everything else upstream ("status" device
# readings, "celcius", PM units, ...) is NOT a radiation measurement and is
# refused with 400 unsupported_unit, so it can never reach radiation statistics.
measurements_radiation_units <- c("cpm", "usv")
measurements_default_unit <- "cpm"

measurements_limits <- list(
  default_limit = 500L,
  max_limit     = 5000L,
  max_bbox_deg  = 5,
  max_days      = 366
)

measurements_attribution <- "Data: Safecast (CC0 1.0), https://safecast.org"
measurements_label <- paste(
  "LIMITED DEVELOPMENT SLICE: one UTC day (2024-01-15) within 10 km of",
  "37.42, 141.03. Not coverage of the Safecast archive. Radiation readings in",
  "one published unit per response (cpm by default); device status rows are",
  "not served."
)

#' Parse exactly "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM:SSZ" as UTC; NA otherwise.
#'
#' The whole string must match one documented format. R's strptime alone
#' accepts a matching PREFIX, so "2024-01-15T06:00:00+09:00" would silently
#' become 2024-01-15 00:00Z and "2024-01-15junk" would pass. Offsets, fractional
#' seconds and missing "Z" are refused rather than guessed. The parsed value
#' must also format back to the input, which rejects impossible dates and
#' times (2024-02-30, 25:00:00).
parse_utc <- function(x) {
  if (is.null(x) || length(x) != 1 || is.na(x) || !is.character(x)) return(NA)
  formats <- list(
    list(re = "^[0-9]{4}-[0-9]{2}-[0-9]{2}$",                           fmt = "%Y-%m-%d"),
    list(re = "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", fmt = "%Y-%m-%dT%H:%M:%SZ")
  )
  for (f in formats) {
    if (!grepl(f$re, x)) next
    t <- as.POSIXct(x, format = f$fmt, tz = "UTC")
    if (is.na(t) || !identical(format(t, f$fmt, tz = "UTC"), x)) return(NA)
    return(t)
  }
  NA
}

#' Parse a digits-only positive integer string; NA otherwise. "1.5", "1e3",
#' "+5", "-5", " 10" and "10abc" are all NA rather than coerced.
parse_limit <- function(x) {
  if (is.null(x) || length(x) != 1 || is.na(x) || !grepl("^[0-9]{1,9}$", x)) return(NA_integer_)
  as.integer(x)
}

format_utc <- function(t) format(t, "%Y-%m-%dT%H:%M:%SZ", tz = "UTC")

#' Parse a Postgres/PostgREST timestamptz string ("2024-01-15T00:00:29+00:00",
#' "...Z", "...+09:00") to POSIXct UTC, applying the offset rather than
#' discarding it.
parse_pg_timestamptz <- function(x) {
  m <- regmatches(x, regexec("^(.*?)(Z|([+-])([0-9]{2}):?([0-9]{2}))?$", x))[[1]]
  t <- as.POSIXct(sub(" ", "T", m[2]), format = "%Y-%m-%dT%H:%M:%OS", tz = "UTC")
  if (nzchar(m[4])) {
    offset <- (as.integer(m[5]) * 60 + as.integer(m[6])) * 60
    t <- t - if (m[4] == "+") offset else -offset
  }
  t
}

#' Validate the query string. Returns list(ok = TRUE, query = ...) or
#' list(ok = FALSE, code = "...", error = "...") — never throws.
parse_measurements_query <- function(min_lat = NULL, min_lon = NULL,
                                     max_lat = NULL, max_lon = NULL,
                                     start = NULL, end = NULL,
                                     unit = NULL, limit = NULL) {
  fail <- function(msg, code = "invalid_query") list(ok = FALSE, code = code, error = msg)
  num <- function(x) if (is.null(x) || !nzchar(x)) NA_real_ else suppressWarnings(as.numeric(x))

  bbox <- c(min_lon = num(min_lon), min_lat = num(min_lat),
            max_lon = num(max_lon), max_lat = num(max_lat))
  if (anyNA(bbox)) return(fail("min_lat, min_lon, max_lat and max_lon are required numbers"))
  if (bbox[["min_lat"]] < -90 || bbox[["max_lat"]] > 90 ||
      bbox[["min_lon"]] < -180 || bbox[["max_lon"]] > 180) {
    return(fail("bbox is outside -90..90 latitude / -180..180 longitude"))
  }
  if (bbox[["min_lat"]] >= bbox[["max_lat"]] || bbox[["min_lon"]] >= bbox[["max_lon"]]) {
    return(fail("bbox minimums must be less than maximums"))
  }
  if (bbox[["max_lat"]] - bbox[["min_lat"]] > measurements_limits$max_bbox_deg ||
      bbox[["max_lon"]] - bbox[["min_lon"]] > measurements_limits$max_bbox_deg) {
    return(fail(sprintf("bbox may span at most %s degrees each way", measurements_limits$max_bbox_deg)))
  }

  t0 <- parse_utc(start)
  t1 <- parse_utc(end)
  if (is.na(t0) || is.na(t1)) {
    return(fail("start and end are required, exactly YYYY-MM-DD or YYYY-MM-DDTHH:MM:SSZ (UTC; no offsets, no fractional seconds)"))
  }
  if (t0 >= t1) return(fail("start must be before end (end is exclusive)"))
  if (as.numeric(difftime(t1, t0, units = "days")) > measurements_limits$max_days) {
    return(fail(sprintf("date range may span at most %s days", measurements_limits$max_days)))
  }

  if (is.null(unit) || !nzchar(unit)) unit <- measurements_default_unit
  if (!unit %in% measurements_radiation_units) {
    return(fail(sprintf("unit must be one of: %s (default %s). Other upstream units, such as status, are not radiation measurements.",
                        paste(measurements_radiation_units, collapse = ", "), measurements_default_unit),
                code = "unsupported_unit"))
  }

  lim <- if (is.null(limit) || !nzchar(limit)) measurements_limits$default_limit else parse_limit(limit)
  if (is.na(lim) || lim < 1 || lim > measurements_limits$max_limit) {
    return(fail(sprintf("limit must be a whole number written in digits, from 1 to %d", measurements_limits$max_limit)))
  }

  list(ok = TRUE, query = list(
    bbox = unname(bbox), min_lat = bbox[["min_lat"]], min_lon = bbox[["min_lon"]],
    max_lat = bbox[["max_lat"]], max_lon = bbox[["max_lon"]],
    start = t0, end = t1, unit = unit, limit = lim
  ))
}

#' Supabase connection settings from the environment. Names only live in code;
#' values come from .Renviron locally or the Connect content's Vars panel.
supabase_config <- function() {
  url <- Sys.getenv("SUPABASE_URL")
  key <- Sys.getenv("SUPABASE_PUBLISHABLE_KEY")
  if (!nzchar(url) || !nzchar(key)) return(NULL)
  list(url = sub("/+$", "", url), key = key)
}

#' Call a Postgres function through Supabase's REST interface (PostgREST).
#' Returns the parsed JSON rows, or stops with class "supabase_error".
supabase_rpc <- function(fn, args, config = supabase_config(), timeout = 15) {
  if (is.null(config)) {
    stop(structure(class = c("supabase_error", "error", "condition"), list(
      message = "Supabase is not configured (SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY unset)",
      call = NULL)))
  }
  h <- curl::new_handle(timeout = timeout, post = TRUE,
                        postfields = jsonlite::toJSON(args, auto_unbox = TRUE, digits = NA, null = "null"))
  curl::handle_setheaders(h, apikey = config$key, `Content-Type` = "application/json",
                          Accept = "application/json")
  r <- tryCatch(curl::curl_fetch_memory(paste0(config$url, "/rest/v1/rpc/", fn), handle = h),
                error = function(e) e)
  if (inherits(r, "error") || r$status_code != 200) {
    why <- if (inherits(r, "error")) conditionMessage(r) else paste("HTTP", r$status_code)
    stop(structure(class = c("supabase_error", "error", "condition"), list(
      message = paste("Supabase request failed:", why), call = NULL)))
  }
  jsonlite::fromJSON(rawToChar(r$content), simplifyVector = FALSE)
}

#' Build the GET /measurements payload. `rpc` is injectable so testme.R can run
#' with no network and no credentials.
measurements_payload <- function(q, rpc = supabase_rpc) {
  rows <- rpc("measurements_slice_query", list(
    p_min_lat = q$min_lat, p_min_lon = q$min_lon,
    p_max_lat = q$max_lat, p_max_lon = q$max_lon,
    p_start = format_utc(q$start), p_end = format_utc(q$end),
    p_unit = q$unit,
    p_limit = q$limit + 1L                       # one extra row = "truncated"
  ))
  # The database function filters by unit too; a row in any other unit means
  # the contract is broken, so fail rather than serve a mixed-unit response.
  if (any(vapply(rows, function(r) !identical(r$unit, q$unit), logical(1)))) {
    stop(structure(class = c("supabase_error", "error", "condition"), list(
      message = "Supabase returned a row in a unit other than the one requested", call = NULL)))
  }
  truncated <- length(rows) > q$limit
  if (truncated) rows <- rows[seq_len(q$limit)]

  measurements <- lapply(rows, function(r) list(
    id          = r$id,
    captured_at = format_utc(parse_pg_timestamptz(r$captured_at)),
    latitude    = r$latitude,
    longitude   = r$longitude,
    value       = r$value,
    unit        = r$unit,
    device_id   = r$device_id,
    height      = r$height
  ))

  list(
    source        = "supabase",
    table         = "public.measurements_slice",
    label         = measurements_label,
    query         = list(bbox = q$bbox, start = format_utc(q$start), end = format_utc(q$end),
                         end_exclusive = TRUE, unit = q$unit, limit = q$limit),
    unit          = q$unit,
    count         = length(measurements),
    truncated     = truncated,
    measurements  = measurements,
    attribution   = measurements_attribution
  )
}
