// 原創向量圖形，以共同的線條與植物色系繪製三個遊戲。
const FRUITS = {
  A: '<path fill="#bd624e" d="M31 24C12 12 5 31 14 49s17 12 18 11c12 9 25-8 24-23-1-13-12-19-25-13Z"/><path d="M32 24q-1-12 7-18" fill="none"/><path fill="#7b9959" d="M33 18q15-17 23-7-5 12-23 7Z"/>',
  B: '<path fill="#e7c15a" d="M10 41q31 10 39-24l5-8 8 5-4 7Q56 58 26 59 13 57 7 49Z"/><path fill="none" d="M13 48q29 9 41-27"/>',
  C: '<path fill="none" d="M32 23q1-15 12-17"/><g fill="#9980ae"><circle cx="20" cy="28" r="10"/><circle cx="42" cy="26" r="10"/><circle cx="32" cy="36" r="11"/><circle cx="19" cy="44" r="9"/><circle cx="42" cy="45" r="9"/><circle cx="31" cy="56" r="9"/></g>',
  D: '<circle fill="#e8a251" cx="32" cy="38" r="24"/><path fill="#789254" d="M31 16Q38 3 54 9q-3 13-23 7Z"/><circle cx="44" cy="41" r="1"/><circle cx="41" cy="48" r="1"/>',
};
const PALETTE = { A: "#a7c8de", B: "#b8d2ac", C: "#e9d18c", D: "#cdbbdf" };
const FLOWER = color => `<path stroke="#608354" fill="none" d="M32 64V33m0 22L15 45m17 13 17-9"/><g fill="${color}"><circle cx="32" cy="15" r="11"/><circle cx="47" cy="26" r="11"/><circle cx="41" cy="44" r="11"/><circle cx="23" cy="44" r="11"/><circle cx="17" cy="26" r="11"/></g><circle fill="#e7bb6b" cx="32" cy="30" r="9"/>`;
function gameIcon(game, zone) {
  const arrows = { A: "M45 48 20 20m0 18V20h18", B: "M20 48 45 20m-18 0h18v18",
    C: "M45 19 20 46m0-18v18h18", D: "M20 19 45 46m-18 0h18V28" };
  const shape = game === "fruit" ? FRUITS[zone] : game === "garden" ? FLOWER(PALETTE[zone])
    : `<circle cx="32" cy="32" r="28" fill="${PALETTE[zone]}"/><path d="${arrows[zone]}" fill="none" stroke-width="4"/>`;
  return `<svg viewBox="0 0 66 66" aria-hidden="true" stroke="#3b5442" stroke-width="2" stroke-linejoin="round" stroke-linecap="round">${shape}</svg>`;
}
function landscape(game) {
  const tree = (x,y,s) => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M0 85V20" stroke="#90704e" stroke-width="9"/><path d="M-42 39 0-34 42 39Z" fill="#829b73"/><path d="M-49 68 0-4 49 68Z" fill="#6f9068"/></g>`;
  const orchard = x => `<g transform="translate(${x} 110)"><path d="M0 115V20m0 52 39-34m-39 7-36-26" stroke="#967655" stroke-width="9" fill="none"/><circle r="42" cy="13" fill="#9cb27b"/><circle cx="-26" cy="33" r="26" fill="#9cb27b"/><circle cx="28" cy="31" r="30" fill="#a9bc87"/><g fill="#c27258"><circle cx="-28" cy="33" r="7"/><circle cx="12" cy="3" r="7"/><circle cx="28" cy="41" r="7"/></g></g>`;
  const special = game === "fruit"
    ? orchard(106)+orchard(690)+'<g id="basket" stroke="#896e4d" stroke-width="5"><path d="M337 245q0-78 63-78t63 78" fill="none"/><path d="M323 224h154l-19 74H342Z" fill="#c6a272"/><path d="M333 249h133m-126 24h119" fill="none"/></g>'
    : game === "forest"
      ? [60,145,235,560,658,750].map((x,i)=>tree(x,85+(i%2)*37,1+(i%3)/4)).join("")+'<path d="M392 145q-75 35 0 69t-12 106" fill="none" stroke="#e5cc9d" stroke-width="53"/><g id="traveler" transform="translate(375 220)"><path d="M-36 56q-29-14-19-39 10 16 32 11" fill="#a77052"/><ellipse rx="35" ry="30" cy="36" fill="#b87e57"/><path d="M-28 9-27-27-3-8 18-10 34-28 33 11Q27 46 1 44-27 42-28 9" fill="#bd8058"/><path d="M-24 17q24 25 25 25 16-8 31-26-28 5-31 14-9-11-25-13" fill="#f3e3c4"/><g fill="#3c3b2e"><circle cx="-11" cy="13" r="3"/><circle cx="15" cy="13" r="3"/><circle cx="2" cy="30" r="3"/></g></g>'
      : '<path d="M-20 300Q240 190 410 255T820 244V320H-20Z" fill="#91ae77"/><g id="blooms"></g>';
  return `<svg class="landscape" viewBox="0 0 800 320" aria-hidden="true"><path fill="#ede9d3" d="M0 0h800v320H0z"/><circle cx="613" cy="64" r="32" fill="#efcf87"/><path d="M0 188Q162 82 367 165T800 150V320H0Z" fill="#c7d0a0"/><path d="M0 229Q170 172 360 221T800 203V320H0Z" fill="#aabd86"/>${special}</svg>`;
}
