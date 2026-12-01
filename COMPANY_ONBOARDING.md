# OMES Company Onboarding and Data Isolation

For a complete, step-by-step production EC2 and company SSO setup, follow [EC2_PRODUCTION_ONBOARDING.md](EC2_PRODUCTION_ONBOARDING.md). The shorter [EC2_QUICKSTART.md](EC2_QUICKSTART.md) covers the persistent EBS volume, company share mount, browser uploads, HTTPS, and first administrator setup.

## Important isolation boundary

The current OMES catalog is **single-company per deployment**. It does not have a tenant/company identifier on inventory rows, jobs, upload folders, saved decisions, or license records. OIDC groups control roles inside one deployment; they do not partition companies from one another.

For multiple companies, provision **one isolated OMES deployment per company**. Do not put companies in separate OIDC groups on one shared OMES instance and assume their data is isolated. The current build does not provide that guarantee.

Each company deployment must have its own:

- OMES process or container and company-specific hostname.
- `OMES_DATA_DIR` on a separate persistent volume. This contains the SQLite catalog, uploads, reports, OIDC configuration, and local license metering.
- `OMES_SESSION_SECRET`, OIDC client ID/secret, callback registration, and role groups.
- `OMES_ALLOWED_ESTATE_ROOTS` restricted to that company's source mounts.
- Network access policy and administrative access.

Use a dedicated VM/container and volume per company for the strongest straightforward boundary. Do not share an OMES SQLite catalog or data directory between companies. The current SQLite catalog is intended for one OMES process/deployment; do not run multiple app replicas against the same SQLite file.

Run one Uvicorn worker/process per OMES data directory. Upload admission locks are process-local, and SQLite WAL is not a supported multi-host shared database. If higher availability or multiple workers are required, migrate the job, licensing, upload quota, and tenant data to a server database and shared coordination service before scaling out.

## Roles and company user onboarding

OMES supports three OIDC group-mapped roles within a deployment:

- `admin`: manage OIDC setup and license status; scan and review.
- `operator`: scan databases and make review decisions.
- `viewer`: read-only inventory access.

To onboard a user, an administrator creates or invites the user in the company's identity provider and adds them to the appropriate group. An ungrouped user is denied. OMES does not create identity-provider accounts.

For a hosted OIDC provider, register a confidential web client with:

- Authorization-code flow enabled.
- Scopes `openid email profile`.
- PKCE method `S256`.
- A groups claim included in the ID token or UserInfo response.
- Exact redirect URI `https://<company-omes-host>/api/auth/oidc/callback`.

For a self-hosted provider such as Authentik or Keycloak, the software may have no per-user license fee, but company hosting, TLS, backups, updates, monitoring, and security operations still need to be provided.

## Deploy a company instance

1. Provision an isolated VM/container and a dedicated persistent data volume for the company.
2. Mount only that company's database source share. Ensure the OMES service account has the least read/traverse permission it needs.
3. Set `OMES_DATA_DIR` to the company's persistent volume path.
4. Set `OMES_ALLOWED_ESTATE_ROOTS` to only the mounted roots that company is authorized to scan.
5. Put OMES behind HTTPS with a valid certificate. Restrict direct API access with security-group/firewall rules; expose only the HTTPS proxy or load balancer.
6. Configure a separate OIDC confidential client for this company. A company-specific client makes callback registration, secret rotation, group assignment, and incident response easier.
7. In the OMES admin SSO setup page, enter the provider discovery URL, client ID and secret, callback URI, group claim, and the company's admin/operator/viewer groups. Use **Test provider**, then **Save encrypted settings**.
8. Create the three role groups at the identity provider. Add the company's OMES administrators and operators. Users not assigned to a configured group must not get OMES access.
9. Have one user from each role sign in and verify the resulting access before importing company data.
10. Enter the server-side mounted source path in Discovery jobs. A path selected in a user's browser is uploaded to this company's OMES instance; it is not a remote scan of the user's drive.

Default resource controls allow one active scan per instance and up to 100,000 Access files per scan. The EC2 installer configures up to 100 uploaded files and 10 GiB aggregate upload storage for the instance, with a 4 GiB per-file limit and 2 GiB free-space reserve; per-folder limits default to 100 files and 10 GiB. Tune with `OMES_MAX_CONCURRENT_SCANS`, `OMES_MAX_FILES_PER_SCAN`, `OMES_UPLOAD_MAX_FILE_BYTES`, `OMES_UPLOAD_MAX_FOLDER_BYTES`, `OMES_UPLOAD_MAX_FILES_PER_FOLDER`, `OMES_UPLOAD_MAX_TOTAL_BYTES`, `OMES_UPLOAD_MAX_FILES`, `OMES_MIN_FREE_DISK_BYTES`, and `OMES_MAX_OPEN_UPLOADS` after measuring the instance size. Configure reverse-proxy rate limits and request timeouts as an additional boundary.

## Secrets and encrypted settings

The setup page encrypts the OIDC client secret in `OMES_DATA_DIR/auth-settings.enc` using `OMES_SESSION_SECRET`. Keep that secret stable, protect it with the platform's secret manager or an access-controlled environment file, and back it up separately. If the session secret is lost or rotated, saved OIDC configuration cannot be decrypted; configure OIDC again.

Environment variables override values saved through the UI. Do not set only some `OMES_OIDC_*` variables unless intentionally managing the entire configuration through the environment. Keep client secrets, session secrets, license files, and private signing keys out of source control, browser code, logs, and support tickets.

The `dev` / `dev` login and `OMES_DEV_FULL_ACCESS=1` are for loopback development only. Never enable them on a company-facing bind or production deployment.

## Per-company acceptance checks

Before a company starts scanning, verify:

- An unauthenticated request to `/api/databases` returns `401`.
- A user without an OMES group is denied sign-in.
- An `omes-viewers` user can read inventory but receives `403` for scan, upload, and decision-write routes.
- An `omes-operators` user can scan only the paths allowed to this deployment and can review records.
- An `omes-admins` user can administer OIDC and view licensing status.
- The OIDC callback host matches the HTTPS hostname exactly.
- The company's mounted share is readable by the OMES service and no other company's share is mounted into this deployment.
- The catalog, uploads, reports, VBA exports, and license/trial state all reside under that company's dedicated `OMES_DATA_DIR`.
- A new test scan returns only that company's files and does not change another company's instance.

## Current limitations

This guide's per-company separation is enforced operationally by separate deployments and storage, not by application-level multitenancy. A shared multi-company instance is not safe for confidential cross-company data. The local offline trial meter can be reset by a host owner; resistance to deliberate trial resets requires a remote licensing authority. OIDC access control also does not replace a security review, patching, backups, monitoring, incident response, or organization-required MFA policies.
