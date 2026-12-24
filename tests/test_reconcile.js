"use strict";

const {test} = require('node:test');
const assert = require('node:assert/strict');
const {reconcileRows} = require('../static/reconcile.js');

function island(id, qty = 1, line = 1) {
  return {name:'Island', set:null, collector:null, qty, line,
    card:{name:'Island', oracle_id:'island', id, lang:'en', set:'m20', collector:'265'}};
}

test('retains automatic and manual choices across insertions, reordering and quantity edits', () => {
  const automatic = island('old');
  const manual = {...island('picked', 2, 4), manual:true, set:'M20', collector:'265'};
  manual.card.lang = 'es';
  const previous = [automatic, manual];
  const snapshot = JSON.parse(JSON.stringify(previous));
  const incoming = [
    {name:'Forest', card:{id:'forest'}, qty:1, line:1},
    {...island('new-1', 5, 3), name:' island ', set:'m20', collector:'265'},
    island('new-2', 3, 5),
  ];
  assert.equal(reconcileRows(previous, incoming, true), true);
  assert.deepEqual(incoming.map(r => r.card.id), ['forest','picked','old']);
  assert.equal(incoming[1].manual, true);
  assert.equal(incoming[1].card.lang, 'es');
  assert.deepEqual(incoming.map(r => [r.qty, r.line]), [[1,1],[5,3],[3,5]]);
  assert.deepEqual(previous, snapshot);
});

test('same card in a newly requested set or collector number still overlaps without reverting', () => {
  const previous = [{...island('old'), set:'ABC', collector:'TD0-A80'}];
  for (const [set, collector] of [['ABC','TD0-A81'], ['M20','TD0-A80'], [null,null]]) {
    const next = {...island('new'), set, collector};
    assert.equal(reconcileRows(previous, [next], true), true);
    assert.equal(next.card.id, 'new');
  }
});

test('changing preferred language never overwrites new results or errors', () => {
  const incoming = [island('new'), {name:'Island', qty:2, error:'No disponible'}];
  const snapshot = JSON.parse(JSON.stringify(incoming));
  assert.equal(reconcileRows([island('old')], incoming, false), true);
  assert.deepEqual(incoming, snapshot);
});

test('duplicates use distinct saved prints once and preserve reordered quantities', () => {
  const previous = [island('a', 1), island('b', 3), island('c', 2)];
  const incoming = [island('extra', 9), island('x', 2), island('y', 1), island('z', 3)];
  reconcileRows(previous, incoming, true);
  assert.deepEqual(incoming.map(r => r.card.id), ['extra','c','a','b']);
});

test('equivalent duplicates stay in order when one quantity changes', () => {
  const previous = [island('a', 1), island('b', 1)];
  const incoming = [island('new', 5), island('new', 1)];
  reconcileRows(previous, incoming, true);
  assert.deepEqual(incoming.map(r => r.card.id), ['a','b']);
});

test('uses a prior resolution when lookup fails but keeps invalid input errors', () => {
  const old = {...island('old'), warning:'Imagen provisional'};
  const valid = {name:'Island', qty:3, line:6, error:'No encontrada'};
  const invalid = {name:'Island', qty:0, line:5, error:'Cantidad inválida'};
  assert.equal(reconcileRows([old], [invalid, valid], true), true);
  assert.equal(valid.card.id, 'old');
  assert.equal(valid.warning, old.warning);
  assert.equal(valid.error, undefined);
  assert.equal(invalid.error, 'Cantidad inválida');
  assert.equal(invalid.card, undefined);
});

test('overlap also works by oracle, exact print or localized name', () => {
  const old = island('old');
  old.card.printed = 'Isla';
  for (const next of [
    {name:'Île', card:{id:'fr', oracle_id:'island'}},
    {name:'Other name', card:{id:'old'}},
    {name:'ISLA', qty:1},
  ]) {
    assert.equal(reconcileRows([old], [next], false), true);
  }
  assert.equal(reconcileRows([old], [{name:'Forest',card:{id:'forest'}}], true), false);
  assert.equal(reconcileRows([{name:''}], [{name:''}], true), false);
  assert.equal(reconcileRows([], [old], true), false);
});
