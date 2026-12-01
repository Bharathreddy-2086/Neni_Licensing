OMES Access Estate Review - Portable Windows Package

No Python, Java, or Node.js installation is needed on the target computer.

1. Extract the ZIP to a writable folder.
2. Open PowerShell in the extracted folder.
3. Run this command, replacing the folder with the location of your MDB/ACCDB files:

   powershell -ExecutionPolicy Bypass -File .\tools\run_portable_windows.ps1 -EstateRoot 'D:\agency-data\access'

To scan the bundled sample estate instead, omit -EstateRoot.
The app scans the selected folder at startup and stores its catalog under app\output.
On first startup, OMES installs the pinned jetdb CLI into app\output\tools\jetdb. Internet
access to GitHub releases and write access to app\output are required for this first install.
When running in the browser, use Select folder to upload and scan another folder. Uploaded
database files remain under app\output\databases; reports and the catalog remain under
app\output.
Open http://127.0.0.1:8080/ in a browser. Press Ctrl+C in PowerShell to stop it.

Sign in using company SSO or a configured OMES administrator account. Production startup
requires either a complete OIDC configuration or OMES_ADMIN_USERNAME plus
OMES_ADMIN_PASSWORD_HASH, and always requires OMES_SESSION_SECRET. To create a local admin
password hash (the password is not echoed), run:

   runtime\python\python.exe tools\bootstrap_admin.py

Store the printed values in a protected environment file; do not commit or email the session
secret or password hash. Production cookies are Secure by default, so serve OMES over HTTPS.

Company SSO (OIDC)
For company onboarding, use a standards-based OIDC identity provider. Authentik and Keycloak
are open source with no per-user license fee when self-hosted; hosting, domain/TLS, backups,
monitoring, upgrades, and security operations may still cost money and staff time.
An existing company OIDC provider can also be used. Create a confidential OIDC web client
with redirect URI https://omes.example.com/api/auth/oidc/callback and scopes openid, email,
profile. Configure the provider to include a `groups` claim in validated userinfo.

Set these protected environment values on the OMES server:

   OMES_OIDC_DISCOVERY_URL=https://id.example.com/application/o/omes/.well-known/openid-configuration
   OMES_OIDC_CLIENT_ID=<client-id>
   OMES_OIDC_CLIENT_SECRET=<client-secret>
   OMES_OIDC_REDIRECT_URI=https://omes.example.com/api/auth/oidc/callback
   OMES_OIDC_GROUP_CLAIM=groups
   OMES_OIDC_ADMIN_GROUPS=omes-admins
   OMES_OIDC_OPERATOR_GROUPS=omes-operators
   OMES_OIDC_VIEWER_GROUPS=omes-viewers

Set OMES_SESSION_SECRET to a random secret of at least 32 characters. Production cookies are
always Secure and require HTTPS. Production should use a valid TLS certificate, reverse proxy,
and restricted network access.
The provider's group claim must contain one of the configured group names; ungrouped users
are denied. Admins can view license status, operators can scan and review, and viewers are
read-only. Attribute owner decisions are taken from the authenticated identity, not the
review form's reviewer text. To onboard someone, invite/create their account in the identity
provider and add them to the appropriate OMES group; OMES has no separate password database
for SSO users.

After signing in as an OMES administrator, use **SSO setup** in the navigation to enter the
discovery URL, client ID/secret, callback, and role groups. The form tests provider discovery
before saving. Its client secret is encrypted at rest in OMES_DATA_DIR/auth-settings.enc
using OMES_SESSION_SECRET; keep that session secret stable and back it up securely with the
data volume. If OIDC environment variables are already set, they take precedence and the UI
is read-only. Add new people in the identity provider, not in the OMES database.

The portable bundle includes pinned Authlib/HTTPX OIDC dependencies. Do not configure an
identity-provider client secret in frontend code or commit it to source control.

For company onboarding and the required one-deployment-per-company data-isolation model,
see COMPANY_ONBOARDING.md.

