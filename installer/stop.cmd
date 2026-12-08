@echo off
setlocal
docker compose --project-directory "%~dp0" --env-file "%~dp0.env" down
echo AI Job Hunter services stopped. The PostgreSQL volume was preserved.
pause
