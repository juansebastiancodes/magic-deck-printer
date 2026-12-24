"use strict";

// The server uses the same placements for the final PDF. Only thumbnails are
// needed here. The SVG axis points down, whereas ReportLab's points up.
let sheetIndex = 0, frontSide = true, previewTimer, previewId = 0;
function svgNode(tag, attrs) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key,value);
  return node;
}

function paintSheet(geometry, cards, options) {
  const [width,height] = geometry.size;
  const sheet = $('sheet');
  sheet.setAttribute('viewBox', [0,0,width,height].join(' '));
  const layer = svgNode('g',{transform:'rotate(' + (-geometry.angle) + ' ' + width/2 + ' ' + height/2 + ')'});
  const masks = svgNode('defs',{});
  const black = options['black-borders'];
  const inset = (options['border-mm'] * 72) / 25.4;
  const radius = Math.max(0, 3.2 * 72 / 25.4 - inset);
  let background = '';
  geometry.cells.forEach(([x,y,w,h],i) => {
    const card = cards[i];
    const href = frontSide ? faceUrl(card) : faceUrl(card,'back') || (options['blank-back'] ? null : '/api/back/' + fields.back.value);
    if (!href) return;
    const top = height-y-h;
    const art = svgNode('image',{x, y:top, width:w, height:h, href, preserveAspectRatio:'none'});
    art.addEventListener('error', () => {
      if (art.isConnected) $('sheet-note').textContent = 'No se pudo cargar una de las imágenes de la hoja.';
    });
    if (black) {
      background += 'M' + x + ' ' + top + 'h' + w + 'v' + h + 'h-' + w + 'Z';
      const id = 'window-' + i;
      const clip = svgNode('clipPath',{id});
      clip.append(svgNode('rect',{x:x+inset, y:top+inset, width:w-2*inset, height:h-2*inset, rx:radius}));
      masks.append(clip);
      art.setAttribute('clip-path','url(#' + id + ')');
    }
    layer.append(art);
  });
  if (background) layer.prepend(svgNode('path',{d:background,fill:'black'}));
  for (const [x1,y1,x2,y2] of [...geometry.marks,...geometry.crosses]) {
    layer.append(svgNode('line',{x1,y1:height-y1,x2,y2:height-y2,stroke:'#585858',
      'stroke-width':0.85,'stroke-linecap':'butt','vector-effect':'non-scaling-stroke'}));
  }
  sheet.replaceChildren(masks,layer);
  $('sheet-note').textContent = cards.length ? '' : 'Cargá una lista para ver la distribución.';
}
function schedulePreview() {
  const ticket = ++previewId;
  clearTimeout(previewTimer);
  const options = readForm();
  const capacity = grid(options);
  const count = copies(printRows());
  const pages = Math.max(1, Math.ceil(count/capacity));
  const frontsOnly = fields.mode.value === 'fronts';
  if (frontsOnly) frontSide = true;
  $('reverse').disabled = frontsOnly;
  $('front').setAttribute('aria-pressed',String(frontSide));
  $('reverse').setAttribute('aria-pressed',String(!frontSide));
  if (!capacity || form.querySelector('input:invalid')) {
    $('sheet-note').textContent = 'Revisá las medidas para actualizar la vista.';
    return;
  }
  sheetIndex = Math.max(0, Math.min(pages-1,sheetIndex));
  $('prev').disabled = sheetIndex === 0;
  $('next').disabled = sheetIndex === pages-1;
  $('sheet-label').textContent = 'Hoja ' + (sheetIndex+1) + ' de ' + pages;
  // Only expand copies for this sheet, including partially filled last pages.
  const cards = [];
  let skip = capacity * sheetIndex;
  for (const row of printRows()) {
    if (!row.card) continue;
    if (skip >= row.qty) { skip -= row.qty; continue; }
    const n = Math.min(capacity-cards.length, row.qty-skip);
    cards.push(...Array(n).fill(row.card));
    skip = 0;
    if (cards.length === capacity) break;
  }
  previewTimer = setTimeout(async () => {
    try {
      const data = await api('layout',post({options, count:cards.length, front:frontSide}));
      if (ticket === previewId) paintSheet(data,cards,options);
    } catch (err) {
      if (ticket === previewId) $('sheet-note').textContent = message(err);
    }
  },80);
}
function zoomSheet(zoom) {
  $('paper-stage').classList.toggle('zoomed',zoom);
  $('zoom').setAttribute('aria-pressed', String(zoom));
  const label = zoom ? 'Ver hoja completa' : 'Ampliar hoja';
  $('zoom').title = label;
  $('zoom').setAttribute('aria-label',label);
  $('zoom').replaceChildren(icon(zoom ? 'minus' : 'zoom'));
  $('paper-stage').scrollTo(0,0);
}
function openPreview() {
  sheetIndex = 0;
  frontSide = true;
  $('sheet').replaceChildren();
  zoomSheet(false);
}
$('front').onclick = () => { frontSide = true; schedulePreview(); };
$('reverse').onclick = () => { frontSide = false; schedulePreview(); };
$('prev').onclick = () => { sheetIndex--; schedulePreview(); };
$('next').onclick = () => { sheetIndex++; schedulePreview(); };
$('zoom').onclick = () => zoomSheet(!$('paper-stage').classList.contains('zoomed'));
