"use strict";

const $ = id => document.getElementById(id);
const icons = {
  library: "M3 4h4v16H3zM10 4h3v16h-3zM16 5l3-1 3 15-3 1z",
  save: "M4 3h12l5 5v13H3V3zM8 3v6h8V3M7 21v-8h10v8",
  link: "M10 13a5 5 0 0 0 7 0l3-3a5 5 0 1 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 1 0 7 7l2-2",
  token: "M12 2 21 7v10l-9 5-9-5V7zM12 7l4 5-4 5-4-5z",
  zoom: "M10 3a7 7 0 1 0 .01 0M15 15l6 6M7 10h6M10 7v6",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  folder: "M3 18V6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18",
  printer: "M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6zM17 11.5h1",
  sliders: "M4 6h6m4 0h6M4 12h11m4 0h1M4 18h1m4 0h11M12 4a2 2 0 1 0 .01 0M17 10a2 2 0 1 0 .01 0M7 16a2 2 0 1 0 .01 0",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  close: "M6 6l12 12M6 18 18 6",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  list: "M8 5h13M8 12h13M8 19h13M3 5h1M3 12h1M3 19h1",
  cross: "M12 5a7 7 0 1 0 .01 0M12 2v6M12 16v6M2 12h6m8 0h6",
  search: "M10.5 3a7.5 7.5 0 1 0 .01 0M16 16l5 5",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  file: "M6 3h8l5 5v13H6zM14 3v6h5M9 13h7m-7 4h5",
  image: "M3 4h18v16H3zM3 17l5-5 4 4 4-6 5 7M8 7a1 1 0 1 0 .01 0",
  cards: "M8 4h12v16H8zM5 6l-3 1 3 13",
  swap: "M3 8h17l-4-4m4 12H3l4 4",
  flip: "M3 12a9 9 0 1 0 3-7L3 8m0-5v5h5",
  check: "m4 12 5 5L20 6",
  minus: "M5 12h14", plus: "M5 12h14M12 5v14"
};
function icon(key) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', icons[key]);
  svg.append(path);
  return svg;
}
document.querySelectorAll('[data-icon]').forEach(el => el.prepend(icon(el.dataset.icon)));
document.querySelectorAll('.close').forEach(el => el.onclick = () => el.closest('dialog').close());

const sample = `1 Birds of Paradise (RAV) 153
2 Lightning Bolt (STA) 42
1 Sol Ring
2 Counterspell (MH2) 267
1 Swords to Plowshares (STA) 10
1 The One Ring (LTR) 246
1 Dark Ritual (STA) 26
1 Delver of Secrets (ISD) 51
2 Brainstorm (STA) 13
1 Llanowar Elves (DOM) 168
1 Arcane Signet (CMM) 367
1 Beast Within (NPH) 103`;
const languages = {en:'Inglés', es:'Español', fr:'Francés', de:'Alemán', it:'Italiano', pt:'Portugués',
  ja:'Japonés', ko:'Coreano', ru:'Ruso', zhs:'Chino simplificado', zht:'Chino tradicional'};
