# AI Job Hunter v1.1.0

A shareable, self-hosted job-search workspace for HR / HRIS, DevOps / Cloud, and Data Engineering roles in India and internationally. It includes account registration, daily compliant public-source discovery, strict 24-hour freshness filtering, resume parsing and truthful tailoring, cover-letter and recruiter-email drafts, application tracking, React/TypeScript UI, FastAPI, PostgreSQL, Docker Compose, and an installable PWA shell.

## Quick start

1. Copy `.env.example` to `.env` and set strong unique values for `POSTGRES_PASSWORD` and `JWT_SECRET` (at least 32 random characters).
2. Optionally set `GREENHOUSE_BOARDS` and `LEVER_SITES` to employer public board slugs. Remotive's public feed is also queried.
3. For approved board or partner feeds, set the corresponding `*_FEED_URL` values in `.env`. For Google Jobs, set your own `SERPAPI_KEY`; empty values are skipped.
4. Run `docker compose up --build -d` and open `http://localhost:8080`.
5. Register an account and use **Discover roles**. Discovery also runs once each day.

Docker Compose uses a named PostgreSQL volume, `pgdata`; it is retained when the app is stopped or upgraded. Never run `docker compose down -v` if you want to preserve the database.

## Resume studio

The previous RoleReady parser/optimizer's core flow is integrated in `frontend/src/ResumeTools.tsx` and `backend/app/resume_tools.py`: PDF/DOCX/TXT parsing, job-description term extraction, rough overlap calculation, missing-term review, and ATS-friendly source-preserving output. The original behavior is retained that absent role terms are suggestions only and must be added only when true. Overlap is not described as an ATS score. The cover letter and recruiter email are editable starting drafts; recruiter communication requires the user's independent approval. Nothing is automatically sent.

Uploaded content is parsed in memory and not saved by the parser endpoint. If the user chooses **Save draft**, generated text is stored in their own account and can be retrieved from `/api/resume/drafts`.

## Job discovery and compliance

- Sources: the public Arbeitnow feed, Remotive's public API, employer Greenhouse and Lever public job-board APIs, and optional compliant feeds for Indeed, LinkedIn, Naukri, Monster, and Shine.
- Discovery and the `/api/jobs` list reject postings older than 24 hours. A source without a reliable publication/update timestamp is skipped.
- Each result includes a serial number, title, company, location, experience level when inferable, source, direct application URL, exact posted timestamp, and an application deadline when the source provides one. Missing deadlines are shown as “Not listed”; the app never invents a closing date.
- Remotive's public feed can be delayed by roughly 24 hours, so a strict last-24-hours view may legitimately be empty. Configure current public Greenhouse or Lever board slugs for fresher employer postings.
- Google Jobs is supported through an optional SerpAPI connector (`SERPAPI_KEY`); the app does not scrape Google, LinkedIn, Indeed, Naukri, Monster, or Shine login/protected pages.
- The UI labels demo listings as examples; configure source boards/feeds and run discovery to fill it with feed results.
- Searches do not use authenticated pages, bypass blocks, or store scraped profiles. Respect source-specific terms, partner permissions, and rate limits. Feed URLs must be public or authorized JSON/RSS endpoints.
- `backend/app/main.py` contains the source adapters and daily scheduler. Add only compliant sources with public APIs or feeds.

## Local development

- Frontend: `npm install`, then `npm run dev` (Vite at port 5173).
- Backend: create a virtual environment in `backend`, install `backend/requirements.txt`, set `DATABASE_URL` to PostgreSQL and `JWT_SECRET`, then run `uvicorn app.main:app --reload` from `backend`.
- API docs: `http://localhost:8000/docs`.

## Backups and updates

Before an update, take a logical backup to a separate, access-controlled location:

```sh
docker compose exec -T db pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > jobhunter-backup.sql
```

Restore into a separately created database using `psql`; verify the backup before updating. Normal `docker compose down` and `docker compose up --build -d` retain the named volume. No volume deletion is required.

## Distribution

Share `AI-Job-Hunter-v1.1.0.zip`. A recipient extracts it, creates `.env`, and follows Quick start. For a public hosted URL, deploy the same Compose services behind TLS at a hosting provider and use managed backups. The ZIP does not include secrets or user data.

For Windows users, share `AI-Job-Hunter-v1.1.0-Setup.exe` from the `outputs` folder. It installs to `%LOCALAPPDATA%\AI Job Hunter`, creates Start Menu and Desktop shortcuts, generates local secrets on first install, and starts the Compose services through Docker Desktop. Docker Desktop for Windows is required. The installer does not delete or recreate the PostgreSQL volume; use the included `stop.cmd` to stop services while preserving data.

Windows Smart App Control may block the installer because this development build is unsigned. In that case, use `AI-Job-Hunter-v1.1.0-Portable-Windows.zip`: extract it, unblock the ZIP if Windows added a download mark, and run `start.cmd`. A Smart App Control compatible `.exe` requires signing with a publicly trusted code-signing certificate.

## Known boundaries

- The PWA shell is installable; this initial release does not cache private pages or resume contents offline.
- Arbeitnow adds fresh international/Europe-focused roles; Remotive provides remote listings; India-specific employer coverage improves when public Greenhouse/Lever board slugs are configured.
- AI career assistance is available as an explicit opt-in in Resume Studio: AI job summaries, evidence-based match scores with strengths/gaps, truthful resume tailoring, cover-letter drafts, and recruiter-email drafts. Set OPENAI_API_KEY and optionally OPENAI_MODEL in the backend .env; the user must check Enable AI tailoring before resume and job-description text is sent to OpenAI. Without a key, the deterministic, evidence-based fallback remains active. AI output is source-preserving, cover letters and recruiter emails are drafts only, and every result must be reviewed before use. Recruiter emails are never sent automatically.
- Password reset and email verification require an SMTP provider and are not wired in this self-hosted v1.1.0 package.

