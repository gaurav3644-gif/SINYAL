(() => {
  const root = document.getElementById('sinyal-agent');
  const launcher = document.querySelector('[data-agent-open]');
  if (!root || !launcher) return;
  const en = root.dataset.language === 'en';
  const chat = root.querySelector('[data-agent-chat]');
  const field = root.querySelector('[data-agent-question]');
  const form = root.querySelector('[data-agent-form]');
  const submit = form.querySelector('button[type=submit]');
  const messages = [];
  let busy = false;
  let errorMessage = '';
  const labels = en ? {
    title: 'Ask about SINYAL', intro: 'I can explain the current page, district reports, signals and forecasts using SINYAL data.',
    suggestions: ['What does this page show?', 'Why might data be missing?', 'How are forecasts different from signals?'],
    you: 'You', source: 'View source', thinking: 'Checking SINYAL data…',
    setup: 'An administrator needs to add the OpenAI API key.', limit: 'Please wait a minute before asking again.',
    error: 'The agent is temporarily unavailable. Please try again.'
  } : {
    title: 'Tanyakan tentang SINYAL', intro: 'Saya dapat menjelaskan halaman ini, laporan wilayah, sinyal, dan prakiraan dengan data SINYAL.',
    suggestions: ['Apa arti halaman ini?', 'Mengapa data bisa tidak tersedia?', 'Apa perbedaan prakiraan dan sinyal?'],
    you: 'Anda', source: 'Lihat sumber', thinking: 'Memeriksa data SINYAL…',
    setup: 'Administrator perlu menambahkan kunci API OpenAI.', limit: 'Mohon tunggu satu menit sebelum bertanya lagi.',
    error: 'Agen sementara tidak tersedia. Coba lagi.'
  };
  function element(tag, cls, content) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (content) node.textContent = content;
    return node;
  }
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
      (message.sources || []).filter(path => path.startsWith('/')).forEach(path => {
        const link = element('a', '', `${labels.source} ↗`); link.href = path; box.append(link);
      }); chat.append(box);
    });
    if (busy) chat.append(element('div', '', labels.thinking));
    if (errorMessage) chat.append(element('div', 'sinyal-agent-error', errorMessage));
    chat.scrollTop = chat.scrollHeight;
  }
  async function send(value) {
    const question = value.trim(); if (!question || busy) return;
    const history = messages.map(({role, content}) => ({role, content}));
    messages.push({role: 'user', content: question}); field.value = ''; errorMessage = ''; busy = true; submit.disabled = true; render();
    try {
      const response = await fetch('/frontend/agent/', {
        method: 'POST', credentials: 'include', cache: 'no-store',
        headers: {'Content-Type': 'application/json', 'X-CSRFToken': root.dataset.csrf},
        body: JSON.stringify({message: question, history, context: {page: root.dataset.page || 'other'}})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'error');
      messages.push({role: 'assistant', content: result.answer, sources: result.sources || []});
    } catch (error) {
      messages.pop(); field.value = question;
      errorMessage = error.message === 'not_configured' ? labels.setup : error.message === 'rate_limited' ? labels.limit : labels.error;
    } finally { busy = false; submit.disabled = false; render(); }
  }
  launcher.addEventListener('click', () => {root.hidden = false; launcher.setAttribute('aria-expanded', 'true'); render(); field.focus();});
  root.querySelectorAll('[data-agent-close]').forEach(node => node.addEventListener('click', () => {root.hidden = true; launcher.setAttribute('aria-expanded', 'false'); launcher.focus();}));
  root.querySelector('[data-agent-new]').addEventListener('click', () => {messages.length = 0; errorMessage = ''; field.value = ''; render(); field.focus();});
  form.addEventListener('submit', event => {event.preventDefault(); send(field.value);});
  field.addEventListener('keydown', event => {if (event.key === 'Enter' && !event.shiftKey) {event.preventDefault(); send(field.value);}});
  document.addEventListener('keydown', event => {if (event.key === 'Escape' && !root.hidden) {root.hidden = true; launcher.setAttribute('aria-expanded', 'false'); launcher.focus();}});
})();
