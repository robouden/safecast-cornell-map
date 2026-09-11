# deployme.R — one-off local deploy of the Plumber API to Posit Connect.
#
# The normal path is CI (.github/workflows/deploy-api-plumber.yml): push to
# `dev` deploys the dev tier, push to `main` deploys prod. Use this only for a
# deliberate manual deploy, and only after:
#   1. Rscript api/testme.R ran clean                      (posit-dlc GATE 1)
#   2. bash posit-dlc/scripts/preflight.sh confirmed the   (posit-dlc GATE 2)
#      target GUID's title is the thing you mean to overwrite
#
# Credentials come from the environment / a gitignored .env — never hardcode
# them here, never print them.
#
# Usage:
#   CONNECT_APP_ID_SAFECAST_API=<prod-or-dev-guid> Rscript api/deployme.R

if (!requireNamespace("rsconnect", quietly = TRUE)) {
  stop("Install rsconnect first: install.packages('rsconnect')")
}

server <- Sys.getenv("CONNECT_SERVER")
api_key <- Sys.getenv("CONNECT_API_KEY")
guid <- Sys.getenv("CONNECT_APP_ID_SAFECAST_API")

if (!nzchar(server) || !nzchar(api_key)) {
  stop("Set CONNECT_SERVER and CONNECT_API_KEY in your environment (gitignored .env).")
}
if (!nzchar(guid)) {
  stop(paste(
    "Set CONNECT_APP_ID_SAFECAST_API to the provisioned content GUID for the",
    "tier you mean to deploy. A human provisions the content item once on",
    "Connect - automation never invents a GUID. See",
    "scripts/provision_connect_content.sh and posit-dlc/core/01-connect-target.md."
  ))
}

api_dir <- if (dir.exists("api")) "api" else "."

rsconnect::deployAPI(
  api = api_dir,
  server = sub("^https?://", "", server),
  apiKey = api_key,
  appId = guid,
  launch.browser = FALSE,
  forceUpdate = TRUE
)

cat("Deploy submitted. Green is not live - verify /health:\n")
cat("   bash posit-dlc/scripts/verify.sh\n")