for (const [code, name] of Object.entries(languages)) {
  for (const id of ['lang','edition-lang']) $(id).add(new Option(name, code));
}
function el(tag, cls, text) {
  const item = document.createElement(tag);
  item.className = cls;
  if (text != null) item.textContent = text;
  return item;
}
function button(cls, label, action, symbol) {
  const b = el('button', cls);
  b.title = label;
  b.setAttribute('aria-label', label);
  b.onclick = action;
  if (symbol) b.append(icon(symbol));
  return b;
}
const post = body => ({method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
async function api(url, init) {
  const resp = await fetch('/api/' + url, init);
  if (!resp.ok) throw Error((await resp.json().catch(() => ({}))).error || 'El servidor no pudo procesar la solicitud.');
  return resp.json();
}
function message(e) {
  return e instanceof TypeError ? 'No se pudo conectar con el servidor local. Verificá que siga abierto.' : e.message;
}

let rows = [], source = '', resolvedLang = '', loading = false, local = false;
let config, defaults, alternative = false, mode;
let tokenRows = [], tokensOnly = false, moxTokens = [], deckTitle = '';
const printRows = () => tokensOnly ? tokenRows : rows.concat(tokenRows);
const copies = list => list.reduce((sum,r) => sum + (r.card ? r.qty : 0), 0);
const isLink = () => /^(?:https?:\/\/|(?:www\.)?moxfield\.com\/)/i.test(text.value.trim());
function defaultPrintSettings() {
  config = {...defaults.options};
  mode = defaults.mode;
  alternative = false;
}
function resetExtras() {
  defaultPrintSettings();
  tokenRows = [];
  tokensOnly = false;
  deckTitle = '';
  moxTokens = [];
}
const form = $('options'), fields = form.elements;
const text = $('text');
const isExample = () => !activeDeck && text.value === sample;
const changed = () => text.value !== source || (!local && resolvedLang !== $('lang').value);
function persist() {
  try {
    localStorage.setItem('printerSettings', JSON.stringify({lang:$('lang').value}));
    if (activeDeck || (!local && (!isExample() || tokenRows.length || rows.some(r => r.manual)))) sessionStorage.setItem('printerDeck',
      JSON.stringify({rows, source, resolvedLang, draft:text.value, tokenRows, tokensOnly, moxTokens, deckTitle, activeDeck, local, config, alternative, mode}));
    else sessionStorage.removeItem('printerDeck');
  } catch { /* Storage may be disabled in private windows. */ }
}
function grid(c) {
  const [w,h] = c.PAGE_SIZE === 'A4' ? [210,297] : [215.9,279.4];
  const fit = (length, size) => Math.floor((length - 2*c.MARGIN_MM + c.GAP_MM)/(size+c.GAP_MM) + 1e-10);
  return fit(w,63.5) * fit(h,88.9);
}
function labelCount(n, one, many) {
  return n + ' ' + (n === 1 ? one : many);
}
function update() {
  updateLibraryControls();
  updateCounter();
  const invalid = !tokensOnly && rows.some(row => row.error);
  const qty = copies(printRows());
  $('deck-title').textContent = deckTitle || 'Vista previa';
  $('deck-title').title = deckTitle;
  $('tokens').disabled = loading || local || changed() || (!copies(rows) && !tokenRows.length);
  $('token-count').textContent = copies(tokenRows);
  $('token-count').hidden = !tokenRows.length;
  $('only-note').hidden = !tokensOnly || loading || changed();
  const sheets = Math.ceil(qty/grid(config));
  $('stats').textContent = labelCount(qty,'carta','cartas') + '  ·  ' + labelCount(sheets,'hoja','hojas');
  $('export').disabled = !qty || invalid || loading || changed();
  $('zip').disabled = $('export').disabled || local;
  $('load').disabled = loading || !text.value.trim();
  text.placeholder = local ? 'Estás viendo imágenes de resources/deck. Pegá una lista para cambiar de mazo.' : '2 Lightning Bolt (STA) 42\n1 Sol Ring\n4x Island';
  $('load').lastChild.textContent = loading ? 'Buscando cartas…' : isLink() ? 'Importar de Moxfield' : 'Cargar lista';
  $('origin').textContent = local && !changed() ? 'Imágenes locales' : isExample() ? 'Lista de ejemplo' :
    labelCount(text.value.split('\n').filter(line => line.trim()).length, 'línea', 'líneas');
  $('pending').hidden = !(rows.length || tokenRows.length) || !changed() || loading;
  $('problems').hidden = changed() || !$('problems').childElementCount;
  $('summary-paper').textContent = config.PAGE_SIZE === 'A4' ? 'A4' : 'Carta';
  $('summary-grid').textContent = grid(config) + ' cartas por hoja';
  $('summary-mode').textContent = {pdf:'Doble faz', separate:'PDF separados', fronts:'Solo frentes'}[mode];
  $('summary-guides').textContent = config['guided-lines'] ? 'En los márgenes' : 'Desactivadas';
  $('summary-border').textContent = !config['black-borders'] ? 'Originales' :
    config['border-mm'] ? 'Negros · ' + config['border-mm'].toLocaleString('es-AR') + ' mm' : 'Esquinas negras';
}
function clearError() { $('inputError').hidden = true; }
function showError(e) {
  $('inputError').hidden = false;
  $('inputError').textContent = message(e);
}
function setSource(value) {
  if (!confirmReplace()) return false;
  activeDeck = null;
  resetExtras();
  text.value = value;
  rows = [];
  local = false;
  source = '';
  resolvedLang = '';
  $('filter').value = '';
  clearError();
  draw();
  persist();
  return true;
}
async function load(fromLocal = false) {
  if (loading) return;
  if (fromLocal && !confirmReplace()) return;
  if (!fromLocal && isLink()) return openMox(text.value.trim());
  const draft = text.value, lang = $('lang').value;
  loading = true;
  clearError();
  $('import').disabled = $('clear').disabled = text.disabled = $('lang').disabled = true;
  draw();
  try {
    const data = fromLocal ? await api('local') : await api('resolve', post({text:draft,lang}));
    if (!data.rows.length) throw Error('No hay imágenes en resources/deck.');
    if (fromLocal || local || (source && !reconcileRows(rows, data.rows, lang === resolvedLang))) {
      if (!fromLocal && !local && !confirmReplace(true)) return;
      resetExtras();
      activeDeck = null;
    }
    rows = data.rows;
    local = fromLocal;
    if (local) text.value = '';
    source = text.value;
    resolvedLang = lang;
    $('filter').value = '';
    persist();
  } catch (e) { showError(e); }
  finally {
    loading = false;
    $('import').disabled = $('clear').disabled = text.disabled = $('lang').disabled = false;
    draw();
  }
}
$('load').onclick = () => load();
$('clear').onclick = () => { setSource(''); text.focus(); };
text.onfocus = () => { if (isExample()) text.select(); };
text.onpaste = e => {
  if (isExample() && e.clipboardData) {
    e.preventDefault();
    text.value = e.clipboardData.getData('text');
    text.dispatchEvent(new Event('input'));
  }
};
text.oninput = $('lang').onchange = () => { clearError(); update(); persist(); };
text.onkeydown = e => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') load(); };
$('import').onclick = () => {
  $('sources').hidden = !$('sources').hidden;
  $('import').setAttribute('aria-expanded', String(!$('sources').hidden));
};
document.addEventListener('click', e => {
  if (!e.target.closest('#import') && !$('sources').hidden) {
    $('sources').hidden = true;
    $('import').setAttribute('aria-expanded','false');
  }
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('sources').hidden) $('import').click();
});
$('demo').onclick = () => { if (setSource(sample)) load(); };
$('file').onclick = () => $('upload').click();
$('repo').onclick = async () => {
  try { setSource((await api('source')).text); } catch (e) { showError(e); }
};
$('local').onclick = () => load(true);
$('upload').onchange = async e => {
  const file = e.target.files[0];
  if (file) {
    if (file.size > 450000) showError(Error('Elegí un archivo de texto de hasta 450 KB.'));
    else setSource(await file.text());
  }
  e.target.value = '';
};

function editRow(row) {
  if (row.token) {
    if (!row.qty) tokenRows = tokenRows.filter(item => item !== row);
    if (!tokenRows.length) tokensOnly = false;
  } else if (!local) {
    const lines = source.split('\n');
    lines[row.line-1] = row.qty ? [row.qty, row.name, row.set && '('+row.set+')', row.collector].filter(Boolean).join(' ') : '';
    source = text.value = lines.join('\n');
  }
  if (!row.qty && !row.token) {
    rows.splice(rows.indexOf(row), 1);
    if (!rows.some(r => r.name === row.name)) moxTokens = [];
  }
  persist();
  draw();
}
function image(card, container) {
  const img = el('img', 'art');
  img.alt = card.printed || card.name;
  img.loading = 'lazy';
  img.src = faceUrl(card);
  img.onerror = () => { img.alt = 'Imagen no disponible · ' + card.name; };
  container.append(img);
  return img;
}
function flip(card, img, container) {
  if (!card.back) return;
  const b = button('flip', 'Ver otra cara', () => {
    img.src = img.src === new URL(faceUrl(card), location).href ? faceUrl(card,'back') : faceUrl(card);
  }, 'flip');
  container.append(b);
}
function editionName(card) {
  return card.set ? card.set.toUpperCase() + ' · #' + card.collector + ' · ' + card.lang.toUpperCase() : 'Imagen local';
}
function tile(row) {
  const card = row.card;
  const item = el('article','tile');
  const frame = el('div','frame');
  const label = 'Cambiar edición de ' + card.name;
  const open = () => {
    if (changed()) { $('pending').scrollIntoView({block:'center'}); return; }
    choose(row);
  };
  const art = local ? el('div','artwork') : button('artwork',label,open);
  const img = image(card, art);
  if (!local) {
    const over = el('span','hover', 'Cambiar edición');
    over.prepend(icon('swap'));
    art.append(over);
  }
  frame.append(art);
  flip(card,img,frame);
  const qty = el('div','qty');
  qty.title = 'Ajustar cantidad';
  qty.tabIndex = 0;
  qty.setAttribute('aria-label', 'Cantidad de '+card.name);
  const change = delta => {
    if (changed()) { $('pending').scrollIntoView({block:'center'}); return; }
    row.qty += delta;
    editRow(row);
  };
  const plus = button('', 'Agregar copia de ' + card.name, () => change(1), 'plus');
  plus.disabled = row.qty >= 1000;
  qty.append(button('',row.qty === 1 ? 'Quitar ' + card.name : 'Restar copia de ' + card.name, () => change(-1), row.qty === 1 ? 'trash' : 'minus'),
    el('span','',row.qty + '×'), plus);
  const info = el('div','info');
  const title = el('h3','',card.printed || card.name);
  title.title = card.name;
  const edit = local ? el('span','edition') : button('edition', label, open);
  edit.title = card.set_name + (local ? '' : ' · Cambiar edición');
  edit.append(editionName(card));
  if (!local) edit.append(icon('swap'));
  info.append(title);
  if (row.token) info.append(el('span','tag','Token'));
  if (!local) info.append(el('span','set-name',card.set_name));
  info.append(edit);
  item.append(frame, info, qty);
  return item;
}
function draw() {
  update();
  const gallery = $('gallery'), empty = $('empty'), problems = $('problems');
  gallery.replaceChildren();
  problems.replaceChildren();
  problems.hidden = true;
  empty.hidden = true;
  const query = $('filter').value.toLowerCase().trim();
  if (loading) {
    for (let i = 0; i < 8; i++) gallery.append(el('div','skeleton'));
    return;
  }
  for (const row of printRows()) {
    if (row.error || row.warning) {
      problems.hidden = false;
      const msg = el('div','notice', 'Línea ' + row.line + ' · ' + (row.error || row.warning));
      const fix = button('quiet small','Revisar línea', () => {
        const lines = text.value.split('\n');
        const start = lines.slice(0,row.line-1).reduce((sum,l) => sum+l.length+1, 0);
        text.focus();
        text.setSelectionRange(start,start+(lines[row.line-1] || '').length);
      });
      fix.textContent = 'Revisar';
      const actions = el('div','problem-actions');
      if (row.set && row.error && row.qty && row.name) {
        const byName = button('quiet small','Buscar por nombre', () => {
          if (changed()) return load();
          row.set = row.collector = null;
          editRow(row);
          load();
        });
        byName.textContent = 'Buscar sin edición';
        actions.append(byName);
      }
      actions.append(fix);
      msg.append(actions);
      problems.append(msg);
    }
    const c = row.card;
    if (c && [c.name,c.printed,c.set_name,editionName(c)].join(' ').toLowerCase().includes(query)) gallery.append(tile(row));
  }
  if (changed()) problems.hidden = true;
  if (!gallery.childElementCount) {
    empty.hidden = false;
    empty.replaceChildren(icon(query ? 'search' : 'cards'),
      el('h2','',query ? 'Sin coincidencias' : rows.length ? 'Revisá las líneas indicadas' : 'Tu mazo va a aparecer acá'),
      el('p','hint',query ? 'Probá con otro nombre o edición.' : 'Pegá tu lista y pulsá “Cargar lista” para ver las cartas.'));
    if (!query && !rows.length) {
      const demo = button('', 'Cargar ejemplo', $('demo').onclick);
      demo.textContent = 'Cargar ejemplo';
      empty.append(demo);
    }
  }
}
$('filter').oninput = draw;
for (const view of ['grid','list']) $(view).onclick = () => {
  $('gallery').classList.toggle('list', view === 'list');
  for (const id of ['grid','list']) $(id).setAttribute('aria-pressed', String(view === id));
};
let selectedRow, onPick, variants, page, requestId = 0;
function choose(row, onSelection = editRow) {
  selectedRow = row;
  onPick = onSelection;
  $('choice-title').textContent = row.card.name.split(' // ')[0];
  $('edition-lang').value = languages[row.card.lang] ? row.card.lang : 'en';
  $('edition-search').value = '';
  $('choices').showModal();
  getVariants();
}
function showVariants() {
  const grid = $('variants');
  const search = $('edition-search').value.trim().toLowerCase();
  grid.replaceChildren();
  for (const card of variants) {
    if (![card.set_name,card.year,editionName(card)].join(' ').toLowerCase().includes(search)) continue;
    const active = card.id === selectedRow.card.id;
    const item = el('div','variant' + (active ? ' active' : ''));
    const pick = button('pick', card.set_name + ' · ' + editionName(card), () => {
      const c = selectedRow;
      Object.assign(c,{card, name:card.name, set:card.set.toUpperCase(), collector:card.collector,
        manual:true, warning:card.quality === 'placeholder' ? 'La imagen todavía es provisional.' : ''});
      $('choices').close();
      onPick(c);
    });
    const frame = el('div','frame');
    const img = image(card,frame);
    if (active) {
      const mark = el('span','selected','Actual');
      mark.prepend(icon('check'));
      frame.append(mark);
    }
    pick.append(frame, el('h3','',card.set_name), el('span','meta',editionName(card) + ' · ' + card.year));
    item.append(pick);
    flip(card,img,item);
    grid.append(item);
  }
  $('choice-state').textContent = grid.childElementCount ? '' :
    (search ? 'Ninguna edición cargada coincide con el filtro.' : 'No hay imágenes en este idioma. Probá con otro.');
}
async function getVariants(more = false) {
  const ticket = ++requestId;
  const current = selectedRow.card;
  const lang = $('edition-lang').value;
  if (!more) {
    variants = [];
    page = 0;
    $('ed-count').textContent = '';
    $('variants').replaceChildren();
    $('variants').parentElement.scrollTop = 0;
  }
  $('more').hidden = true;
  $('choice-state').textContent = 'Cargando ediciones…';
  try {
    const data = await api('editions/' + current.id + '?lang=' + lang + '&page=' + (page+1));
    if (ticket !== requestId) return;
    page++;
    if (!more && current.lang === lang) variants.push(current);
    variants.push(...data.cards.filter(c => c.id !== current.id));
    $('ed-count').textContent = labelCount(data.total,'edición','ediciones');
    $('more').hidden = !data.more;
    $('more').textContent = 'Ver más ediciones';
    showVariants();
  } catch (e) {
    if (ticket !== requestId) return;
    $('choice-state').textContent = message(e);
    $('more').hidden = false;
    $('more').textContent = 'Reintentar';
  }
}
$('more').onclick = () => getVariants(page > 0);
$('edition-lang').onchange = () => getVariants();
$('edition-search').oninput = showVariants;
$('choices').onclose = () => ++requestId;

function readForm() {
  const c = {...config};
  for (const key of Object.keys(c)) {
    const f = fields.namedItem(key);
    if (f) c[key] = f.type === 'checkbox' ? f.checked : f.type === 'number' ? f.valueAsNumber : f.value;
  }
  c['blank-back'] = fields.back.value === 'blank';
  c['pages-intercalation'] = fields.mode.value !== 'separate';
  return c;
}
function layout() {
  const draft = readForm();
  const perPage = grid(draft);
  $('layout').textContent = perPage ? perPage + ' cartas por hoja · 63,5 × 88,9 mm' : 'Revisá las medidas.';
  $('back-options').hidden = fields.mode.value === 'fronts';
  $('border-options').hidden = !draft['black-borders'];
  const border = fields['border-mm'];
  if (!draft['black-borders'] && !border.validity.valid) border.value = config['border-mm'];
  border.disabled = !draft['black-borders'];
  $('back-limit').hidden = draft['back-oversize'] <= draft.GAP_MM;
  schedulePreview();
}
function fillForm(c, output, alt) {
  for (const [key,value] of Object.entries(c)) {
    const f = fields.namedItem(key);
    if (!f) continue;
    if (f.type === 'checkbox') f.checked = value;
    else f.value = value;
  }
  fields.mode.value = output;
  fields.back.value = c['blank-back'] ? 'blank' : alt ? 'alternative' : 'default';
  layout();
}
$('settings').onclick = $('adjust').onclick = () => {
  openPreview();
  fillForm(config,mode,alternative);
  $('preferences').showModal();
  form.querySelector('.form-body').scrollTop = 0;
};
$('reset').onclick = () => fillForm(defaults.options, defaults.mode, false);
$('gapless').onclick = () => {
  fields.GAP_MM.value = 0;
  layout();
};
form.oninput = layout;
form.onsubmit = e => {
  e.preventDefault();
  config = readForm();
  alternative = fields.back.value === 'alternative';
  mode = fields.mode.value;
  $('preferences').close();
  update();
  persist();
};

let exporting = false;
$('output').oncancel = e => { if (exporting) e.preventDefault(); };
// Print the generated, same-origin PDF. Printing the editor would include
// the controls and change the physical size used for cutting.
let printFrame;
function clearPrintFrame() {
  printFrame?.remove();
  printFrame = null;
}
$('output').addEventListener('close', clearPrintFrame);
function printPdf(file, trigger) {
  clearPrintFrame();
  const frame = el('iframe', 'print-frame');
  frame.title = 'PDF para imprimir';
  frame.tabIndex = -1;
  frame.setAttribute('aria-hidden', 'true');
  printFrame = frame;
  const controls = $('files').querySelectorAll('.print-pdf');
  controls.forEach(b => b.disabled = true);
  trigger.lastChild.textContent = 'Preparando…';
  const reset = () => {
    clearTimeout(timeout);
    controls.forEach(b => b.disabled = false);
    trigger.lastChild.textContent = trigger.title;
  };
  const fail = () => {
    if (frame !== printFrame) return;
    reset();
    clearPrintFrame();
    $('status').textContent = 'No se pudo abrir la impresión. Abrí el PDF e imprimilo al 100 %.';
  };
  const timeout = setTimeout(fail, 60000);
  frame.onerror = fail;
  frame.onload = () => {
    if (frame !== printFrame) return;
    frame.onload = null;
    reset();
    try { frame.contentWindow.print(); }
    catch { fail(); }
  };
  frame.src = file.url;
  $('output').append(frame);
}
function showFiles(files, type) {
  $('output-title').textContent = {images:'Imágenes listas', calibration:'Calibración lista', pdf:'PDF listo'}[type];
  $('status').textContent = type === 'images' ? 'El ZIP incluye las ediciones seleccionadas y sus reversos propios.' :
    'Imprimí al 100 % o en tamaño real, sin ajustar al papel.' +
      (type === 'calibration' || mode === 'pdf' ? ' Para doble faz, girá por el borde largo.' : '');
  for (const file of files) {
    if (type !== 'images') {
      const label = files.length === 1 ? 'Imprimir' :
        file.name.endsWith('_fronts.pdf') ? 'Imprimir frentes' : 'Imprimir dorsos';
      const print = button('primary print-pdf', label, () => printPdf(file, print), 'printer');
      print.append(label);
      $('files').append(print);
    }
    const link = el('a',type === 'images' ? 'button primary' : 'button',type === 'images' ? 'Descargar ZIP' : files.length === 1 ?
      'Abrir PDF' : file.name.endsWith('_fronts.pdf') ? 'Abrir frentes' : 'Abrir dorsos');
    link.href = file.url;
    link.target = '_blank';
    link.rel = 'noopener';
    link.prepend(icon(type === 'images' ? 'download' : 'file'));
    if (defaults.desktop) {
      link.removeAttribute('target');
      link.onclick = e => { e.preventDefault(); openOutput({name:file.name}); };
      if (type === 'images') link.lastChild.textContent = 'Abrir ZIP';
    }
    $('files').append(link);
    if (!defaults.desktop && type !== 'images') {
      const save = el('a','button secondary-file', files.length === 1 ? 'Descargar' :
        file.name.endsWith('_fronts.pdf') ? 'Descargar frentes' : 'Descargar dorsos');
      save.download = file.name;
      save.href = file.url;
      save.prepend(icon('download'));
      $('files').append(save);
    }
  }
  if (defaults.desktop) {
    const folder = button(type === 'images' ? '' : 'secondary-file', 'Abrir carpeta', () => openOutput({folder:true}), 'folder');
    folder.append('Abrir carpeta');
    $('files').append(folder);
  } else $('files').append(el('p','hint','También se guardó en la carpeta results del proyecto.'));
}
async function openOutput(data) {
  try { await api('open-output', post(data)); }
  catch (e) { $('status').textContent = message(e); }
}
async function generate(type) {
  const progress = $('progress');
  const close = $('output').querySelector('.close');
  exporting = true;
  close.disabled = true;
  $('files').replaceChildren();
  $('output-title').textContent = type === 'images' ? 'Preparando imágenes' : 'Generando PDF';
  $('status').textContent = 'Preparando archivos…';
  progress.hidden = false;
  progress.removeAttribute('value');
  $('output').showModal();
  try {
    if (type === 'calibration') {
      showFiles((await api('calibration',post({options:config}))).files,type);
      return;
    }
    const items = printRows().map(r => ({qty:r.qty,id:r.card.id}));
    const action = type === 'images' ? 'images' : mode === 'fronts' ? 'fronts' : 'pdf';
    const response = await fetch('/api/export',post({items,mode:action,options:config,alternative}));
    if (!response.ok) throw Error((await response.json()).error);
    const stream = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let tail = '';
    while (true) {
      const {value,done} = await stream.read();
      if (done) break;
      const parts = (tail + value).split('\n');
      tail = parts.pop();
      for (const part of parts) {
        const step = JSON.parse(part);
        if (step.error) throw Error(step.error);
        if (step.files) { showFiles(step.files,type); return; }
        progress.max = step.total;
        progress.value = step.done;
        $('status').textContent = step.total === step.done ? 'Guardando archivos…' :
          'Preparando imágenes · ' + step.done + ' de ' + step.total;
      }
    }
    throw Error('La descarga se interrumpió. Volvé a intentarlo.');
  } catch (e) {
    $('output-title').textContent = 'No se pudo completar';
    $('status').textContent = message(e);
  } finally {
    exporting = false;
    progress.hidden = true;
    close.disabled = false;
  }
}
$('calibrate').onclick = () => generate('calibration');
$('zip').onclick = () => generate('images');
$('export').onclick = () => generate('pdf');

async function init() {
  try {
    defaults = await api('defaults');
    let prefs, deck;
    try {
      prefs = JSON.parse(localStorage.getItem('printerSettings'));
      deck = JSON.parse(sessionStorage.getItem('printerDeck'));
    } catch { /* Use the project defaults. */ }
    defaultPrintSettings();
    $('lang').value = prefs?.lang || defaults.language;
    if (!$('lang').value) $('lang').value = 'en';
    fields.back.querySelector('[value="alternative"]').disabled = !defaults.has_alternative;
    $('local').disabled = !defaults.has_local;
    $('repo').disabled = !defaults.has_list;
    if (deck) {
      activeDeck = deck.activeDeck || null;
      local = Boolean(deck.local);
      if (deck.config && deck.mode) applyPrintSettings(deck);
      rows = deck.rows;
      tokenRows = deck.tokenRows || [];
      tokensOnly = Boolean(deck.tokensOnly && tokenRows.length);
      moxTokens = deck.moxTokens || [];
      deckTitle = deck.deckTitle || '';
      source = deck.source;
      resolvedLang = deck.resolvedLang;
      text.value = deck.draft;
      await loadCachedFaces();
      draw();
    } else {
      const recent = await api('decks').catch(() => ({decks:[]}));
      if (recent.decks.length) await restoreDeck(recent.decks[0].id);
      else {
        text.value = sample;
        await load();
      }
    }
  } catch (e) { showError(e); }
}
window.addEventListener('DOMContentLoaded', init);
