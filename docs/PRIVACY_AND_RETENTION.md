# Privacy and data-retention notes (engineering view - not legal advice)

CareerIQ stores personal data, including resumes. Before real users: have the operator (and ideally counsel) confirm the
legal basis, notices and retention periods for the jurisdictions you serve (e.g. GDPR, India's DPDP Act). This file
documents what the software does today so that review is possible.

## What is stored
| Data | Where | Notes |
|---|---|---|
| Account: email, name, phone, role, password hash (bcrypt/argon via passlib) | `users` | Passwords never stored or logged in clear. |
| Candidate profile: headline, desired role, location, links, skills, education, experience | `candidates` + child tables | Editable on the Account page. |
| Recruiter profile: company, designation, website, industry, size | `recruiter_profiles` | |
| Resume files and extracted text | `data/resumes/` volume + DB | Highly sensitive. Stored unencrypted at the application layer: use encrypted volumes / disk encryption. |
| Applications, match scores, recommendations, learning plans | DB | |
| Chat messages | `chat_threads`, `chat_messages` | Visible to the two participants only. Not end-to-end encrypted. |
| AI assistant conversations | `assistant_*` | **Prompts (including profile/job context) are sent to Google Gemini** to produce answers - disclose this in the privacy notice. |
| Auth tokens (hashed), lockout counters | `refresh_tokens`, `one_time_tokens`, `users` | Purged by `scripts/ops/purge_expired.py`. |
| Logs | stdout | Contain request ids, paths, error codes. Passwords, tokens, API keys and message bodies are not logged. |

## User rights implemented
- **Access / portability**: `GET /api/v1/account/export` (also "Download my data" on the Account page) returns the user's data as JSON.
- **Rectification**: `PATCH /api/v1/account/profile` and the Account page.
- **Erasure**: `POST /api/v1/account/delete` (password + typing DELETE). Removes the user, profile, resumes (files and rows), applications, matches, recommendations, learning plans, assistant conversations and chat threads. Recruiters' job postings and applications to them are removed too. Administrators cannot self-delete.
- **Limits**: backups keep deleted data until they expire (`RETAIN_DAYS`, default 14) - state this in the policy. Chat history the *other* party already read is deleted for both sides. Data already sent to Gemini is governed by Google's terms.

## Retention (decisions the operator must make)
The software keeps account data until the user deletes it. It does **not** auto-delete inactive accounts, old resumes, or old
assistant conversations. Recommended: define periods (e.g. delete inactive accounts after N months with prior email notice) and
implement them as scheduled jobs; `purge_expired.py` is the pattern to follow.

## Security controls relevant to privacy
Role-based access plus ownership checks (other people's records return 404), recruiters see only applicants to their own jobs,
rate limiting, account lockout, rotating refresh tokens, strict security headers, upload size/type validation, no secrets in logs.
