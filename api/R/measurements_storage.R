# R/measurements_storage.R — GET /measurements from Supabase Storage CSVs.
#
# SPEC §6.1 PROPOSAL (not ratified). Opt-in with MEASUREMENTS_SOURCE=
# supabase_storage; the database source in measurements.R stays the default.
#
# Reads realtime snapshot CSVs (Safecast REST API records + ingested_at,
# source) from a PRIVATE bucket with the publishable key. Rules:
#   * The searched scope is configured (an explicit object list or one prefix),
#     never inferred from the request. Folder dates and ingestion lag are NOT
#     used to skip objects: every object in scope is searched, and the time
#     filter is on captured_at only.
#   * Bounded: object count, bytes per object, bytes per request, list calls
#     and wall time. Over a bound -> error, never a partial answer.
#   * user_id and every column outside the 8 output fields are dropped on read.
#   * Same id + same fields across objects = one measurement. Same id +
#     different fields = conflict: no variant is served, all are reported.
#   * No fallback to the database, the Safecast API, or a local file.
# Uses only base R, curl and jsonlite (already in the manifest).

storage_limits <- list(
  default_max_objects = 50L,
  hard_max_objects    = 200L,
  max_object_bytes    = 10 * 1024^2,
  max_total_bytes     = 100 * 1024^2,
  list_page_size      = 100L,
  max_list_calls      = 20L,
  request_budget_s    = 25,
  max_call_timeout_s  = 15,
  cache_ttl_s         = 300,
  max_conflicts_shown = 50L
)

storage_label <- paste(
  "LIMITED DEVELOPMENT SOURCE: Safecast realtime snapshot CSVs in Supabase",
  "Storage. Results cover ONLY the objects listed in coverage.objects, not all",
  "Safecast measurements in the requested window. Radiation readings in one",
  "published unit per response (cpm by default), never converted."
)
storage_scope_statement <- paste(
  "Results are limited to the Storage objects listed here. They are not",
  "complete coverage of Safecast measurements in the requested time window."
)

storage_output_fields <- c("id", "captured_at", "latitude", "longitude",
                           "value", "unit", "device_id", "height")
storage_required_columns <- c("id", "captured_at", "latitude", "longitude", "value", "unit")

storage_error <- function(code, msg) {
  stop(structure(class = c("storage_error", "error", "condition"),
                 list(message = msg, code = code, call = NULL)))
}

# In-process cache of parsed objects (allowed columns only) and of the last
# listing. Entries for objects outside the current scope are dropped, so the
# cache is bounded by the scope bounds.
storage_cache <- new.env(parent = emptyenv())
storage_cache_clear <- function() rm(list = ls(storage_cache, all.names = TRUE), envir = storage_cache)

#' Clean one object path or prefix: no leading/trailing slash, no "..",
#' no empty segments. NA if unusable.
storage_clean_path <- function(x) {
  x <- sub("^/+", "", sub("/+$", "", trimws(x)))
  if (!nzchar(x) || grepl("(^|/)[.][.]?(/|$)", x) || grepl("//", x, fixed = TRUE)) return(NA_character_)
  x
}

