# Logins: email + password and Google

## How it works

- **Users** live in the `users` table in your own Postgres. Passwords are stored as
  **argon2id hashes**, never as text: we can check a password, but nobody (you
  included) can read it back.
- **Sessions.** Logging in creates a random 256-bit token. The browser keeps it in an
  `HttpOnly`, `Secure`, `SameSite=Lax` cookie called `session`; the database keeps only
  its SHA-256 hash in the `sessions` table. Logging out deletes the row, so that
  cookie stops working at once. Sessions last 30 days.
- **Protected API.** Every `/api/decks` and `/api/cards` route answers `401` without a
  valid session. `/api/health` stays public so Jenkins' smoke test still works.
- **Rate limits.** 5 wrong passwords for one email in 15 minutes locks that email for
  15 minutes; 30 login/sign-up attempts from one IP in 15 minutes locks that IP. The
  counts are kept in memory, which is fine with `max_replicas = 1`.
- **Admin.** The account whose email equals `ADMIN_EMAIL` becomes admin, but **only
  after signing in with Google**, because Google proves you own the address. Anyone
  can type your email into the sign-up form; that never makes them admin.
- **Google + password on one email.** If an email/password account exists and the
  same address later signs in with Google, they become one account and the old
  password is removed (it was never proven to belong to the owner). From then on,
  use Google for that account.

Code: `backend/app/auth.py` (routes), `backend/app/security.py` (hashing, sessions,
rate limits), `backend/app/config.py` (settings). Tests: `backend/tests/test_auth.py`.

## Create the Google OAuth client (once, ~10 minutes)

1. Open <https://console.cloud.google.com/>, create a project called `flashcard`
   (top bar, project picker, **New project**).
2. **APIs & Services → OAuth consent screen** (also called **Google Auth Platform**):
   - App name `Flashcards`, your email as support and developer contact.
   - Audience: **External**.
   - Scopes: `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`.
     These are "non-sensitive", so Google needs no review.
   - While the app is in **Testing**, only the test users you list can sign in. Add
     your own Gmail there. Press **Publish app** when you want anyone to sign in.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**:
   - Application type: **Web application**, name `flashcard-web`.
   - **Authorised redirect URIs** (must match exactly):
     - `http://localhost:8000/api/auth/google/callback`
     - `https://app.mertrasna.com/api/auth/google/callback`
   - Leave "Authorised JavaScript origins" empty; our flow runs on the server.
4. Google shows a **Client ID** and **Client secret**. Treat the secret like a password:
   put it only in the two git-ignored files below, never in Git, chat or Jenkins logs.
   If it leaks, open the client in Google Cloud and add a new secret, then delete the old one.

## Local (docker compose)

In `.env` (git-ignored):

```
ADMIN_EMAIL=you@gmail.com
GOOGLE_CLIENT_ID=1234-abc.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=...
```

`docker compose up --build`, open http://localhost:8000, press **Continue with Google**.

## Azure (Terraform)

In `infra/terraform.tfvars` (git-ignored):

```hcl
admin_email          = "you@gmail.com"
google_client_id     = "1234-abc.apps.googleusercontent.com"
google_client_secret = "..."
```

```bash
cd infra
terraform plan    # expect: container app updated in place, a new secret and env vars
terraform apply
```

Terraform stores the secret as a **Container App secret** (encrypted by Azure) and
hands it to the app as the `GOOGLE_CLIENT_SECRET` environment variable. It also ends
up in the Terraform state, which is why the state lives in your private storage account.
Jenkins doesn't need any of these values: `az containerapp update --image` keeps them.

## Handy checks

```bash
curl -i https://app.mertrasna.com/api/decks          # 401 when logged out
curl https://app.mertrasna.com/api/auth/config       # {"google_enabled":true}
```

To see users: connect with psql and run `SELECT id, email, role, email_verified FROM users;`.
