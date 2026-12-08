# Windows portable prototype

This bundle is the same prototype without a signed executable wrapper. It is useful when Windows Smart App Control blocks the unsigned installer.

1. Install and start Docker Desktop for Windows.
2. Extract this ZIP to a folder you control.
3. Double-click `start.cmd`.
4. The first build may take a few minutes, then the browser opens at the first free port from `8080` through `8099`.

The script creates `.env` with random local secrets the first time it runs. Use `stop.cmd` to stop services without deleting the PostgreSQL volume. Do not run `docker compose down -v`.

If you run Compose manually instead of `start.cmd`, create `.env` first from `.env.example` and replace the database password and JWT secret placeholders.

If Windows marks the downloaded files as blocked, right-click the ZIP, choose Properties, select **Unblock**, then extract it. This does not disable Smart App Control.

