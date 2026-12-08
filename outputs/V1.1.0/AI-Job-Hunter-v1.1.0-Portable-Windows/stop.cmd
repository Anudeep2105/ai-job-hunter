@echo off
setlocal
docker compose --project-directory "%~dp0" --env-file "%~dp0.env" down
echo Services stopped. The PostgreSQL volume was preserved.
pause
