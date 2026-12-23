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
  let busy = false;
  let errorMessage = '';
  const labels = en ? {
    title: 'Ask about SINYAL', intro: 'I can explain the current page, district reports, signals and forecasts using SINYAL data.',
    suggestions: ['What does this page show?', 'Why might data be missing?', 'How are forecasts different from signals?'],
    you: 'You', source: 'View source', thinking: 'Checking SINYAL data…',
    setup: 'An administrator needs to add the OpenAI API key.', limit: 'Please wait a minute before asking again.',
    error: 'The agent is temporarily unavailable. Please try again.',
    imageError: 'Use up to three PNG, JPEG, or WebP images, 5 MB each.',
    imageQuestion: 'Please explain this image in the context of SINYAL.', remove: 'Remove image'
  } : {
    title: 'Tanyakan tentang SINYAL', intro: 'Saya dapat menjelaskan halaman ini, laporan wilayah, sinyal, dan prakiraan dengan data SINYAL.',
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
      box.append(element('b', '', message.role === 'user' ? labels.you : 'SINYAL Agent'), element('p', '', message.content));
      if (message.images && message.images.length) box.append(imageRow(message.images, false));
      (message.sources || []).filter(path => path.startsWith('/')).forEach(path => {
        const link = element('a', '', `${labels.source} ↗`); link.href = path; box.append(link);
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
    messages.push({role: 'user', content: question, images: attachments}); field.value = ''; errorMessage = ''; busy = true; renderPending(); render();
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
      messages.push({role: 'assistant', content: result.answer, sources: result.sources || []});
    } catch (error) {
      messages.pop(); field.value = value; pending.push(...attachments);
      errorMessage = error.message === 'not_configured' ? labels.setup : error.message === 'rate_limited' ? labels.limit :
        ['invalid_image', 'too_many_images'].includes(error.message) ? labels.imageError : labels.error;
    } finally { busy = false; renderPending(); render(); }
  }
  launcher.addEventListener('click', () => {root.hidden = false; launcher.setAttribute('aria-expanded', 'true'); render(); field.focus();});
  root.querySelectorAll('[data-agent-close]').forEach(node => node.addEventListener('click', () => {root.hidden = true; launcher.setAttribute('aria-expanded', 'false'); launcher.focus();}));
  root.querySelector('[data-agent-new]').addEventListener('click', () => {imageUrls.forEach(URL.revokeObjectURL); imageUrls.length = 0; pending.length = 0; messages.length = 0; errorMessage = ''; field.value = ''; renderPending(); render(); field.focus();});
  form.addEventListener('submit', event => {event.preventDefault(); send(field.value);});
  field.addEventListener('keydown', event => {if (event.key === 'Enter' && !event.shiftKey) {event.preventDefault(); send(field.value);}});
  document.addEventListener('keydown', event => {if (event.key === 'Escape' && !root.hidden) {root.hidden = true; launcher.setAttribute('aria-expanded', 'false'); launcher.focus();}});
})();