#' Storage settings from the environment. Returns a list, or stops with
#' storage_error. The key is checked FIRST, so a missing key fails before any
#' cached data can be used.
storage_config <- function(env = Sys.getenv) {
  url <- env("SUPABASE_URL"); key <- env("SUPABASE_PUBLISHABLE_KEY")
  if (!nzchar(url) || !nzchar(key)) {
    storage_error("storage_unavailable",
                  "Supabase Storage is not configured (SUPABASE_URL / SUPABASE_PUBLISHABLE_KEY unset)")
  }
  bucket <- env("SUPABASE_STORAGE_BUCKET")
  if (!grepl("^[A-Za-z0-9_.-]+$", bucket)) {
    storage_error("source_misconfigured", "SUPABASE_STORAGE_BUCKET must be set to a bucket name")
  }
  objects_raw <- env("SUPABASE_STORAGE_OBJECTS"); prefix_raw <- env("SUPABASE_STORAGE_PREFIX")
  if (nzchar(objects_raw) == nzchar(prefix_raw)) {
    storage_error("source_misconfigured",
                  "set exactly one of SUPABASE_STORAGE_OBJECTS (comma-separated object paths) or SUPABASE_STORAGE_PREFIX")
  }
  max_raw <- env("SUPABASE_STORAGE_MAX_OBJECTS")
  max_objects <- if (!nzchar(max_raw)) storage_limits$default_max_objects else
    if (grepl("^[0-9]{1,4}$", max_raw)) as.integer(max_raw) else NA_integer_
  if (is.na(max_objects) || max_objects < 1L || max_objects > storage_limits$hard_max_objects) {
    storage_error("source_misconfigured",
                  sprintf("SUPABASE_STORAGE_MAX_OBJECTS must be 1-%d", storage_limits$hard_max_objects))
  }
  cfg <- list(url = sub("/+$", "", url), key = key, bucket = bucket, max_objects = max_objects,
              objects = NULL, prefix = NULL)
  if (nzchar(objects_raw)) {
    objs <- vapply(strsplit(objects_raw, ",", fixed = TRUE)[[1]], storage_clean_path, "", USE.NAMES = FALSE)
    if (!length(objs) || anyNA(objs)) storage_error("source_misconfigured", "SUPABASE_STORAGE_OBJECTS has an empty or invalid path")
    objs <- unique(objs)
    if (length(objs) > max_objects) {
      storage_error("storage_scope_too_large",
                    sprintf("%d objects configured; the limit is %d", length(objs), max_objects))
    }
    cfg$objects <- objs
  } else {
    p <- storage_clean_path(prefix_raw)
    if (is.na(p)) storage_error("source_misconfigured", "SUPABASE_STORAGE_PREFIX is not a valid path")
    cfg$prefix <- p
  }
  cfg
}

#' One HTTP call to Supabase Storage. Mirrors supabase-js: the publishable key
#' goes in `apikey` and as the bearer token (role anon). Returns
#' list(status, content, headers) or stops with storage_error. Never logs the
#' key or a URL with a token in it (none is built here).
storage_http <- function(method, url, config, body = NULL, timeout = 15,
                         max_bytes = storage_limits$max_object_bytes) {
  h <- curl::new_handle(timeout = max(1, ceiling(timeout)), maxfilesize_large = max_bytes + 1)
  if (identical(method, "POST")) {
    curl::handle_setopt(h, post = TRUE,
                        postfields = jsonlite::toJSON(body, auto_unbox = TRUE))
  }
  curl::handle_setheaders(h, apikey = config$key, Authorization = paste("Bearer", config$key),
                          `Content-Type` = "application/json")
  r <- tryCatch(curl::curl_fetch_memory(url, handle = h), error = function(e) e)
  if (inherits(r, "error")) {
    storage_error("storage_unavailable", paste("Supabase Storage request failed:", conditionMessage(r)))
  }
  list(status = r$status_code, content = r$content)
}

storage_status_error <- function(what, r) {
  # Storage answers a missing/unreadable object with 400 + statusCode "404";
  # keep only the code and message, never echo request details.
  detail <- tryCatch({
    j <- jsonlite::fromJSON(rawToChar(r$content))
    paste0(j$error %||% "", if (!is.null(j$message)) paste0(": ", j$message) else "")
  }, error = function(e) "")
  storage_error("storage_unavailable",
                sprintf("Supabase Storage %s failed: HTTP %d %s", what, r$status, detail))
}

`%||%` <- function(a, b) if (is.null(a) || length(a) == 0) b else a

