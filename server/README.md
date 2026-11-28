# music-helper-server

The v2 analysis server: FastAPI + PyTorch (CUDA) on native Windows. Design:
`../docs/plan-pc-backend.md`. Commands: `../CLAUDE.md`. Work items: `../product/backlog.md`.

```powershell
uv sync --directory server
uv run --directory server mh info                  # versions, GPU, data folder
uv run --directory server music-helper-server      # http://127.0.0.1:8443/api/health
```

Settings come from `MH_*` environment variables or `server/.env` (gitignored):
`MH_HOST`, `MH_PORT`, `MH_DATA_DIR` (default `%LOCALAPPDATA%\MusicHelper`).
