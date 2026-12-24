"use strict";

// Keep the full selected printing (including language and UUID), independent
// of the current results for a name on Scryfall.
let activeDeck = null, library = [], cachedFaces = {}, toastTimeout;
function snapshot() {
  return {rows, source, resolvedLang, local, tokenRows, tokensOnly, moxTokens, config, alternative, mode};
}
function signature() {
  const ids = list => list.map(r => [r.qty, r.card?.id]);
  return JSON.stringify([source, resolvedLang, ids(rows), ids(tokenRows), tokensOnly, config, alternative, mode]);
}
function dirty() {
  return activeDeck && activeDeck.saved !== signature();
}
function confirmReplace(replacingText = false) {
  const modified = dirty() || (!replacingText && activeDeck && changed());
  return !modified || confirm('Hay cambios sin guardar en «' + activeDeck.name + '». ¿Querés descartarlos?');
}
function notifyUser(label) {
  clearTimeout(toastTimeout);
  $('toast').textContent = label;
  $('toast').hidden = false;
  toastTimeout = setTimeout(() => { $('toast').hidden = true; }, 3000);
}
function updateLibraryControls() {
  $('my-decks').disabled = loading || !defaults;
  $('save').disabled = loading || changed() || !(rows.length || tokenRows.length);
  const edited = activeDeck && (changed() || dirty());
  $('save').classList.toggle('modified', Boolean(edited));
  $('save').title = changed() ? 'Cargá la lista para poder guardarla' :
    edited ? 'Guardar cambios (Ctrl+S)' : 'Guardar mazo (Ctrl+S)';
  document.title = (activeDeck ? (edited ? '• ' : '') + activeDeck.name + ' · ' : '') + 'Magic Deck Printer';
}

// A draft may contain headings, split cards or trailing quantities. Count with
// the same parser as import, without resolving cards or sending text online.
let countTimer, countSequence = 0;
function updateCounter() {
  const sequence = ++countSequence;
  clearTimeout(countTimer);
  const display = count => {
    if (sequence !== countSequence) return;
    $('total-cards').textContent = count === null ? '— cartas' : labelCount(count, 'carta', 'cartas');
  };
  const draft = text.value;
  const pending = draft !== source;
  const extra = copies(tokenRows);
  $('total-tokens').hidden = !extra || pending;
  $('total-tokens').textContent = '+ ' + labelCount(extra, 'token', 'tokens');
  $('total').title = pending ? 'Copias en la lista sin cargar' : 'Total del mazo, incluidas las copias';
  if (!pending) return display(rows.reduce((n, r) => n + (r.qty || 0), 0));
  if (!draft.trim()) return display(0);
  if (isLink()) return display(null);
  countTimer = setTimeout(async () => {
    try { display((await api('count', post({text:draft}))).count); }
    catch { display(null); }
  }, 160);
}

function faceUrl(card, side = 'front') {
  return cachedFaces[card.id]?.[side] || (side === 'front' ? card.image : card.back);
}
async function loadCachedFaces() {
  if (local) return;
  const ids = [...new Set(rows.concat(tokenRows).map(r => r.card?.id).filter(Boolean))];
  try { cachedFaces = (await api('cached', post({ids}))).images; }
  catch { cachedFaces = {}; }
}
function applyPrintSettings(state) {
  config = {...defaults.options, ...state.config};
  alternative = defaults.has_alternative && state.alternative;
  mode = state.mode;
}
function setActive(data) {
  activeDeck = {id:data.id, name:data.name, revision:data.revision, saved:signature()};
  deckTitle = data.name;
  persist();
}

