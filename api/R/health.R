# R/health.R — plain functions, no plumber import.
#
# Everything that can be tested without an HTTP server lives here; plumber.R is
# a thin routing shell over these. That split is what lets testme.R assert the
# health payload by sourcing R/ alone, with no port and no running API.

#' Packages the API depends on at runtime, with whether each is installed.
health_deps <- function(packages = c("plumber", "jsonlite")) {
  stats::setNames(
    lapply(packages, function(p) requireNamespace(p, quietly = TRUE)),
    packages
  )
}

#' The GET /health payload.
#'
#' @param now  POSIXct, injectable so tests are deterministic.
#' @return list(status, time, r_version, deps)
health_payload <- function(now = Sys.time()) {
  list(
    status = "ok",
    time = format(as.POSIXct(now, tz = "UTC"), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"),
    r_version = paste(R.version$major, R.version$minor, sep = "."),
    deps = names(Filter(isTRUE, health_deps()))
  )
}

#' The GET /version payload.
version_payload <- function(app_version = "0.1.0") {
  list(
    app = "safecast-api",
    version = app_version,
    r_version = paste(R.version$major, R.version$minor, sep = ".")
  )
}
