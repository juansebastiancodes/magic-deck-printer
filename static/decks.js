"use strict";

// Moxfield returns boards separately. Keep the editable deck and optional tokens
// independent so removing a suggestion never erases a line pasted by the user.
let importedDeck, lookupId = 0;
function openMox(url = '') {
  $('mox-url').value = url;
  $('mox-status').textContent = 'Podés elegir qué secciones del mazo querés imprimir.';
  $('mox-details').hidden = true;
  $('mox-read').disabled = false;
  $('ask-tokens').checked = true;
  $('mox').showModal();
  if (url) $('mox-form').requestSubmit();
  else $('mox-url').focus();
}
$('mox-open').onclick = () => openMox(isLink() ? text.value.trim() : '');
function resetLookup() {
  lookupId++;
  $('mox-read').disabled = false;
  $('mox-details').hidden = true;
  $('mox-status').textContent = '';
}
$('mox').onclose = $('mox-url').oninput = resetLookup;
function selectedBoards() {
  return importedDeck.boards.filter((_,i) => $('boards').children[i].querySelector('input').checked);
}
function reviewBoards() {
  const count = selectedBoards().reduce((sum, b) => sum + b.count, 0);
  $('mox-apply').disabled = !count || count > 1000;
  $('mox-apply').textContent = !count ? 'Elegí una sección' : count > 1000 ?
    'Máximo de 1000 cartas' : 'Cargar ' + labelCount(count,'carta','cartas');
}
$('mox-form').onsubmit = async e => {
  e.preventDefault();
  const ticket = ++lookupId;
  $('mox-details').hidden = true;
  $('mox-read').disabled = true;
  $('mox-status').textContent = 'Buscando el mazo…';
  try {
    const result = await api('moxfield', post({url:$('mox-url').value.trim()}));
    if (lookupId !== ticket) return;
    importedDeck = result;
    $('mox-status').textContent = '';
    $('mox-name').textContent = result.name;
    $('boards').replaceChildren();
    for (const board of result.boards) {
      const line = el('label','check');
      const checkbox = el('input','');
      checkbox.type = 'checkbox';
      checkbox.checked = board.default;
      checkbox.onchange = reviewBoards;
      line.append(checkbox, board.label, el('span','meta',labelCount(board.count,'carta','cartas')));
      $('boards').append(line);
    }
    reviewBoards();
    $('mox-details').hidden = false;
  } catch (err) {
    if (lookupId === ticket) $('mox-status').textContent = message(err);
  } finally {
    if (lookupId === ticket) $('mox-read').disabled = false;
  }
};
$('mox-apply').onclick = async () => {
  const boards = selectedBoards();
  const ask = $('ask-tokens').checked;
  const related = importedDeck.tokens.concat(boards.flatMap(b => b.tokens));
  const identifiers = new Map(related.map(t => [t.id || t.set + ':' + t.collector_number, t]));
  if (!setSource(boards.map(b => '# ' + b.label + '\n' + b.text).join('\n\n'))) return;
  $('mox').close();
  deckTitle = importedDeck.name;
  moxTokens = [...identifiers.values()];
  await load();
  if (ask && copies(rows)) openTokens();
};