#' List every CSV object under cfg$prefix, recursing into folders, with
#' offset pagination. Bounded by list calls and object count. Returns a data
#' frame (name, size, sig) sorted by name.
storage_list_scope <- function(cfg, http, deadline) {
  queue <- paste0(cfg$prefix, "/"); calls <- 0L
  page_size <- cfg$list_page_size %||% storage_limits$list_page_size
  found <- list(); skipped <- 0L
  while (length(queue)) {
    dir <- queue[1]; queue <- queue[-1]; offset <- 0L
    repeat {
      calls <- calls + 1L
      if (calls > storage_limits$max_list_calls) {
        storage_error("storage_scope_too_large",
                      sprintf("listing %s needs more than %d list calls", cfg$prefix, storage_limits$max_list_calls))
      }
      left <- deadline - as.numeric(Sys.time())
      if (left <= 0) storage_error("storage_unavailable", "request time budget exhausted while listing")
      r <- http("POST", paste0(cfg$url, "/storage/v1/object/list/", cfg$bucket), cfg,
                body = list(prefix = dir, limit = page_size, offset = offset,
                            sortBy = list(column = "name", order = "asc")),
                timeout = min(left, storage_limits$max_call_timeout_s), max_bytes = 5 * 1024^2)
      if (r$status != 200) storage_status_error("list", r)
      page <- jsonlite::fromJSON(rawToChar(r$content), simplifyVector = FALSE)
      for (e in page) {
        path <- paste0(dir, e$name)
        if (is.null(e$id)) {                       # a folder: recurse
          queue <- c(queue, paste0(path, "/"))
        } else if (grepl("[.]csv$", e$name, ignore.case = TRUE)) {
          size <- as.numeric(e$metadata$size %||% NA)
          found[[length(found) + 1L]] <- data.frame(
            name = path, size = size,
            sig = paste(e$metadata$eTag %||% "", e$updated_at %||% "", size), stringsAsFactors = FALSE)
          if (length(found) > cfg$max_objects) {
            storage_error("storage_scope_too_large",
                          sprintf("more than %d CSV objects under %s; narrow SUPABASE_STORAGE_PREFIX or use SUPABASE_STORAGE_OBJECTS",
                                  cfg$max_objects, cfg$prefix))
          }
        } else {
          skipped <- skipped + 1L
        }
      }
      if (length(page) < page_size) break
      offset <- offset + page_size
    }
  }
  if (!length(found)) storage_error("storage_unavailable", sprintf("no CSV objects visible under %s", cfg$prefix))
  out <- do.call(rbind, found)
  out <- out[order(out$name, method = "radix"), , drop = FALSE]
  attr(out, "list_calls") <- calls; attr(out, "skipped_non_csv") <- skipped
  out
}

#' Strict, vectorised timestamp parse: "YYYY-MM-DD[T ]HH:MM:SS[.fff](Z|±HH[:]MM)".
#' Anything else is NA (the row is rejected, never guessed).
storage_parse_time <- function(x) {
  re <- "^([0-9]{4}-[0-9]{2}-[0-9]{2})[T ]([0-9]{2}:[0-9]{2}:[0-9]{2}([.][0-9]{1,6})?)(Z|([+-])([0-9]{2}):?([0-9]{2}))$"
  ok <- grepl(re, x)
  out <- rep(NA_real_, length(x))
  if (!any(ok)) return(out)
  m <- regmatches(x[ok], regexec(re, x[ok]))
  base <- as.numeric(as.POSIXct(paste(vapply(m, `[`, "", 2), vapply(m, `[`, "", 3)),
                                format = "%Y-%m-%d %H:%M:%OS", tz = "UTC"))
  sign <- vapply(m, `[`, "", 6)
  off  <- (as.numeric(vapply(m, `[`, "", 7)) * 60 + as.numeric(vapply(m, `[`, "", 8))) * 60
  off[!nzchar(sign)] <- 0
  out[ok] <- base - ifelse(sign == "-", -off, off)
  out
}