For local development on loopback only, explicitly set OMES_ENV=development before launching.
The test login is username dev and password dev. This login is disabled in production. To
also bypass trial metering for local testing, explicitly set OMES_DEV_FULL_ACCESS=1. The
portable launcher rejects developer full access on non-loopback binds.

For deployment to other users or networks, use HTTPS and restrict network access with an
approved private proxy, VPN, and security-group rules. Do not expose the app directly to the
public internet; use an identity-aware proxy or add an organization identity provider before
enabling multi-user company access.

Licensing
The first scan starts a 24-hour trial. The trial permits scanning two distinct database
contents, identified by SHA-256; scanning the same bytes from another path does not use
another slot. Re-scanning either known database is allowed after both slots are used, but a
third distinct database is denied. The meter is shared by every account using this OMES
installation; creating another local user does not create another trial. Trial usage is stored
in the SQLite catalog under OMES_DATA_DIR. The /api/license endpoint reports current usage.

Paid licenses are offline RSA-SHA256 signed JSON claims. Keep the vendor private key outside
the application and customer machines. Generate a key pair on a secured vendor workstation:

   openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out omes-license-private.pem
   openssl pkey -in omes-license-private.pem -pubout -out omes-license-public.pem

Issue a license (OpenSSL is required on the issuing workstation):

   runtime\python\python.exe tools\issue_license.py --customer "Company" --license-id "LIC-001" --expires-at "2027-12-31T23:59:59+00:00" --database-limit 100 --private-key omes-license-private.pem --output company-license.json

Install the public key and signed license outside the application package, then configure
OMES_LICENSE_PUBLIC_KEY_FILE and OMES_LICENSE_FILE before launching OMES. Use --unlimited
instead of --database-limit for an unlimited database-count entitlement. Do not copy the
private key to an EC2 instance, customer installation, source repository, or app archive.

For developer testing only, set OMES_ENV=development and OMES_DEV_FULL_ACCESS=1 before
launching the portable script with its default loopback bind address. This is a local
full-access test mode, not a login account; no shared dummy credentials are shipped. The
launcher rejects this mode when bound to a non-loopback address. Do not enable it in EC2 or
production.

This self-hosted, offline trial meter has no recurring licensing-service cost, but it is not
tamper-proof against a customer who controls the host: deleting/restoring the catalog,
changing the system clock, or modifying the application can reset or bypass local checks.
Preventing resets across accounts, installations, or host owners requires a remotely
authoritative activation/reservation service (for example, account-bound entitlements with
server-side database-hash reservations); that service has operating cost and cannot be
enforced by a purely offline app. Licensing is also not user authentication; protect network deployments
with an authenticated proxy/VPN and restrict direct API access.

For EC2, mount a persistent EBS volume and set OMES_DATA_DIR to its mounted directory
before starting the API, for example OMES_DATA_DIR=/mnt/omes-data. Uploaded databases,
the SQLite catalog, VBA exports, and generated reports/results are stored there. Keep the
SQLite catalog on EBS or another filesystem with reliable file locking; do not put the
live SQLite database on S3. S3 can be used separately for backups or exported reports.
On first startup, OMES downloads the platform-matched jetdb v0.4.0 CLI into
OMES_DATA_DIR/tools/jetdb after verifying its published SHA-256 digest. The instance needs
outbound HTTPS access to GitHub releases and write permission for OMES_DATA_DIR. To manage
the binary yourself, install jetdb-cli 0.4.0 and set JETDB to its executable path.

To scan a network share from EC2, mount it on the instance before starting OMES, grant the
OMES service account read/traverse permission, and set OMES_ALLOWED_ESTATE_ROOTS to the
mounted root, for example /mnt/agency-share. Enter that server-side mount path in Discovery
jobs. A drive letter or path visible only on a user's computer cannot be scanned directly
by EC2; use Select local folder to upload a copy instead.