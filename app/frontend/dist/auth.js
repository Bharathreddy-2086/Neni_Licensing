(() => {
  const root = document.getElementById('root');
  if (!root) return;

  root.inert = true;
  root.style.visibility = 'hidden';

  const styles = document.createElement('style');
  styles.textContent = `
    .omes-auth-screen{position:fixed;inset:0;z-index:10000;display:grid;place-items:center;padding:20px;background:#101b18;color:#f1f5f2;font:15px/1.5 "DM Sans",sans-serif}
    .omes-auth-panel{width:min(100%,390px);padding:28px;background:#f7f8f6;color:#17221e;border-radius:8px;box-shadow:0 20px 70px #0006}
    .omes-auth-panel h1{margin:0 0 6px;font:700 24px/1.2 "Manrope",sans-serif}
    .omes-auth-panel p{color:#53615b;margin:0 0 20px}
    .omes-auth-panel label{display:block;margin:14px 0 5px;font-weight:600}
    .omes-auth-panel input{box-sizing:border-box;width:100%;padding:11px 12px;border:1px solid #bec9c3;border-radius:4px;font:inherit;color:#17221e;background:#fff}
    .omes-auth-panel button,.omes-logout{border:0;border-radius:4px;background:#236b56;color:#fff;padding:10px 14px;font:600 14px "DM Sans",sans-serif;cursor:pointer}
    .omes-auth-panel button{width:100%;margin-top:20px}
    .omes-auth-panel .omes-sso-button{background:#172d26}
    .omes-auth-panel button:disabled{opacity:.65;cursor:wait}
    .omes-auth-message{min-height:22px;margin-top:12px!important;color:#9e3325!important}
    .omes-auth-dev{padding:9px 10px;background:#e8f2ed;border-left:3px solid #236b56;font-size:13px}
    .omes-logout{margin:12px 16px 0;background:#315a4e}
    .omes-auth-tools{display:flex;gap:8px;align-items:center;margin:12px 16px 0}
    .omes-sso-setup-trigger{border:1px solid #9aaca3;border-radius:4px;background:transparent;color:inherit;padding:8px 10px;font:600 12px "DM Sans",sans-serif;cursor:pointer}
    .omes-sso-backdrop{position:fixed;inset:0;z-index:10001;display:grid;place-items:center;padding:18px;background:#0d1714bb}
    .omes-sso-dialog{box-sizing:border-box;width:min(100%,720px);max-height:min(92vh,900px);overflow:auto;padding:24px;background:#f7f8f6;color:#17221e;border-radius:8px;box-shadow:0 20px 70px #0006;font:14px/1.5 "DM Sans",sans-serif}
    .omes-sso-dialog h2{margin:0 0 6px;font:700 22px/1.25 "Manrope",sans-serif}
    .omes-sso-dialog p{color:#53615b;margin:8px 0 14px}
    .omes-sso-dialog label{display:block;margin:12px 0 5px;font-weight:600}
    .omes-sso-dialog input,.omes-sso-dialog select{box-sizing:border-box;width:100%;padding:10px 11px;border:1px solid #bec9c3;border-radius:4px;background:#fff;color:#17221e;font:inherit}
    .omes-sso-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 14px}
    .omes-sso-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
    .omes-sso-actions button{border:0;border-radius:4px;background:#236b56;color:#fff;padding:9px 13px;font:600 13px "DM Sans",sans-serif;cursor:pointer}
    .omes-sso-actions button.secondary{background:#465850}
    .omes-sso-result{min-height:22px;margin-top:12px;color:#236b56;overflow-wrap:anywhere}
    .omes-sso-result.error{color:#9e3325}
    .omes-sso-note{padding:10px 12px;background:#e8f2ed;border-left:3px solid #236b56}
    .omes-sso-close{float:right;background:transparent!important;color:#17221e!important;font-size:18px!important;padding:2px 8px!important}
    @media(max-width:600px){.omes-auth-panel{padding:22px}}
    @media(max-width:600px){.omes-sso-grid{grid-template-columns:1fr}.omes-sso-dialog{padding:18px}}
  `;
  document.head.append(styles);

  let authenticatedUser = null;

  function attachAuthTools() {
    const user = authenticatedUser;
    const navigation = document.querySelector('nav[aria-label="Main navigation"]');
    if (!user || !navigation || navigation.querySelector('.omes-auth-tools')) return;
    const tools = document.createElement('div');
    tools.className = 'omes-auth-tools';
    if (user.role === 'admin') {
      const setup = document.createElement('button');
      setup.className = 'omes-sso-setup-trigger';
      setup.type = 'button';
      setup.textContent = 'SSO setup';
      setup.addEventListener('click', openSSOSetup);
      tools.append(setup);
    }
    const logout = document.createElement('button');
    logout.className = 'omes-logout';
    logout.type = 'button';
    logout.textContent = `Sign out (${user.username} · ${user.role})`;
    logout.addEventListener('click', async () => {
      await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
      location.reload();
    });
    tools.append(logout);
    navigation.append(tools);
  }

  const authToolbarObserver = new MutationObserver(attachAuthTools);
  authToolbarObserver.observe(document.body, { childList: true, subtree: true });

  const showApp = (user, expiresIn = 8 * 60 * 60) => {
    authenticatedUser = user;
    root.dataset.role = user.role;
    root.inert = false;
    root.style.visibility = '';
    document.dispatchEvent(new CustomEvent('omes:authenticated', { detail: { role: user.role } }));
    document.querySelector('.omes-auth-screen')?.remove();
    setTimeout(() => location.reload(), Math.max(1, expiresIn) * 1000);
    attachAuthTools();
  };

  async function openSSOSetup() {
    const response = await fetch('/api/auth/oidc/setup', { cache: 'no-store' });
    if (!response.ok) return;
    const current = await response.json();
    const backdrop = document.createElement('div');
    backdrop.className = 'omes-sso-backdrop';
    backdrop.innerHTML = `
      <section class="omes-sso-dialog" role="dialog" aria-modal="true" aria-labelledby="omes-sso-title">
        <button type="button" class="omes-sso-close" aria-label="Close setup">×</button>
        <h2 id="omes-sso-title">Company SSO setup</h2>
        <p>Connect an OIDC provider. Then onboard people in that provider by adding them to one of the OMES groups below.</p>
        <div class="omes-sso-note" data-sso-source>Authentik or Keycloak are open-source options with no per-user license fee when self-hosted. You still need a secured host, HTTPS, backups, and updates. OMES never creates provider accounts or stores plaintext client secrets.</div>
        <form>
          <div class="omes-sso-grid">
            <div>
              <label for="omes-oidc-provider">Provider example</label>
              <select id="omes-oidc-provider">
                <option value="authentik">Authentik</option>
                <option value="keycloak">Keycloak</option>
                <option value="other">Other OIDC provider</option>
              </select>
            </div>
            <div>
              <label for="omes-oidc-discovery">OIDC discovery URL</label>
              <input id="omes-oidc-discovery" name="discovery_url" required value="${escapeAttr(current.discovery_url || '')}" placeholder="https://sso.example.com/.../.well-known/openid-configuration">
            </div>
            <div>
              <label for="omes-oidc-client">Client ID</label>
              <input id="omes-oidc-client" name="client_id" required value="${escapeAttr(current.client_id || '')}" autocomplete="off">
            </div>
            <div>
              <label for="omes-oidc-secret">Client secret ${current.client_secret_configured ? '(enter again to replace)' : ''}</label>
              <input id="omes-oidc-secret" name="client_secret" type="password" required minlength="8" autocomplete="new-password">
            </div>
            <div>
              <label for="omes-oidc-callback">Registered callback URL</label>
              <input id="omes-oidc-callback" name="callback_url" readonly value="${escapeAttr(location.origin + '/api/auth/oidc/callback')}">
            </div>
            <div>
              <label for="omes-oidc-claim">Group claim name</label>
              <input id="omes-oidc-claim" name="group_claim" required value="${escapeAttr(current.group_claim || 'groups')}">
            </div>
            <div>
              <label for="omes-oidc-admins">Admin groups</label>
              <input id="omes-oidc-admins" name="admin_groups" value="${escapeAttr((current.admin_groups || []).join(',') || 'omes-admins')}" placeholder="omes-admins">
            </div>
            <div>
              <label for="omes-oidc-operators">Operator groups</label>
              <input id="omes-oidc-operators" name="operator_groups" value="${escapeAttr((current.operator_groups || []).join(',') || 'omes-operators')}" placeholder="omes-operators">
            </div>
            <div>
              <label for="omes-oidc-viewers">Viewer groups</label>
              <input id="omes-oidc-viewers" name="viewer_groups" value="${escapeAttr((current.viewer_groups || []).join(',') || 'omes-viewers')}" placeholder="omes-viewers">
            </div>
          </div>
          <p>Register the callback above with scopes <b>openid email profile</b>, enable PKCE S256, and make the configured group claim available in the validated ID token/userinfo.</p>
          <div class="omes-sso-actions">
            <button type="button" class="omes-sso-test">Test provider</button>
            <button type="submit">Save encrypted settings</button>
            <button type="button" class="secondary omes-sso-cancel">Cancel</button>
          </div>
          <p class="omes-sso-result" role="status" aria-live="polite"></p>
        </form>
      </section>`;
    document.body.append(backdrop);

    const form = backdrop.querySelector('form');
    const result = backdrop.querySelector('.omes-sso-result');
    const discovery = form.elements.discovery_url;
    const provider = form.querySelector('#omes-oidc-provider');
    if (current.environment_managed) {
      backdrop.querySelector('[data-sso-source]').textContent = 'SSO is managed by server environment variables. Edit those protected values and restart OMES; this form is read-only for that configuration.';
      form.querySelectorAll('input, select, button').forEach(element => { element.disabled = true; });
      backdrop.querySelector('.omes-sso-close').disabled = false;
      backdrop.querySelector('.omes-sso-cancel').disabled = false;
    }
    provider.addEventListener('change', () => {
      if (provider.value === 'authentik') discovery.placeholder = 'https://sso.example.com/application/o/omes/.well-known/openid-configuration';
      else if (provider.value === 'keycloak') discovery.placeholder = 'https://sso.example.com/realms/company/.well-known/openid-configuration';
      else discovery.placeholder = 'https://identity.example.com/.well-known/openid-configuration';
    });
    const close = () => backdrop.remove();
    backdrop.querySelector('.omes-sso-close').addEventListener('click', close);
    backdrop.querySelector('.omes-sso-cancel').addEventListener('click', close);
    backdrop.addEventListener('click', event => { if (event.target === backdrop) close(); });

    const collect = () => Object.fromEntries(new FormData(form).entries());
    const send = async (url, body) => {
      const resultResponse = await fetch(url, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        credentials: 'same-origin', body: JSON.stringify(body),
      });
      const data = await resultResponse.json();
      if (!resultResponse.ok) throw new Error(data.detail || 'Provider setup failed.');
      return data;
    };
    backdrop.querySelector('.omes-sso-test').addEventListener('click', async event => {
      const button = event.currentTarget;
      button.disabled = true;
      result.classList.remove('error');
      result.textContent = 'Contacting provider discovery endpoint...';
      try {
        const checked = await send('/api/auth/oidc/test', collect());
        result.textContent = `Connection verified: ${checked.provider.issuer}`;
      } catch (error) {
        result.classList.add('error');
        result.textContent = error.message;
      } finally { button.disabled = false; }
    });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      button.disabled = true;
      result.classList.remove('error');
      result.textContent = 'Validating provider and encrypting settings...';
      try {
        await send('/api/auth/oidc/settings', collect());
        result.textContent = 'SSO settings saved encrypted. Signing out so the next sign-in uses company SSO...';
        await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
        setTimeout(() => location.reload(), 700);
      } catch (error) {
        result.classList.add('error');
        result.textContent = error.message;
      } finally { button.disabled = false; }
    });
  }

  function escapeAttr(value) {
    return String(value).replace(/[&<>"']/g, character => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[character]);
  }

  const showLogin = async () => {
    const screen = document.createElement('main');
    screen.className = 'omes-auth-screen';
    screen.innerHTML = `
      <form class="omes-auth-panel" aria-labelledby="omes-login-title">
        <h1 id="omes-login-title">OMES sign in</h1>
        <p>Access your database inventory and review workspace.</p>
        <div class="omes-auth-dev" hidden></div>
        <button class="omes-sso-button" type="button" hidden>Continue with company SSO</button>
        <label for="omes-username">Username</label>
        <input id="omes-username" name="username" autocomplete="username" required maxlength="200">
        <label for="omes-password">Password</label>
        <input id="omes-password" name="password" type="password" autocomplete="current-password" required maxlength="1024">
        <button type="submit">Sign in</button>
        <p class="omes-auth-message" role="alert" aria-live="polite"></p>
      </form>`;
    document.body.append(screen);

    const form = screen.querySelector('form');
    const button = form.querySelector('button[type="submit"]');
    const message = form.querySelector('.omes-auth-message');
    const devNotice = form.querySelector('.omes-auth-dev');
    try {
      const configResponse = await fetch('/api/auth/config', { cache: 'no-store' });
      if (configResponse.ok) {
        const config = await configResponse.json();
        if (config.oidc_enabled) {
          const ssoButton = form.querySelector('.omes-sso-button');
          ssoButton.hidden = false;
          ssoButton.addEventListener('click', () => { location.href = '/api/auth/oidc/login'; });
          if (!config.development) {
            form.querySelectorAll('label, input, button[type="submit"]').forEach(element => { element.hidden = true; });
          }
        }
        if (config.development) {
          devNotice.hidden = false;
          devNotice.textContent = 'Local development login: username dev, password dev. This profile is loopback-only.';
        }
      }
    } catch { /* Login remains available if the hint endpoint is unavailable. */ }

    form.addEventListener('submit', async event => {
      event.preventDefault();
      button.disabled = true;
      message.textContent = '';
      try {
        const response = await fetch('/api/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'same-origin',
          body: JSON.stringify({
            username: form.elements.username.value,
            password: form.elements.password.value,
          }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.detail || 'Sign in failed.');
        showApp(result.user, result.expires_in);
        location.reload();
      } catch (error) {
        message.textContent = error.message || 'Sign in failed.';
      } finally {
        button.disabled = false;
      }
    });
    form.elements.username.focus();
  };

  fetch('/api/auth/session', { credentials: 'same-origin', cache: 'no-store' })
    .then(async response => {
      if (!response.ok) throw new Error('Sign in required');
      return response.json();
    })
    .then(result => showApp(result.user, result.expires_in))
    .catch(showLogin);
})();
