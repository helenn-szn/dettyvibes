// Unsplash mood photos for listed events (with credit), loaded after common.js
const UTM = '?utm_source=dettyvibes&utm_medium=referral';
function creditHTML(e) {
  return e.photo_credit ? `Photo: <a href="${esc(safeUrl(e.photo_link))}${UTM}" target="_blank" rel="noopener">${esc(e.photo_credit)}</a> / <a href="https://unsplash.com/${UTM}" target="_blank" rel="noopener">Unsplash</a>` : '';
}
function artHTML(e) {
  if (safeUrl(e.flyer_url)) return `<div class="cover flyer-cover"><img src="${esc(e.flyer_url)}" alt="Flyer for ${esc(e.title)}" loading="lazy"></div>`;
  if (safeUrl(e.photo_url)) return `<div class="cover"><img src="${esc(e.photo_url)}" alt="${e.party_id ? 'Party mood photo' : 'Crowd at a concert'}" loading="lazy">${e.photo_credit ? `<span class="credit">${creditHTML(e)}</span>` : ''}</div>`;
  return `<div class="char">${MASCOTS[hash((e.id || e.title) + 'm') % 4]}</div>`;
}