let tokenDraft, tokenTicket = 0, unavailableTokens = [];
const identity = c => c.oracle_id || c.id;
function tokenTotals() {
  const selected = copies(tokenDraft);
  const only = $('tokens-only');
  only.disabled = selected === 0;
  if (!selected) only.checked = false;
  const total = (only.checked ? 0 : copies(rows)) + selected;
  const sheets = Math.ceil(total / grid(config));
  const free = sheets * grid(config) - total;
  $('token-sheets').textContent = labelCount(sheets,'hoja','hojas') + ' · ' + labelCount(free,'espacio libre','espacios libres');
  $('save-tokens').textContent = total > 1000 ? 'Máximo de 1000 cartas' :
    selected ? 'Usar ' + labelCount(selected,'token','tokens') : 'Continuar sin tokens';
  $('save-tokens').disabled = total > 1000;
}
function tokenTile(row) {
  const card = row.card;
  const item = el('article','token-item');
  const pic = button('artwork', 'Seleccionar token ' + card.name, () => change(row.qty ? 0 : 1));
  const frame = el('div','frame');
  const img = image(card,pic);
  const check = el('span','selected');
  check.append(icon('check'));
  frame.append(pic,check);
  flip(card,img,frame);
  const edit = button('edition','Cambiar edición de ' + card.name, () => choose(row, () => {
    if (!row.qty) row.qty = 1;
    showTokens();
  }));
  edit.append(editionName(card),icon('swap'));
  const selection = el('div','copies');
  const less = button('','Restar ' + card.name, () => change(row.qty - 1),'minus');
  const more = button('','Sumar ' + card.name, () => change(row.qty + 1),'plus');
  const quantity = el('input','');
  quantity.type = 'number';
  quantity.min = 0;
  quantity.max = 1000;
  quantity.setAttribute('aria-label', 'Cantidad de ' + card.name);
  quantity.onchange = () => change(quantity.valueAsNumber);
  quantity.onfocus = () => quantity.select();
  selection.append(less,quantity,more);
  function change(value) {
    row.qty = Number.isInteger(value) && value >= 0 && value <= 1000 ? value : row.qty;
    less.disabled = !row.qty;
    more.disabled = row.qty >= 1000;
    quantity.value = row.qty;
    item.classList.toggle('active', row.qty > 0);
    pic.setAttribute('aria-pressed',String(Boolean(row.qty)));
    check.hidden = !row.qty;
    tokenTotals();
  }
  change(row.qty);
  const sources = el('p','meta source-names', row.sources.length ? row.sources.join(', ') : 'Incluido en Moxfield');
  sources.title = sources.textContent;
  const type = [...new Set(card.type.split(' // '))].join(' // ');
  item.append(frame, el('h3','',card.printed || card.name), edit,selection,
    el('p','meta token-kind',type),sources);
  return item;
}
function showTokens() {
  const search = $('token-filter').value.trim().toLowerCase();
  const results = tokenDraft.filter(({card,sources}) =>
    [card.name,card.printed,card.type,...sources].join(' ').toLowerCase().includes(search));
  $('token-grid').replaceChildren(...results.map(tokenTile));
  $('token-picker').classList.toggle('few', tokenDraft.length <= 3);
  $('token-bar').hidden = !tokenDraft.length;
  const errors = [...unavailableTokens];
  if (!results.length) errors.push(search ? 'No hay coincidencias.' : 'No se encontraron más tokens para este mazo.');
  $('token-status').textContent = errors.join(' ');
  tokenTotals();
}
async function openTokens() {
  const ticket = ++tokenTicket;
  const ids = rows.filter(r => r.card).map(r => r.card.id);
  $('token-status').textContent = 'Buscando fichas y emblemas…';
  if (!$('token-picker').open) $('token-picker').showModal();
  $('token-filter').value = '';
  $('token-bar').hidden = true;
  $('token-grid').replaceChildren();
  $('token-picker').querySelector('.choice-scroll').scrollTop = 0;
  $('tokens-only').checked = tokensOnly;
  $('tokens-only').disabled = $('save-tokens').disabled = true;
  $('save-tokens').textContent = 'Buscando…';
  $('token-sheets').textContent = '';
  try {
    const result = ids.length ? await api('tokens',post({ids,lang:resolvedLang,extra:moxTokens})) : {tokens:[],missing:[]};
    if (tokenTicket !== ticket) return;
    unavailableTokens = [];
    const included = new Set(rows.filter(r => r.card).map(r => identity(r.card)));
    const choices = new Map();
    for (const row of tokenRows) choices.set(identity(row.card),{...row});
    let already = 0;
    for (const card of result.tokens) {
      const key = identity(card);
      if (included.has(key)) { already++; continue; }
      if (!choices.has(key)) choices.set(key,{card, qty:0, token:true, sources:card.sources});
    }
    if (already) unavailableTokens.push('Los tokens que ya figuran en la lista se mantienen allí.');
    if (result.missing.length) unavailableTokens.push('No se pudieron identificar ' + result.missing.length + ' referencias.');
    tokenDraft = [...choices.values()];
    showTokens();
  } catch (err) {
    if (tokenTicket !== ticket) return;
    $('token-status').textContent = message(err);
    $('save-tokens').textContent = 'Reintentar';
    $('save-tokens').disabled = false;
    tokenDraft = null;
  }
}
$('tokens').onclick = openTokens;
$('token-picker').onclose = () => ++tokenTicket;
$('tokens-only').onchange = tokenTotals;
$('token-filter').oninput = showTokens;
$('no-tokens').onclick = $('all-tokens').onclick = e => {
  for (const row of tokenDraft) row.qty = e.currentTarget.id === 'all-tokens' ? 1 : 0;
  showTokens();
};
$('save-tokens').onclick = () => {
  if (!tokenDraft) return openTokens();
  tokenRows = tokenDraft.filter(t => t.qty > 0);
  tokensOnly = $('tokens-only').checked && tokenRows.length > 0;
  $('token-picker').close();
  $('filter').value = '';
  persist();
  draw();
};
$('include-deck').onclick = () => {
  tokensOnly = false;
  persist();
  draw();
};
