/* IPLBuzz badges — our own team roundels and player avatars, drawn in code.
 * No franchise logos and no player photos are used anywhere in the app: every
 * team gets the same roundel (team abbreviation in its colours) and every player
 * the same avatar (initials on a team-coloured circle). Both are SVG data URIs,
 * so any <img src> in the app can use them and they work offline. */
(function () {
  'use strict';

  // [primary, accent] per team. Colours only; the badge design is ours.
  var PALETTE = {
    CSK: ['#F9CD05', '#1C4E9D'], MI: ['#004BA0', '#D1AB3E'], RCB: ['#C9112E', '#1A1A1A'],
    KKR: ['#3A225D', '#D4AF37'], SRH: ['#F26522', '#1A1A1A'], DC: ['#17479E', '#E1262D'],
    PBKS: ['#D71920', '#DCDDDF'], RR: ['#EA1A85', '#254AA5'], GT: ['#1B2951', '#C8A45A'],
    LSG: ['#0B5CAD', '#F28B00'],
    DCG: ['#1F2A44', '#B8C2D0'], KTK: ['#E86A1D', '#5B2A86'], PWI: ['#2F9BE3', '#14213D'],
    RPS: ['#C2187E', '#1B2951'], GL: ['#E04F16', '#1C2C5B']
  };
  var FALLBACK = ['#4A5878', '#AAB6D0'];
  var FONT = "'Arial Black','Arial Bold',Arial,Helvetica,sans-serif";
  var memo = {};

  function hex(c) {
    c = String(c || '').replace('#', '');
    if (c.length === 3) c = c.replace(/./g, '$&$&');
    var n = parseInt(c, 16);
    return isNaN(n) ? [74, 88, 120] : [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function luminance(c) {
    var v = hex(c).map(function (x) { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2];
  }
  function ink(bg) { return luminance(bg) > 0.45 ? '#0B1A33' : '#FFFFFF'; }
  function shade(c, k) { // k < 0 darker, k > 0 lighter
    return '#' + hex(c).map(function (x) {
      var y = Math.round(k < 0 ? x * (1 + k) : x + (255 - x) * k);
      return ('0' + Math.max(0, Math.min(255, y)).toString(16)).slice(-2);
    }).join('');
  }
  function esc(s) { return String(s).replace(/[&<>"']/g, ''); }
  function uri(svg) { return 'data:image/svg+xml,' + encodeURIComponent(svg); }

  function colours(code, color) {
    var p = PALETTE[code];
    if (p) return p;
    return color ? [color, shade(color, 0.55)] : FALLBACK;
  }

  // Team roundel: two-tone ring, team abbreviation in the centre.
  function team(code, color) {
    code = String(code || '').toUpperCase().slice(0, 4);
    var key = 't:' + code + ':' + (color || '');
    if (memo[key]) return memo[key];
    var c = colours(code, color), main = c[0], accent = c[1], txt = ink(main);
    var len = code.length, size = len <= 2 ? 22 : len === 3 ? 19 : 15.5, width = len <= 2 ? 25 : len === 3 ? 33 : 37;
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' +
      '<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0" stop-color="' + shade(main, 0.18) + '"/><stop offset="1" stop-color="' + shade(main, -0.22) + '"/></linearGradient></defs>' +
      '<circle cx="32" cy="32" r="31" fill="' + accent + '"/>' +
      '<circle cx="32" cy="32" r="27.5" fill="url(#g)"/>' +
      '<circle cx="32" cy="32" r="23.5" fill="none" stroke="' + txt + '" stroke-opacity=".28" stroke-width="1"/>' +
      '<path d="M14 41.5h36" stroke="' + accent + '" stroke-width="2.2" stroke-linecap="round" opacity=".9"/>' +
      '<text x="32" y="' + (31 + size * 0.36).toFixed(1) + '" text-anchor="middle" font-family="' + FONT + '" font-weight="900" font-size="' + size + '"' +
      ' textLength="' + width + '" lengthAdjust="spacingAndGlyphs" fill="' + txt + '">' + esc(code) + '</text></svg>';
    return (memo[key] = uri(svg));
  }

  function initials(name) {
    var parts = String(name || '').replace(/[^A-Za-z .'-]/g, '').split(/[\s.]+/).filter(Boolean);
    if (!parts.length) return '?';
    var a = parts[0][0], b = parts.length > 1 ? parts[parts.length - 1][0] : (parts[0][1] || '');
    return (a + b).toUpperCase();
  }

  // Player avatar: initials on a circle in the team's main colour.
  function avatar(name, code, color) {
    var key = 'p:' + name + ':' + code + ':' + (color || '');
    if (memo[key]) return memo[key];
    var c = colours(String(code || '').toUpperCase(), color), main = c[0], txt = ink(main), ini = initials(name);
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">' +
      '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="' + shade(main, 0.2) + '"/><stop offset="1" stop-color="' + shade(main, -0.25) + '"/></linearGradient></defs>' +
      '<circle cx="32" cy="32" r="32" fill="url(#g)"/>' +
      '<text x="32" y="40.5" text-anchor="middle" font-family="' + FONT + '" font-weight="900" font-size="23"' +
      (ini.length > 1 ? ' textLength="31" lengthAdjust="spacingAndGlyphs"' : '') + ' fill="' + txt + '">' + esc(ini) + '</text></svg>';
    return (memo[key] = uri(svg));
  }

  window.Badges = { team: team, avatar: avatar, initials: initials, palette: PALETTE };
})();
