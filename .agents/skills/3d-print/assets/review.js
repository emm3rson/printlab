// Hosted viewer controls only. The saved HTML remains an offline viewer.
(() => {
  const revision = __REVIEW_REVISION__;
  const style = document.createElement('style');
  style.textContent = `
    .review-controls{display:flex;gap:10px;align-items:center;pointer-events:auto}
    .review-controls select,.review-controls button{font:12px Segoe UI,system-ui,sans-serif;border:1px solid #dedede;border-radius:2px;padding:9px 11px;background:#f8f8f8;color:#222}
    .review-controls .approve-export{background:#222;border-color:#222;color:#fff;cursor:pointer}
    .review-controls :disabled{opacity:.45;cursor:default}
    #export-result{position:fixed;top:76px;right:30px;box-sizing:border-box;width:max-content;max-width:min(340px,calc(100% - 36px));padding:14px 44px 14px 16px;overflow-wrap:anywhere;background:#fff;border:1px solid #dedede;font:12px/1.6 Segoe UI,system-ui,sans-serif;z-index:5}
    #export-result a{display:block;color:#222;text-underline-offset:3px}
    #export-result .open-folder{display:block;margin:8px 0 0;padding:5px 8px;background:#f8f8f8;border:1px solid #bbb;color:#222;cursor:pointer;font:inherit}
    #export-result .dismiss{position:absolute;top:8px;right:8px;width:30px;height:30px;border:0;background:transparent;color:#555;font:20px/1 system-ui;cursor:pointer}
    #export-result .dismiss:focus-visible{outline:2px solid #222;outline-offset:2px}
    #live-status{position:fixed;top:76px;left:30px;z-index:10;box-sizing:border-box;display:flex;align-items:flex-start;gap:10px;width:max-content;max-width:min(380px,calc(100% - 60px));max-height:40vh;overflow:auto;padding:10px 13px;border:1px solid #dedede;border-radius:3px;background:#fff;color:#444;box-shadow:0 3px 12px #0000000a;font:12px/1.5 Segoe UI,system-ui,sans-serif;white-space:pre-wrap;overflow-wrap:anywhere}
    #live-status[hidden]{display:none}
    #live-status::before{content:"";flex:none;width:7px;height:7px;margin-top:5px;border-radius:50%;background:#858585;animation:status-pulse 1.5s ease-in-out infinite}
    #live-status[data-state="error"]{border-color:#e5c9c4;color:#7c3027}
    #live-status[data-state="error"]::before{background:#a94c40;animation:none}
    @keyframes status-pulse{50%{opacity:.35}}
    @media(prefers-reduced-motion:reduce){#live-status::before{animation:none}}
    @media(max-width:600px){.header{flex-wrap:wrap;gap:10px}.header .identity{width:100%}.review-controls{margin-left:auto}.review-controls select,.review-controls button{padding:8px}#export-result{top:118px;right:18px}#details{top:118px}#live-status{top:118px;left:18px;max-width:calc(100% - 36px)}}
    .review-controls select{appearance:none;-webkit-appearance:none;padding-right:30px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' fill='none' stroke='%23777' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m4 6 4 4 4-4'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 10px center;background-size:12px 12px}
  `;
  document.head.append(style);
  const controls = document.createElement('div');
  controls.className = 'review-controls';
  controls.innerHTML = '<select aria-label="Export format"><option value="stl">STL</option><option value="3mf">3MF</option></select><button class="approve-export" disabled>Approve &amp; export</button>';
  const header = document.querySelector('.header');
  const info = document.getElementById('info');
  header.append(controls);
  controls.append(info);
  const format = controls.querySelector('select');
  const button = controls.querySelector('.approve-export');
  const result = document.createElement('div');
  result.id = 'export-result';
  result.setAttribute('role', 'status');
  result.hidden = true;
  const status = document.createElement('div');
  status.id = 'live-status';
  status.setAttribute('role', 'status');
  status.hidden = true;
  document.body.append(result, status);
  let busy = false, ready = false, shownExport = '';
  let motionVersion = null;

  function setMotion(result) {
    motionVersion = result?.version ?? null;
    document.dispatchEvent(new CustomEvent('printlab-motion', {detail:result}));
  }

  async function refreshMotion(state) {
    const version = state.ready ? state.motion ?? null : null;
    if (version === motionVersion) return;
    if (motionVersion) setMotion(null);
    if (!version) return;
    try {
      const response = await fetch('motion', {cache:'no-store'});
      if (!response.ok) return;
      const result = await response.json();
      if (result.revision === revision && result.version === version) setMotion(result);
    } catch {
      // A transient motion fetch can retry on the next poll without affecting review.
    }
  }

  function dismissControl() {
    const close = document.createElement('button');
    close.className = 'dismiss';
    close.type = 'button';
    close.setAttribute('aria-label', 'Dismiss export message');
    close.textContent = '×';
    close.onclick = () => { result.hidden = true; };
    result.append(close);
  }

  function render(state) {
    ready = state.ready && state.revision === revision && document.getElementById('error').hidden;
    button.disabled = busy || !ready;
    format.disabled = busy || !ready;
    status.hidden = state.ready;
    status.dataset.state = state.error ? 'error' : 'working';
    status.textContent = state.error ? 'Preview outdated. Build failed: ' + state.error :
      state.status === 'exporting' ? 'Generating approved files…' : 'Rebuilding preview…';
    if (!state.ready) { result.hidden = true; shownExport = ''; }
    if (ready && state.export) {
      const key = JSON.stringify(state.export);
      if (shownExport === key) return;
      shownExport = key;
      result.replaceChildren(document.createTextNode('Approved · ' + state.export.format.toUpperCase() + ' ready'));
      for (const file of state.export.files) {
        const link = document.createElement('a');
        link.href = file.url;
        link.download = file.name;
        link.textContent = file.name + (file.quantity > 1 ? ' · print ' + file.quantity : '');
        result.append(link);
      }
      const folder = document.createElement('button');
      folder.type = 'button';
      folder.className = 'open-folder';
      folder.textContent = 'Open output folder';
      folder.onclick = async () => {
        folder.disabled = true;
        try {
          const response = await fetch('open-outputs', {method:'POST', headers:{'Content-Type':'application/json'}, body:'{}'});
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || 'Could not open output folder.');
        } catch (error) {
          folder.textContent = error.message;
        } finally { folder.disabled = false; }
      };
      result.append(folder);
      dismissControl();
      result.hidden = false;
    } else if (!state.approved && shownExport) {
      result.hidden = true;
      shownExport = '';
    }
  }

  button.onclick = async () => {
    if (busy || !ready) return;
    busy = true;
    button.disabled = format.disabled = true;
    button.textContent = 'Generating…';
    result.hidden = false;
    result.textContent = 'Approving this draft and generating ' + format.value.toUpperCase() + ' files…';
    try {
      const response = await fetch('approve-export', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({revision, format:format.value})
      });
      const state = await response.json();
      if (!response.ok) throw new Error(state.error || 'Export failed. Try again.');
      shownExport = '';
      render(state);
    } catch (error) {
      shownExport = '';
      result.hidden = false;
      result.textContent = error.message;
      dismissControl();
    } finally {
      busy = false;
      button.textContent = 'Approve & export';
      button.disabled = format.disabled = !ready;
    }
  };

  async function poll() {
    try {
      const response = await fetch('status', {cache:'no-store'});
      if (!response.ok) throw new Error();
      const state = await response.json();
      if (state.ready && state.revision !== revision) { location.reload(); return; }
      if (!busy) {
        render(state);
        await refreshMotion(state);
      }
    } catch {
      ready = false;
      if (motionVersion) setMotion(null);
      shownExport = '';
      button.disabled = format.disabled = true;
      result.hidden = true;
      status.hidden = false;
      status.dataset.state = 'error';
      status.textContent = 'Preview disconnected. Run printlab dev for this project to reconnect.';
    }
    setTimeout(poll, 1000);
  }
  poll();
})();
