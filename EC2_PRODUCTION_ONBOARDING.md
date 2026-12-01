# OMES Company Production Onboarding on EC2

This runbook deploys one OMES instance for one company, lets staff sign in through company SSO, and lets them upload Access database files from their own computers. It assumes Ubuntu Server 24.04 LTS, an EBS data volume, Nginx, and HTTPS.

Read every **Stop and check** note before running commands. Replace values such as `<company-domain>` and `<device>` with your real values. Never paste passwords, private keys, or client secrets into a ticket or source file.

## What “free” means

- Authentik/Keycloak are open-source identity-provider options without a per-user software fee under their respective licenses; Let's Encrypt certificates are free. Using the company's existing IdP avoids operating another identity service. **Do not assume OMES has an unlimited free production entitlement:** this build's built-in trial is limited as described below, and larger/ongoing scans need an appropriate OMES license.
- AWS is not guaranteed to be free. EC2, EBS, public IPv4, data transfer, backups, DNS/domain registration, and support can cost money. AWS Free Tier/credits depend on account eligibility, offer terms, region, and usage. Check the Billing console and create a budget alert before launching.
- The built-in OMES trial is **24 hours and two distinct database contents**. This is for a small evaluation, not a full-company estate scan. Exact copies share a slot. The current scanner can reserve a slot before discovering that a file is unreadable, so verify your pilot files first. Do not set `OMES_DEV_FULL_ACCESS=1` or `OMES_ENV=development` on an Internet-facing system.
- A company can avoid a separate SSO software subscription by using its existing OIDC identity provider, or by self-hosting an open-source provider. Self-hosting still needs compute, storage, updates, backups, TLS, and an administrator.

## Deployment shape

Use one OMES deployment and one persistent data volume per company. The app uses a local SQLite catalog and must run as one Uvicorn process. Do not run multiple workers, app replicas, or companies against the same `OMES_DATA_DIR`.

Recommended public URLs:

- OMES: `https://omes.<company-domain>`
- Self-hosted Authentik, only if needed: `https://sso.<company-domain>`

Users open the OMES HTTPS hostname from any computer. **Select local folder** uploads a copy of the selected `.mdb`/`.accdb` files to EC2; it does not give EC2 access to the user's C: drive or mapped network drive. A share mounted on EC2 can instead be scanned by its server path.

## 1. Prepare accounts and names

1. Confirm the company authorizes this service and identifies the data owner, system administrator, SSO administrator, and retention policy.
2. Obtain a DNS name the company controls. Create `omes.<company-domain>`. If using self-hosted Authentik, also create `sso.<company-domain>`.
3. Decide whether staff will upload local folders, scan an authorized share mounted on EC2, or use both.
4. Decide how the company will pay for/cover infrastructure. A personal AWS Free Tier account is not a production ownership or billing plan.
5. In AWS, enable MFA for the root account, do not use root for daily work, and use an IAM Identity Center/least-privilege administrator. Set a monthly AWS Budget and email alert. Review AWS's current free offer and public IPv4 pricing before proceeding.

