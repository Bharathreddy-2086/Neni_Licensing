(() => {
  const root = document.getElementById('root');
  if (!root) return;

  const state = {
    page: 'inventory',
    summary: { total: 0, reviewed: 0, pending: 0, agencies: [], outcomes: [] },
    summaryLoaded: false,
    jobs: [],
    selectedJob: '',
    jobSelectionPinned: false,
    pageNumber: 1,
    total: 0,
    busy: false,
  };
  const pageSize = 50;
  const decisions = ['Pending', 'Retire', 'Move data', 'Rebuild', 'Replace', 'Human review', 'Manual review'];

  const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, character => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character]);

  async function api(url, options = {}) {
    const response = await fetch(url, {
      credentials: 'same-origin',
      cache: 'no-store',
      ...options,
      headers: { ...(options.headers || {}) },
    });
    const text = await response.text();
    let payload = {};
    try { payload = text ? JSON.parse(text) : {}; } catch { payload = { detail: text }; }
    if (!response.ok) {
      const detail = Array.isArray(payload.detail)
        ? payload.detail.map(item => item.msg || JSON.stringify(item)).join('; ')
        : payload.detail;
      throw new Error(detail || `Request failed (${response.status})`);
    }
    return payload;
  }

  function notice(message, isError = false) {
    const element = document.getElementById('oc-notice');
    if (!element) return;
    element.textContent = message;
    element.classList.toggle('is-error', isError);
    element.hidden = !message;
  }

  function shell() {
    root.innerHTML = `
      <div class="oc-layout">
        <aside class="oc-sidebar">
          <a class="oc-brand" href="/" aria-label="OMES home">
            <span class="oc-brand-mark" aria-hidden="true">O</span>
            <span><strong>OMES</strong><small>ESTATE REVIEW</small></span>
          </a>
          <span class="oc-nav-heading">WORKSPACE</span>
          <nav class="oc-nav" aria-label="Main navigation">
            <button type="button" class="oc-nav-item is-active" data-page="inventory">Inventory</button>
            <button type="button" class="oc-nav-item" data-page="jobs">Discovery jobs</button>
          </nav>
          <div class="oc-sidebar-foot">
            <span class="oc-health-dot" id="oc-health-dot"></span>
            <span id="oc-health-label">Checking service</span>
          </div>
        </aside>
        <div class="oc-body">
          <header class="oc-topbar">
            <div><span class="oc-kicker">ACCESS MODERNIZATION</span><h1 id="oc-page-title">Inventory</h1></div>
            <div class="oc-top-actions">
              <a class="oc-button oc-button-quiet" href="/api/decisions/export" aria-label="Export review decisions">Export CSV</a>
              <button type="button" class="oc-button" data-action="refresh">Refresh</button>
            </div>
          </header>
          <div id="oc-notice" class="oc-notice" role="status" aria-live="polite" hidden></div>
          <main id="oc-main" class="oc-main"></main>
        </div>
        <div id="oc-modal"></div>
      </div>`;

    root.querySelectorAll('[data-page]').forEach(button => button.addEventListener('click', () => {
      state.page = button.dataset.page;
      root.querySelectorAll('[data-page]').forEach(item => item.classList.toggle('is-active', item === button));
      document.getElementById('oc-page-title').textContent = state.page === 'jobs' ? 'Discovery jobs' : 'Inventory';
      notice('');
      if (state.page === 'jobs') showJobs();
      else {
        showInventory();
        loadSummary().catch(error => notice(error.message, true));
      }
    }));
    root.querySelector('[data-action="refresh"]').addEventListener('click', refresh);
    applyRole(root.dataset.role);
  }

  function applyRole(role) {
    const canScan = role !== 'viewer';
    const scanSection = document.querySelector('.oc-scan-section');
    const uploadPanel = document.querySelector('[data-folder-picker]');
    if (scanSection) scanSection.hidden = !canScan;
    if (uploadPanel) uploadPanel.hidden = !canScan;
  }

  document.addEventListener('omes:authenticated', event => applyRole(event.detail?.role));

  function metric(label, id) {
    return `<section class="oc-metric"><span>${escapeHtml(label)}</span><strong id="${id}">--</strong></section>`;
  }

  function paintSummary() {
    if (!state.summaryLoaded) return;
    for (const [id, value] of [['oc-total', state.summary.total], ['oc-reviewed', state.summary.reviewed], ['oc-pending', state.summary.pending]]) {
      const element = document.getElementById(id);
      if (element) element.textContent = Number(value || 0).toLocaleString();
    }
  }

  function showInventory() {
    const main = document.getElementById('oc-main');
    main.innerHTML = `
      <section class="oc-metrics" aria-label="Inventory summary">
        ${metric('DATABASES', 'oc-total')}${metric('REVIEWED', 'oc-reviewed')}${metric('PENDING', 'oc-pending')}
      </section>
      <section class="oc-scan-section" aria-labelledby="oc-scan-title">
        <div class="oc-section-heading"><div><span class="oc-kicker">DISCOVERY</span><h2 id="oc-scan-title">Scan a mounted source</h2></div><span class="oc-section-note">Server paths must be allowlisted</span></div>
        <form id="oc-scan-form" class="oc-scan-form">
          <label class="oc-path-label" for="oc-roots">Agency source folders<textarea id="oc-roots" name="roots" rows="2" placeholder="/mnt/company-share\n/mnt/legacy-access"></textarea></label>
          <div class="oc-scan-actions"><label class="oc-worker-label" for="oc-workers">Workers <input id="oc-workers" type="number" min="1" max="16" value="4"></label><button class="oc-button oc-button-primary" type="submit">Start scan</button></div>
        </form>
        <p class="oc-helper">For a drive on this EC2 instance, enter its mounted server path. To scan a folder on your own computer, use the folder upload control below.</p>
        <p id="oc-scan-status" class="oc-scan-status" role="status" aria-live="polite"></p>
      </section>
      <section class="oc-inventory-section" aria-labelledby="oc-inventory-title">
        <div class="oc-section-heading"><div><span class="oc-kicker">REVIEW QUEUE</span><h2 id="oc-inventory-title">Database inventory</h2></div><span id="oc-result-count" class="oc-section-note">Loading records</span></div>
        <div class="oc-filters">
          <label class="oc-search-label" for="oc-search">Search<input id="oc-search" type="search" placeholder="Path, file, agency, recommendation"></label>
          <label for="oc-job-filter">Discovery job<select id="oc-job-filter"><option value="">Latest job</option></select></label>
          <label for="oc-agency-filter">Agency<select id="oc-agency-filter"><option value="">All agencies</option></select></label>
          <label for="oc-status-filter">Review status<select id="oc-status-filter"><option value="">All statuses</option><option value="pending">Pending</option><option value="decided">Decided</option></select></label>
        </div>
        <div class="oc-table-wrap"><table class="oc-table"><thead><tr><th>Database</th><th>Agency</th><th>Recommendation</th><th>Owner decision</th><th>Review</th><th></th></tr></thead><tbody id="oc-rows"><tr><td colspan="6" class="oc-empty">Loading inventory...</td></tr></tbody></table></div>
        <div class="oc-pagination"><span id="oc-page-summary"></span><div><button type="button" class="oc-button oc-button-quiet" data-action="previous">Previous</button><button type="button" class="oc-button oc-button-quiet" data-action="next">Next</button></div></div>
      </section>`;

    paintSummary();

    main.querySelector('#oc-job-filter').value = state.selectedJob;
    main.querySelector('#oc-job-filter').addEventListener('change', event => {
      state.selectedJob = event.target.value;
      state.jobSelectionPinned = Boolean(event.target.value);
      state.pageNumber = 1;
      loadInventory();
    });
    main.querySelector('#oc-agency-filter').addEventListener('change', () => { state.pageNumber = 1; loadInventory(); });
    main.querySelector('#oc-status-filter').addEventListener('change', () => { state.pageNumber = 1; loadInventory(); });
    let searchTimer;
    main.querySelector('#oc-search').addEventListener('input', () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(() => { state.pageNumber = 1; loadInventory(); }, 250);
    });
    main.querySelector('#oc-scan-form').addEventListener('submit', startServerScan);
    main.querySelector('[data-action="previous"]').addEventListener('click', () => { if (state.pageNumber > 1) { state.pageNumber -= 1; loadInventory(); } });
    main.querySelector('[data-action="next"]').addEventListener('click', () => { if (state.pageNumber * pageSize < state.total) { state.pageNumber += 1; loadInventory(); } });
    main.querySelector('#oc-rows').addEventListener('click', event => {
      const button = event.target.closest('[data-file-id]');
      if (button) openDetails(button.dataset.fileId);
    });
    loadInventory();
  }

  function showJobs() {
    const main = document.getElementById('oc-main');
    main.innerHTML = `
      <section class="oc-jobs-section">
        <div class="oc-section-heading"><div><span class="oc-kicker">ACTIVITY</span><h2>Discovery history</h2></div><span class="oc-section-note">One active scan is recommended per instance</span></div>
        <div class="oc-table-wrap"><table class="oc-table"><thead><tr><th>Job</th><th>Source</th><th>Status</th><th>Progress</th><th>Created</th><th></th></tr></thead><tbody id="oc-job-rows"><tr><td colspan="6" class="oc-empty">Loading jobs...</td></tr></tbody></table></div>
      </section>`;
    renderJobs();
  }

  function renderJobOptions() {
    const select = document.getElementById('oc-job-filter');
    if (!select) return;
    const current = state.selectedJob;
    select.innerHTML = `<option value="">Latest job</option>${state.jobs.map(job => `<option value="${escapeHtml(job.job_id)}">${escapeHtml(job.job_id.slice(0, 8))} - ${escapeHtml(job.status)}</option>`).join('')}`;
    select.value = current;
  }

  function renderJobs() {
    const body = document.getElementById('oc-job-rows');
    if (!body) return;
    if (!state.jobs.length) {
      body.innerHTML = '<tr><td colspan="6" class="oc-empty">No discovery jobs yet.</td></tr>';
      return;
    }
    body.innerHTML = state.jobs.map(job => {
      const total = Number(job.total_found || 0);
      const processed = Number(job.total_processed || 0);
      const created = job.created_at ? new Date(job.created_at).toLocaleString() : '—';
      return `<tr><td class="oc-mono" data-label="Job">${escapeHtml(job.job_id.slice(0, 8))}</td><td class="oc-path-cell" data-label="Source">${escapeHtml(job.estate_root || '')}</td><td data-label="Status"><span class="oc-status oc-status-${escapeHtml(job.status)}">${escapeHtml(job.status)}</span></td><td data-label="Progress">${processed} / ${total}</td><td data-label="Created">${escapeHtml(created)}</td><td data-action-cell><button class="oc-button oc-button-quiet" type="button" data-open-job="${escapeHtml(job.job_id)}">View inventory</button></td></tr>`;
    }).join('');
    body.querySelectorAll('[data-open-job]').forEach(button => button.addEventListener('click', () => {
      state.selectedJob = button.dataset.openJob;
      state.jobSelectionPinned = true;
      state.page = 'inventory';
      root.querySelectorAll('[data-page]').forEach(item => item.classList.toggle('is-active', item.dataset.page === 'inventory'));
      document.getElementById('oc-page-title').textContent = 'Inventory';
      showInventory();
    }));
  }

  async function loadSummary() {
    state.summary = await api('/api/summary');
    state.summaryLoaded = true;
    paintSummary();
    const agency = document.getElementById('oc-agency-filter');
    if (agency) {
      const current = agency.value;
      agency.innerHTML = `<option value="">All agencies</option>${(state.summary.agencies || []).map(name => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join('')}`;
      agency.value = current;
    }
  }

  async function loadJobs() {
    const result = await api('/api/jobs?page=1&page_size=100');
    state.jobs = result.items || [];
    renderJobOptions();
    renderJobs();
  }

  async function loadInventory() {
    const body = document.getElementById('oc-rows');
    if (!body) return;
    body.innerHTML = '<tr><td colspan="6" class="oc-empty">Loading inventory...</td></tr>';
    const params = new URLSearchParams({ page: String(state.pageNumber), page_size: String(pageSize) });
    const search = document.getElementById('oc-search')?.value.trim();
    const agency = document.getElementById('oc-agency-filter')?.value;
    const status = document.getElementById('oc-status-filter')?.value;
    if (state.selectedJob) params.set('job_id', state.selectedJob);
    if (search) params.set('search', search);
    if (agency) params.set('agency', agency);
    if (status) params.set('review_status', status);
    try {
      const result = await api(`/api/databases?${params}`);
      state.total = Number(result.total || 0);
      state.lastItems = result.items || [];
      body.innerHTML = state.lastItems.length ? state.lastItems.map(record => `<tr>
        <td data-label="Database"><strong>${escapeHtml(record.file_name || record.path)}</strong><small class="oc-subline">${escapeHtml(record.path)}</small>${record.error_category === 'license_limit' ? '<span class="oc-history-badge">Not scanned: trial limit</span>' : record.readable === 0 || record.readable === false ? `<span class="oc-history-badge">Not readable: ${escapeHtml(record.error_category || 'unknown')}</span>` : ''}${record.duplicate_in_job ? `<span class="oc-copy-badge">Exact copy in this scan</span><small class="oc-subline">Copy of ${escapeHtml(record.same_job_copy_path || 'another file in this scan')}</small>` : record.is_duplicate ? `<span class="oc-history-badge">Seen in an earlier scan</span><small class="oc-subline">Matching contents: ${escapeHtml(record.canonical_path || 'previous catalog entry')}</small>` : ''}</td>
        <td data-label="Agency">${escapeHtml(record.agency || 'Unknown')}</td>
        <td data-label="Recommendation">${record.error_category === 'license_limit' ? 'Not scanned' : escapeHtml(record.recommendation || record.outcome || 'Manual review')}</td>
        <td data-label="Owner decision">${record.error_category === 'license_limit' ? 'Not applicable' : escapeHtml(record.owner_decision || 'Pending')}</td>
        <td data-label="Review"><span class="oc-status oc-status-${record.error_category === 'license_limit' ? 'not-scanned' : escapeHtml(record.review_status || 'pending')}">${record.error_category === 'license_limit' ? 'Not scanned' : escapeHtml(record.review_status || 'pending')}</span></td>
        <td data-action-cell><button class="oc-button oc-button-quiet" type="button" data-file-id="${escapeHtml(record.file_id)}">Details</button></td>
      </tr>`).join('') : '<tr><td colspan="6" class="oc-empty">No databases match these filters.</td></tr>';
      const trialBlocked = state.lastItems.filter(record => record.error_category === 'license_limit').length;
      const unreadable = state.lastItems.filter(record => (record.readable === 0 || record.readable === false) && record.error_category !== 'license_limit').length;
      const scanIssues = [trialBlocked ? `${trialBlocked} not scanned (trial limit)` : '', unreadable ? `${unreadable} unreadable` : ''].filter(Boolean);
      document.getElementById('oc-result-count').textContent = `${state.total.toLocaleString()} records${scanIssues.length ? ` · ${scanIssues.join(' · ')}` : ''}`;
      document.getElementById('oc-page-summary').textContent = state.total ? `Page ${state.pageNumber} of ${Math.ceil(state.total / pageSize)}` : '';
      document.querySelector('[data-action="previous"]').disabled = state.pageNumber <= 1;
      document.querySelector('[data-action="next"]').disabled = state.pageNumber * pageSize >= state.total;
    } catch (error) {
      body.innerHTML = `<tr><td colspan="6" class="oc-empty oc-error-text">${escapeHtml(error.message)}</td></tr>`;
      document.getElementById('oc-result-count').textContent = 'Inventory unavailable';
    }
  }

  async function openDetails(fileId) {
    if (!fileId) return;
    try {
      const selected = state.lastItems.find(item => item.file_id === fileId);
      const params = new URLSearchParams({ file_id: fileId });
      if (selected?.path) params.set('path', selected.path);
      const record = await api(`/api/databases/detail?${params}`);
      const modal = document.getElementById('oc-modal');
      const tables = record.tables_detail || [];
      const modules = record.vba_modules || [];
      const measured = value => value === null || value === undefined ? 'Not measured' : Number(value).toLocaleString();
      const scoreBreakdown = Object.entries(record.score_breakdown || {});
      const extractionNotice = record.error_category === 'license_limit'
        ? `<p class="oc-history-notice"><strong>Not scanned: trial database limit reached.</strong> No database-object or VBA metadata was extracted for this file. The file is listed so the scan attempt is visible.</p>`
        : (record.readable === 0 || record.readable === false)
          ? `<p class="oc-history-notice"><strong>Database metadata unavailable (${escapeHtml(record.error_category || 'unknown')}).</strong> ${escapeHtml(record.read_error || 'The database could not be read.')}</p>`
          : '';
      const objectFacts = [
        ['Tables', record.table_count],
        ['Linked tables', record.linked_table_count],
        ['Queries', record.query_count],
        ['Relationships', record.relationship_count],
        ['Business-rule lines', record.business_rule_lines],
        ['Form modules detected', record.form_count],
        ['Report modules detected', record.report_count],
        ['Macro modules/calls detected', record.macro_count],
        ['VBA modules', record.vba_module_count],
      ];
      modal.innerHTML = `<div class="oc-backdrop" data-dismiss="true"><section class="oc-dialog" role="dialog" aria-modal="true" aria-labelledby="oc-dialog-title">
        <header class="oc-dialog-header"><div><span class="oc-kicker">DATABASE DETAIL</span><h2 id="oc-dialog-title">${escapeHtml(record.file_name || record.path)}</h2><p class="oc-mono">${escapeHtml(record.path)}</p></div><button type="button" class="oc-icon-button" data-close aria-label="Close details">Close</button></header>
        ${extractionNotice}
        ${record.duplicate_in_job ? `<p class="oc-copy-notice"><strong>Exact copy in this scan</strong> of ${escapeHtml(record.same_job_copy_path || 'another file in this scan')} (matching SHA-256).</p>` : record.is_duplicate ? `<p class="oc-history-notice"><strong>Previously scanned identical contents</strong> match ${escapeHtml(record.canonical_path || 'an earlier catalog entry')} (matching SHA-256). This file is not duplicated within the selected scan.</p>` : ''}
        <div class="oc-detail-grid"><div><span>Agency</span><strong>${escapeHtml(record.agency || 'Unknown')}</strong></div><div><span>Size</span><strong>${record.size_bytes === null ? 'Not measured' : `${Number(record.size_kb || 0).toLocaleString()} KB`}</strong></div><div><span>Recommendation</span><strong>${record.error_category === 'license_limit' ? 'Not scanned' : escapeHtml(record.recommendation || 'Not classified')}</strong></div><div><span>Confidence</span><strong>${escapeHtml(record.confidence || 'Not measured')}</strong></div><div><span>Total score</span><strong>${record.score === null || record.score === undefined ? 'Not scored' : `${Number(record.score)} points`}</strong></div><div><span>VBA lines</span><strong>${measured(record.vba_line_count)}</strong></div></div>
        <section class="oc-detail-block"><h3>Database objects</h3><div class="oc-object-grid">${objectFacts.map(([label, value]) => `<div><span>${escapeHtml(label)}</span><strong>${measured(value)}</strong></div>`).join('')}</div></section>
        <section class="oc-detail-block"><h3>Score evidence</h3>${scoreBreakdown.length ? `<ul class="oc-score-list">${scoreBreakdown.map(([label, points]) => `<li><strong>${escapeHtml(label)}</strong><span>+${Number(points)} ${Number(points) === 1 ? 'point' : 'points'}</span></li>`).join('')}</ul>` : '<p class="oc-muted">No score breakdown was recorded for this database.</p>'}<p class="oc-muted">Form/report counts reflect exported VBA modules; macro counts reflect exported modules or detected calls, not Access objects that could not be extracted.</p></section>
        <section class="oc-detail-block"><h3>Tables (${tables.length || measured(record.table_count)})</h3>${tables.length ? `<ul>${tables.map(table => `<li><strong><span class="oc-object-symbol" aria-hidden="true">▦</span>${escapeHtml(table.name)}</strong><span>${table.row_count === null || table.row_count === undefined ? 'Rows not measured' : `${Number(table.row_count).toLocaleString()} rows`}</span></li>`).join('')}</ul>` : '<p class="oc-muted">No table detail was recorded.</p>'}</section>
        <section class="oc-detail-block"><h3>VBA modules (${modules.length})</h3>${modules.length ? `<ul>${modules.map(module => `<li><strong>${escapeHtml(module.module_name)}</strong><span>${escapeHtml(module.module_type || 'module')} &middot; ${Number(module.line_count || 0)} lines</span></li>`).join('')}</ul>` : '<p class="oc-muted">No VBA modules recorded.</p>'}</section>
        ${record.error_category === 'license_limit' ? '' : `<form id="oc-decision-form" class="oc-decision-form"><h3>Owner decision</h3><label>Decision<select name="owner_decision">${decisions.map(value => `<option value="${escapeHtml(value)}" ${record.owner_decision === value ? 'selected' : ''}>${escapeHtml(value)}</option>`).join('')}</select></label><label>Justification<textarea name="justification" maxlength="4000" rows="3">${escapeHtml(record.owner_justification || '')}</textarea></label><button type="submit" class="oc-button oc-button-primary">Save decision</button><span id="oc-decision-status" role="status"></span></form>`}
      </section></div>`;
      modal.querySelector('[data-close]').addEventListener('click', () => { modal.innerHTML = ''; });
      modal.querySelector('[data-dismiss]').addEventListener('click', event => { if (event.target === event.currentTarget) modal.innerHTML = ''; });
      modal.querySelector('#oc-decision-form')?.addEventListener('submit', async event => {
        event.preventDefault();
        const form = event.currentTarget;
        const submit = form.querySelector('button[type="submit"]');
        const status = form.querySelector('#oc-decision-status');
        submit.disabled = true;
        status.textContent = 'Saving...';
        try {
          await api('/api/decisions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              path: record.path,
              file_id: record.file_id,
              owner_decision: form.elements.owner_decision.value,
              justification: form.elements.justification.value,
              reviewer: 'local-reviewer',
            }),
          });
          modal.innerHTML = '';
          notice('Decision saved.');
          await Promise.all([loadSummary(), loadInventory()]);
        } catch (error) {
          status.textContent = error.message;
          submit.disabled = false;
        }
      });
    } catch (error) {
      notice(error.message, true);
    }
  }

  async function startServerScan(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const roots = form.elements.roots.value.split(/\r?\n/).map(value => value.trim()).filter(Boolean);
    const status = document.getElementById('oc-scan-status');
    const submit = form.querySelector('button[type="submit"]');
    if (!roots.length) {
      status.textContent = 'Enter at least one allowlisted server path.';
      return;
    }
    submit.disabled = true;
    status.textContent = 'Starting discovery...';
    try {
      const job = await api('/api/jobs/discovery', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ estate_roots: roots, workers: Number(form.elements.workers.value) || 4 }),
      });
      status.textContent = `Scan ${job.job_id.slice(0, 8)} is running.`;
      state.selectedJob = job.job_id;
      while (true) {
        await new Promise(resolve => window.setTimeout(resolve, 2500));
        const current = await api(`/api/jobs/${encodeURIComponent(job.job_id)}`);
        status.textContent = current.status === 'running'
          ? `Scanning: ${Number(current.total_processed || 0).toLocaleString()} of ${Number(current.total_found || 0).toLocaleString()} files processed.`
          : `Scan ${current.status}: ${Number(current.total_processed || 0).toLocaleString()} files processed.`;
        if (current.status === 'complete') break;
        if (current.status === 'failed') throw new Error(current.error_message || 'Discovery failed.');
      }
      notice('Discovery completed.');
      await Promise.all([loadSummary(), loadJobs(), loadInventory()]);
    } catch (error) {
      status.textContent = error.message;
      notice(error.message, true);
    } finally {
      submit.disabled = false;
    }
  }

  async function refresh() {
    try {
      await Promise.all([loadSummary(), loadJobs()]);
      if (!state.jobSelectionPinned) state.selectedJob = '';
      if (state.page === 'inventory') await loadInventory();
      else renderJobs();
      notice('Updated just now.');
    } catch (error) {
      notice(error.message, true);
    }
  }

  async function start() {
    shell();
    showInventory();
    try {
      const [health, summary] = await Promise.all([api('/api/health'), api('/api/summary')]);
      state.summary = summary;
      if (!state.jobSelectionPinned) state.selectedJob = '';
      const dot = document.getElementById('oc-health-dot');
      dot.classList.toggle('is-down', health.status !== 'ok');
      document.getElementById('oc-health-label').textContent = health.status === 'ok' ? 'Service online' : 'Service unavailable';
      await Promise.all([loadJobs(), loadSummary(), loadInventory()]);
    } catch (error) {
      notice(error.message, true);
      const label = document.getElementById('oc-health-label');
      if (label) label.textContent = 'Waiting for sign-in';
    }
  }

  start();
})();
