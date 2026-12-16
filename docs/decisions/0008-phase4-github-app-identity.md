# 0008 Phase 4.5: GitHub App identity

Result: IssuePilot can authenticate to GitHub as its own App. It signs a short-lived JWT with the app's private key, exchanges it for an installation access token, caches that token, and uses it for read-only API calls. A manual check against a sandbox repository returned the app's name and the installed repository, and a second call reused the cached token. Nothing is written to GitHub yet; labels and comments come in 4.6.

1. **Why a GitHub App.** A personal access token acts as the developer, usually reaches every repository the developer can, and is long-lived. An App has its own identity, is installed on chosen repositories with only the permissions ticked (Issues read and write, Metadata read), and does its daily work with a token that expires after one hour.

2. **Setup.** `PyJWT[crypto]==2.15.1` in `requirements.txt` (the `crypto` extra brings in `cryptography`, needed for RS256). `GITHUB_APP_CLIENT_ID` and `GITHUB_APP_PRIVATE_KEY_PATH` are read through `github_app_client_id()` and `github_app_private_key_path()` in `services/common/config.py`; both are listed in `.env.example`. The key file lives in `secrets/`, and `/secrets/` and `*.pem` are in `.gitignore`.

3. **The JWT.** `make_app_jwt` in `services/github/auth.py` signs with RS256. Claims: `iss` is the app's client ID (GitHub's recommendation), `iat` is 60 seconds before now so a local clock that runs slightly fast does not produce a token from the future, and `exp` is 540 seconds after now, under GitHub's 10 minute cap. The JWT can only act on the app itself (`GET /app`, finding an installation, requesting an installation token).

4. **The installation token.** `POST /app/installations/{id}/access_tokens` with the JWT as a Bearer header returns a token that expires after one hour. All repository work uses this token. It is requested without narrowing to specific repositories or permissions, so it carries everything the installation was granted.

5. **Cache.** `GitHubApp` keeps one token per installation id in memory, with the expiry time GitHub reports. A token is treated as stale 5 minutes before it expires (a placeholder, not measured). The clock is a constructor argument so tests move time without waiting. A 401 on an ordinary call drops the cached token and retries once with a new one; a second 401 raises `GitHubError`. `token_requests` counts exchanges, and the manual check uses it to show the second call did not fetch a new token.

6. **Key handling.** The key text is read once when the client is created, held in memory and never logged. A missing file or an invalid key raises an error that names the file path or says the key is invalid, without echoing key text; the second case uses `raise ... from None` so the original exception cannot carry it along. Tests generate throwaway RSA keys.

7. **Headers.** Every request sends `Accept: application/vnd.github+json` and `X-GitHub-Api-Version: 2026-03-10`, the version GitHub's documentation showed as current; the manual check against the live API succeeded with it.

