# Dependencies

Mermaid diagram of what the Safecast map depends on. Built from `app/package.json`,
`api/manifest.json`, the `requirements.txt` files, `.github/workflows/` and URLs in the source.
Dashed lines are paths not confirmed by reading the code.

```mermaid
flowchart LR
  subgraph Upstream
    SC["Safecast<br/>api.safecast.org + bulk CSV<br/>(CC0)"]
  end

  subgraph Pipelines["Data pipelines (run by people, not deployed)"]
    ING["ingest/slice<br/>R: jsonlite, curl, digest,<br/>dplyr, purrr"]
    AGG["aggregator<br/>Python: requests, pandas, pyarrow"]
    TILE["archive/tiles<br/>Python: duckdb, pyarrow, h3, boto3"]
  end

  subgraph Supabase["Supabase (one project, dev + prod)"]
    PG[("Postgres 17<br/>RLS, migrations")]
    ST[("Storage<br/>public bucket safecast-tiles")]
  end

  subgraph Connect["Posit Connect (connect.systems-apps.com)"]
    API["Plumber API<br/>R 4.5: plumber, httr2, jose,<br/>openssl, jsonlite"]
    SPA["React SPA (static)<br/>react 18, maplibre-gl, h3-js,<br/>supabase-js, motion"]
    BRK["research-mcp broker<br/>read / write / ddl roles"]
  end

  subgraph CI["GitHub Actions"]
    GHA["deploy-api-plumber<br/>deploy-app-react<br/>check-contract<br/>Node 20, Python 3.12, rsconnect"]
  end

  ESRI["Esri ArcGIS<br/>raster basemap tiles"]
  AGENT["Student + coding agent"]
  USER(("Browser"))

  SC --> ING --> PG
  SC --> AGG
  SC -.-> TILE
  TILE --> ST
  USER --> SPA
  SPA -->|"path-relative fetch"| API
  SPA -->|"anon read"| ST
  SPA --> ESRI
  API -->|"read-only role"| PG
  API -.->|"MEASUREMENTS_SOURCE=supabase_storage"| ST
  AGENT -->|"reader / builder token"| BRK
  BRK -->|"write / ddl roles"| PG
  GHA -->|"rsconnect deploy manifest"| API
  GHA -->|"deploy static bundle"| SPA
```

## Per-language packages

| Area | Packages |
|---|---|
| `app/` (JS) | react, react-dom, maplibre-gl, h3-js, @supabase/supabase-js, motion; dev: vite, @vitejs/plugin-react, vitest, jsdom |
| `api/` (R 4.5.2) | plumber, jsonlite, httr2, curl, jose, openssl, sodium, digest, yaml, swagger, rsconnect, renv |
| `archive/` (Python) | duckdb, pyarrow, h3, boto3 |
| `aggregator/` (Python) | requests, pandas, pyarrow; `api/`: fastapi, uvicorn, pydantic; `job/`: pinned Jupyter stack |
