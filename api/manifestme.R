# manifestme.R — regenerate api/manifest.json for Posit Connect.
#
# Run this ON YOUR MACHINE, from the repo root, every time you add an R/ helper
# or change dependencies — then commit the regenerated manifest in the SAME
# commit. CI verifies the manifest against R/*.R on disk and refuses to deploy
# a stale one; it never regenerates it. The manifest is an environment
# fingerprint of the machine that wrote it (posit-dlc/core/03-manifest-hygiene.md).
#
# Usage: Rscript api/manifestme.R

if (!requireNamespace("rsconnect", quietly = TRUE)) {
  stop("Install rsconnect first: install.packages('rsconnect')")
}

# appMode "api" is explicit: autodetection can misread this folder and Connect
# then launches it wrong (appmode is baked into the manifest).
api_dir <- if (dir.exists("api")) "api" else "."
rsconnect::writeManifest(appDir = api_dir, appMode = "api")
cat("Wrote", file.path(api_dir, "manifest.json"),
    "- commit it with the change that required it.\n")