#' Parse one CSV object's bytes into the allowed columns. Bad rows are
#' counted by reason, not repaired. A missing required column fails the
#' object (and the request): a different file shape must not pass silently.
storage_parse_csv <- function(content, object) {
  txt <- rawToChar(content); Encoding(txt) <- "UTF-8"
  d <- tryCatch(utils::read.csv(text = txt, colClasses = "character", na.strings = character(0),
                                check.names = FALSE, strip.white = FALSE),
                error = function(e) storage_error("storage_unavailable",
                                                   sprintf("%s is not a readable CSV: %s", object, conditionMessage(e))))
  miss <- setdiff(storage_required_columns, names(d))
  if (length(miss)) {
    storage_error("storage_unavailable", sprintf("%s lacks required column(s): %s", object, paste(miss, collapse = ", ")))
  }
  col <- function(n) if (n %in% names(d)) d[[n]] else rep("", nrow(d))
  num <- function(v) suppressWarnings(as.numeric(v))
  id <- d$id; t <- storage_parse_time(d$captured_at)
  lat <- num(d$latitude); lon <- num(d$longitude); val <- num(d$value); unit <- d$unit
  dev_raw <- col("device_id"); h_raw <- col("height")
  dev <- ifelse(nzchar(dev_raw), num(dev_raw), NA_real_)
  hgt <- ifelse(nzchar(h_raw), num(h_raw), NA_real_)
  reason <- rep(NA_character_, nrow(d))
  set <- function(cond, why) reason[is.na(reason) & cond] <<- why
  set(!grepl("^[0-9]{1,18}$", id), "id")
  set(is.na(t), "captured_at")
  set(is.na(lat) | lat < -90 | lat > 90, "latitude")
  set(is.na(lon) | lon < -180 | lon > 180, "longitude")
  set(is.na(val) | !is.finite(val), "value")
  set(!nzchar(unit), "unit")
  set(nzchar(dev_raw) & (is.na(dev) | !grepl("^[0-9]+([.]0+)?$", dev_raw)), "device_id")
  set(nzchar(h_raw) & (is.na(hgt) | !is.finite(hgt)), "height")
  good <- is.na(reason)
  rows <- data.frame(id = id, t = t, latitude = lat, longitude = lon, value = val, unit = unit,
                     device_id = dev, height = hgt, object = object,
                     stringsAsFactors = FALSE)[good, , drop = FALSE]
  list(rows = rows, rejected = table(factor(reason[!good], levels = c(
    "id", "captured_at", "latitude", "longitude", "value", "unit", "device_id", "height"))))
}

#' Fetch and parse every object in scope (cache-aware). Returns
#' list(rows, objects data frame, rejected counts, bytes).
storage_load_scope <- function(cfg, http, deadline, now = as.numeric(Sys.time())) {
  if (!is.null(cfg$prefix)) {
    lst <- storage_cache$listing
    if (is.null(lst) || !identical(lst$key, c(cfg$bucket, cfg$prefix, cfg$max_objects)) ||
        now - lst$at > 60) {
      lst <- list(key = c(cfg$bucket, cfg$prefix, cfg$max_objects), at = now,
                  objects = storage_list_scope(cfg, http, deadline))
      assign("listing", lst, envir = storage_cache)
    }
    objs <- lst$objects
    if (any(!is.na(objs$size) & objs$size > storage_limits$max_object_bytes)) {
      storage_error("storage_scope_too_large", "an object in scope is larger than 10 MB")
    }
    if (sum(objs$size, na.rm = TRUE) > storage_limits$max_total_bytes) {
      storage_error("storage_scope_too_large", "objects in scope total more than 100 MB")
    }
  } else {
    objs <- data.frame(name = cfg$objects, size = NA_real_, sig = NA_character_, stringsAsFactors = FALSE)
  }

  parsed <- if (exists("parsed", envir = storage_cache)) get("parsed", envir = storage_cache) else list()
  parsed <- parsed[intersect(names(parsed), paste(cfg$bucket, objs$name, sep = "|"))]
  total <- 0; fetched <- 0L
  for (i in seq_len(nrow(objs))) {
    k <- paste(cfg$bucket, objs$name[i], sep = "|"); hit <- parsed[[k]]
    fresh <- !is.null(hit) && (if (!is.na(objs$sig[i])) identical(hit$sig, objs$sig[i])
                               else now - hit$at <= storage_limits$cache_ttl_s)
    if (!fresh) {
      left <- deadline - as.numeric(Sys.time())
      if (left <= 0) storage_error("storage_unavailable", "request time budget exhausted while downloading")
      path <- paste(vapply(strsplit(objs$name[i], "/", fixed = TRUE)[[1]], curl::curl_escape, ""), collapse = "/")
      r <- http("GET", paste0(cfg$url, "/storage/v1/object/authenticated/", cfg$bucket, "/", path), cfg,
                timeout = min(left, storage_limits$max_call_timeout_s))
      if (r$status != 200) storage_status_error(sprintf("download of %s", objs$name[i]), r)
      if (length(r$content) > storage_limits$max_object_bytes) {
        storage_error("storage_scope_too_large", sprintf("%s is larger than 10 MB", objs$name[i]))
      }
      p <- storage_parse_csv(r$content, objs$name[i])
      hit <- list(sig = objs$sig[i], at = now, bytes = length(r$content), rows = p$rows, rejected = p$rejected)
      parsed[[k]] <- hit; fetched <- fetched + 1L
    }
    total <- total + hit$bytes
    if (total > storage_limits$max_total_bytes) {
      storage_error("storage_scope_too_large", "objects in scope total more than 100 MB")
    }
  }
  assign("parsed", parsed, envir = storage_cache)
  keys <- paste(cfg$bucket, objs$name, sep = "|")
  list(rows = do.call(rbind, lapply(keys, function(k) parsed[[k]]$rows)),
       objects = objs$name,
       rejected = Reduce(`+`, lapply(keys, function(k) parsed[[k]]$rejected)),
       bytes = total, fetched = fetched,
       list_calls = if (is.null(cfg$prefix)) 0L else attr(objs, "list_calls") %||% 0L)
}

