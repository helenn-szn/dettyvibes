// DettyVibes avatars, drawn by DiceBear's free "Avataaars" style (by Pablo Stanley, free for personal and commercial use).
const AV_API = 'https://api.dicebear.com/9.x/avataaars/svg';
const AV = {
  skin: ['614335', 'ae5d29', 'd08b5b', 'edb98a', 'ffdbb4', 'fd9841', 'f8d25c'],
  hair: [['theCaesar', 'Low cut'], ['shortWaved', 'Waves'], ['shortCurly', 'Short curly'], ['dreads01', 'Twists'], ['dreads', 'Locs'],
    ['fro', 'Afro'], ['froBand', 'Afro + band'], ['bun', 'Bun'], ['curly', 'Curly'], ['curvy', 'Long curls'], ['straight01', 'Long'],
    ['bob', 'Bob'], ['frida', 'Flower crown'], ['sides', 'Bald'], ['hijab', 'Hijab'], ['turban', 'Turban'],
    ['winterHat03', 'Santa hat \ud83c\udf85'], ['winterHat02', 'Bobble hat'], ['winterHat04', 'Cat-ear hat']],
  hairColor: ['2c1b18', '4a312c', '724133', 'a55728', 'b58143', 'd6b370', 'f59797', 'e8e1e1'],
  clothes: [['hoodie', 'Hoodie'], ['graphicShirt', 'Tee'], ['shirtCrewNeck', 'Crew neck'], ['collarAndSweater', 'Sweater'], ['blazerAndShirt', 'Blazer'], ['overall', 'Overalls']],
  color: ['c6f432', 'ff9f1c', '5cc4ff', '8f6bff', 'ff5fa2', 'ff5c5c', '262e33', 'ffffff'],
  glasses: [['', 'None'], ['round', 'Round'], ['prescription02', 'Specs'], ['sunglasses', 'Shades'], ['wayfarers', 'Wayfarers']],
  beard: [['', 'None'], ['beardLight', 'Light beard'], ['beardMedium', 'Beard'], ['moustacheFancy', 'Moustache']],
  eyes: [['happy', 'Happy'], ['default', 'Normal'], ['wink', 'Wink'], ['hearts', 'Hearts'], ['squint', 'Squint']],
  mouth: [['smile', 'Smile'], ['twinkle', 'Grin'], ['default', 'Calm'], ['tongue', 'Cheeky']],
  bg: ['8f6bff', 'ff9f1c', '5cc4ff', 'ff5fa2', 'c6f432'],
};
const AV_DEFAULT = { v: 2, skin: 1, hair: 16, hairColor: 0, clothes: 0, color: 0, glasses: 0, beard: 0, eyes: 0, mouth: 0, bg: 0 };
const pick = (n) => Math.floor(Math.random() * n);
function avatarRandom() {
  return { v: 2, skin: pick(AV.skin.length), hair: pick(AV.hair.length), hairColor: pick(5), clothes: pick(AV.clothes.length), color: pick(AV.color.length),
    glasses: Math.random() < 0.3 ? 1 + pick(4) : 0, beard: Math.random() < 0.2 ? 1 + pick(3) : 0, eyes: pick(3), mouth: pick(2), bg: pick(AV.bg.length) };
}
function avNorm(a) {
  a = a || {};
  if (a.v !== 2) { // first-version avatars: keep skin and background, pick a look from the old choices
    const oldHair = [1, 5, 4, 7, 10, 13, 0][a.hair] ?? 0;
    return Object.assign({}, AV_DEFAULT, { skin: [4, 3, 2, 1, 1, 0][a.skin] ?? 1, hair: a.acc === 1 ? 16 : oldHair, glasses: a.acc === 2 ? 3 : 0, bg: a.bg || 0, color: a.top || 0 });
  }
  const o = Object.assign({}, AV_DEFAULT, a);
  for (const [k, list] of [['skin', AV.skin], ['hair', AV.hair], ['hairColor', AV.hairColor], ['clothes', AV.clothes], ['color', AV.color], ['glasses', AV.glasses], ['beard', AV.beard], ['eyes', AV.eyes], ['mouth', AV.mouth], ['bg', AV.bg]]) {
    if (!(o[k] >= 0 && o[k] < list.length)) o[k] = AV_DEFAULT[k];
  }
  return o;
}
function avatarURL(a) {
  a = avNorm(a);
  const top = AV.hair[a.hair][0], hat = top.startsWith('winterHat');
  const q = new URLSearchParams({ top, skinColor: AV.skin[a.skin], hairColor: AV.hairColor[a.hairColor], hatColor: top === 'winterHat03' ? 'ff5c5c' : AV.color[a.color],
    clothing: AV.clothes[a.clothes][0], clothesColor: AV.color[a.color], eyes: AV.eyes[a.eyes][0], mouth: AV.mouth[a.mouth][0], eyebrows: 'defaultNatural',
    backgroundColor: AV.bg[a.bg], radius: '50', facialHairColor: AV.hairColor[a.hairColor], clothingGraphic: 'diamond' });
  if (AV.glasses[a.glasses][0]) { q.set('accessories', AV.glasses[a.glasses][0]); q.set('accessoriesProbability', '100'); } else q.set('accessoriesProbability', '0');
  if (AV.beard[a.beard][0]) { q.set('facialHair', AV.beard[a.beard][0]); q.set('facialHairProbability', '100'); } else q.set('facialHairProbability', '0');
  if (hat) q.set('topProbability', '100');
  return `${AV_API}?${q}`;
}
// kept the old name so every page keeps working
function avatarSVG(a, cls = '') { return `<img class="av ${cls}" src="${avatarURL(a)}" alt="" loading="lazy" decoding="async">`; }
// profile kept on this device
const ME_KEY = 'dv.me';
function myProfile() { try { return JSON.parse(localStorage.getItem(ME_KEY) || 'null'); } catch { return null; } }
function saveMyProfile(v) { try { localStorage.setItem(ME_KEY, JSON.stringify(v)); } catch {} }
function crowdHTML(c, max = 5) {
  if (!c || !c.count) return '';
  const faces = (c.people || []).slice(0, max).map((p) => `<span class="face" title="${esc(p.name)}">${avatarSVG(p.avatar)}</span>`).join('');
  const names = (c.people || []).slice(0, 2).map((p) => esc(p.name));
  const rest = c.count - names.length;
  const text = names.length ? `${names.join(', ')}${rest > 0 ? ` +${rest}` : ''} going` : `${c.count} going`;
  return `<div class="crowd"><span class="faces">${faces}</span><span>${text}</span></div>`;
}
