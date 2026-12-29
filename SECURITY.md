# Security

## Reporting a problem

Please don't put the details of a security problem in a public issue. Open an [issue](https://github.com/adithi-kr/IntelliDocs-AI/issues) that only says you found one, and I will reply with a private way to send the details.

Useful details: what someone could do with it, the steps to repeat it, and the commit you tested.

Only the latest version on `main` gets fixes. This is a student project, so replies may take a few days.

## What the project does

- Passwords are stored only as Argon2 hashes, and the app won't start without a private `SECRET_KEY`.
- Uploaded PDFs stay on the server, but their text is sent to OpenRouter to write notes and answer questions. Don't upload anything confidential.
- `.env`, the database and uploads stay out of the repository.
