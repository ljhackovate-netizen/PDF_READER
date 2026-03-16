/* ══════════════════════════════════════════════════════════════
   PDF → Website Generator  |  Client-side Logic
   ══════════════════════════════════════════════════════════════ */

const API = '/api';

// ── DOM refs ────────────────────────────────────────────────
const pdfDropZone = document.getElementById('pdfDropZone');
const pdfInput = document.getElementById('pdfInput');
const pdfFileName = document.getElementById('pdfFileName');
const generateBtn = document.getElementById('generateBtn');
const assetGrid = document.getElementById('assetGrid');
const assetInput = document.getElementById('assetInput');
const logContainer = document.getElementById('logContainer');
const progressStep = document.getElementById('progressStep');
const progressPct = document.getElementById('progressPct');
const progressFill = document.getElementById('progressFill');
const confRing = document.getElementById('confRing');
const confValue = document.getElementById('confValue');
const modelBadge = document.getElementById('modelBadge');
const matchBody = document.getElementById('matchBody');
const previewFrame = document.getElementById('previewFrame');
const statusText = document.getElementById('statusText');
const dlHTML = document.getElementById('dlHTML');
const dlCSS = document.getElementById('dlCSS');
const dlJS = document.getElementById('dlJS');
const dlZIP = document.getElementById('dlZIP');
const openPreviewBtn = document.getElementById('openPreviewBtn');

let selectedPDF = null;
let currentJobId = null;
let pollTimer = null;

// ── Logging helper ──────────────────────────────────────────
function log(msg, level = 'info') {
  const ts = new Date().toLocaleTimeString();
  const line = document.createElement('div');
  line.className = `log-line ${level}`;
  line.innerHTML = `<span class="timestamp">[${ts}]</span> ${msg}`;
  logContainer.appendChild(line);
  logContainer.scrollTop = logContainer.scrollHeight;
}

// ══════════════════════════════════════════════════════════════
// PDF Upload (Drag & Drop + Click)
// ══════════════════════════════════════════════════════════════

pdfDropZone.addEventListener('click', () => pdfInput.click());

pdfDropZone.addEventListener('dragover', e => {
  e.preventDefault();
  pdfDropZone.classList.add('drag-over');
});

pdfDropZone.addEventListener('dragleave', () => {
  pdfDropZone.classList.remove('drag-over');
});

pdfDropZone.addEventListener('drop', e => {
  e.preventDefault();
  pdfDropZone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file && file.type === 'application/pdf') {
    selectPDF(file);
  } else {
    log('Please drop a PDF file.', 'warning');
  }
});

pdfInput.addEventListener('change', () => {
  if (pdfInput.files[0]) selectPDF(pdfInput.files[0]);
});

function selectPDF(file) {
  selectedPDF = file;
  const sizeMB = (file.size / 1024 / 1024).toFixed(1);
  pdfFileName.textContent = `📎 ${file.name} (${sizeMB} MB)`;
  generateBtn.disabled = false;
  log(`PDF selected: ${file.name} (${sizeMB} MB)`);
}

// ══════════════════════════════════════════════════════════════
// Asset Manager
// ══════════════════════════════════════════════════════════════

async function loadAssets() {
  try {
    const res = await fetch(`${API}/assets/list`);
    const data = await res.json();
    assetGrid.innerHTML = '';
    data.assets.forEach(asset => {
      const isSVG = asset.extension === '.svg';
      const thumb = document.createElement('div');
      thumb.className = 'asset-thumb';
      thumb.innerHTML = `
        <img src="/assets/${asset.name}" alt="${asset.name}" loading="lazy"
             onerror="this.style.display='none'" />
        <button class="remove-btn" title="Remove" data-name="${asset.name}">✕</button>
      `;
      thumb.querySelector('.remove-btn').addEventListener('click', async (e) => {
        e.stopPropagation();
        await deleteAsset(asset.name);
      });
      assetGrid.appendChild(thumb);
    });
    log(`Assets loaded: ${data.total} files`, 'info');
  } catch (err) {
    log('Failed to load assets: ' + err.message, 'error');
  }
}

async function deleteAsset(name) {
  try {
    await fetch(`${API}/assets/${name}`, { method: 'DELETE' });
    log(`Asset deleted: ${name}`, 'warning');
    loadAssets();
  } catch (err) {
    log('Delete failed: ' + err.message, 'error');
  }
}

assetInput.addEventListener('change', async () => {
  const files = assetInput.files;
  if (!files.length) return;
  const formData = new FormData();
  for (const f of files) formData.append('files', f);
  try {
    const res = await fetch(`${API}/assets/upload`, { method: 'POST', body: formData });
    const data = await res.json();
    log(`Uploaded ${data.total} asset(s)`, 'success');
    loadAssets();
  } catch (err) {
    log('Upload failed: ' + err.message, 'error');
  }
  assetInput.value = '';
});

// ══════════════════════════════════════════════════════════════
// Generate Pipeline
// ══════════════════════════════════════════════════════════════

