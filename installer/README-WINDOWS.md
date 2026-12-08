# Windows installation

1. Install and start Docker Desktop for Windows.
2. Run `AI-Job-Hunter-v1.1.0-Setup.exe`.
3. Open the Start Menu or Desktop shortcut named **AI Job Hunter**.
4. The first start builds the web and API images and may take a few minutes. The browser opens at `http://localhost:8080` (or `http://localhost:8081` if port 8080 is already occupied).

The installer uses `%LOCALAPPDATA%\AI Job Hunter` and creates a `.env` with random local secrets. It never includes your resume data or database volume. Use `stop.cmd` to stop services; this preserves the PostgreSQL volume. To remove shortcuts and stop services while keeping files, run `uninstall.ps1`.

Docker Desktop is required because the application contains a PostgreSQL service and a FastAPI service. The Docker deployment remains available in `docker-compose.yml` for teams that already use Compose.
