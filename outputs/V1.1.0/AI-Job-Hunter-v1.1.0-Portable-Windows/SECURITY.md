# Security

- Set unique, high-entropy `JWT_SECRET` and `POSTGRES_PASSWORD` values before use.
- Do not expose an unencrypted HTTP deployment to a public network. Put HTTPS in front of the service.
- Accounts use Argon2id password hashing and 12-hour signed bearer tokens.
- Uploaded resume contents are parsed in memory and are not stored by the parser endpoint. Saved drafts and job activity are isolated by user ID.
- Resume uploads are limited to 10 MB and accepted formats are PDF, DOCX, and TXT.
- Recruiter content is stored as a draft only; this application has no email sending integration.
- Back up PostgreSQL using a logical backup (see README) before upgrades or migrations.
- Job discovery uses public job board APIs/feeds. Follow the terms and request limits of each source; do not scrape login pages or bypass access controls.
