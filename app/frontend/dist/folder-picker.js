(() => {
  const sleep = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));
  const request = async (url, options) => {
    const response = await fetch(url, options);
    if (!response.ok) throw new Error((await response.text()) || `Request failed (${response.status})`);
    return response.json();
  };

  function showTrialWelcome(license) {
    if (license.mode !== 'trial' || license.started || sessionStorage.getItem('omes-trial-welcome-dismissed')) return;
    const backdrop = document.createElement('div');
    backdrop.className = 'oc-trial-backdrop';
    backdrop.innerHTML = `
      <section class="oc-trial-dialog" role="dialog" aria-modal="true" aria-labelledby="oc-trial-title">
        <span class="oc-kicker">FIRST-TIME ACCESS</span>
        <h2 id="oc-trial-title">Your free 24-hour trial</h2>
        <p>Scan up to <strong>${Number(license.database_limit) || 2} distinct database contents</strong>. The 24-hour period starts when the first new database is scanned.</p>
        <ul>
          <li>All accounts on this OMES installation share the same trial.</li>
          <li>Exact copies do not use another slot. Known databases can be scanned again.</li>
          <li>This offline trial is stored on the server. A host owner can reset its local state.</li>
        </ul>
        <p class="oc-trial-note">Select a local folder to upload it, or scan a server-mounted folder. Scanning starts the clock.</p>
        <button type="button" class="oc-button oc-button-primary" data-trial-dismiss>Continue</button>
      </section>`;
    const dismiss = () => {
      sessionStorage.setItem('omes-trial-welcome-dismissed', '1');
      backdrop.remove();
    };
    backdrop.querySelector('[data-trial-dismiss]').addEventListener('click', dismiss);
    backdrop.addEventListener('click', event => { if (event.target === backdrop) dismiss(); });
    document.body.append(backdrop);
  }

  function showTrialDialog(license) {
    if (license.mode !== 'trial' || license.started || sessionStorage.getItem('omes-trial-welcome-dismissed')) return;
    const dialog = document.createElement('div');
    dialog.className = 'oc-trial-backdrop';
    dialog.innerHTML = `
      <section class="oc-trial-dialog" role="dialog" aria-modal="true" aria-labelledby="oc-trial-title">
        <span class="oc-kicker">FIRST-TIME ACCESS</span>
        <h2 id="oc-trial-title">Your free 24-hour trial</h2>
        <p>Scan up to <strong>${Number(license.database_limit) || 2} distinct database contents</strong>. The 24-hour period starts when the first new database is scanned.</p>
        <ul>
          <li>All accounts on this OMES installation share the same two-database allowance.</li>
          <li>Exact copies do not use another slot. Already-counted databases may be scanned again.</li>
          <li>This self-hosted trial is stored on this server. A host owner can reset its local state.</li>
        </ul>
        <p class="oc-trial-note">Select a local folder to upload it, or scan a server-mounted folder. Scanning starts the clock.</p>
        <button type="button" class="oc-button oc-button-primary" data-trial-dismiss>Continue</button>
      </section>`;
    dialog.querySelector('[data-trial-dismiss]').addEventListener('click', () => {
      sessionStorage.setItem('omes-trial-welcome-dismissed', '1');
      dialog.remove();
    });
    dialog.addEventListener('click', event => {
      if (event.target === dialog) {
        sessionStorage.setItem('omes-trial-welcome-dismissed', '1');
        dialog.remove();
      }
    });
    document.body.append(dialog);
  }

  const responsiveStyle = document.createElement('style');
  responsiveStyle.textContent = '@media (max-width: 600px) {[data-folder-picker] {grid-template-columns:minmax(0,1fr) !important;gap:8px !important}[data-folder-picker] button {justify-self:start}}';
  document.head.append(responsiveStyle);

  function attachLocalFolderPicker() {
    if (document.getElementById('root')?.dataset.role === 'viewer') return;
    const textarea = Array.from(document.querySelectorAll('textarea')).find(field =>
      field.closest('label')?.textContent.includes('Agency source folders')
    );
    const label = textarea?.closest('label');
    if (!label || label.nextElementSibling?.matches('[data-folder-picker]')) return;

    const panel = document.createElement('section');
    panel.dataset.folderPicker = 'true';
    panel.setAttribute('aria-label', 'Choose discovery source');
    panel.style.cssText = 'display:grid;grid-template-columns:auto 1fr;gap:8px 12px;align-items:center;margin-top:-4px;padding:12px 14px;border:1px solid #d8ded8;border-radius:6px;background:#f3f5f2;color:#18231f;font:13px/1.45 "DM Sans",sans-serif';

    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Select local folder';
    button.style.cssText = 'border:0;border-radius:4px;padding:8px 12px;background:#236b56;color:#fff;font:600 13px "DM Sans",sans-serif;cursor:pointer';

    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');
    status.textContent = 'Uploads selected .mdb/.accdb files to this OMES server.';

    const licenseStatus = document.createElement('p');
    licenseStatus.style.cssText = 'grid-column:1/-1;margin:0;color:#236b56;font-weight:600';
    licenseStatus.textContent = 'Checking license...';
    request('/api/license/trial').then(license => {
      if (license.mode === 'trial' && !license.started) {
        licenseStatus.textContent = `Free 24-hour trial: ${license.database_limit} distinct databases. Clock starts with your first new database; shared across all accounts.`;
        showTrialWelcome(license);
      } else if (license.mode === 'trial') {
        const remaining = license.databases_remaining ?? 0;
        licenseStatus.textContent = license.expired
          ? 'Free trial expired. Contact your OMES license administrator.'
          : `Free trial: ${remaining} of ${license.database_limit} distinct databases remain; expires ${new Date(license.expires_at).toLocaleString()}. Known contents can be scanned again.`;
      } else if (license.mode === 'licensed') {
        licenseStatus.textContent = 'Licensed installation.';
      } else if (license.mode === 'developer') {
        licenseStatus.textContent = 'Developer test mode: full scan access.';
      }
    }).catch(() => {
      licenseStatus.textContent = 'License status unavailable; scanning is enforced by the server.';
    });

    const guidance = document.createElement('p');
    guidance.textContent = 'For a network share mounted on EC2, enter its server mount path above and click Start scan. The mount must be readable by the OMES service and included in OMES_ALLOWED_ESTATE_ROOTS. A drive mapped only on your computer is not an EC2 path.';
    guidance.style.cssText = 'grid-column:1/-1;margin:0;color:#52625b';

    const input = document.createElement('input');
    input.type = 'file';
    input.multiple = true;
    input.setAttribute('webkitdirectory', '');
    input.setAttribute('directory', '');
    input.accept = '.mdb,.accdb';
    input.hidden = true;
    button.addEventListener('click', () => input.click());

    input.addEventListener('change', async () => {
      const files = Array.from(input.files || []).filter(file => /\.(mdb|accdb)$/i.test(file.name));
      input.value = '';
      if (!files.length) {
        status.textContent = 'No .mdb or .accdb files were found in that folder.';
        return;
      }

      button.disabled = true;
      try {
        const { upload_id: uploadId } = await request('/api/folder-uploads', { method: 'POST' });
        for (let index = 0; index < files.length; index += 1) {
          const file = files[index];
          const relativePath = file.webkitRelativePath || file.name;
          status.textContent = `Uploading ${index + 1} of ${files.length}: ${relativePath}`;
          await request(`/api/folder-uploads/${uploadId}/file`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/octet-stream', 'X-Relative-Path': encodeURIComponent(relativePath) },
            body: file,
          });
        }

        const { job_id: jobId } = await request(`/api/folder-uploads/${uploadId}/discover?workers=4`, { method: 'POST' });
        status.textContent = `Scanning ${files.length} uploaded database files...`;
        while (true) {
          await sleep(2000);
          const job = await request(`/api/jobs/${jobId}`);
          if (job.status === 'complete') {
            status.textContent = `Scan complete: ${files.length} uploaded database files.`;
            location.reload();
            return;
          }
          if (job.status === 'failed') throw new Error(job.error_message || 'Discovery failed.');
          status.textContent = `Scanning uploaded files (${job.total_processed || 0} processed)...`;
        }
      } catch (error) {
        status.textContent = `Folder upload failed: ${error.message}`;
      } finally {
        button.disabled = false;
      }
    });

    panel.append(button, status, licenseStatus, guidance, input);
    label.insertAdjacentElement('afterend', panel);
  }

  const observer = new MutationObserver(attachLocalFolderPicker);
  observer.observe(document.body, { childList: true, subtree: true });
  document.addEventListener('omes:authenticated', event => {
    if (event.detail?.role === 'viewer') document.querySelector('[data-folder-picker]')?.remove();
    else attachLocalFolderPicker();
  });
  attachLocalFolderPicker();
})();
