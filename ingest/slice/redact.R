# redact.R — remove people-shaped identifiers from a raw Safecast API response.
#
# SPEC.md §7.6: "No personal data is stored ... the only people-shaped
# identifiers in this repo are GitHub handles." Safecast's REST API returns
# `user_id` (the uploader's account id) on every measurement, so it is removed
# BEFORE the response is written into this repo. Everything else is kept
# byte-for-byte: the redaction is a text edit on the response, not a re-encode,
# so numbers, timestamps and field order stay exactly as Safecast sent them.
#
# Provenance: query.json records the sha256 of the ORIGINAL upstream bytes
# (`upstream_sha256`, never written to disk) and of the redacted file
# (`sha256`). Refetching the logged URL reproduces the original.

redacted_fields <- c("user_id")

#' Remove `"user_id":<number|null>` members from a JSON text, with the comma
#' that joins them to a neighbour. Returns the redacted text.
redact_response <- function(text) {
  for (f in redacted_fields) {
    member <- sprintf('"%s":(null|-?[0-9]+)', f)
    text <- gsub(paste0(member, ","), "", text, perl = TRUE)   # field followed by another
    text <- gsub(paste0(",", member), "", text, perl = TRUE)   # field last in its object
    text <- gsub(paste0("[{]", member, "[}]"), "{}", text, perl = TRUE)
  }
  text
}

#' Check that `redacted` equals `original` with exactly `redacted_fields`
#' dropped from every record. Stops on any other difference.
assert_redaction_exact <- function(original, redacted) {
  a <- jsonlite::fromJSON(original, simplifyVector = FALSE)
  b <- jsonlite::fromJSON(redacted, simplifyVector = FALSE)
  expected <- lapply(a, function(r) r[setdiff(names(r), redacted_fields)])
  if (!identical(expected, b)) stop("❌ redaction changed more than ", paste(redacted_fields, collapse = ", "), call. = FALSE)
  if (grepl(paste0('"(', paste(redacted_fields, collapse = "|"), ')"'), redacted)) {
    stop("❌ a redacted field is still present", call. = FALSE)
  }
  invisible(TRUE)
}