#' Split rows into unique measurements and conflicts by Safecast `id`.
storage_dedupe <- function(rows) {
  fp <- paste(sprintf("%.6f", rows$t), format(rows$latitude, digits = 15), format(rows$longitude, digits = 15),
              format(rows$value, digits = 15), rows$unit, format(rows$device_id, digits = 15),
              format(rows$height, digits = 15), sep = "|")
  variants <- tapply(fp, rows$id, function(v) length(unique(v)))
  conflict_ids <- names(variants)[variants > 1]
  keep <- !duplicated(rows$id) & !rows$id %in% conflict_ids
  list(unique = rows[keep, , drop = FALSE],
       conflicts = rows[rows$id %in% conflict_ids, , drop = FALSE],
       duplicates_merged = sum(duplicated(rows$id) & !rows$id %in% conflict_ids))
}

storage_row_out <- function(r) list(
  id = as.numeric(r$id), captured_at = format_utc(as.POSIXct(r$t, origin = "1970-01-01", tz = "UTC")),
  latitude = r$latitude, longitude = r$longitude, value = r$value, unit = r$unit,
  device_id = if (is.na(r$device_id)) NULL else r$device_id,
  height = if (is.na(r$height)) NULL else r$height
)

#' Build the GET /measurements payload from Storage. `http` and `config` are
#' injectable so testme.R runs with no network and no credentials.
measurements_storage_payload <- function(q, config = storage_config(), http = storage_http,
                                         budget_s = storage_limits$request_budget_s) {
  deadline <- as.numeric(Sys.time()) + budget_s
  scope <- storage_load_scope(config, http, deadline)
  rows <- scope$rows
  d <- storage_dedupe(rows)

  in_query <- function(x) x$unit == q$unit & x$t >= as.numeric(q$start) & x$t < as.numeric(q$end) &
    x$latitude >= q$min_lat & x$latitude <= q$max_lat & x$longitude >= q$min_lon & x$longitude <= q$max_lon
  hits <- d$unique[in_query(d$unique), , drop = FALSE]
  hits <- hits[order(hits$t, as.numeric(hits$id), method = "radix"), , drop = FALSE]
  truncated <- nrow(hits) > q$limit
  if (truncated) hits <- hits[seq_len(q$limit), , drop = FALSE]

  # Conflicts that touch this query: any variant matches the filter.
  cq_ids <- unique(d$conflicts$id[in_query(d$conflicts)])
  cq <- d$conflicts[d$conflicts$id %in% cq_ids, , drop = FALSE]
  cq <- cq[order(as.numeric(cq$id), cq$object, method = "radix"), , drop = FALSE]
  shown <- utils::head(cq_ids[order(as.numeric(cq_ids))], storage_limits$max_conflicts_shown)
  conflicts <- lapply(shown, function(i) {
    v <- cq[cq$id == i, , drop = FALSE]
    list(id = as.numeric(i), variants = lapply(seq_len(nrow(v)), function(j)
      c(storage_row_out(v[j, ]), list(object = v$object[j]))))
  })

  rejected <- as.list(scope$rejected[scope$rejected > 0])
  n_rejected <- sum(scope$rejected)
  trange <- if (nrow(rows)) format_utc(as.POSIXct(range(rows$t), origin = "1970-01-01", tz = "UTC")) else c(NA, NA)

  list(
    source       = "supabase_storage",
    table        = NULL,
    label        = storage_label,
    query        = list(bbox = q$bbox, start = format_utc(q$start), end = format_utc(q$end),
                        end_exclusive = TRUE, unit = q$unit, limit = q$limit),
    unit         = q$unit,
    count        = nrow(hits),
    truncated    = truncated,
    measurements = lapply(seq_len(nrow(hits)), function(i) storage_row_out(hits[i, ])),
    coverage     = list(
      statement            = storage_scope_statement,
      bucket               = config$bucket,
      scope                = if (is.null(config$prefix)) "configured_objects" else "prefix",
      prefix               = config$prefix,
      objects_searched     = length(scope$objects),
      objects              = I(scope$objects),
      bytes_read           = scope$bytes,
      rows_read            = nrow(rows) + n_rejected,
      rows_rejected        = n_rejected,
      rows_rejected_by_reason = if (length(rejected)) rejected else NULL,
      duplicate_rows_merged = d$duplicates_merged,
      conflicting_ids_in_scope = length(unique(d$conflicts$id)),
      conflicting_ids_matching_query = length(cq_ids),
      conflicts            = conflicts,
      captured_at_min_in_scope = trange[1],
      captured_at_max_in_scope = trange[2],
      complete_for_scope   = n_rejected == 0 && length(cq_ids) == 0,
      ordering             = "captured_at, then id, ascending",
      time_filter          = "captured_at (not ingested_at, not folder dates)"
    ),
    attribution  = measurements_attribution
  )
}

