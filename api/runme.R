# runme.R — run the API locally on http://127.0.0.1:8000
#
# Usage: Rscript api/runme.R
# Then:  curl http://127.0.0.1:8000/health
#
# This is the LOCAL runner only. Connect starts the API itself from
# manifest.json; nothing here runs in production.

if (!requireNamespace("plumber", quietly = TRUE)) {
  stop("Install plumber first: install.packages('plumber')")
}

api_dir <- if (dir.exists("api")) "api" else "."
pr <- plumber::pr(file.path(api_dir, "plumber.R"))
plumber::pr_run(pr, host = "127.0.0.1", port = 8000)