generateBtn.addEventListener('click', async () => {
  if (!selectedPDF) return;
  generateBtn.disabled = true;
  statusText.textContent = 'Processing…';
  log('🚀 Starting generation pipeline…', 'info');

  const formData = new FormData();
  formData.append('pdf', selectedPDF);

  try {
    const res = await fetch(`${API}/generate`, { method: 'POST', body: formData });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || res.statusText);
    }
    const data = await res.json();
    currentJobId = data.job_id;
    log(`Job created: ${currentJobId}`, 'success');
    startPolling();
  } catch (err) {
    log('Generation failed: ' + err.message, 'error');
    generateBtn.disabled = false;
    statusText.textContent = 'Error';
  }
});

// ══════════════════════════════════════════════════════════════
// Status Polling
// ══════════════════════════════════════════════════════════════

function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollStatus, 2000);
  pollStatus();
}

async function pollStatus() {
  if (!currentJobId) return;
  try {
    const res = await fetch(`${API}/generate/${currentJobId}/status`);
    if (!res.ok) return;
    const data = await res.json();

    // Update progress
    updateProgress(data.progress_percent, data.current_step);
    statusText.textContent = data.current_step || data.status;

    if (data.status === 'completed') {
      clearInterval(pollTimer);
      log('✅ Pipeline completed!', 'success');
      statusText.textContent = 'Completed';
      await loadResult();
    } else if (data.status === 'failed') {
      clearInterval(pollTimer);
      log(`❌ Pipeline failed: ${data.message}`, 'error');
      statusText.textContent = 'Failed';
      generateBtn.disabled = false;
    } else {
      log(`⏳ ${data.current_step} — ${data.progress_percent.toFixed(0)}%`);
    }
  } catch (err) {
    // silently retry
  }
}

function updateProgress(pct, step) {
  progressFill.style.width = pct + '%';
  progressPct.textContent = Math.round(pct) + '%';
  progressStep.textContent = step || 'Processing…';
}

// ══════════════════════════════════════════════════════════════
// Results
// ══════════════════════════════════════════════════════════════

async function loadResult() {
  try {
    const res = await fetch(`${API}/generate/${currentJobId}/result`);
    if (!res.ok) return;
    const data = await res.json();

    // Confidence
    setConfidence(data.confidence_score);

    // Model badge
    if (data.model_used) {
      modelBadge.textContent = data.model_used;
      modelBadge.classList.remove('hidden');
    }

    // Match report
    renderMatchTable(data.asset_matches);

    // Preview
    previewFrame.src = `${API}/generate/${currentJobId}/preview`;

    // Enable downloads
    enableDownloads(data);

    log(`Model: ${data.model_used} | Pages: ${data.pages_scanned} | Confidence: ${(data.confidence_score * 100).toFixed(0)}%`, 'success');
  } catch (err) {
    log('Failed to load result: ' + err.message, 'error');
  }
}

function setConfidence(score) {
  const pct = Math.round(score * 100);
  const circumference = 157;
  const offset = circumference - (circumference * score);
  confRing.style.strokeDashoffset = offset;
  confValue.textContent = pct + '%';

  // Color by score
  if (score >= 0.7) confRing.style.stroke = 'var(--success)';
  else if (score >= 0.4) confRing.style.stroke = 'var(--warning)';
  else confRing.style.stroke = 'var(--error)';
}

function renderMatchTable(matches) {
  if (!matches || !matches.length) return;
  matchBody.innerHTML = '';
  matches.forEach(m => {
    const scorePct = (m.score * 100).toFixed(0);
    const barColor = m.matched ? 'var(--success)' : 'var(--error)';
    const row = document.createElement('tr');
    row.innerHTML = `
      <td>${m.slot_id}</td>
      <td>${m.matched_asset || '—'}</td>
      <td>
        <span class="score-bar"><span class="fill" style="width:${scorePct}%;background:${barColor}"></span></span>
        ${scorePct}%
      </td>
      <td>${m.matched_asset ? `<img class="match-preview" src="/assets/${m.matched_asset}" alt="" />` : '—'}</td>
    `;
    matchBody.appendChild(row);
  });
}

function enableDownloads(data) {
  dlHTML.disabled = false;
  dlCSS.disabled = false;
  dlJS.disabled = false;
  dlZIP.disabled = false;

  const base = `/output/${currentJobId}`;

  dlHTML.onclick = () => downloadFile(`${base}/index.html`, 'index.html');
  dlCSS.onclick = () => downloadFile(`${base}/style.css`, 'style.css');
  dlJS.onclick = () => downloadFile(`${base}/script.js`, 'script.js');
  dlZIP.onclick = () => downloadAllAsZip(base);
}

async function downloadFile(url, name) {
  try {
    const res = await fetch(url);
    const blob = await res.blob();
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    URL.revokeObjectURL(a.href);
  } catch (err) {
    log('Download failed: ' + err.message, 'error');
  }
}

async function downloadAllAsZip(base) {
  // Simple multi-file download (no zip library needed — downloads individually)
  await downloadFile(`${base}/index.html`, 'index.html');
  await downloadFile(`${base}/style.css`, 'style.css');
  await downloadFile(`${base}/script.js`, 'script.js');
  log('All files downloaded.', 'success');
}

// ══════════════════════════════════════════════════════════════
// Init
// ══════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {
  loadAssets();
});

openPreviewBtn.addEventListener('click', () => {
  if (previewFrame.src && previewFrame.src !== 'about:blank' && !previewFrame.src.endsWith('status')) {
    window.open(previewFrame.src, '_blank');
  } else {
    log('No preview available to open yet.', 'warning');
  }
});
