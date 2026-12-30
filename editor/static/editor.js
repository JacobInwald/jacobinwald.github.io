const SAVE_DELAY_MS = 500;

// Field kinds: text, url, date, long (paragraph), markdown, check,
// lines (one list entry per line), commas (comma-separated list), list (repeating group)
const LINK_FIELDS = [
  { key: 'name', label: 'Name' },
  { key: 'url', label: 'Address', kind: 'url' },
  { key: 'description', label: 'Description', kind: 'long' },
];

const SECTIONS = {
  profile: {
    label: 'Profile & skills',
    preview: '/overview/',
    fields: [
      { key: 'name', label: 'Name' },
      { key: 'status', label: 'Job' },
      { key: 'location', label: 'Location' },
      { key: 'bio', label: 'Bio', kind: 'long' },
      { key: 'social.github', label: 'GitHub address', kind: 'url' },
      { key: 'social.linkedin', label: 'LinkedIn address', kind: 'url' },
      {
        key: 'skill_categories', label: 'Skills', kind: 'list', noun: 'skill group',
        blank: { name: '', skills: [] },
        fields: [
          { key: 'name', label: 'Group' },
          { key: 'skills', label: 'Skills', kind: 'commas', hint: 'Separate with commas' },
        ],
      },
    ],
  },
  projects: {
    label: 'Projects',
    preview: '/projects/',
    noun: 'project',
    blank: { title: '', description: '', github_url: null, demo_url: null, featured: false },
    fields: [
      { key: 'title', label: 'Title' },
      { key: 'description', label: 'Description', kind: 'long' },
      { key: 'github_url', label: 'GitHub address', kind: 'url' },
      { key: 'demo_url', label: 'Live demo address', kind: 'url' },
      { key: 'featured', label: 'Show on the Overview page (first three)', kind: 'check' },
    ],
  },
  experience: {
    label: 'Experience',
    preview: '/experience/',
    noun: 'job',
    blank: { role: '', company: '', period: '', description: '', highlights: [] },
    fields: [
      { key: 'role', label: 'Role' },
      { key: 'company', label: 'Company' },
      { key: 'period', label: 'Dates' },
      { key: 'description', label: 'Description', kind: 'long' },
      { key: 'highlights', label: 'Highlights', kind: 'lines', hint: 'One per line' },
    ],
  },
};

const POST_FIELDS = [
  { key: 'meta.title', label: 'Title' },
  { key: 'meta.date', label: 'Date', kind: 'date' },
  { key: 'meta.summary', label: 'Summary', kind: 'long', hint: 'Shown on the Writing page' },
  {
    key: 'body', label: 'Article', kind: 'markdown',
    hint: 'Drag in or paste photos. Text inside the [ ] becomes the caption; '
      + 'photos on neighbouring lines sit side by side.',
  },
  {
    key: 'meta.links', label: 'Links', kind: 'list', noun: 'link',
    blank: { name: '', url: '', description: '' }, fields: LINK_FIELDS,
  },
];

const sectionsEl = document.getElementById('sections');
const formEl = document.getElementById('form');
const headingEl = document.getElementById('heading');
const statusEl = document.getElementById('status');
const previewEl = document.getElementById('preview');

let documents = []; // everything editable: { id, label, preview, url, content, version, ... }
let current = null;
let nextFieldId = 0;

// ---------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------
function el(tag, properties = {}, ...children) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...children);
  return node;
}

function getValue(target, key) {
  return key.split('.').reduce((value, part) => value?.[part], target);
}

function setValue(target, key, value) {
  const parts = key.split('.');
  const last = parts.pop();
  const parent = parts.reduce((value, part) => (value[part] ??= {}), target);
  parent[last] = value;
}

