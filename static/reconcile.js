"use strict";

// Overlap is about card identity. Keeping an exact printing additionally
// requires the same request (including an omitted set or collector number).
function reconcileRows(previous, incoming, sameLanguage) {
  const norm = value => String(value ?? '').normalize().trim().replace(/\s+/g, ' ').toLowerCase();
  const signature = row => JSON.stringify([row.name, row.set, row.collector].map(norm));
  function identities({name, card}) {
    const names = [name, card?.name, card?.printed].map(norm).filter(Boolean);
    const ids = [card?.oracle_id, card?.id].filter(Boolean);
    return names.map(n => 'name:' + n).concat(ids.map(id => 'id:' + id));
  }
  const known = new Set(previous.flatMap(identities));
  const overlap = incoming.some(row => identities(row).some(key => known.has(key)));
  if (!sameLanguage || !overlap) return overlap;

  const groups = new Map();
  for (const row of previous) {
    if (!row.card || row.error) continue;
    const key = signature(row);
    if (!groups.has(key)) groups.set(key, {before:[], after:[]});
    groups.get(key).before.push(row);
  }
  for (const row of incoming) {
    // Do not hide parse errors (e.g. "0 Island") with an old search result.
    if (row.name && row.qty > 0) groups.get(signature(row))?.after.push(row);
  }

  for (const {before, after} of groups.values()) {
    function restore(i, j) {
      const row = after[i], saved = before[j];
      row.card = saved.card;
      row.warning = saved.warning || '';
      if (saved.manual) row.manual = true;
      else delete row.manual;
      delete row.error;
      before[j] = after[i] = null; // Consume each occurrence exactly once.
    }

    // First keep equal quantities at the same occurrence, then match reordered
    // quantities. Remaining duplicate lines with edited counts pair in order.
    after.forEach((row, i) => {
      if (before[i]?.qty === row.qty) restore(i, i);
    });
    after.forEach((row, i) => {
      if (!row) return;
      const j = before.findIndex(saved => saved?.qty === row.qty);
      if (j >= 0) restore(i, j);
    });
    const unused = before.map((row, i) => row ? i : null).filter(i => i !== null).reverse();
    after.forEach((row, i) => {
      if (row && unused.length) restore(i, unused.pop());
    });
  }
  return overlap;
}

if (typeof module !== 'undefined') module.exports = {reconcileRows};
