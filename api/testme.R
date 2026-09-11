# testme.R — source R/ and assert the health payload. No server, no port.
#
# posit-dlc GATE 1: this must run clean before any deploy, local or CI.
# Usage: Rscript api/testme.R

api_dir <- if (dir.exists("api")) "api" else "."
source(file.path(api_dir, "R", "health.R"))

failures <- 0L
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

if (failures > 0L) {
  cat(failures, "FAILURE(S)\n")
  quit(status = 1L)
}
cat("ALL PASS\n")
