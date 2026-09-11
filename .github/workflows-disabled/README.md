# Disabled workflows

`deploy-api-fastapi.yml` is the fully commented-out FastAPI-on-Connect variant. It lives here
rather than in `.github/workflows/` because GitHub treats a workflow file with no runnable
jobs as *invalid* and records a failed run on every push. To adopt it: uncomment it, create
`api-fastapi/` with a committed `requirements.txt` + manifest, and move it back.