Official references: [AWS EC2 getting started](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/EC2_GetStarted.html), [AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html), [AWS Free Tier](https://aws.amazon.com/free/), and [AWS public IPv4/EIP pricing](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/elastic-ip-addresses-eip.html).

## 2. Create the EC2 instance and network rules

In the AWS Console:

1. Open **EC2 → Instances → Launch instances**.
2. Name it for the company and purpose, for example `omes-company-prod`.
3. Select the current Ubuntu Server 24.04 LTS AMI. Select an architecture supported by your software bundle; the bundled JetDB installer supports x86-64 and ARM64 Linux. Check the instance type and memory against expected database sizes and simultaneous user activity. Do not size production from the tiny demo estate alone.
4. Create or select an SSH key pair. Download the private key once and store it in the company-approved secrets store. Never email it or place it in the OMES archive.
5. Use a public subnet if users must reach this host directly. For a production name, allocate and associate an Elastic IP, then point DNS to it. AWS charges for public IPv4 addresses; a normal auto-assigned public IP can change after stop/start.
6. Create a dedicated security group with only these inbound rules:
   - SSH TCP 22: **your administrator/VPN CIDR only**, not `0.0.0.0/0` or `::/0`.
   - HTTP TCP 80: public only if you use HTTP-01 certificate validation and redirect users to HTTPS.
   - HTTPS TCP 443: the company users' networks, or public if this is an Internet-facing service.
   - Do **not** add ports 8080 (OMES), 9000/9443 (Authentik), PostgreSQL, or Docker ports to public ingress.
7. Keep outbound HTTPS available for OS/package updates and the first verified JetDB download. Restrict outbound access further only after testing all required destinations.
8. Create a separate encrypted EBS General Purpose SSD (`gp3`) data volume in the same Availability Zone as the instance. Choose its size from the estimated total uploaded databases, catalog, generated exports, and backups. OMES rejects uploads when free space would fall below 2 GiB. Keep growth headroom.
9. Attach the EBS volume to the instance. Do not place the live SQLite catalog on S3.

AWS references: [EC2 launch/connect](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/EC2_GetStarted.html), [EBS format and mount](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ebs-using-volumes.html), [EBS volume types](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ebs-volume-types.html).

## 3. Connect and mount the EBS data volume

Connect from an administrator computer. For the Ubuntu AMI, the SSH login is usually `ubuntu`; verify the AMI's documented login name.

```bash
ssh -i <private-key-file.pem> ubuntu@<elastic-ip-or-public-dns>
```

On the EC2 host, identify the new disk by size and filesystem. Do not guess its device name:

```bash
lsblk -o NAME,SIZE,FSTYPE,UUID,MOUNTPOINTS
sudo file -s /dev/<candidate-device>
```

**Stop and check:** match the candidate to the EBS volume in the AWS Console. If it already has a filesystem or data, do not format it. Only if it is the brand-new, confirmed-empty volume, format it (example uses ext4):

```bash
sudo mkfs -t ext4 /dev/<confirmed-empty-device>
```

Mount it at `/var/lib/omes` and record its UUID/type:

```bash
sudo mkdir -p /var/lib/omes
sudo mount /dev/<confirmed-device> /var/lib/omes
sudo blkid /dev/<confirmed-device>
df -h /var/lib/omes
```

Make it mount after reboot. Use the actual UUID and filesystem type from `blkid`:

```bash
sudo cp /etc/fstab /etc/fstab.before-omes
sudoedit /etc/fstab
```

Add one line, replacing both placeholders:

```fstab
UUID=<actual-volume-uuid> /var/lib/omes ext4 defaults,nofail 0 2
```

Verify the entry before continuing:

```bash
sudo mount -a
mountpoint /var/lib/omes
df -h /var/lib/omes
```

The `mountpoint` command must report `/var/lib/omes`. If it does not, stop and repair the mount before installing OMES. The installer intentionally refuses to use a data path that is not a mounted volume.

## 4. Prepare the company's database source

### If staff upload from their own computers

No network share is required. The installer still requires an allowlisted server-side directory. Create an empty directory on the EBS data volume for this purpose:

```bash
sudo install -d -o ubuntu -g ubuntu -m 0750 /mnt/omes-company
```

The OMES installer creates the `omes` service account but does not automatically change this existing directory's permissions. Before running the installer, set it readable/traversable by that service account after the account exists; the installer checks access. Easiest safe sequence is to create the account through the installer only if already known, but because it validates the root during install, create it explicitly first:

```bash
sudo groupadd --system omes
sudo useradd --system --gid omes --home-dir /var/lib/omes --no-create-home --shell /usr/sbin/nologin omes
sudo chown omes:omes /mnt/omes-company
sudo chmod 0750 /mnt/omes-company
```

The installer detects and reuses this account. The selected folder will be uploaded to `/var/lib/omes/databases`; a local Windows drive is never mounted or browsed directly by EC2.

### If OMES scans an authorized share mounted on EC2

Have the company's storage administrator mount only the approved share at `/mnt/omes-company`. Configure the share to mount at boot, and give the `omes` service account read and directory-traverse permission without write permission to source data. For NFS/SMB, use your company's approved mount instructions and secret handling; do not put share passwords in command history. Verify access after the `omes` account exists:

```bash
sudo -u omes test -r /mnt/omes-company
sudo -u omes test -x /mnt/omes-company
findmnt /mnt/omes-company
```

Both `test` commands should succeed. If the share is mounted after OMES starts, restart the service after confirming the mount.

## 5. Package and transfer OMES

On the trusted build computer, use the reviewed project version that contains the current JetDB metadata adapter and updated installer. Do not upload `.env` files, private keys, license private keys, customer data, or another company's catalog.

From the project root on a Linux/WSL/Git Bash build host, create a release archive:

```bash
tar -czf omes-release.tar.gz \
  --exclude=.git --exclude=.venv --exclude=runtime \
  --exclude=app/output --exclude=app/sample_estate \
  --exclude=app/vba_exports --exclude=tests \
  --exclude='*.pem' --exclude='*.key' \
  .
```

Transfer it using the administrator's SSH key:

```bash
scp -i <private-key-file.pem> omes-release.tar.gz ubuntu@<elastic-ip-or-public-dns>:/tmp/
```

On EC2, unpack it into a clean release directory and check that the required files are present:

```bash
mkdir -p ~/omes-release
 tar -xzf /tmp/omes-release.tar.gz -C ~/omes-release
cd ~/omes-release
test -f tools/install_ec2_ubuntu.sh
test -f app/review/api.py
test -f app/discovery/jetdb_metadata.py
```

If any `test` command fails, stop: this archive is incomplete. Keep the release archive's checksum and source revision in the company's change record.

## 6. Install OMES as a restricted service

Choose the correct estate root. Use `/mnt/omes-company` for either the mounted share or the empty upload-only directory above. Run:

```bash
sudo env \
  OMES_INSTALL_DATA_DIR=/var/lib/omes \
  OMES_INSTALL_ESTATE_ROOT=/mnt/omes-company \
  bash tools/install_ec2_ubuntu.sh
```

The installer installs the required system packages and pinned Python dependencies, copies the app to `/opt/omes`, creates `/etc/omes/omes.env`, prompts for the initial local administrator, installs the systemd service, and starts it. Enter the administrator password only at the prompt; it must be at least 12 characters. The password itself is not written to the environment file; a hash is stored there.

The first service start downloads the pinned JetDB release and checks its SHA-256 digest. If it fails, do not disable verification or download a random binary. Check outbound HTTPS, EBS free space, and service logs.

Verify installation:

```bash
sudo systemctl status --no-pager omes
sudo journalctl -u omes -n 100 --no-pager
curl -fsS http://127.0.0.1:8080/api/health
sudo ls -ld /var/lib/omes /var/lib/omes/databases
sudo ls -l /etc/omes/omes.env
findmnt /var/lib/omes
df -h /var/lib/omes
```

The app must listen only on `127.0.0.1:8080`. The systemd unit is configured for one worker/process. Do not launch a second Uvicorn manually against this data directory.

## 7. Point DNS and configure HTTPS

1. In the company's DNS provider, create an `A` record for `omes.<company-domain>` pointing to the instance's Elastic IP. If using a self-hosted SSO host, create its `A` record too.
2. Wait for DNS to resolve. Check from your workstation:

   ```bash
   nslookup omes.<company-domain>
   ```

   The answer must be the intended Elastic IP.
3. On EC2, install Nginx and Certbot's Nginx plugin:

   ```bash
   sudo apt-get update
   sudo apt-get install -y nginx snapd
   sudo snap install --classic certbot
   sudo ln -sfn /snap/bin/certbot /usr/local/bin/certbot
   ```

   Use the official [Certbot Nginx instructions](https://certbot.eff.org/instructions?ws=nginx&os=ubuntufocal) if package availability differs on the chosen Ubuntu release.
4. Install the OMES proxy configuration using the real hostname:

   ```bash
   sudo sed 's/omes.example.com/omes.<company-domain>/g' \
     /opt/omes/deploy/nginx-omes.conf \
     | sudo tee /etc/nginx/sites-available/omes
   sudo ln -sfn /etc/nginx/sites-available/omes /etc/nginx/sites-enabled/omes
   sudo nginx -t
   sudo systemctl enable --now nginx
   sudo systemctl reload nginx
   ```

5. Issue and install the free Let's Encrypt certificate:

   ```bash
   sudo certbot --nginx -d omes.<company-domain>
   sudo certbot renew --dry-run
   ```

   Certbot should configure HTTPS and renewal. Keep TCP 80 available if using HTTP validation; users must use the HTTPS URL. Let's Encrypt certificates are free, but DNS/domain and AWS hosting can cost money.
6. Confirm the site works from a separate computer: open `https://omes.<company-domain>` and verify the browser shows a valid certificate. Do not tell staff to use `http://`, `:8080`, or an unencrypted public IP.

Official references: [Let's Encrypt getting started](https://letsencrypt.org/getting-started/) and [Certbot](https://certbot.eff.org/).

## 8. Choose the SSO provider

### Option A: Use the company's existing OIDC provider

This is the lowest-operations option if the company already operates an OIDC provider. Ask its identity administrator to create a confidential web client for OMES and include a group-membership claim named `groups` in UserInfo or the ID token. The client must use authorization code flow and PKCE S256.

The OMES callback is exactly:

```text
https://omes.<company-domain>/api/auth/oidc/callback
```

Register this exact URI; scheme, hostname, path, and trailing slash must match. Do not register a wildcard callback. Required scopes are `openid email profile`. OMES validates discovery and callback URLs as HTTPS in production.

### Option B: Self-host Authentik (open source)

Authentik can provide OIDC without a per-user license fee. It is an additional production service: maintain its database, secrets, upgrades, TLS, backups, and monitoring. Prefer a separate secured host for Authentik. If cost forces both services onto one EC2 instance, treat that as a smaller pilot with shared failure and resource risk; do not expose the container ports publicly.

Use the official [Authentik Docker Compose installation](https://docs.goauthentik.io/install-config/install/docker-compose/), [first steps](https://docs.goauthentik.io/install-config/first-steps/), and [reverse-proxy guide](https://docs.goauthentik.io/install-config/reverse-proxy/). This recipe assumes a separate Ubuntu 24.04 host named `sso.<company-domain>`. Authentik documents a minimum of 2 CPU cores and 2 GB RAM for Compose; choose more capacity for real usage. A separate host avoids sharing OMES's failure and resource limits. A self-hosted IdP is open-source software, but a second EC2 host and storage are not free.

1. In AWS, launch the separate Ubuntu host with an encrypted EBS-backed root volume sized for Docker images and Authentik's PostgreSQL data, an Elastic IP, and a DNS `A` record for `sso.<company-domain>`. Keep the root volume after instance termination only if your recovery policy calls for it; otherwise take encrypted backups/snapshots and test restoration. Its security group should allow SSH only from administrators, and TCP 80/443 for browser traffic and certificate issuance. Do not add public rules for 9000/9443, PostgreSQL, Redis, or Docker.
2. Connect by SSH, check the exact Ubuntu release, then install Docker Engine from its signed apt repository as described in [Docker's Ubuntu instructions](https://docs.docker.com/engine/install/ubuntu/). Do not use Docker's convenience installer for production. Verify:

   ```bash
   sudo systemctl enable --now docker
   sudo systemctl status --no-pager docker
   sudo docker compose version
   ```

3. Prepare the Authentik directory and obtain its official Compose file:

   ```bash
   sudo install -d -o root -g root -m 0750 /opt/authentik
   cd /opt/authentik
   sudo curl -fsSLo compose.yml https://docs.goauthentik.io/compose.yml
   sudo chmod 0644 compose.yml
   ```

4. Choose a specific supported Authentik release from its official [release notes](https://docs.goauthentik.io/releases/); do not use the deprecated `latest` tag. Create the Compose environment file with unique secrets. Replace `<exact-release-tag>` before running:

   ```bash
   sudo bash -c 'umask 077; printf "PG_PASS=%s\nAUTHENTIK_SECRET_KEY=%s\nAUTHENTIK_TAG=%s\n" \
     "$(openssl rand -base64 36 | tr -d "\n")" \
     "$(openssl rand -base64 60 | tr -d "\n")" \
     "<exact-release-tag>" > /opt/authentik/.env'
   sudo chown root:root /opt/authentik/.env
   sudo chmod 0600 /opt/authentik/.env
   ```

   Keep this file and encrypted EBS backups confidential. The official Compose file uses persistent Docker volumes for PostgreSQL and Authentik media; confirm their names with `sudo docker compose config --volumes` and include those volumes in the host's backup plan. Do not prune volumes as part of routine Docker cleanup.

   Review the official Compose file's Docker socket mount. If this Authentik installation will not manage Docker outposts, remove that mount before startup; the Authentik documentation warns that access to `/var/run/docker.sock` carries security risk. If an outpost feature requires it, follow Authentik's Docker Socket Proxy guidance instead of exposing unrestricted Docker control.

5. Before starting containers, edit the official Compose file's `server` port mappings. Bind HTTP only to loopback (`127.0.0.1:9000:9000`) and remove the public HTTPS container port mapping (`9443`) because Nginx terminates public TLS. Preserve the official service definitions, database, worker, volumes, health checks, and networks. Validate the rendered configuration and start:

   ```bash
   cd /opt/authentik
   sudo docker compose config
   sudo docker compose pull
   sudo docker compose up -d
   sudo docker compose ps
   sudo docker compose logs --tail=100 server worker
   sudo ss -lntp
   ```

   Confirm the host listener is `127.0.0.1:9000`, not `0.0.0.0:9000`, and there is no public listener on 9443. If the official Compose file's port syntax has changed, follow its current documentation and preserve this same loopback-only result.

6. Configure DNS and the Authentik Nginx virtual host. The following is the HTTP stage; Certbot will add HTTPS after DNS works. Open the map file in a root editor:

   ```bash
   sudoedit /etc/nginx/conf.d/00-authentik-websocket-map.conf
   ```

   Paste and save:

   ```nginx
   map $http_upgrade $connection_upgrade {
       default upgrade;
       '' close;
   }
   ```

   Open the virtual-host file:

   ```bash
   sudoedit /etc/nginx/sites-available/authentik
   ```

   Paste the following, replacing the hostname, then save:

   ```nginx
   server {
       listen 80;
       listen [::]:80;
       server_name sso.<company-domain>;
       client_max_body_size 20m;

       location / {
           proxy_pass http://127.0.0.1:9000;
           proxy_http_version 1.1;
           proxy_set_header Host $http_host;
           proxy_set_header X-Forwarded-Host $http_host;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection $connection_upgrade;
           proxy_read_timeout 300s;
           proxy_send_timeout 300s;
       }
   }
   ```

   Install the file, check the Nginx config, and request the certificate:

   ```bash
   sudo ln -sfn /etc/nginx/sites-available/authentik /etc/nginx/sites-enabled/authentik
   sudo nginx -t
   sudo systemctl reload nginx
   sudo certbot --nginx -d sso.<company-domain>
   sudo certbot renew --dry-run
   ```

   If OMES and Authentik share the same Nginx host, keep these as separate `server` blocks with distinct `server_name` values and certificates. Confirm Nginx sends the original host, HTTPS scheme, client-forwarding information, and WebSocket upgrade headers; Authentik ignores forwarded headers from untrusted proxy addresses.

7. Open `https://sso.<company-domain>/` and complete Authentik's initial administrator setup. Set up MFA for the IdP administrator. Configure SMTP only if the company needs Authentik to send invitations or recovery mail; without SMTP, administrators can create users and securely provide one-time setup instructions through the company's approved channel.
8. Keep Authentik updated from its official upgrade and release instructions. Back up its PostgreSQL volume and `.env` secrets; test restoring both. Restrict access to the Authentik admin UI according to company policy.

This guide intentionally does not generate an Authentik Compose file from scratch: use the maintained official file so the database, worker, server, volumes, health checks, and version-specific settings stay aligned. Review changes to its Docker port mappings before starting it.

## 9. Configure Authentik groups and the OMES OIDC client

In Authentik, log in as the Authentik administrator:

1. Create three groups under **Directory → Groups** with these exact names:
   - `omes-admins`
   - `omes-operators`
   - `omes-viewers`
2. Do not mark any group as an Authentik superuser group just to grant OMES access. OMES roles are mapped by the group-name claim; Authentik superuser privileges are unrelated and much broader.
3. Create a staff user, set an initial password through the supported Authentik flow, and add that user to exactly the required OMES group. Keep at least two controlled administrator identities in `omes-admins` to avoid lockout.
4. Go to **Applications → Applications → New Application**. Create an application named `OMES` with a clear slug, for example `omes`.
5. Choose **OAuth2/OpenID Connect** as provider type. Set the client type to confidential and use the authorization-code grant only. Do not use implicit flow. Enable/use PKCE S256 where the provider UI exposes that option. Select an asymmetric signing key (Authentik's generated certificate is suitable for a test deployment) so the OIDC discovery document publishes a usable JWKS endpoint.
6. Add a **strict** redirect URI equal to:

   ```text
   https://omes.<company-domain>/api/auth/oidc/callback
   ```

7. Save the application/provider. Copy the client ID and client secret into the approved password manager; do not put them in the release archive or a shell command.
8. Check the provider's default `profile` scope mapping. Authentik's default profile scope returns group names in a `groups` claim. If it has been customized, restore a `groups` list of exact group names in UserInfo. The OMES group claim field must be `groups`. Do not add a custom mapping unless the default is missing or filtered.
9. Restrict the Authentik application to the three OMES groups using an application binding, if desired. OMES itself rejects a sign-in when the account is not in one of the three configured role groups.

Authentik references: [Create an OAuth2 provider/application](https://docs.goauthentik.io/add-secure-apps/providers/oauth2/create-oauth2-provider/), [OIDC provider details](https://docs.goauthentik.io/add-secure-apps/providers/oauth2/), [property mappings and group claims](https://docs.goauthentik.io/add-secure-apps/providers/property-mappings/), [create groups](https://docs.goauthentik.io/users-sources/groups/manage_groups/), and [manage users/group membership](https://docs.goauthentik.io/users-sources/user/user_basic_operations/).

## 10. Connect OMES to SSO

1. Open `https://omes.<company-domain>` and sign in with the initial local admin account created by the installer.
2. Select **SSO setup**. Keep the browser page open until provider testing and saving finish.
3. For Authentik, fill in:
   - Provider: `Authentik`
   - OIDC discovery URL: `https://sso.<company-domain>/application/o/omes/.well-known/openid-configuration` (replace `omes` if you chose a different application slug)
   - Client ID: the value copied from the Authentik provider
   - Client secret: the confidential secret copied from the Authentik provider
   - Callback URL: keep the exact read-only URL shown by OMES
   - Group claim name: `groups`
   - Admin groups: `omes-admins`
   - Operator groups: `omes-operators`
   - Viewer groups: `omes-viewers`
4. Select **Test provider**. Continue only after OMES reports the provider issuer. If it fails, check DNS, the HTTPS certificate, the discovery URL, provider/client ID, outbound connectivity from EC2, and the callback URI.
5. Select **Save encrypted settings**. OMES stores the provider configuration encrypted under `OMES_DATA_DIR` using `OMES_SESSION_SECRET`, then signs out so the next sign-in uses company SSO.
6. Sign in using a test account in `omes-admins`. Verify the displayed role is `admin`, and that **SSO setup** is still available. Keep the second admin identity ready before inviting anyone else. Once OIDC is enabled, OMES disables local username/password sign-in; there is no local-password fallback. If all IdP admin accounts are lost or removed from the group, you can lock yourself out.

If you intentionally manage OIDC through environment variables instead of the admin UI, set **all** `OMES_OIDC_*` values in `/etc/omes/omes.env`, use the same exact HTTPS values, and restart `omes`. Environment variables take precedence and make the UI settings read-only. Do not mix half a provider configuration between environment and the UI.

## 11. Add company users

For each person:

1. Create/invite the account in the company identity provider, not in OMES. Configure the company's approved MFA and account-recovery policy in that provider.
2. Add the user to exactly the necessary group:
   - `omes-admins`: SSO administration and license visibility; keep membership very small.
   - `omes-operators`: scan authorized data and make review decisions.
   - `omes-viewers`: read-only inventory and details.
3. Share only `https://omes.<company-domain>` with the user. Explain that **Select local folder** uploads database copies to the company's EC2 storage. Users must not upload data unless the company has authorized the upload and retention.
4. To remove access, disable the account or remove it from all OMES groups in the identity provider. Existing OMES browser sessions last up to one hour, so removal may not invalidate an already-issued OMES session immediately; follow the company's incident process for urgent revocation.

## 12. Production acceptance checks

Run these checks before uploading company databases:

```bash
# On EC2: app responds locally and the persistent volume is mounted.
curl -fsS http://127.0.0.1:8080/api/health
findmnt /var/lib/omes
df -h /var/lib/omes
sudo systemctl is-active omes
sudo nginx -t
sudo certbot renew --dry-run

# From a separate workstation: protected API must not be public without a session.
curl -sS -o /dev/null -w '%{http_code}\n' https://omes.<company-domain>/api/databases
```

Expected unauthenticated API status is `401`. Then test through a browser:

- Admin can log in through SSO and configure SSO/licensing.
- Operator can scan only the allowlisted company source and save a review decision.
- Viewer can read inventory but cannot scan, upload, or save decisions.
- An account in no OMES role group is denied sign-in.
- Upload a company-approved, non-sensitive test database and verify the resulting inventory details and job status before starting a large import.
- Verify files marked `Not scanned: trial limit` are not mistaken for completed scans.
- Check `sudo journalctl -u omes -n 100 --no-pager` and Authentik logs for errors; do not copy secrets into the logs or this guide.

The EC2 security group must still deny public access to TCP 8080, 9000, 9443, and database ports. Verify after every firewall or Docker change.

## 13. Backups, updates, and normal operations

- Back up `/var/lib/omes` (catalog, uploads, encrypted OIDC settings, reports, and license meter) and `/etc/omes/omes.env` using company-approved encryption and retention. Keep the session secret with the backup: losing or changing it makes encrypted OIDC settings unreadable and invalidates sessions.
- Take EBS snapshots using the company's backup policy. For consistent SQLite backups, stop OMES briefly or use a tested SQLite backup procedure; do not copy a live database file blindly. Test restoration to a separate volume before relying on backups.
- For service status and logs:

  ```bash
  sudo systemctl status --no-pager omes
  sudo journalctl -u omes -f
  sudo df -h /var/lib/omes
  ```

- Patch Ubuntu, OMES, Nginx, Docker/Authentik, and dependencies on a planned schedule. Test upgrades in a staging environment, take a backup, then upgrade and verify login, upload, scan, and restore paths.
- Keep one active OMES process per data directory. This app's SQLite catalog and process-local upload coordination are not configured for horizontal scaling.
- Do not expose confidential company data until the company has approved the security review, identity/MFA policy, data retention, monitoring, backups, recovery tests, and incident response plan.

## Current product and deployment limits

- OIDC groups provide roles inside one deployment; they do **not** create company data isolation. Separate companies require separate OMES deployments, data volumes, hostnames, identity-provider clients, and allowlists.
- The offline trial meter is local to the data directory and is not tamper-proof against the host owner. The 24-hour/two-distinct-database limit cannot be bypassed in production by enabling developer mode. Use only a valid OMES entitlement for larger or ongoing company scans.
- The current scanner may count an unreadable database against a trial slot because reservation happens before metadata extraction. A small pilot should use known-readable, non-sensitive files and verify outcomes. Do not promise that a complete estate scan is covered by the free trial.
- Uploads consume EBS space even when a file later cannot be scanned or is blocked by the trial limit. Keep storage alarms, retention rules, and adequate free-space headroom.

## Official references

- [OMES EC2 quick start](EC2_QUICKSTART.md)
- [OMES company isolation and roles](COMPANY_ONBOARDING.md)
- [Authentik Docker Compose install](https://docs.goauthentik.io/install-config/install/docker-compose/)
- [Authentik first steps](https://docs.goauthentik.io/install-config/first-steps/)
- [Authentik OAuth2/OIDC provider](https://docs.goauthentik.io/add-secure-apps/providers/oauth2/)
- [Authentik reverse proxy](https://docs.goauthentik.io/install-config/reverse-proxy/)
- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [AWS EBS volumes](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ebs-using-volumes.html)
- [AWS EC2 security groups](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-security-groups.html)
- [Let's Encrypt getting started](https://letsencrypt.org/getting-started/)
- [Certbot](https://certbot.eff.org/)
