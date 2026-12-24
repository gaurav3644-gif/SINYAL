(() => {
  const root = document.getElementById('sinyal-agent');
  const launcher = document.querySelector('[data-agent-open]');
  if (!root || !launcher) return;
  const en = root.dataset.language === 'en';
  const chat = root.querySelector('[data-agent-chat]');
  const field = root.querySelector('[data-agent-question]');
  const form = root.querySelector('[data-agent-form]');
  const submit = form.querySelector('button[type=submit]');
  const imageInput = form.querySelector('[data-agent-images]');
  const attach = form.querySelector('[data-agent-attach]');
  const pendingView = form.querySelector('[data-agent-pending]');
  const pending = [];
  const imageUrls = [];
  const maxImages = 3;
  const maxBytes = 5 * 1024 * 1024;
  const messages = [];
  const storageKey = `sinyal-agent-chat:${root.dataset.user || 'user'}`;
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey) || '[]');
    if (Array.isArray(saved)) messages.push(...saved.slice(-20).filter(item =>
      item && ['user', 'assistant'].includes(item.role) && typeof item.content === 'string'));
    if (sessionStorage.getItem(`${storageKey}:open`) === '1') {
      root.hidden = false; root.inert = false; root.setAttribute('aria-hidden', 'false');
      root.classList.add('is-open'); launcher.setAttribute('aria-expanded', 'true');
    }
  } catch { /* Ignore unavailable or invalid browser storage. */ }
  let busy = false;
  let errorMessage = '';
  const labels = en ? {
    title: 'Ask the SINYAL Agent', intro: 'Ask about SINYAL data, images, or general topics. I can check current facts on the web.',
    suggestions: ['What does this page show?', 'Why might data be missing?', 'How are forecasts different from signals?'],
    you: 'You', source: 'View source', thinking: 'Checking SINYAL data…',
    setup: 'An administrator needs to add the OpenAI API key.', limit: 'Please wait a minute before asking again.',
    error: 'The agent is temporarily unavailable. Please try again.',
    imageError: 'Use up to three PNG, JPEG, or WebP images, 5 MB each.',
    imageQuestion: 'Please explain this image in the context of SINYAL.', remove: 'Remove image'
  } : {
    title: 'Tanyakan kepada Agen SINYAL', intro: 'Tanyakan tentang data SINYAL, gambar, atau topik umum. Saya dapat memeriksa fakta terkini di web.',
    suggestions: ['Apa arti halaman ini?', 'Mengapa data bisa tidak tersedia?', 'Apa perbedaan prakiraan dan sinyal?'],
    you: 'Anda', source: 'Lihat sumber', thinking: 'Memeriksa data SINYAL…',
    setup: 'Administrator perlu menambahkan kunci API OpenAI.', limit: 'Mohon tunggu satu menit sebelum bertanya lagi.',
    error: 'Agen sementara tidak tersedia. Coba lagi.',
    imageError: 'Gunakan maksimal tiga gambar PNG, JPEG, atau WebP, 5 MB per gambar.',
    imageQuestion: 'Tolong jelaskan gambar ini dalam konteks SINYAL.', remove: 'Hapus gambar'
  };
  function element(tag, cls, content) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (content) node.textContent = content;
    return node;
  }
  function appendFormattedAnswer(parent, text) {
    const bold = /\*\*([^*\n]+)\*\*/g;
    let cursor = 0;
    for (const match of text.matchAll(bold)) {
      const start = match.index;
      if (start > cursor) parent.append(document.createTextNode(text.slice(cursor, start)));
      parent.append(element('strong', '', match[1]));
      cursor = start + match[0].length;
    }
    if (cursor < text.length) parent.append(document.createTextNode(text.slice(cursor)));
  }
  function imageRow(items, removable) {
    const row = element('div', removable ? 'sinyal-agent-pending-images' : 'sinyal-agent-msg-images');
    items.forEach(item => {
      const tile = element('div', 'sinyal-agent-image-tile');
      const img = element('img'); img.src = item.url; img.alt = item.file.name; tile.append(img);
      if (removable) {
        const button = element('button', '', '×'); button.type = 'button'; button.setAttribute('aria-label', `${labels.remove}: ${item.file.name}`);
        button.addEventListener('click', () => {
          pending.splice(pending.indexOf(item), 1);
          imageUrls.splice(imageUrls.indexOf(item.url), 1);
          URL.revokeObjectURL(item.url); renderPending();
        }); tile.append(button);
      }
      row.append(tile);
    });
    return row;
  }
  function renderPending() {
    pendingView.replaceChildren();
    if (pending.length) pendingView.append(imageRow(pending, true));
    attach.disabled = busy || pending.length >= maxImages;
    submit.disabled = busy || (!field.value.trim() && !pending.length);
  }
  imageInput.addEventListener('change', () => {
    const files = Array.from(imageInput.files || []);
    imageInput.value = '';
    if (files.length + pending.length > maxImages || files.some(file =>
      !['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || !file.size || file.size > maxBytes)) {
      errorMessage = labels.imageError; render(); return;
    }
    files.forEach(file => { const url = URL.createObjectURL(file); pending.push({file, url}); imageUrls.push(url); });
    errorMessage = ''; renderPending(); render();
  });
  attach.addEventListener('click', () => imageInput.click());
  field.addEventListener('input', renderPending);
  function render() {
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(messages.slice(-20).map(({images, ...item}) => item)));
    } catch { /* The chat remains available until navigation. */ }
    chat.replaceChildren();
    if (!messages.length) {
      const empty = element('div', 'sinyal-agent-empty');
      empty.append(element('h2', '', labels.title), element('p', '', labels.intro));
      labels.suggestions.forEach(text => {
        const button = element('button', 'sinyal-agent-suggestion', text);
        button.type = 'button'; button.addEventListener('click', () => send(text)); empty.append(button);
      });
      chat.append(empty);
    }
    messages.forEach(message => {
      const box = element('div', `sinyal-agent-msg ${message.role}`);
      const paragraph = element('p');
      if (Array.isArray(message.segments) && message.segments.length) {
        message.segments.forEach(part => {
          if (part.url && part.url.startsWith('https://')) {
            const link = element('a', 'sinyal-agent-inline-citation', part.text);
            link.href = part.url; link.title = part.title || labels.source;
            link.target = '_blank'; link.rel = 'noopener noreferrer'; paragraph.append(link);
          } else if (message.role === 'assistant') appendFormattedAnswer(paragraph, part.text || '');
          else paragraph.append(document.createTextNode(part.text || ''));
        });
      } else if (message.role === 'assistant') appendFormattedAnswer(paragraph, message.content);
      else paragraph.textContent = message.content;
      box.append(element('b', '', message.role === 'user' ? labels.you : 'SINYAL Agent'), paragraph);
      if (message.images && message.images.length) box.append(imageRow(message.images, false));
      else if (message.imageNames && message.imageNames.length) box.append(element('small', 'sinyal-agent-image-names', message.imageNames.join(', ')));
      (message.sources || []).filter(path => path.startsWith('/')).forEach(path => {
        const link = element('a', '', `${labels.source} ↗`); link.href = path; box.append(link);
      });
      (message.citations || []).filter(item => item.url && item.url.startsWith('https://') && !message.segments?.some(part => part.url)).forEach(item => {
        const link = element('a', '', `${item.title} ↗`); link.href = item.url;
        link.target = '_blank'; link.rel = 'noopener noreferrer'; box.append(link);
      }); chat.append(box);
    });
    if (busy) chat.append(element('div', '', labels.thinking));
    if (errorMessage) chat.append(element('div', 'sinyal-agent-error', errorMessage));
    chat.scrollTop = chat.scrollHeight;
  }
  async function send(value) {
    const question = value.trim() || (pending.length ? labels.imageQuestion : ''); if (!question || busy) return;
    const attachments = pending.splice(0);
    const history = messages.map(({role, content}) => ({role, content}));
    messages.push({role: 'user', content: question, images: attachments, imageNames: attachments.map(item => item.file.name)}); field.value = ''; errorMessage = ''; busy = true; renderPending(); render();
    try {
      const body = new FormData();
      body.append('message', question);
      body.append('history', JSON.stringify(history));
      body.append('context', JSON.stringify({page: root.dataset.page || 'other'}));
      attachments.forEach(item => body.append('images', item.file));
      const response = await fetch('/frontend/agent/', {
        method: 'POST', credentials: 'include', cache: 'no-store',
        headers: {'X-CSRFToken': root.dataset.csrf}, body
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'error');
      messages.push({role: 'assistant', content: result.answer, sources: result.sources || [], citations: result.citations || [], segments: result.segments || []});
    } catch (error) {
      messages.pop(); field.value = value; pending.push(...attachments);
      errorMessage = error.message === 'not_configured' ? labels.setup : error.message === 'rate_limited' ? labels.limit :
        ['invalid_image', 'too_many_images'].includes(error.message) ? labels.imageError : labels.error;
    } finally { busy = false; renderPending(); render(); }
  }
  let closeTimer;
  function openPanel() {
    clearTimeout(closeTimer);
    root.hidden = false;
    root.inert = false;
    root.setAttribute('aria-hidden', 'false');
    // Give the hidden panel a starting position before triggering the transition.
    void root.offsetWidth;
    root.classList.add('is-open');
    launcher.setAttribute('aria-expanded', 'true');
    try { sessionStorage.setItem(`${storageKey}:open`, '1'); } catch {}
    render(); field.focus();
  }
  function closePanel() {
    root.classList.remove('is-open');
    root.inert = true;
    root.setAttribute('aria-hidden', 'true');
    launcher.setAttribute('aria-expanded', 'false');
    try { sessionStorage.setItem(`${storageKey}:open`, '0'); } catch {}
    launcher.focus();
    clearTimeout(closeTimer);
    closeTimer = setTimeout(() => { if (!root.classList.contains('is-open')) root.hidden = true; }, 300);
  }
  launcher.addEventListener('click', openPanel);
  root.querySelectorAll('[data-agent-close]').forEach(node => node.addEventListener('click', closePanel));
  root.querySelector('[data-agent-new]').addEventListener('click', () => {imageUrls.forEach(URL.revokeObjectURL); imageUrls.length = 0; pending.length = 0; messages.length = 0; errorMessage = ''; field.value = ''; renderPending(); render(); field.focus();});
  form.addEventListener('submit', event => {event.preventDefault(); send(field.value);});
  field.addEventListener('keydown', event => {if (event.key === 'Enter' && !event.shiftKey) {event.preventDefault(); send(field.value);}});
  document.addEventListener('keydown', event => {if (event.key === 'Escape' && root.classList.contains('is-open')) closePanel();});
  renderPending(); render();
})();