$('save').onclick = () => {
  $('deck-name').value = (deckTitle || rows.find(r => r.card)?.card.name || 'Mi mazo').slice(0,120);
  $('save-title').textContent = activeDeck ? 'Guardar cambios' : 'Guardar mazo';
  $('save-note').textContent = 'Se guardan las ediciones, cantidades, tokens y ajustes de impresión en este equipo.' +
    (local ? ' Conservá los archivos de imagen en resources/deck.' : '');
  $('save-copy').hidden = !activeDeck;
  $('save-error').hidden = true;
  $('save-dialog').showModal();
  $('deck-name').select();
};
async function saveDeck(createCopy) {
  const name = $('deck-name').value.trim();
  const current = !createCopy && activeDeck;
  $('save-submit').disabled = $('save-copy').disabled = true;
  $('save-error').hidden = true;
  try {
    if (!name) throw Error('Ingresá un nombre para el mazo.');
    const route = current ? 'decks/' + current.id : 'decks';
    const data = await api(route, post({name, state:snapshot(), revision:current?.revision}));
    setActive(data);
    $('save-dialog').close();
    update();
    notifyUser('Guardado en Mis mazos · ' + data.name);
  } catch (err) {
    $('save-error').textContent = message(err);
    $('save-error').hidden = false;
  } finally {
    $('save-submit').disabled = $('save-copy').disabled = false;
  }
}
$('save-form').onsubmit = e => { e.preventDefault(); saveDeck(false); };
$('save-copy').onclick = () => {
  if ($('deck-name').value.trim() === activeDeck.name) {
    $('deck-name').value = activeDeck.name.slice(0,112) + ' (copia)';
  }
  if ($('save-form').reportValidity()) saveDeck(true);
};
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault();
    if (!document.querySelector('dialog[open]')) $('save').click();
  }
});

async function restoreDeck(id) {
  const data = await api('decks/' + id);
  const state = data.state;
  rows = state.rows;
  tokenRows = state.tokenRows;
  tokensOnly = state.tokensOnly && tokenRows.length > 0;
  moxTokens = state.moxTokens;
  local = state.local;
  source = text.value = state.source;
  resolvedLang = $('lang').value = state.resolvedLang;
  applyPrintSettings(state);
  $('filter').value = '';
  clearError();
  setActive(data);
  await loadCachedFaces();
  draw();
  window.scrollTo(0,0);
}
function libraryMessage(value) {
  $('library-message').textContent = value;
  $('library-message').hidden = !value;
}
async function openSaved(id) {
  if (!confirmReplace()) return;
  $('deck-library').inert = true;
  try {
    await restoreDeck(id);
    $('deck-library').close();
  } catch (err) { libraryMessage(message(err)); }
  finally { $('deck-library').inert = false; }
}
async function deleteSaved(deck) {
  if (!confirm('¿Eliminar «' + deck.name + '» de Mis mazos? Esta acción no se puede deshacer.')) return;
  try {
    await api('decks/' + deck.id + '/delete', post({revision:deck.revision}));
    if (activeDeck?.id === deck.id) {
      activeDeck = null;
      persist();
      update();
    }
    library = library.filter(d => d.id !== deck.id);
    showLibrary();
  } catch (err) { libraryMessage(message(err)); }
}
const dateFormat = new Intl.DateTimeFormat('es-AR', {dateStyle:'medium', timeStyle:'short'});
function showLibrary() {
  const query = $('find-deck').value.trim().toLowerCase();
  const list = $('saved-decks');
  list.replaceChildren();
  for (const deck of library.filter(d => d.name.toLowerCase().includes(query))) {
    const row = el('div', 'saved-row between');
    const open = button('open-saved', 'Abrir ' + deck.name, () => openSaved(deck.id));
    const cover = el('img','cover');
    cover.loading = 'lazy';
    cover.alt = '';
    cover.onerror = () => { cover.onerror = null; cover.src = '/static/mark.svg'; };
    cover.src = deck.cover || '/static/mark.svg';
    const info = el('span','saved-info');
    info.append(el('strong','',deck.name),
      el('span','',labelCount(deck.cardCount,'carta','cartas') + ' · ' + labelCount(deck.tokenCount,'token','tokens')),
      el('span','meta',dateFormat.format(new Date(deck.updated))));
    open.append(cover, info);
    if (deck.id === activeDeck?.id) open.append(el('span','tag','Abierto'));
    row.append(open, button('quiet remove-saved','Eliminar ' + deck.name, () => deleteSaved(deck),'trash'));
    list.append(row);
  }
  libraryMessage(list.childElementCount ? '' : query ? 'No hay mazos que coincidan.' :
    'Todavía no guardaste ningún mazo. Cargá una lista y usá Guardar para volver a imprimirla después.');
}
$('my-decks').onclick = async () => {
  $('find-deck').value = '';
  $('saved-decks').replaceChildren();
  libraryMessage('Cargando…');
  $('deck-library').showModal();
  $('find-deck').focus();
  try {
    library = (await api('decks')).decks;
    showLibrary();
  } catch (err) { libraryMessage(message(err)); }
};
$('find-deck').oninput = showLibrary;
$('new-deck').onclick = () => {
  if (!setSource('')) return;
  $('deck-library').close();
  text.focus();
};