# ---- Source selection (SPEC §6.1) ------------------------------------------

measurements_sources <- c("supabase_db", "supabase_storage")

#' Which source serves GET /measurements. Unset = supabase_db (the original
#' behavior). An unknown value is an error, not a guess.
measurements_source <- function(env = Sys.getenv) {
  s <- env("MEASUREMENTS_SOURCE")
  if (!nzchar(s)) return("supabase_db")
  if (!s %in% measurements_sources) return(NA_character_)
  s
}

#' Answer a validated query from the selected source. Returns
#' list(status, body). There is no fallback between sources.
measurements_dispatch <- function(q, source = measurements_source(),
                                  rpc = supabase_rpc, storage = measurements_storage_payload) {
  if (is.na(source)) {
    return(list(status = 503L, body = list(
      code = "source_misconfigured",
      error = sprintf("MEASUREMENTS_SOURCE must be one of: %s (unset = supabase_db)",
                      paste(measurements_sources, collapse = ", ")))))
  }
  if (identical(source, "supabase_db")) {
    return(tryCatch(
      list(status = 200L, body = measurements_payload(q, rpc = rpc)),
      supabase_error = function(e) list(status = 503L, body = list(
        code = "supabase_unavailable", error = conditionMessage(e), source = "supabase"))))
  }
  tryCatch(
    list(status = 200L, body = storage(q)),
    storage_error = function(e) list(status = 503L, body = list(
      code = e$code, error = conditionMessage(e), source = "supabase_storage")))
}
