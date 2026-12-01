# OMES on EC2: Company Quick Start

For the full production runbook, including Authentik/enterprise OIDC onboarding, user roles, security checks, backups, and the trial limits, see [EC2_PRODUCTION_ONBOARDING.md](EC2_PRODUCTION_ONBOARDING.md).

This setup gives one company a private OMES website, its own persistent catalog/uploads, browser folder upload, and scans of company shares mounted on the EC2 instance. It uses Ubuntu 24.04 LTS, one OMES process, SQLite on EBS, and HTTPS in front of the app.

## What the browser can access

- **Folder on a user's computer:** the user selects it in OMES. The browser uploads `.mdb` and `.accdb` files to this company's OMES instance, which then scans the uploaded copy. The browser cannot give EC2 direct access to a user's drive or mapped network share.
- **Company share mounted on EC2:** the system administrator mounts the authorized share on the instance. OMES scans its server path after it is added to `OMES_ALLOWED_ESTATE_ROOTS`.

Local folder selection depends on the browser supporting directory upload. For a managed browser where that control is unavailable, mount the company share on EC2 and use its server path instead.

Keep one deployment and one data volume per company. This release is not a multi-company tenant platform.

## One-time setup

1. Launch **Ubuntu Server 24.04 LTS** on EC2. Assign a DNS name such as `omes.company.example`. In the security group, allow SSH only from administrator IPs and allow inbound TCP 80/443 for certificate issuance and HTTPS. Do not expose port 8080.
2. Attach a dedicated EBS volume for OMES data. Identify its device with `lsblk -f`, format it only if it is a new empty volume, mount it at `/var/lib/omes`, and add its UUID to `/etc/fstab` so it returns after reboot. Example after the filesystem exists:

  ```bash
  sudo mkdir -p /var/lib/omes
  sudo mount /dev/nvme1n1 /var/lib/omes
  sudo blkid /dev/nvme1n1
  ```

  Put the reported UUID and filesystem type in `/etc/fstab` with `nofail`, then verify with `sudo mount -a`. Do not format a volume containing data. Keep the live SQLite catalog on this EBS-backed filesystem, not S3.
3. Mount the company's authorized read-only database share at `/mnt/omes-company` before scanning. Grant the `omes` service account read and directory-traverse permissions. If the share is mounted later, restart the service after it is available.
4. Copy/extract the OMES project onto the instance, `cd` to the project root, and run:

   ```bash
   sudo OMES_INSTALL_DATA_DIR=/var/lib/omes \
     OMES_INSTALL_ESTATE_ROOT=/mnt/omes-company \
     bash tools/install_ec2_ubuntu.sh
   ```

   The installer installs Python 3, Java 17, pinned Python requirements, creates a restricted `omes` service account and systemd service, and interactively creates the first local administrator. The app binds only to `127.0.0.1:8080`. First startup downloads the pinned `jetdb` binary and verifies its SHA-256 digest; allow outbound HTTPS to GitHub releases and write access to the data volume.
5. Point DNS to the instance or load balancer. Install Nginx and Certbot, configure the proxy template, then obtain a certificate:

   ```bash
   sudo apt-get install -y nginx certbot python3-certbot-nginx
   sudo sed 's/omes.example.com/omes.company.example/g' \
     /opt/omes/deploy/nginx-omes.conf | sudo tee /etc/nginx/sites-available/omes
   sudo ln -s /etc/nginx/sites-available/omes /etc/nginx/sites-enabled/omes
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d omes.company.example
   ```

   The proxy template supports large streamed uploads and long scans. Keep HTTPS enabled, and expose only ports 80/443 publicly. The app itself must remain on loopback.
6. Browse to `https://omes.company.example`, sign in with the administrator account created by the installer, then use **SSO setup** to test and save the company's OIDC settings. Register the exact callback shown by OMES: `https://omes.company.example/api/auth/oidc/callback`. Create admin/operator/viewer groups in the identity provider and add company users there. OMES does not create identity-provider accounts.

## Everyday use

- Choose **Select local folder** to upload `.mdb`/`.accdb` files from a user's computer, or enter an allowlisted server mount path and choose **Start scan**.
- Use **Discovery jobs** to check progress and select a previous job. Uploading consumes the instance's EBS space; archive or remove old uploads only under the company's retention policy.
- Keep only one active OMES process for this data volume. Back up the data volume and `/etc/omes/omes.env` using the company's approved encrypted backup process. The environment file contains the administrator password hash and session secret.
- For service status: `sudo systemctl status omes`. For logs: `sudo journalctl -u omes -f`. For a configuration change: edit `/etc/omes/omes.env`, then run `sudo systemctl restart omes`.

## Limits and costs

Default browser-upload limits are 100 databases and 10 GiB total per folder upload, with a 4 GiB per-file maximum and 2 GiB free-space reserve. Nginx must permit 10 GiB request bodies. Increase limits only after sizing the EBS volume, proxy, scan timeouts, and company retention policy. The UI uploads files one at a time; large folder uploads depend on the user's browser remaining open and the network staying connected.

The OMES code, Python dependencies, Java, and local OIDC software can be used without a per-user OMES integration fee. AWS compute, EBS, data transfer, DNS/domain, TLS-related operations, identity-provider hosting if self-hosted, backups, and ongoing security/operations may still cost money. A self-hosted trial/license meter is not tamper-proof against an instance owner.

This setup is a practical single-instance deployment, not a substitute for a company security review, tested backup/restore, monitoring/alerting, patch process, identity-provider MFA, or incident response. Do not deploy confidential data until those controls meet company requirements.
