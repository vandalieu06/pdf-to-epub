(function () {
  const fileInput = document.getElementById('file');
  const drop = document.getElementById('drop');
  const rowsEl = document.getElementById('rows');
  const countEl = document.getElementById('count');
  const summaryEl = document.getElementById('summary');
  const convertBtn = document.getElementById('convert');
  const clearBtn = document.getElementById('clear');
  const cancelBtn = document.getElementById('cancel');
  const outpath = document.getElementById('outpath');
  const pathNote = document.getElementById('path-note');
  const maxUpload = document.getElementById('max-upload');
  const split = document.getElementById('split');
  const quality = document.getElementById('quality');
  const keep = document.getElementById('keep');
  const overwrite = document.getElementById('overwrite');

  const labels = {
    pending: 'Pendiente',
    processing: 'Procesando',
    done: 'Procesado',
    error: 'Error',
    cancelled: 'Cancelado'
  };

  let serverJobs = [];
  let localFiles = [];
  let uploading = false;
  let pollTimer = null;
  let config = { output_dir: '', max_upload_mb: 250 };

  function newKey() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') {
      return window.crypto.randomUUID();
    }
    return String(Date.now()) + '-' + String(Math.random()).slice(2);
  }

  async function api(url, options) {
    const response = await fetch(url, Object.assign({ cache: 'no-store' }, options || {}));
    if (!response.ok) {
      let detail = response.statusText || 'error HTTP ' + response.status;
      try {
        const data = await response.json();
        if (data && data.detail) {
          detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
        }
      } catch (err) {
        // keep the status text
      }
      throw new Error(detail);
    }
    return response.json();
  }

  function setError(message) {
    pathNote.textContent = message;
    pathNote.classList.add('is-error');
  }

  function clearError() {
    pathNote.textContent = '';
    pathNote.classList.remove('is-error');
  }

  function hasActiveJobs() {
    return serverJobs.some(function (job) {
      return job.status === 'pending' || job.status === 'processing';
    });
  }

  function schedulePoll() {
    if (hasActiveJobs()) {
      if (!pollTimer) {
        pollTimer = window.setInterval(refresh, 1000);
      }
      return;
    }
    if (pollTimer) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function statusNode(status) {
    const span = document.createElement('span');
    span.className = 'status ' + status;
    if (status === 'processing') {
      const dot = document.createElement('span');
      dot.className = 'dot';
      dot.setAttribute('aria-hidden', 'true');
      span.appendChild(dot);
    }
    span.appendChild(document.createTextNode(labels[status] || status));
    return span;
  }

  function detailFor(job) {
    if (job.status === 'processing' && job.elapsed_s != null) {
      return 'Procesando, ' + Math.round(job.elapsed_s) + ' s';
    }
    if (job.status === 'error') {
      return job.error || job.detail || 'Error';
    }
    if (job.status === 'cancelled') {
      return 'Cancelado';
    }
    return job.detail || labels[job.status] || '';
  }

  function cell(label) {
    const td = document.createElement('td');
    if (label) td.dataset.label = label;
    return td;
  }

  function renderEmpty() {
    const tr = document.createElement('tr');
    tr.className = 'empty-row';
    const td = cell('');
    td.colSpan = 4;
    const title = document.createElement('p');
    title.className = 'empty-title';
    title.textContent = 'No hay PDFs en este lote.';
    const body = document.createElement('p');
    body.className = 'empty-body';
    body.textContent = 'Arrastra archivos o elige PDFs para empezar. La lista queda vacía hasta que añadas algo.';
    const again = document.createElement('button');
    again.type = 'button';
    again.className = 'empty-link';
    again.textContent = 'Elegir PDFs';
    again.addEventListener('click', function () { fileInput.click(); });
    td.append(title, body, again);
    tr.appendChild(td);
    rowsEl.appendChild(tr);
  }

  function formatSize(bytes) {
    if (bytes == null || !isFinite(bytes)) return '';
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
    return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
  }

  function sizeSuffix(output) {
    const size = formatSize(output.size_bytes);
    return size ? ' · ' + size : '';
  }

  function downloadLink(output, text) {
    const link = document.createElement('a');
    link.className = 'download';
    link.href = output.download_url;
    link.textContent = text;
    if (output.name) link.setAttribute('download', output.name);
    return link;
  }

  function appendOutputs(container, job) {
    const outputs = Array.isArray(job.outputs) ? job.outputs : [];
    if (outputs.length === 0) {
      if (!job.output_name) return;
      const epub = document.createElement('div');
      epub.className = 'epub';
      epub.textContent = job.output_name;
      container.appendChild(epub);
      return;
    }
    if (outputs.length === 1) {
      const output = outputs[0];
      const line = document.createElement('div');
      line.className = 'epub';
      line.appendChild(downloadLink(output, 'Descargar'));
      line.appendChild(
        document.createTextNode(' ' + output.name + sizeSuffix(output))
      );
      container.appendChild(line);
      return;
    }
    const summary = document.createElement('div');
    summary.className = 'epub';
    summary.textContent = outputs.length + ' partes';
    const parts = document.createElement('div');
    parts.className = 'parts';
    outputs.forEach(function (output) {
      const text = 'Parte ' + output.part_index + '/' + output.part_total +
        ' · ' + output.name + sizeSuffix(output);
      parts.appendChild(downloadLink(output, text));
    });
    container.append(summary, parts);
  }

  function renderServerRow(job, index) {
    const tr = document.createElement('tr');

    const num = cell('Número');
    num.className = 'num';
    num.textContent = String(index + 1).padStart(2, '0');

    const fileCell = cell('Archivo');
    const file = document.createElement('div');
    file.className = 'file';
    file.textContent = job.filename;
    fileCell.appendChild(file);
    if (job.status === 'done') {
      appendOutputs(fileCell, job);
    }

    const detail = cell('Detalle');
    detail.className = 'detail';
    detail.textContent = detailFor(job);

    const statusCell = cell('Estado');
    statusCell.appendChild(statusNode(job.status));

    tr.append(num, fileCell, detail, statusCell);
    rowsEl.appendChild(tr);
  }

  function renderLocalRow(item, index) {
    const tr = document.createElement('tr');

    const num = cell('Número');
    num.className = 'num';
    num.textContent = String(index + 1).padStart(2, '0');

    const fileCell = cell('Archivo');
    const file = document.createElement('div');
    file.className = 'file';
    file.textContent = item.name;
    fileCell.appendChild(file);

    const detail = cell('Detalle');
    detail.className = 'detail';
    detail.textContent = 'Pendiente de subir';

    const statusCell = cell('Estado');
    statusCell.appendChild(statusNode('pending'));

    tr.append(num, fileCell, detail, statusCell);
    rowsEl.appendChild(tr);
  }

  function render() {
    rowsEl.textContent = '';

    const done = serverJobs.filter(function (job) { return job.status === 'done'; }).length;
    const total = serverJobs.length + localFiles.length;
    const pendingServer = serverJobs.some(function (job) { return job.status === 'pending'; });

    countEl.textContent = total === 1 ? '1 archivo' : total + ' archivos';
    summaryEl.textContent = total === 0 ? 'Sin archivos' : done + ' de ' + total + ' listos';
    convertBtn.disabled = uploading || localFiles.length === 0;
    convertBtn.textContent = uploading ? 'Subiendo' : 'Convertir lote';
    cancelBtn.hidden = !pendingServer;

    if (total === 0) {
      renderEmpty();
      return;
    }

    serverJobs.forEach(function (job, index) {
      renderServerRow(job, index);
    });
    localFiles.forEach(function (item, index) {
      renderLocalRow(item, serverJobs.length + index);
    });
  }

  async function refresh() {
    try {
      const data = await api('/api/jobs');
      serverJobs = Array.isArray(data.jobs) ? data.jobs : [];
    } catch (err) {
      setError('No se pudieron leer los trabajos: ' + err.message);
    }
    render();
    schedulePoll();
  }

  function addFiles(list) {
    const files = Array.from(list || []);
    const pdfs = files.filter(function (file) { return /\.pdf$/i.test(file.name); });
    const skipped = files.length - pdfs.length;

    pdfs.forEach(function (file) {
      localFiles.push({ key: newKey(), file: file, name: file.name });
    });

    if (skipped > 0) {
      setError('Se ignoraron ' + skipped + ' archivo(s) que no son PDF.');
    } else {
      clearError();
    }
    render();
  }

  async function convert() {
    if (uploading || localFiles.length === 0) return;

    const target = outpath.value.trim();
    if (!target) {
      setError('Escribe una carpeta de salida antes de convertir.');
      outpath.focus();
      return;
    }

    const qualityValue = Number(quality.value);
    if (!Number.isInteger(qualityValue) || qualityValue < 1 || qualityValue > 100) {
      setError('La calidad de imagen debe ser un número entre 1 y 100.');
      quality.focus();
      return;
    }

    const batch = localFiles.slice();
    uploading = true;
    clearError();
    render();

    const form = new FormData();
    batch.forEach(function (item) {
      form.append('files', item.file, item.name);
    });
    form.append('output_dir', target);
    form.append('split_mode', split.value);
    form.append('image_quality', String(qualityValue));
    form.append('keep_intermediate', keep.checked ? 'true' : 'false');
    form.append('overwrite', overwrite.checked ? 'true' : 'false');

    try {
      await api('/api/upload', { method: 'POST', body: form });
      localFiles = localFiles.filter(function (item) { return batch.indexOf(item) === -1; });
      clearError();
      await refresh();
    } catch (err) {
      setError('No se pudo iniciar la conversión: ' + err.message);
    } finally {
      uploading = false;
      render();
      schedulePoll();
    }
  }

  async function cancelPending() {
    try {
      await api('/api/jobs/cancel-pending', { method: 'POST' });
      await refresh();
    } catch (err) {
      setError('No se pudieron cancelar los pendientes: ' + err.message);
    }
  }

  async function clearAll() {
    if (uploading || serverJobs.some(function (job) { return job.status === 'processing'; })) {
      setError('Hay una conversión en curso; espera a que termine para vaciar.');
      return;
    }
    const cleared = localFiles.slice();
    try {
      if (serverJobs.some(function (job) { return job.status === 'pending'; })) {
        await api('/api/jobs/cancel-pending', { method: 'POST' });
      }
      await api('/api/jobs/clear', { method: 'POST' });
      localFiles = localFiles.filter(function (item) { return cleared.indexOf(item) === -1; });
      clearError();
      await refresh();
    } catch (err) {
      setError('No se pudo vaciar el lote: ' + err.message);
    }
  }

  fileInput.addEventListener('change', function () {
    addFiles(fileInput.files);
    fileInput.value = '';
  });

  ['dragenter', 'dragover'].forEach(function (type) {
    drop.addEventListener(type, function (event) {
      event.preventDefault();
      drop.classList.add('is-over');
    });
  });

  ['dragleave', 'drop'].forEach(function (type) {
    drop.addEventListener(type, function (event) {
      event.preventDefault();
      drop.classList.remove('is-over');
    });
  });

  drop.addEventListener('drop', function (event) {
    if (event.dataTransfer && event.dataTransfer.files) {
      addFiles(event.dataTransfer.files);
    }
  });

  outpath.addEventListener('input', function () {
    if (outpath.value.trim()) clearError();
  });

  convertBtn.addEventListener('click', convert);
  cancelBtn.addEventListener('click', cancelPending);
  clearBtn.addEventListener('click', clearAll);

  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) refresh();
  });

  async function init() {
    try {
      const data = await api('/api/config');
      config = data;
      outpath.value = data.output_dir || '';
      maxUpload.textContent = String(data.max_upload_mb || 250);
    } catch (err) {
      setError('No se pudo leer la configuración: ' + err.message);
    }
    await refresh();
  }

  init();
})();