async function request(method, url, body) {
  const response = await fetch(url, {
    method,
    headers: body && !(body instanceof Blob) ? { 'Content-Type': 'application/json' } : {},
    body: body instanceof Blob ? body : body && JSON.stringify(body),
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = typeof result.detail === 'string' ? result.detail : response.statusText;
    throw Object.assign(new Error(message), { status: response.status });
  }
  return result;
}

function setStatus(message, isError = false) {
  statusEl.textContent = message;
  statusEl.classList.toggle('error', isError);
}

// ---------------------------------------------------------------
// Saving: automatic, shortly after typing stops
// ---------------------------------------------------------------
function changed() {
  const doc = current;
  doc.dirty = true;
  setStatus(doc.conflict ? CONFLICT_MESSAGE : 'Saving…', doc.conflict);
  clearTimeout(doc.timer);
  doc.timer = setTimeout(() => save(doc), SAVE_DELAY_MS);
}

const CONFLICT_MESSAGE = 'Not saved: this file changed outside the editor. Copy your text, then reload.';

// One save at a time per document, since each needs the version the last one returned
function save(doc) {
  clearTimeout(doc.timer);
  doc.saving = (doc.saving ?? Promise.resolve()).then(async () => {
    if (!doc.dirty || doc.conflict || doc.deleted) return;
    doc.dirty = false;
    try {
      const body = doc.slug ? doc.content : { data: doc.content };
      const { version } = await request('PUT', doc.url, { ...body, version: doc.version });
      doc.version = version;
      if (doc === current && !doc.dirty) setStatus('Saved');
      if (doc === current) await refreshPreview();
    } catch (error) {
      doc.dirty = true;
      doc.conflict = error.status === 409;
      const message = doc.conflict ? CONFLICT_MESSAGE : `Not saved: ${error.message}`;
      if (doc === current) setStatus(message, true);
    }
  });
  return doc.saving;
}

window.addEventListener('beforeunload', (e) => {
  if (documents.some(doc => doc.dirty)) e.preventDefault();
});

// Swaps the content in place, so the preview keeps its scroll position
async function refreshPreview() {
  const { preview } = current;
  const html = await (await fetch(preview)).text();
  if (current.preview !== preview) return;

  const target = previewEl.contentDocument?.getElementById('editor-content-wrapper');
  if (!target || previewEl.contentWindow.location.pathname !== preview) {
    previewEl.src = preview;
    return;
  }
  const page = new DOMParser().parseFromString(html, 'text/html');
  target.innerHTML = page.getElementById('editor-content-wrapper').innerHTML;
}

// ---------------------------------------------------------------
// Form
// ---------------------------------------------------------------
function renderField(target, field) {
  if (field.kind === 'list') return renderList(target, field);

  const id = `field-${nextFieldId++}`;
  const value = getValue(target, field.key);
  const label = el('label', { htmlFor: id, textContent: field.label });
  const wrapper = el('div', { className: 'form-field' });
  const update = (newValue) => {
    setValue(target, field.key, newValue);
    changed();
  };

  if (field.kind === 'check') {
    const input = el('input', { id, type: 'checkbox', checked: Boolean(value) });
    input.addEventListener('change', () => update(input.checked));
    label.className = 'checkbox';
    label.prepend(input);
    wrapper.append(label);
    return wrapper;
  }

  const isMultiline = ['long', 'markdown', 'lines', 'commas'].includes(field.kind);
  const input = el(isMultiline ? 'textarea' : 'input', { id, className: 'text-input' });
  if (field.kind === 'markdown') input.classList.add('markdown');
  if (field.kind === 'date') input.type = 'date';
  if (field.kind === 'url') Object.assign(input, { type: 'url', placeholder: 'https://' });

  const splitters = { lines: '\n', commas: ',' };
  const separator = splitters[field.kind];
  if (separator) {
    input.value = (value ?? []).join(separator === ',' ? ', ' : separator);
  } else {
    input.value = value ?? '';
  }
  input.addEventListener('input', () => {
    if (separator) update(input.value.split(separator).map(s => s.trim()).filter(Boolean));
    else if (field.kind === 'url') update(input.value.trim() || null);
    else update(input.value);
  });

  wrapper.append(label);
  if (field.kind === 'markdown') wrapper.append(renderToolbar(input));
  wrapper.append(input);
  if (field.hint) wrapper.append(el('div', { className: 'hint', textContent: field.hint }));
  return wrapper;
}

function renderList(target, field) {
  const container = el('section');
  if (field.label) {
    container.append(el('h2', { className: 'list-title', textContent: field.label }));
  }
  const items = field.key ? (getValue(target, field.key) ?? []) : target;

  const commit = () => {
    if (field.key) setValue(target, field.key, items);
    changed();
    const updated = renderList(target, field);
    container.replaceWith(updated);
    return updated;
  };
  const button = (text, title, disabled, action) => {
    const node = el('button', { type: 'button', textContent: text, title, disabled });
    node.addEventListener('click', action);
    return node;
  };
  const move = (from, to) => {
    items.splice(to, 0, ...items.splice(from, 1));
    commit();
  };

  items.forEach((item, i) => {
    const getName = () => item[field.fields[0].key] || `New ${field.noun}`;
    const heading = el('strong');
    const itemEl = el('div', { className: 'item', role: 'group' },
      el('div', { className: 'item-header' },
        heading,
        button('↑', 'Move up', i === 0, () => move(i, i - 1)),
        button('↓', 'Move down', i === items.length - 1, () => move(i, i + 1)),
        button('Remove', '', false, () => {
          if (!window.confirm(`Remove “${getName()}”?`)) return;
          items.splice(i, 1);
          commit();
        })),
      ...field.fields.map(child => renderField(item, child)));
    const showName = () => {
      heading.textContent = getName();
      itemEl.ariaLabel = getName();
    };
    showName();
    itemEl.addEventListener('input', showName);
    container.append(itemEl);
  });

  const add = button(`Add ${field.noun}`, '', false, () => {
    items.push(structuredClone(field.blank));
    commit().querySelector(':scope > .item:last-of-type input').focus();
  });
  add.className = 'action-btn';
  container.append(add);
  return container;
}

// ---------------------------------------------------------------
// Markdown toolbar
// ---------------------------------------------------------------
function renderToolbar(textarea) {
  // insertText, unlike setting the value, keeps the browser's undo history
  const replaceSelection = (text) => {
    textarea.focus();
    document.execCommand(text ? 'insertText' : 'delete', false, text);
  };
  const selected = () => textarea.value.slice(textarea.selectionStart, textarea.selectionEnd);

  const wrap = (before, after, placeholder) => () => {
    const text = selected() || placeholder;
    const start = textarea.selectionStart + before.length;
    replaceSelection(before + text + after);
    textarea.setSelectionRange(start, start + text.length);
  };
  const prefixLines = prefix => () => {
    const { value, selectionStart, selectionEnd } = textarea;
    const start = value.lastIndexOf('\n', selectionStart - 1) + 1;
    const lineEnd = value.indexOf('\n', selectionEnd);
    textarea.setSelectionRange(start, lineEnd === -1 ? value.length : lineEnd);
    const lines = selected().split('\n').map(line => prefix + line).join('\n');
    // Lists and quotes need a blank line above them to be recognised
    const needsGap = start > 0 && !value.slice(0, start).endsWith('\n\n');
    replaceSelection((needsGap ? '\n' : '') + lines);
  };
  const link = () => {
    const text = selected() || 'link text';
    const start = textarea.selectionStart + text.length + 3;
    replaceSelection(`[${text}](https://)`);
    textarea.setSelectionRange(start, start + 'https://'.length);
  };

  const actions = [
    ['Bold', wrap('**', '**', 'bold text'), 'b'],
    ['Italic', wrap('*', '*', 'italic text'), 'i'],
    ['Link', link, 'k'],
    ['Heading', prefixLines('## ')],
    ['List', prefixLines('- ')],
    ['Quote', prefixLines('> ')],
    ['Code', wrap('`', '`', 'code')],
    ['Photo', () => fileInput.click()],
  ];

  const addPhotos = async (files) => {
    const photos = [...files].filter(file => file.type.startsWith('image/') || /\.hei[cf]$/i.test(file.name));
    if (photos.length === 0) return;
    const doc = current;
    const lines = [];
    let failure = null;
    setStatus(photos.length > 1 ? 'Adding photos…' : 'Adding photo…');
    for (const photo of photos) {
      try {
        const url = `${doc.url}/photos?name=${encodeURIComponent(photo.name)}`;
        lines.push(`![](${(await request('POST', url, photo)).url})`);
      } catch (error) {
        failure = `${photo.name} wasn't added: ${error.message}`;
      }
    }
    if (lines.length > 0 && textarea.isConnected) {
      // In their own paragraph, with the cursor ready for the first caption
      const before = textarea.value.slice(0, textarea.selectionStart);
      const after = textarea.value.slice(textarea.selectionEnd);
      const gapBefore = before.trim() ? '\n'.repeat(2 - Math.min(2, before.match(/\n*$/)[0].length)) : '';
      const gapAfter = '\n'.repeat(2 - Math.min(2, after.match(/^\n*/)[0].length));
      const start = textarea.selectionStart + gapBefore.length;
      replaceSelection(gapBefore + lines.join('\n') + gapAfter);
      textarea.setSelectionRange(start + 2, start + 2);
    }
    if (failure) setStatus(failure, true);
  };
  const fileInput = el('input', {
    type: 'file', accept: 'image/*,.heic,.heif', multiple: true, hidden: true,
  });
  fileInput.addEventListener('change', async () => {
    await addPhotos(fileInput.files);
    fileInput.value = '';
  });
  textarea.addEventListener('paste', (e) => {
    if (e.clipboardData.files.length === 0) return;
    e.preventDefault();
    addPhotos(e.clipboardData.files);
  });
  textarea.addEventListener('dragover', (e) => {
    if (e.dataTransfer.types.includes('Files')) e.preventDefault();
  });
  textarea.addEventListener('drop', (e) => {
    if (e.dataTransfer.files.length === 0) return;
    e.preventDefault();
    addPhotos(e.dataTransfer.files);
  });
  textarea.addEventListener('keydown', (e) => {
    const action = (e.ctrlKey || e.metaKey) && actions.find(([, , key]) => key === e.key);
    if (!action) return;
    e.preventDefault();
    action[1]();
  });

  return el('div', { className: 'toolbar' }, fileInput, ...actions.map(([name, run, key]) => {
    const button = el('button', {
      type: 'button', textContent: name, title: key ? `Ctrl+${key.toUpperCase()}` : '',
    });
    button.addEventListener('click', run);
    return button;
  }));
}

// ---------------------------------------------------------------
// Sections
// ---------------------------------------------------------------
function open(doc) {
  if (current?.dirty) save(current);
  current = doc;
  window.location.hash = doc.id;
  headingEl.textContent = doc.slug ? 'Article' : doc.label;
  setStatus(doc.conflict ? CONFLICT_MESSAGE : '', doc.conflict);

  if (doc.slug) {
    const remove = el('button', {
      type: 'button', className: 'action-btn danger', textContent: 'Delete article',
    });
    remove.addEventListener('click', () => deletePost(doc));
    formEl.replaceChildren(...POST_FIELDS.map(field => renderField(doc.content, field)), remove);
  } else if (Array.isArray(doc.content)) {
    formEl.replaceChildren(renderList(doc.content, SECTIONS[doc.id]));
    formEl.querySelector('.list-title')?.remove();
  } else {
    const { fields } = SECTIONS[doc.id];
    formEl.replaceChildren(...fields.map(field => renderField(doc.content, field)));
  }
  formEl.parentElement.scrollTop = 0;
  previewEl.src = doc.preview;
  renderSections();
}

function renderSections() {
  const item = (doc) => {
    const button = el('button', {
      type: 'button',
      textContent: doc.slug ? doc.content.meta.title || doc.slug : doc.label,
      className: doc === current ? 'selected' : '',
    });
    button.addEventListener('click', () => open(doc));
    return button;
  };
  const posts = documents.filter(doc => doc.slug)
    .sort((a, b) => b.content.meta.date.localeCompare(a.content.meta.date));
  const add = el('button', { type: 'button', textContent: '+ New article' });
  add.addEventListener('click', createPost);

  sectionsEl.replaceChildren(
    el('h2', { textContent: 'Pages' }), ...documents.filter(doc => !doc.slug).map(item),
    el('h2', { textContent: 'Articles' }), ...posts.map(item), add);
}

function postDocument({ slug, meta, body, version }) {
  return {
    id: `post-${slug}`,
    slug,
    preview: `/blog/${slug}/`,
    url: `/edit/api/posts/${slug}`,
    content: { meta, body },
    version,
  };
}

async function createPost() {
  const title = window.prompt('Title of the new article (this also sets its web address):');
  if (!title?.trim()) return;
  try {
    const doc = postDocument(await request('POST', '/edit/api/posts', { title }));
    documents.push(doc);
    open(doc);
  } catch (error) {
    setStatus(`Couldn't create it: ${error.message}`, true);
  }
}

async function deletePost(doc) {
  if (!window.confirm(`Delete “${doc.content.meta.title}”? This removes the file and its photos.`)) return;
  await save(doc);
  try {
    await request('DELETE', `${doc.url}?version=${doc.version}`);
    doc.deleted = true;
    doc.dirty = false;
    documents = documents.filter(d => d !== doc);
    open(documents[0]);
  } catch (error) {
    setStatus(`Couldn't delete it: ${error.message}`, true);
  }
}

formEl.addEventListener('submit', e => e.preventDefault());
// Keep article titles in the sidebar up to date
formEl.addEventListener('input', () => { if (current.slug) renderSections(); });

request('GET', '/edit/api/content').then(({ data, posts }) => {
  documents = [
    ...Object.entries(SECTIONS).map(([id, { label, preview }]) => ({
      id, label, preview, url: `/edit/api/data/${id}`, content: data[id].data, version: data[id].version,
    })),
    ...posts.map(postDocument),
  ];
  open(documents.find(doc => `#${doc.id}` === window.location.hash) ?? documents[0]);
}).catch(error => setStatus(`Couldn't load the content: ${error.message}`, true));
