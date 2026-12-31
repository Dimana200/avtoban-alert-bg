// Avtoban Alert BG – the map drawn only by MapLibre (karta.html). 7.12.2026.
// index.html stays as it was (Leaflet, with MapLibre only under it): the website and every app version keep using it until
// karta.html is chosen. The texts, files, popups and rules below are the same as in index.html; only the drawing is new.
"use strict";
var TYPES = {
  fog:   { name: "Възможна мъгла", fmt: function () { return "по прогноза"; } },
  fogobs: { name: "Мъгла", fmt: function (v) { return v.v ? "измерена видимост " + v.v + " m (" + v.s + ")" : "наблюдавана (" + v.s + ")"; } },
  snowobs: { name: "Снеговалеж", fmt: function (v) { return "наблюдаван (" + v.s + ")"; } },
  iceobs: { name: "Поледица", fmt: function (v) { return "наблюдавана (" + v.s + ")"; } },
  windobs: { name: "Силен вятър", fmt: function (v) { return "измерен " + v.s; } },
  nimhwind: { name: "Силен вятър", fmt: function (v) { return "предупреждение НИМХ за община " + v.s + ", днес"; } },
  nimhrain: { name: "Обилен дъжд", fmt: function (v) { return "предупреждение НИМХ за община " + v.s + ", днес"; } },
  nimhsnow: { name: "Сняг/поледица", fmt: function (v) { return "предупреждение НИМХ за община " + v.s + ", днес"; } },
  nimhfog: { name: "Мъгла", fmt: function (v) { return "предупреждение НИМХ за областта, днес"; } },
  nimhstorm: { name: "Гръмотевици", fmt: function (v) { return "предупреждение НИМХ за областта, днес"; } },
  wind:  { name: "Силен вятър", fmt: function (v) { return "пориви до " + v + " km/h"; } },
  snow:  { name: "Снеговалеж", fmt: function (v) { return v + " cm/h"; } },
  ice:   { name: "Поледица",   fmt: function (v) { return "валежи при " + v + " °C"; } },
  rain:  { name: "Силен дъжд", fmt: function (v) { return v + " mm/h"; } },
  storm: { name: "Гръмотевична буря", fmt: function () { return ""; } }
};
var LV = ["Нормално", "Внимание", "Опасно", "Много опасно"];
var WIDTH = [2.5, 2, 1.5, 1];          // half of the first version: thin lines; a tap still lands up to 14 px beside a road
var showCls = [true, true, true, true];
// what the viewer chose to see on the map (kept in this browser / this phone)
var SHOW = { wx: true, ok: true, speed: true, red: true, avg: true, rep: true, api: true, ukptp: true, river: true, fire: true, air: false,
  tcount: false,                                 // 28.12 the traffic by number of vehicles; instead of "traffic", never with it
  traffic: !/[?&]app=1/.test(location.search) };   // 12.12 live traffic (БГ ТОЛ): on for the website, off in the app until it is chosen
SHOW.rtemp = SHOW.traffic;                        // 25.12 measured road temperatures (БГ ТОЛ): the same rule
try { var saved = JSON.parse(localStorage.getItem("layers") || "{}"); for (var k in saved) if (k in SHOW) SHOW[k] = !!saved[k]; } catch (e) { /* no storage: defaults */ }
function css(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
function color(lv) { return lv ? css("--lv" + lv) : css("--ok"); }
function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
function km(a, b, c, d) {
  var r = Math.PI / 180, x = (c - a) * r, y = (d - b) * r;
  var h = Math.sin(x / 2) * Math.sin(x / 2) + Math.cos(a * r) * Math.cos(c * r) * Math.sin(y / 2) * Math.sin(y / 2);
  return 12742 * Math.asin(Math.sqrt(h));
}
function hhmm(t) { return t ? t.slice(11, 16) : ""; }
function level(cell) { var h = haz && haz.points[cell]; return h && h.length ? h[0].level : 0; }
function describe(cell) {
  return (haz.points[cell] || []).map(function (h) {
    var tp = TYPES[h.type] || { name: h.type, fmt: function () { return ""; } };
    var v = tp.fmt(h.value);
    return tp.name + (v ? " – " + v : "") + (h.at ? " (" + hhmm(h.at) + " ч.)" : "");
  });
}
function roadName(r) {
  if (r.cls === 0) return r.ref.replace("A", "А") + (r.name ? " „" + r.name + "“" : "");
  return "Път " + r.ref;
}

var byRef = {};
function groups() {
  // per road: neighbouring cells along the road with the same warning become one item
  var out = [];
  roads.roads.forEach(function (r) {
    if (!showCls[r.cls]) return;
    var cur = null;
    r.cells.forEach(function (c) {
      var lv = level(c);
      if (!lv) { cur = null; return; }
      var txt = describe(c).join(" · ");
      if (cur && cur.txt === txt && cur.lv === lv) cur.cells.push(c);
      else { cur = { road: r, txt: txt, lv: lv, cells: [c] }; out.push(cur); }
    });
  });
  return out;
}
function glabel(g) {
  var a = pts[g.cells[0]], b = pts[g.cells[g.cells.length - 1]];
  var where = !a.near || !b.near || a.near === b.near ? ((a.near || b.near) ? " край " + (a.near || b.near) : "") : " между " + a.near + " и " + b.near;
  return roadName(g.road) + where;
}
function glen(g) {
  var t = 0;
  for (var i = 1; i < g.cells.length; i++) { var a = pts[g.cells[i - 1]], b = pts[g.cells[i]]; t += km(a.lat, a.lon, b.lat, b.lon); }
  return Math.round((t + 20) / 10) * 10;
}
function gdist(g) { return Math.min.apply(null, g.cells.map(function (c) { var p = pts[c]; return km(userPos[0], userPos[1], p.lat, p.lon); })); }

function render() {
  var c = [0, 0, 0, 0];
  roads.roads.forEach(function (r) { if (showCls[r.cls]) r.cells.forEach(function (x) { c[level(x)]++; }); });
  document.getElementById("summary").innerHTML = [3, 2, 1, 0].map(function (lv) {
    return '<div class="sum l' + lv + '"><b>' + c[lv] + "</b><span>" + LV[lv] + "</span></div>";
  }).join("");
  var gs = groups();
  gs.sort(function (a, b) {
    if (userPos) return gdist(a) - gdist(b);
    return b.lv - a.lv || a.road.cls - b.road.cls || b.cells.length - a.cells.length;
  });
  var list = document.getElementById("list");
  if (!gs.length) {
    list.innerHTML = '<div class="empty"><b>Няма опасности</b> по избраните пътища сега и в следващите 3 часа.</div>';
  } else {
    list.innerHTML = gs.slice(0, 80).map(function (g, i) {
      return '<button class="item l' + g.lv + '" data-g="' + i + '"><span class="stripe"></span><span><span class="where">' + esc(glabel(g)) +
        '</span><br><span class="what">' + esc(g.txt + (g.cells.length > 1 ? " · ~" + glen(g) + " km" : "")) + "</span></span>" +
        '<span class="tag l' + g.lv + '">' + (userPos ? '<span class="dist">' + Math.round(gdist(g)) + " km</span>" : LV[g.lv]) + "</span></button>";
    }).join("") + (gs.length > 80 ? '<div class="empty">Показани са първите 80 от ' + gs.length + ".</div>" : "");
  }
  shown = gs;
  var w = haz.warnings, wl = document.getElementById("warn");
  if (w === null) wl.innerHTML = '<div class="empty">Официалните предупреждения не са достъпни в момента.</div>';
  else if (!w.length) wl.innerHTML = '<div class="empty"><b>Няма</b> активни предупреждения от НИМХ.</div>';
  else wl.innerHTML = w.map(function (x) {
    return '<div class="item l' + x.level + '" style="cursor:default"><span class="stripe"></span><span><span class="where">' + esc(x.area) +
      '</span><br><span class="what">' + esc(x.event) + (x.to ? " · до " + esc(x.to.slice(8, 10) + "." + x.to.slice(5, 7) + " " + x.to.slice(11, 16)) : "") +
      '</span></span><span class="tag l' + x.level + '">' + LV[x.level] + "</span></div>";
  }).join("");
  drawRoads();
  stamp();
}
function stamp() {
  var el = document.getElementById("upd");
  if (!haz) return;
  var t = new Date(haz.updated), min = Math.round((Date.now() - t) / 60000);
  el.className = "upd" + (min > 90 ? " stale" : "");
  el.innerHTML = "Обновено <b>" + t.toLocaleTimeString("bg-BG", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Sofia" }) + " ч.</b> българско време (преди " + Math.max(0, min) + " мин.) · " + roads.roads.length + " пътя" +
    "";
}
function load() {
  return Promise.all([
    roads ? roads : fetch("roads.json").then(function (r) { return r.json(); }),
    fetch("hazards.json", { cache: "no-cache" }).then(function (r) { return r.json(); })
  ]).then(function (res) {
    if (!roads) {
      roads = res[0];
      roads.points.forEach(function (p) { pts[p.id] = p; });
      roads.roads.forEach(function (r) { byRef[r.ref] = r; });
    }
    haz = res[1];
    render();
  }).catch(function () {
    document.getElementById("upd").innerHTML = "<b>Данните не се заредиха.</b> Проверете интернета.";
  });
}
var REPORT_NAMES = { accident: "Катастрофа", stranded: "Закъсал автомобил", jam: "Задръстване", closed: "Затворен участък", roadworks: "Участък в ремонт", fog: "Мъгла", wind: "Силен вятър", ice: "Заледен участък", rocks: "Падащи камъни", camera: "Мобилна камера", fixedcam: "Стационарна камера", bgtoll: "Екип на БГ ТОЛ", closedst: "Затворена улица/подлез" };
var REPORT_LETTER = { accident: "!", stranded: "А", jam: "З", closed: "✕", roadworks: "Р", fog: "М", wind: "В", ice: "Л", rocks: "К", camera: "📷", fixedcam: "C", bgtoll: "Т", closedst: "У" };
// " · преди 12 мин" from the time the report was sent (empty when unknown)
function agoText(at) {
  var t = at ? new Date(at).getTime() : NaN;
  if (isNaN(t)) return "";
  var m = Math.max(0, Math.floor((Date.now() - t) / 60000));
  return " · " + (m < 1 ? "току-що" : m < 60 ? "преди " + m + " мин" : "преди " + Math.floor(m / 60) + " ч" + (m % 60 ? " " + (m % 60) + " мин" : ""));
}

var APP_INSET = { top: 0, bottom: 0, cover: 0 };
var OLD_APP_TEXT = "Предстои публикуване на приложението в Google Play и в момента тук не е налично. Обърнете се към: multiserviceshalle@gmail.com";
function oldAppStop() {
  var q = location.search, shown = false;
  function show() {
    if (shown) return;
    shown = true;
    var d = document.createElement("div");
    d.id = "old-app";
    d.setAttribute("role", "alertdialog");
    d.style.cssText = "position:fixed;inset:0;z-index:2147483647;display:flex;align-items:center;justify-content:center;"
      + "padding:24px;background:#141820;color:#fff;font:18px/1.5 system-ui,sans-serif;text-align:center;touch-action:none";
    var p = document.createElement("p");
    p.style.cssText = "max-width:420px;margin:0;user-select:text;-webkit-user-select:text";
    p.textContent = OLD_APP_TEXT;
    d.appendChild(p);
    ["click", "touchstart", "touchmove", "wheel", "dblclick"].forEach(function (t) { d.addEventListener(t, function (e) { e.stopPropagation(); }, { passive: true }); });
    document.body.appendChild(d);
  }
  var v = /[?&]v=(\d+)/.exec(q);
  if (v) {
    fetch("minver.json", { cache: "no-store" }).then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (j && +v[1] < +j.min) show(); }).catch(function () { /* no file: works */ });
    return;
  }
  if (/[?&]gl=1/.test(q) && /[?&]test=1/.test(q)) return;
  function isOld() {
    try { if (window.AvtobanApp && typeof AvtobanApp.camVote === "function") return true; } catch (e) { /* older app */ }
    return !!document.getElementById("ctrleft");
  }
  if (isOld()) { show(); return; }
  var n = 0, iv = setInterval(function () { if (isOld()) show(); if (shown || ++n > 40) clearInterval(iv); }, 250);   // look for 10 s
  try { new MutationObserver(function (m, o) { if (isOld()) { show(); o.disconnect(); } }).observe(document.head, { childList: true }); } catch (e) { /* no observer */ }
}
var AREA_KM = 10, AREA_REGION_ZOOM = 8;
var REGIONS = { BGS: "Бургас", BLG: "Благоевград", DOB: "Добрич", GAB: "Габрово", HKV: "Хасково", JAM: "Ямбол", KNL: "Кюстендил",
  KRZ: "Кърджали", LOV: "Ловеч", MON: "Монтана", PAZ: "Пазарджик", PDV: "Пловдив", PER: "Перник", PVN: "Плевен", RAZ: "Разград",
  RSE: "Русе", SFO: "София", SHU: "Шумен", SLS: "Силистра", SLV: "Сливен", SML: "Смолян", SOF: "София (столица)", SZR: "Стара Загора",
  TGV: "Търговище", VAR: "Варна", VID: "Видин", VRC: "Враца", VTR: "Велико Търново" };
var WMO = { 0: "ясно", 1: "предимно ясно", 2: "разкъсана облачност", 3: "облачно", 45: "мъгла", 48: "мъгла със скреж",
  51: "слаб ръмеж", 53: "ръмеж", 55: "силен ръмеж", 56: "замръзващ ръмеж", 57: "замръзващ ръмеж", 61: "слаб дъжд", 63: "дъжд",
  65: "силен дъжд", 66: "замръзващ дъжд", 67: "замръзващ дъжд", 71: "слаб сняг", 73: "сняг", 75: "силен сняг", 77: "снежни зърна",
  80: "превалявания", 81: "превалявания", 82: "силни превалявания", 85: "снеговалежи", 86: "силни снеговалежи",
  95: "гръмотевици", 96: "гръмотевици с градушка", 99: "гръмотевици с градушка" };
var NIMH_KIND = { hot: "Висока температура", cold: "Ниска температура", wind: "Силен вятър", rain: "Обилен дъжд", snow: "Сняг/поледица" };
var RAW = {};          // the last reports, fires, rivers and accident sections, as the loaders read them
var AREA = { munis: null, wait: null, air: null, alerts: null, got: 0, shape: null, ring: null, card: null };
// names in munis.json are in small letters: "стара загора" -> "Стара Загора", but "Две могили", "Долна баня"
var LOWER2 = { "дол": 1, "могили": 1, "баня": 1, "чифлик": 1, "бани": 1, "пазар": 1, "село": 1, "поле": 1, "бряг": 1 };
function muniName(m) {
  if (m.r === "SOF") return "Столична община";
  return "Община " + m.n.split(" ").map(function (w, i) { return i && LOWER2[w] ? w : w.charAt(0).toUpperCase() + w.slice(1); }).join(" ");
}
function regionName(r) { return r === "SOF" ? "София-град" : r === "SFO" ? "Софийска област" : "област " + (REGIONS[r] || r); }
function areaData() {
  if (AREA.munis) return Promise.resolve(AREA.munis);
  if (!AREA.wait) AREA.wait = fetch("munis.json").then(function (r) { return r.json(); }).then(function (list) {
    list.forEach(function (m) {
      var b = [90, 180, -90, -180];
      m.w.forEach(function (w) { for (var i = 0; i < w.length; i += 2) {
        b[0] = Math.min(b[0], w[i]); b[1] = Math.min(b[1], w[i + 1]); b[2] = Math.max(b[2], w[i]); b[3] = Math.max(b[3], w[i + 1]); } });
      m.b = b;
    });
    return (AREA.munis = list);
  }).catch(function (e) { AREA.wait = null; throw e; });
  return AREA.wait;
}
// weather and NIMH warnings: read again at most every 10 minutes
function areaExtra() {
  if (AREA.got && Date.now() - AREA.got < 10 * 60000) return Promise.resolve();
  AREA.got = Date.now();
  return Promise.all([
    fetch("air.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) { AREA.air = j; }).catch(function () { AREA.air = null; }),
    fetch("alerts.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) { AREA.alerts = j; }).catch(function () { AREA.alerts = null; }),
    fetch("nimh_now.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (j) { AREA.now = j; }).catch(function () { AREA.now = null; })
  ]);
}
// the boundary lines of a municipality close into rings: a point is inside when a line to the east crosses them an odd number of times
function inMuni(m, lat, lon) {
  if (lat < m.b[0] || lat > m.b[2] || lon < m.b[1] || lon > m.b[3]) return false;
  var n = 0;
  m.w.forEach(function (w) {
    for (var i = 0; i + 3 < w.length; i += 2) {
      var a = w[i], b = w[i + 1], c = w[i + 2], d = w[i + 3];
      if ((a > lat) !== (c > lat) && lon < b + (lat - a) * (d - b) / (c - a)) n++;
    }
  });
  return n % 2 === 1;
}
function muniAt(lat, lon) {
  var list = AREA.munis || [];
  for (var i = 0; i < list.length; i++) if (inMuni(list[i], lat, lon)) return list[i];
  return null;
}
function wayLatLngs(w) { var o = []; for (var i = 0; i < w.length; i += 2) o.push([w[i], w[i + 1]]); return o; }
// a region's outline: the lines of its municipalities, without those two of them share (they are inside the region)
function regionWays(r) {
  var seen = {};
  AREA.munis.forEach(function (m) {
    if (m.r !== r) return;
    m.w.forEach(function (w) {
      var back = []; for (var i = w.length - 2; i >= 0; i -= 2) back.push(w[i], w[i + 1]);
      var a = w.join(","), b = back.join(","), k = a < b ? a : b;
      seen[k] = seen[k] ? null : w;
    });
  });
  return Object.keys(seen).filter(function (k) { return seen[k]; }).map(function (k) { return seen[k]; });
}
function todayISO() { return new Date().toLocaleDateString("sv-SE", { timeZone: "Europe/Sofia" }); }
// 6.12 (Anima): the temperature "now" measured by a NIMH station when one is near the tapped point and its report is fresh;
// otherwise the model value for the municipality centre, saying so. The day's forecast is always the model's.
var STATION_KM = 25;
function sofiaNowHours() {
  var p = {}; new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Sofia", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", hourCycle: "h23" })
    .formatToParts(new Date()).forEach(function (x) { p[x.type] = +x.value; });
  return Date.UTC(p.year, p.month - 1, p.day, p.hour) / 3600000;
}
function nearStation(at) {
  var js = AREA.now, best = null, now = sofiaNowHours();
  if (!js || !js.stations) return null;
  js.stations.forEach(function (st) {
    if (st.t == null || !/^\d{2}\.\d{2}\.\d{4}$/.test(st.date || "") || !/^\d{1,2}$/.test(String(st.hour))) return;
    var d = st.date.split("."), age = now - Date.UTC(+d[2], +d[1] - 1, +d[0], +st.hour) / 3600000;
    if (age < -1 || age > 3) return;                         // an old report is not "now"
    var dist = km(at.lat, at.lng, st.lat, st.lon);
    if (dist <= STATION_KM && (!best || dist < best.dist)) best = { st: st, dist: dist };
  });
  return best;
}
function weatherHtml(m, at) {
  var v = AREA.air ? (AREA.air.w || AREA.air.m || {})[m.r + "|" + m.n] : null, near = nearStation(at);
  var where = esc(m.r === "SOF" ? "Столична община" : muniName(m).replace("Община", "община"));
  if (!near && (!v || (v.t == null && !v.d))) return '<div class="ar-sec">Времето: <i>няма данни в момента</i></div>';
  var t = todayISO(), day = v ? (v.d || []).filter(function (x) { return x[0] === t; })[0] || null : null, out = [], notes = [];
  // 13.12 (Anima): the numbers in blocks, as in the traffic popup; the texts about the sources stay, smaller, below them
  var tile = function (label, val, sub) { return '<div class="ar-tile"><small>' + label + "</small><b>" + val + "</b>" + (sub ? "<span>" + sub + "</span>" : "") + "</div>"; };
  if (near) {
    out.push(tile("Сега", near.st.t + " °C", "станция " + esc(near.st.n)));
    notes.push("Температурата сега е измерена от станция " + esc(near.st.n) + " на НИМХ в " + esc(near.st.hour) + " ч. (на " + Math.round(near.dist) + " km).");
  } else if (v && v.t != null) {
    out.push(tile("Сега", v.t + " °C", "прогноза ECMWF"));
    notes.push("Няма станция на НИМХ до " + STATION_KM + " km: температурата сега е по прогнозата на ECMWF за центъра на " + where + ", а не измерена от станция.");
  }
  if (day) {
    var s = WMO[day[3]] || "";
    out.push(tile("Днес", day[1] + "…" + day[2] + " °C", [s ? esc(s) : "", day[6] >= 55 ? "пориви до " + day[6] + " km/h" : ""].filter(Boolean).join(", ")));
    notes.push("Прогнозата за днес е по модела на ECMWF за центъра на " + where + ".");
  }
  return '<div class="ar-sec"><div class="ar-wx">' + out.join("") + '</div><small class="ar-src">' + notes.join(" ") + "</small></div>";
}
// official NIMH warnings for today: the municipality's own and the region's text (fog, storms)
function nimhWarn(m) {
  var a = AREA.alerts, out = [];
  if (!a || !a.days) return out;
  var d = a.days.filter(function (x) { return x.date === todayISO(); })[0];
  if (!d) return out;
  var mine = d.m[m.r + "|" + m.n] || {};
  Object.keys(mine).forEach(function (k) { if (mine[k] > 0) out.push([mine[k], (NIMH_KIND[k] || k) + " (за общината, днес)"]); });
  var r = d.r[m.r];
  if (r && r.level > 0 && r.text) out.push([r.level, r.text + " (" + regionName(m.r) + ", днес)"]);
  out.sort(function (x, y) { return y[0] - x[0]; });
  return out.map(function (x) { return [Math.min(x[0], 3), "НИМХ: " + x[1]]; });
}
function near(lat, lon) {
  var out = [];        // [level 1..3, text, km]
  if (haz && roads) {
    var best = {};      // one line per place and hazard, with the roads through it (a crossroads is one point of many roads)
    roads.roads.forEach(function (r) {
      r.cells.forEach(function (c) {
        var lv = level(c), p = pts[c]; if (!lv || !p) return;
        var d = km(lat, lon, p.lat, p.lon); if (d > AREA_KM) return;
        var txt = describe(c).join(" · "), k = (p.near || c) + "|" + txt, b = best[k];
        if (!b) b = best[k] = { lv: lv, txt: txt, near: p.near, d: d, roads: [] };
        b.d = Math.min(b.d, d);
        var name = r.cls === 0 ? r.ref.replace("A", "А") : r.ref;
        if (b.roads.indexOf(name) < 0) b.roads.push(name);
      });
    });
    Object.keys(best).forEach(function (k) {
      var b = best[k], rs = b.roads.length > 3 ? b.roads.slice(0, 3).join(", ") + " и още " + (b.roads.length - 3) : b.roads.join(", ");
      out.push([b.lv, b.txt + (b.near ? " край " + b.near : "") + " (" + (b.roads.length > 1 ? "пътища " : "път ") + rs + ")", b.d]);
    });
  }
  (RAW.reports || []).forEach(function (f) {
    var up = f.up || 0, down = f.down || 0;
    if (!REPORT_NAMES[f.t] || new Date(f.exp) < new Date() || (down >= 2 && down > up)) return;
    var d = km(lat, lon, f.lat, f.lon); if (d > AREA_KM) return;
    out.push([(f.t === "accident" || f.t === "closed") ? 3 : 2, "Сигнал от шофьор: " + REPORT_NAMES[f.t] + (up >= 1 ? "" : " (непотвърден)"), d]);
  });
  (RAW.fires || []).forEach(function (f) {
    var d = km(lat, lon, f.lat, f.lon); if (d <= AREA_KM) out.push([f.n >= 3 ? 2 : 1, "Пожар, засечен от сателит", d]);
  });
  (RAW.rivers || []).forEach(function (s) {
    if (s.level < 2) return;
    var d = km(lat, lon, s.lat, s.lon); if (d <= AREA_KM) out.push([s.level, "Висока вода: р. " + s.river + " – " + s.place, d]);
  });
  (RAW.ukptp || []).forEach(function (s) {
    var d = Math.min.apply(null, s.c.map(function (p) { return km(lat, lon, p[0], p[1]); }));
    if (d <= AREA_KM) out.push([1, "Участък с концентрация на ПТП: път " + s.road + ", км " + s.from + "–" + s.to, d]);
  });
  out.sort(function (a, b) { return b[0] - a[0] || a[2] - b[2]; });
  return out;
}
var MAP_FILE = "https://pub-c6b1176858a7454780f1fd9cd784b107.r2.dev/bg.pmtiles";
function darkScheme() {
  var t = document.documentElement.getAttribute("data-theme");
  if (t) return t === "dark";
  return !!(window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches);
}
var MAP_FLAVOR = (new URLSearchParams(location.search)).get("flavor") || (darkScheme() ? "dark" : "light");
var REGION_FILE = "https://pub-c6b1176858a7454780f1fd9cd784b107.r2.dev/region.pmtiles";   // neighbours, coarse, for zoomed-out views
var OSM_ATTR = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
var SETTLEMENTS = null;                  // the ЕКАТТЕ names (selishta.json); null = not loaded: then no filter by name
var NOT_SETTLEMENT = ["locality", "isolated_dwelling", "farm", "allotments"];     // Protomaps kind_detail of OSM place=* that are not villages
var QUARTER_PREFIX = ["кв.", "кв ", "ж.к", "ж. к", "жк ", "жк.", "квартал ", "жилищен комплекс", "к-с "];
var QUARTERS_IN_APP = false;             // true: the same quarter names also in the app (1.79+); waits for Anima (6.12.2026)
function loadSettlements() {
  return fetch("selishta.json").then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (j) { SETTLEMENTS = new Set(j.names); }).catch(function () { SETTLEMENTS = null; });
}
function placeName(p) { return String(p["name:bg"] || p.name || "").trim(); }
function isSettlement(p) {
  if (NOT_SETTLEMENT.indexOf(p.kind_detail) >= 0) return false;
  if (!SETTLEMENTS) return true;
  var n = placeName(p).replace(/^(гр\.|с\.|град|село)\s*/i, "").trim();
  return !n || SETTLEMENTS.has(n);
}
function isQuarter(p) {
  var n = placeName(p).toLowerCase();
  return QUARTER_PREFIX.some(function (x) { return n.indexOf(x) === 0; });
}
function quartersShown() { return !/[?&]app=1/.test(location.search) || (QUARTERS_IN_APP && /[?&]gl=1/.test(location.search)); }   // older apps: as before
function glSupported() {
  try { var c = document.createElement("canvas"); return !!(window.WebGL2RenderingContext && c.getContext("webgl2")) || !!(c.getContext("webgl") || c.getContext("experimental-webgl")); } catch (e) { return false; }
}
// a size given by the style, made k times bigger (zoom curves keep their shape: only their values grow)
function glScale(v, k) {
  if (typeof v === "number") return Math.round(v * k * 10) / 10;
  if (Array.isArray(v) && (v[0] === "interpolate" || v[0] === "step")) {
    var o = v.slice(), i = v[0] === "interpolate" ? 4 : 3;
    if (v[0] === "step") o[2] = glScale(v[2], k);
    for (; i < o.length; i += 2) o[i] = glScale(o[i], k);
    return o;
  }
  return v == null ? v : ["*", k, v];
}
function glStyle() {
  var dark = MAP_FLAVOR === "dark", flavor = basemaps.namedFlavor(dark ? "dark" : "light");
  var FILL = dark ? "#F1F3F5" : "#111418", HALO = dark ? "#0B0D12" : "#FFFFFF";
  function fix(l, region) {
    if (l.id === "pois") return null;                                       // no shops
    if (l.id === "places_subplace") {                                       // town quarters: only кв./ж.к. (махали and old names not)
      if (region || !quartersShown()) return null;
      var low = ["downcase", ["coalesce", ["get", "name:bg"], ["get", "name"], ""]];
      l.filter = ["all", ["in", ["get", "kind"], ["literal", ["neighbourhood", "macrohood"]]],
        ["any"].concat(QUARTER_PREFIX.map(function (x) { return ["==", ["slice", low, 0, x.length], x]; }))];
      l.minzoom = 11;                                                      // Leaflet zoom 12 and closer
    }
    if (l.id === "places_locality" && !region) {                           // towns and villages: not localities, houses, farms; ЕКАТТЕ names
      var f = ["all", ["==", ["get", "kind"], "locality"], ["!", ["in", ["coalesce", ["get", "kind_detail"], ""], ["literal", NOT_SETTLEMENT]]]];
      if (SETTLEMENTS) f.push(["in", ["coalesce", ["get", "name:bg"], ["get", "name"]], ["literal", Array.from(SETTLEMENTS)]]);
      l.filter = f;
    }
    if (l.type === "symbol") {
      l.paint = l.paint || {}; l.layout = l.layout || {};
      l.paint["text-color"] = FILL; l.paint["text-halo-color"] = HALO; l.paint["text-halo-width"] = 1.6;
      if (l["source-layer"] === "roads" && /labels/.test(l.id)) l.layout["text-size"] = 13;
      else if (l["source-layer"] === "places" && l.id !== "places_subplace") l.layout["text-size"] = glScale(l.layout["text-size"], 1.5);
      else if (l.id === "places_subplace") { l.paint["text-color"] = dark ? "#C9CED8" : "#4A4F5C"; l.layout["text-size"] = glScale(l.layout["text-size"], 1.15); }
      if (l.id === "roads_labels_minor") {                                   // small streets one step earlier (Leaflet zoom 14), footpaths as before
        l.minzoom = 13;
        l.filter = ["any", ["in", ["get", "kind"], ["literal", ["minor_road", "other"]]], ["all", [">=", ["zoom"], 15], ["==", ["get", "kind"], "path"]]];
      }
    }
    // the overview of the neighbours up to Leaflet zoom 8, the map of Bulgaria from 9 (MapLibre counts one lower)
    if (region) { l.id = "r_" + l.id; l.maxzoom = Math.min(l.maxzoom == null ? 24 : l.maxzoom, 8); }
    else if (l.type !== "background") l.minzoom = Math.max(l.minzoom || 0, 8);
    return l;
  }
  // the background first, then the overview, then Bulgaria (a background after the overview would cover it)
  var main = basemaps.layers("protomaps", flavor, { lang: "bg" }), layers = main.filter(function (l) { return l.type === "background"; });
  basemaps.layers("region", flavor, { lang: "bg" }).forEach(function (l) { if (l.type !== "background") { l = fix(l, true); if (l) layers.push(l); } });
  main.forEach(function (l) { if (l.type !== "background") { l = fix(l, false); if (l) layers.push(l); } });
  return { version: 8,
    glyphs: "https://protomaps.github.io/basemaps-assets/fonts/{fontstack}/{range}.pbf",
    sprite: "https://protomaps.github.io/basemaps-assets/sprites/v4/" + (dark ? "dark" : "light"),
    sources: { protomaps: { type: "vector", url: "pmtiles://" + MAP_FILE }, region: { type: "vector", url: "pmtiles://" + REGION_FILE } },
    layers: layers };
}
// ===================================================================================================================
// The map itself: MapLibre only (7.12.2026, Anima: "smooth like Vigirota"). Everything on the map is drawn by MapLibre
// on the phone's graphics chip: the base map, the roads with their hazard colours, every mark (cameras, reports, АПИ,
// rivers, fires…), the lines of АПИ events and of the accident sections. Moving and zooming never redraws them in
// JavaScript, and nothing is redrawn when the GPS position has not really moved.
// All zoom numbers in this file are in Leaflet's scale (index.html, the app's code): MapLibre's zoom is one lower
// (512-pixel tiles instead of 256), so lz() / toGl() translate.
// ===================================================================================================================
var gl = null;                                  // the MapLibre map
var IS_APP = /[?&]app=1/.test(location.search);
var TESTMAP = /[?&]test=1/.test(location.search);  // TEMPORARY, only for the test build (try the app outside Bulgaria)
var TOUCH = !!(window.matchMedia && matchMedia("(pointer: coarse)").matches);
var TAP_PX = TOUCH ? 14 : 6;                    // a finger is wider than a mouse: a tap up to 14 px beside a road still counts
var CL_MAXZ = 13, CL_COL = { 1: "#495057", 2: "#F08C00", 3: "#E03131" };
function lz() { return gl ? gl.getZoom() + 1 : 7; }
function toGl(z) { return z - 1; }

// ---- the app (1.79+) still talks to the page as if it were Leaflet in a few places: these small stand-ins keep
//      those calls working without a new app version (the "На картата" counter, the app's own scripts) ----
function LatLng(lat, lng) { this.lat = lat; this.lng = lng; }
function Item(o) { for (var k in o) this[k] = o[k]; }
Item.prototype.getLatLng = function () { return new LatLng(this.lat, this.lon); };
function Group(key, vis) { this._items = []; this.key = key; this.vis = vis || key; }
var map = {
  getZoom: function () { return lz(); },
  getCenter: function () { var c = gl.getCenter(); return new LatLng(c.lat, c.lng); },
  getBounds: function () {
    var b = gl.getBounds();
    return { contains: function (p) { return p.lat >= b.getSouth() && p.lat <= b.getNorth() && p.lng >= b.getWest() && p.lng <= b.getEast(); } };
  },
  hasLayer: function (g) { return !!(g && g._items && SHOW[g.vis] !== false); },
  eachLayer: function () { /* no Leaflet layers here: the app's old Leaflet-only scripts find nothing to change */ },
  invalidateSize: function () { if (gl) gl.resize(); }
};

// ---- pictures for the marks: drawn once into the map's own image list (MapLibre asks for each name when it needs it) ----
var ICONS = {}, R = 2;                           // drawn at double size: sharp on phone screens
function iconSpec(id, spec) { if (!ICONS[id]) ICONS[id] = spec; return id; }
function addIcon(id) {
  var s = ICONS[id];
  if (!s || !gl || gl.hasImage(id)) return;
  if (s.pin) { addPin(id, s); return; }
  var c = document.createElement("canvas"); c.width = Math.ceil(s.w * R); c.height = Math.ceil(s.h * R);
  var x = c.getContext("2d", { willReadFrequently: true }); x.scale(R, R);
  if (s.draw) s.draw(x);
  gl.addImage(id, x.getImageData(0, 0, c.width, c.height), { pixelRatio: R });
  if (!s.svg) return;
  // an SVG picture loads in the background: first an empty one of the same size, then the picture itself
  var img = new Image();
  img.onload = function () {
    x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, c.width, c.height); x.scale(R, R);
    if (s.op != null) x.globalAlpha = s.op;
    x.drawImage(img, s.pad || 0, s.pad || 0, s.sw, s.sh);
    x.globalAlpha = 1;
    try { gl.updateImage(id, x.getImageData(0, 0, c.width, c.height)); } catch (e) { /* the map was closed */ }
  };
  img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(s.svg.replace('width="100%" height="100%"', 'width="' + s.sw * R + '" height="' + s.sh * R + '"'));
}
var FONT = '"Roboto Condensed", "Arial Narrow", Arial, sans-serif';
function shadow(x, on) { x.shadowColor = on ? "rgba(0,0,0,.4)" : "transparent"; x.shadowBlur = on ? 6 : 0; x.shadowOffsetY = on ? 2 : 0; }
// a round mark with a letter (the same look as the old HTML marks)
function dotIcon(bg, txt, size, font, ink) {    // font (px) and ink (text colour): 28.12, only the traffic by number of vehicles
  var id = "dot|" + bg + "|" + txt + "|" + size + (font ? "|" + font + "|" + ink : ""), P = 5;
  return iconSpec(id, { w: size + 2 * P, h: size + 2 * P, draw: function (x) {
    var r = size / 2, c = P + r;
    shadow(x, true); x.beginPath(); x.arc(c, c, r - 1, 0, 2 * Math.PI); x.fillStyle = bg; x.fill();
    shadow(x, false); x.lineWidth = 2; x.strokeStyle = "#fff"; x.stroke();
    x.fillStyle = ink || "#fff"; x.textAlign = "center"; x.textBaseline = "middle";
    x.font = "700 " + (font || Math.round(size * 0.48)) + "px " + FONT; x.fillText(String(txt), c, c + 1);
  } });
}
// ---- 29.12 (Anima's own drawings): the pins of the hazards and cameras. All in one picture, pins.webp (tools/pins/build.py):
//      cells of 46 x 56 at 3x, the pin 42 wide, its tip in the middle of the bottom edge, exactly on the place. The numbers of
//      a speed limit (34) and a weight limit (37) are written here. map_signs.js is not changed (index.html and the app use it);
//      its old signs are drawn only if the picture cannot be loaded, so a hazard is never missing from the map. ----
var PIN_AT = "01 02 03 04 05 06 07 08 09 10 11 12 16 17 18 19 23 24 25 26 28 29 31 32 33 34 35 36 37 39 40".split(" ");
var PIN = { w: 46, h: 56, k: 3, cols: 8, img: null, state: 0, wait: [] };
var PIN_KIND = { accident: "01", stranded: "02", jam: "03", closed: "04", closedst: "04", roadworks: "05", fog: "06", wind: "07", ice: "08", rocks: "09",
  camera: "10", fixedcam: "11", bgtoll: "12", lights: "39", avg: "40", danger: "36" };
var PIN_API = { Accident: "01", VehicleObstruction: "02", AbnormalTraffic: "03", RoadClosed: "04", LaneClosed: "16", RoadOrCarriagewayOrLaneManagement: "17",
  GeneralObstruction: "23", AnimalPresenceObstruction: "24", InfrastructureDamageObstruction: "25", WeatherRelatedRoadConditions: "08", Snow: "28", Fog: "29",
  Wind: "07", HeavyRain: "31", PoorEnvironmentConditions: "32", ReversibleLane: "33", SpeedLimit: "34", PublicEvent: "35" };
// the pin of an АПИ event: k is its old kind (apiKind)
function apiPin(e, k) {
  if (k === "weight") return "37";
  if (e.type === "EnvironmentalObstruction") return k === "rocks" ? "09" : "23";
  if (e.type === "NonWeatherRelatedRoadConditions") return k === "narrow" ? "18" : "26";
  return PIN_API[e.type] || (k === "roadworks" ? "19" : "36");
}
// n: the number of the pin; k, v: the old sign and the number on it; op: paler for an unconfirmed report
function pinIcon(n, k, v, op) {
  var num = n === "34" || n === "37" ? String(v) : "";
  return iconSpec("pin|" + n + "|" + num + "|" + (op || 1), { pin: n, k: k, v: v, num: num, op: op || 1 });
}
function pinSheet(cb) {
  if (PIN.state === 2) return cb();
  PIN.wait.push(cb);
  if (PIN.state === 1) return;
  PIN.state = 1;
  var im = new Image(), done = function (ok) { PIN.img = ok ? im : null; PIN.state = 2; PIN.wait.splice(0).forEach(function (f) { f(); }); };
  im.onload = function () { done(true); }; im.onerror = function () { done(false); };
  im.src = "pins.webp";
}
function addPin(id, s) {
  var K = PIN.k, W = PIN.w * K, H = PIN.h * K, c = document.createElement("canvas"); c.width = W; c.height = H;
  var x = c.getContext("2d", { willReadFrequently: true });
  var put = function () { try { gl.updateImage(id, x.getImageData(0, 0, W, H)); } catch (e) { /* the map was closed */ } };
  gl.addImage(id, x.getImageData(0, 0, W, H), { pixelRatio: K });      // an empty one first, the picture follows
  pinSheet(function () {
    x.globalAlpha = s.op;
    if (!PIN.img) {
      var old = new Image(), z = 32 * K;
      old.onload = function () { x.drawImage(old, (W - z) / 2, H - z, z, z); put(); };
      old.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(SG.svg(SG.keys.indexOf(s.k) < 0 && !/^(weight|limit|avg)$/.test(s.k) ? "danger" : s.k, s.v).replace('width="100%" height="100%"', 'width="' + z + '" height="' + z + '"'));
      return;
    }
    var i = PIN_AT.indexOf(s.pin);
    x.drawImage(PIN.img, i % PIN.cols * W, Math.floor(i / PIN.cols) * H, W, H, 0, 0, W, H);
    if (s.num) {
      // the middle of the white field, in the picture's own pixels
      var t = s.pin === "37" ? s.num + " т" : s.num, max = (s.pin === "37" ? 18 : 20) * K, f = (s.pin === "37" ? 7.8 : t.length > 2 ? 12 : 15) * K;
      x.fillStyle = "#111"; x.textAlign = "center"; x.textBaseline = "alphabetic"; x.font = "700 " + f + "px Arial, Helvetica, sans-serif";
      x.fillText(t, W / 2 + (s.pin === "37" ? 0.8 : 0.9) * K, (s.pin === "37" ? 34 : 29.4) * K, max);
    }
    put();
  });
}
// numbered circle for marks that sit close together (zoomed out); the colour of the worst mark inside
function clusterIcon(n, sev) {
  var label = n > 999 ? "999+" : String(n), size = n < 10 ? 34 : n < 100 ? 40 : 46, P = 6;
  return iconSpec("cl|" + label + "|" + sev, { w: size + 2 * P, h: size + 2 * P, draw: function (x) {
    var r = size / 2, c = P + r;
    x.shadowColor = "rgba(0,0,0,.5)"; x.shadowBlur = 8; x.shadowOffsetY = 2;
    x.beginPath(); x.arc(c, c, r - 1.5, 0, 2 * Math.PI); x.fillStyle = CL_COL[sev] || CL_COL[1]; x.fill();
    shadow(x, false); x.lineWidth = 3; x.strokeStyle = "#fff"; x.stroke();
    x.fillStyle = "#fff"; x.textAlign = "center"; x.textBaseline = "middle";
    x.font = "700 " + (n < 100 ? 15 : 13) + "px " + FONT; x.fillText(label, c, c + 1);
  } });
}
var UKPTP_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 26 24"><path d="M13 1 25 23H1Z" fill="#fff" stroke="#E03131" stroke-width="3" stroke-linejoin="round"/>' +
  '<text x="13" y="20" text-anchor="middle" font-size="13" font-weight="700" font-family="Arial,sans-serif" fill="#212529">!</text></svg>';
function ukptpIcon() { return iconSpec("ukptp", { w: 26, h: 24, sw: 26, sh: 24, svg: UKPTP_SVG }); }
// a label under a mark: the picture is as tall above the mark as below it, so the mark stays centred
function tagUnder(x, cx, top, txt, bg, fg) {
  x.font = "700 11px Arial, sans-serif"; var w = x.measureText(txt).width + 10;
  shadow(x, true); x.fillStyle = bg; roundRect(x, cx - w / 2, top, w, 17, 6); x.fill(); shadow(x, false);
  x.fillStyle = fg; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(txt, cx, top + 9);
}
function roundRect(x, l, t, w, h, r) { x.beginPath(); x.moveTo(l + r, t); x.arcTo(l + w, t, l + w, t + h, r); x.arcTo(l + w, t + h, l, t + h, r); x.arcTo(l, t + h, l, t, r); x.arcTo(l, t, l + w, t, r); x.closePath(); }

// ---- the marks: every kind keeps its own list; the map gets them as two sources (grouped / never grouped) ----
// item: { lat, lon, img, sev (1..3, the colour of a group), z (which mark lies on top), pin (never grouped), html (popup) }
var ITEMS = [];                                 // every mark on the map now, by number (the map knows only the number)
var LAYERS = {};                                // key -> Group (cameras: speed, red; avg; rep; api; ukptp; river; fire; air)
var LINES = {};                                 // key -> list of line items (АПИ events and detours, accident sections)
var ptsT = 0;
function setGroup(key, items, vis) {
  var g = new Group(key, vis);
  g._items = items.map(function (o) { o.key = key; return new Item(o); });
  LAYERS[key] = g;
  ptsSoon();
  return g;
}
function setLines(key, lines) { LINES[key] = lines; ptsSoon(); }
function showLayer(k) { ptsSoon(); if (k === "ok" || k === "wx") roadsVisible(); }
function ptsSoon() { clearTimeout(ptsT); ptsT = setTimeout(ptsDraw, 30); }
function isPin(m) { return m.img.indexOf("pin|") === 0; }
function visible(g) { return SHOW[g.vis] !== false; }
// 31.12 (Anima): АПИ's snow, ice and fog also belong to "Обстановка за времето": they stay while either layer is on (one mark, never two)
function byWeather(o) { return !!o.wx && SHOW.wx !== false; }
function ptsDraw() {
  trafficNote();
  if (!gl || !gl.getSource("pts")) return;
  ITEMS = [];
  var grouped = [], pins = [], lines = [], traffic = [], rtemp = [];
  Object.keys(LAYERS).forEach(function (k) {
    var g = LAYERS[k], on = visible(g);
    g._items.forEach(function (m) {
      if (!on && !byWeather(m)) return;
      var i = ITEMS.push(m) - 1;
      var f = { type: "Feature", geometry: { type: "Point", coordinates: [m.lon, m.lat] },
        properties: { i: i, img: m.img, sev: m.key === "traffic" || m.key === "tcount" ? m.sev : m.sev || 1, z: (m.pin ? 1000 : 0) + (m.z || 0) + (isPin(m) ? (45 - m.lat) / 10 : 0), a: isPin(m) ? "bottom" : "center" } };   // of two pins the southern one lies in front
      (m.key === "traffic" || m.key === "tcount" ? traffic : m.key === "rtemp" ? rtemp : m.pin ? pins : grouped).push(f);
    });
  });
  Object.keys(LINES).forEach(function (k) {
    var on = SHOW[k] !== false;
    LINES[k].forEach(function (l) {
      if (!on && !byWeather(l)) return;
      var i = ITEMS.push(l) - 1;
      lines.push({ type: "Feature", geometry: { type: "LineString", coordinates: l.c.map(function (p) { return [p[1], p[0]]; }) },
        properties: { i: i, kind: l.kind, color: l.color || "#F08C00" } });
    });
  });
  gl.getSource("pts").setData({ type: "FeatureCollection", features: grouped });
  gl.getSource("pins").setData({ type: "FeatureCollection", features: pins });
  if (gl.getSource("traffic")) gl.getSource("traffic").setData({ type: "FeatureCollection", features: traffic });
  if (gl.getSource("rtemp")) gl.getSource("rtemp").setData({ type: "FeatureCollection", features: rtemp });
  gl.getSource("lines").setData({ type: "FeatureCollection", features: lines });
}

// ---- the roads (roads.json: about 23 000 pieces): one source, two layers (normal and with a hazard on top) ----
var ROADS_FC = null, ROADS_AT = -1;
function drawRoads() {
  if (!gl || !gl.getSource("roads") || !roads) return;
  if (!ROADS_FC) ROADS_FC = roads.segments.map(function (s, i) {
    return { type: "Feature", properties: { i: i, k: s.k, lv: 0 }, geometry: { type: "LineString", coordinates: s.c.map(function (p) { return [p[1], p[0]]; }) } };
  });
  // the map gets the roads again only when the hazards changed (the road classes and "only hazards" are filters)
  if (ROADS_AT !== (haz && haz.updated)) {
    ROADS_AT = haz && haz.updated;
    roads.segments.forEach(function (s, i) { ROADS_FC[i].properties.lv = level(s.p); });
    gl.getSource("roads").setData({ type: "FeatureCollection", features: ROADS_FC });
  }
  roadsFilter();
}
function roadsFilter() {
  if (!gl || !gl.getLayer("roads-ok")) return;
  var cls = [0, 1, 2, 3].filter(function (k) { return showCls[k]; });
  gl.setFilter("roads-ok", ["all", ["==", ["get", "lv"], 0], ["in", ["get", "k"], ["literal", cls]]]);
  gl.setFilter("roads-hot", ["all", [">", ["get", "lv"], 0], ["in", ["get", "k"], ["literal", cls]]]);
  roadsVisible();
}
// 12.12 (Anima): "Обстановка за времето по пътищата" off hides the coloured roads and their popups (app and website)
function roadsVisible() {
  if (!gl || !gl.getLayer("roads-ok")) return;
  gl.setLayoutProperty("roads-ok", "visibility", SHOW.wx !== false && SHOW.ok ? "visible" : "none");
  gl.setLayoutProperty("roads-hot", "visibility", SHOW.wx !== false ? "visible" : "none");
}

// ---- the layers of our own data, over the base map ----
var OVERLAY_IDS = [];
function addOverlays() {
  var empty = { type: "FeatureCollection", features: [] };
  gl.addSource("roads", { type: "geojson", data: empty, tolerance: 0.4 });
  gl.addSource("lines", { type: "geojson", data: empty });
  gl.addSource("area", { type: "geojson", data: empty });
  // marks close together become one numbered circle up to Leaflet zoom 13 (29.12: 11 before; the pins are 42 wide, not 28,
  // and covered Sofia. The app drives at 14 or closer, so on the road every mark stands alone)
  gl.addSource("pts", { type: "geojson", data: empty, cluster: true, clusterRadius: 40, clusterMaxZoom: toGl(CL_MAXZ),
    clusterProperties: { sev: ["max", ["get", "sev"]] } });
  gl.addSource("pins", { type: "geojson", data: empty });
  gl.addSource("traffic", { type: "geojson", data: empty });
  gl.addSource("rtemp", { type: "geojson", data: empty });
  gl.addSource("me", { type: "geojson", data: empty });
  var W = ["match", ["get", "k"], 0, WIDTH[0], 1, WIDTH[1], 2, WIDTH[2], WIDTH[3]];
  var LVC = ["match", ["get", "lv"], 1, color(1), 2, color(2), color(3)];
  var round = { "line-cap": "round", "line-join": "round" };
  var add = function (l) { gl.addLayer(l); OVERLAY_IDS.push(l.id); };
  add({ id: "roads-ok", type: "line", source: "roads", layout: round,
    paint: { "line-color": color(0), "line-width": W, "line-opacity": ["case", ["==", ["get", "k"], 3], 0.75, 1] } });
  add({ id: "roads-hot", type: "line", source: "roads", layout: Object.assign({ "line-sort-key": ["get", "lv"] }, round),
    paint: { "line-color": LVC, "line-width": ["+", W, 1] } });
  // live traffic (БГ ТОЛ): the road around each place in the colour of the place, beside the road (the weather colours stay seen)
  add({ id: "ln-traffic-case", type: "line", source: "lines", filter: ["==", ["get", "kind"], "traffic"], layout: round,
    paint: { "line-color": "#fff", "line-width": ["interpolate", ["linear"], ["zoom"], 6, 3.5, 12, 8], "line-offset": ["interpolate", ["linear"], ["zoom"], 6, 2.5, 12, 6], "line-opacity": 0.9 } });
  add({ id: "ln-traffic", type: "line", source: "lines", filter: ["==", ["get", "kind"], "traffic"], layout: round,
    paint: { "line-color": ["get", "color"], "line-width": ["interpolate", ["linear"], ["zoom"], 6, 2, 12, 5], "line-offset": ["interpolate", ["linear"], ["zoom"], 6, 2.5, 12, 6] } });
  // accident sections (red dots along the road), АПИ detours (purple dashes), АПИ events (dashed; closed roads and accidents solid)
  // zoomed out a section is only a few pixels long: a round red spot (as before); closer, red dots along the road
  add({ id: "ln-ukptp-spot", type: "line", source: "lines", filter: ["==", ["get", "kind"], "ukptp"], maxzoom: toGl(12), layout: round,
    paint: { "line-color": "#E03131", "line-width": 9, "line-opacity": 0.85 } });
  add({ id: "ln-ukptp", type: "line", source: "lines", filter: ["==", ["get", "kind"], "ukptp"], minzoom: toGl(12), layout: round,
    paint: { "line-color": "#E03131", "line-width": 9, "line-opacity": 0.85, "line-dasharray": [0, 1.1] } });
  add({ id: "ln-detour", type: "line", source: "lines", filter: ["==", ["get", "kind"], "detour"], minzoom: toGl(10),
    paint: { "line-color": "#AE3EC9", "line-width": 4, "line-opacity": 0.9, "line-dasharray": [2.5, 1.5] } });
  add({ id: "ln-api", type: "line", source: "lines", filter: ["==", ["get", "kind"], "api"], minzoom: toGl(10),
    paint: { "line-color": ["get", "color"], "line-width": 5, "line-opacity": 0.9, "line-dasharray": [1.6, 1.2] } });
  add({ id: "ln-api-hot", type: "line", source: "lines", filter: ["==", ["get", "kind"], "apihot"], minzoom: toGl(10), layout: round,
    paint: { "line-color": ["get", "color"], "line-width": 7, "line-opacity": 0.9 } });
  // the outline of a tapped municipality / region and the 10 km circle (website)
  add({ id: "area-shape", type: "line", source: "area", filter: ["==", ["get", "kind"], "shape"], layout: round,
    paint: { "line-color": "#1E66F5", "line-width": 4, "line-opacity": 0.9 } });
  add({ id: "area-ring", type: "line", source: "area", filter: ["==", ["get", "kind"], "ring"],
    paint: { "line-color": css("--muted") || "#5A616E", "line-width": 1.5, "line-opacity": 0.8, "line-dasharray": [2.7, 4] } });
  var sym = { "icon-allow-overlap": true, "icon-ignore-placement": true, "symbol-z-order": "source" };
  add({ id: "pts-cl", type: "symbol", source: "pts", filter: ["has", "point_count"],
    layout: Object.assign({ "icon-image": ["concat", "cl|", ["case", [">", ["get", "point_count"], 999], "999+", ["to-string", ["get", "point_count"]]], "|", ["to-string", ["get", "sev"]]],
      "symbol-sort-key": ["*", 100, ["get", "sev"]] }, sym) });
  add({ id: "pts", type: "symbol", source: "pts", filter: ["!", ["has", "point_count"]],
    layout: Object.assign({ "icon-image": ["get", "img"], "icon-anchor": ["get", "a"], "symbol-sort-key": ["get", "z"] }, sym) });
  add({ id: "pins", type: "symbol", source: "pins", layout: Object.assign({ "icon-image": ["get", "img"], "icon-anchor": ["get", "a"], "symbol-sort-key": ["get", "z"] }, sym) });
  // live traffic (БГ ТОЛ), small dots over the other marks (the toll cameras of the average speed stand on the same spots):
  // busy / slowdown / congestion always, the normal and unknown places only closer in
  add({ id: "traffic-ok", type: "symbol", source: "traffic", filter: ["<", ["get", "sev"], 1], minzoom: toGl(9),
    layout: Object.assign({ "icon-image": ["get", "img"], "symbol-sort-key": ["get", "z"] }, sym) });
  add({ id: "traffic-hot", type: "symbol", source: "traffic", filter: [">=", ["get", "sev"], 1],
    layout: Object.assign({ "icon-image": ["get", "img"], "symbol-sort-key": ["get", "z"] }, sym) });
  // 25.12 measured road temperatures (БГ ТОЛ): a number under the place (the station stands on a toll camera, whose pin
  // stands above it). They hide each other when there is no room, the coldest stays; they never hide the other marks
  add({ id: "rtemp", type: "symbol", source: "rtemp",
    layout: { "icon-image": ["get", "img"], "icon-anchor": "top", "icon-offset": [0, 9], "icon-allow-overlap": false, "icon-ignore-placement": false,
      "icon-padding": 1, "symbol-sort-key": ["get", "z"] } });
  gl.on("styleimagemissing", function (e) {
    var id = e.id;
    if (!ICONS[id] && id.indexOf("cl|") === 0) { var p = id.split("|"); clusterIcon(p[1] === "999+" ? 1000 : +p[1], +p[2]); }
    addIcon(id);
  });
}
var HIT_MARKS = ["rtemp", "traffic-hot", "traffic-ok", "pins", "pts", "pts-cl"], HIT_LINES = ["ln-traffic", "ln-api-hot", "ln-api", "ln-detour", "ln-ukptp", "ln-ukptp-spot"], HIT_ROADS = ["roads-hot", "roads-ok"];
function hit(point, layers, pad) {
  var have = layers.filter(function (id) { return gl.getLayer(id) && gl.getLayoutProperty(id, "visibility") !== "none"; });
  if (!have.length) return [];
  var box = pad ? [[point.x - pad, point.y - pad], [point.x + pad, point.y + pad]] : point;
  return gl.queryRenderedFeatures(box, { layers: have });
}

// ---- popups: one at a time; it moves into the part of the map the app's buttons leave free ----
// a pin stands above its place: the popup opens over the top of the pin (or beside / under it)
var PIN_POP = { center: [0, 0], top: [0, 6], "top-left": [0, 6], "top-right": [0, 6], bottom: [0, -56], "bottom-left": [0, -56], "bottom-right": [0, -56], left: [23, -34], right: [-23, -34] };
var POP = null, popItem = null, popEdge = null;
function openPopup(lngLat, html, offset, item) {
  if (!POP) {
    POP = new maplibregl.Popup({ closeOnClick: false, maxWidth: "360px", focusAfterOpen: false });
    POP.on("close", function () {
      popItem = null;
      if (popEdge) { gl.setMaxBounds(popEdge); popEdge = null; }          // back inside the edge of the map
    });
  }
  popItem = item || null;
  POP.setOffset(offset || 0).setLngLat(lngLat).setHTML(html);
  // 13.12 (Anima: the popup was cut off at the top): the edge of the map must not stop the map from moving the popup into
  // view, and a popup taller than the free part of the map scrolls inside
  // (13.12, Anima: the map ran off to Moldova): the edge is widened only as far as the popup needs, not taken away
  if (!popEdge && gl.getMaxBounds()) popEdge = gl.getMaxBounds();
  var box = POP.getElement() || null;
  if (!POP.isOpen()) { POP.addTo(gl); box = POP.getElement(); }
  var c = box && box.querySelector(".maplibregl-popup-content");
  if (c) { c.style.maxHeight = Math.max(160, gl.getContainer().clientHeight - POP_TOP() - APP_INSET.bottom - 60) + "px"; c.style.overflowY = "auto"; }
  if (popEdge && box) {
    var at = gl.project(lngLat), w = box.offsetWidth / 2 + 30, h = box.offsetHeight + POP_TOP() + 40;
    var wide = new maplibregl.LngLatBounds(popEdge.getSouthWest(), popEdge.getNorthEast());
    // the popup can open above or below its place: room for both
    wide.extend(gl.unproject([at.x - w, at.y - h])); wide.extend(gl.unproject([at.x + w, at.y + h]));
    gl.setMaxBounds(wide);
  }
  requestAnimationFrame(popInView);
}
// 13.12: the top edge of a popup stays below the map's own buttons (layers, zoom), so its "×" is never under them
function POP_TOP() { return Math.max(APP_INSET.cover, APP_INSET.top) + 58; }
function closePopup() { if (POP && POP.isOpen()) POP.remove(); }
function popInView() {
  var el = POP && POP.getElement(); if (!el) return;
  var r = el.getBoundingClientRect(), m = gl.getContainer().getBoundingClientRect();
  var top = m.top + POP_TOP(), bottom = m.bottom - APP_INSET.bottom - 12, left = m.left + 12, right = m.right - 12, dx = 0, dy = 0;
  if (r.top < top) dy = r.top - top; else if (r.bottom > bottom) dy = Math.min(r.bottom - bottom, r.top - top);
  if (r.left < left) dx = r.left - left; else if (r.right > right) dx = r.right - right;
  if (dx || dy) gl.panBy([dx, dy], { duration: 250 });
}
// 13.12 (Anima: every window in the same dark style): the road's popup as a card, the hazards as coloured rows
function roadHtml(r, p, lv, d) {
  return '<div class="rp"><div class="tp-h"><small>Обстановка по пътя</small><b>' + esc(roadName(r)) + "</b>" +
    (p.near ? '<span class="rp-near">край ' + esc(p.near) + "</span>" : "") + "</div>" +
    (lv ? '<div class="rp-lv"><span class="tag l' + lv + '">' + LV[lv] + "</span></div>" +
      d.map(function (x) { return '<div class="ar-i l' + lv + '">' + esc(x) + "</div>"; }).join("")
      : '<div class="ar-i ar-ok"><b>✓ Няма опасност</b><br><span class="rp-near">по прогнозата до 3 часа</span></div>') + "</div>";
}
function popup(ref, cell, at) {
  var r = byRef[ref], p = pts[cell], lv = level(cell), d = describe(cell);
  openPopup(at ? [at.lng, at.lat] : [p.lon, p.lat],
    roadHtml(r, p, lv, d));
}
function itemHtml(m) { return typeof m.html === "function" ? m.html() : m.html; }

// ---- a tap on the map: a mark first, then a line, then a road; on the website an empty place shows the area ----
function onTap(e) {
  var listOpen = !!document.querySelector(".lyr-box:not([hidden])");
  if (listOpen) { closeLayers(); }
  var f = hit(e.point, HIT_MARKS, TOUCH ? 6 : 0)[0];
  if (f) {
    if (f.properties.cluster) {
      var src = gl.getSource("pts"), id = f.properties.cluster_id;
      Promise.resolve(src.getClusterLeaves(id, 1000, 0)).then(function (leaves) {
        var b = new maplibregl.LngLatBounds();
        leaves.forEach(function (x) { b.extend(x.geometry.coordinates); });
        gl.fitBounds(b, { padding: 50, maxZoom: toGl(CL_MAXZ + 2), duration: 400 });
      }).catch(function () { gl.easeTo({ center: f.geometry.coordinates, zoom: gl.getZoom() + 2 }); });
      return;
    }
    var m = ITEMS[f.properties.i];
    if (m) { if (m.tap) m.tap(); else openPopup([m.lon, m.lat], itemHtml(m), isPin(m) ? PIN_POP : 14, m); }
    return;
  }
  var l = hit(e.point, HIT_LINES, TAP_PX)[0];
  if (l && ITEMS[l.properties.i]) { var it = ITEMS[l.properties.i]; openPopup(e.lngLat, itemHtml(it), 0, it); return; }
  var rd = hit(e.point, HIT_ROADS, TAP_PX);
  if (rd.length) {
    var s = roads.segments[rd[0].properties.i];
    if (s) { popup(s.r, s.p, { lat: e.lngLat.lat, lng: e.lngLat.lng }); return; }
  }
  closePopup();
  if (!IS_APP && !listOpen) areaTap(e);
}
// the website on a computer: a hand over what can be tapped
function hoverCursor() {
  if (TOUCH) return;
  var all = HIT_MARKS.concat(HIT_LINES, HIT_ROADS), t = 0;
  gl.on("mousemove", function (e) {
    if (t) return;
    t = requestAnimationFrame(function () {
      t = 0;
      gl.getCanvas().style.cursor = hit(e.point, all, 4).length ? "pointer" : "";
    });
  });
}

// ---- "me" on the map: an arrow that turns where the person or the driver is heading ----
var meMark = null, follow = true, ME = { h: 0 }, meImg = null;
function makeMe(p) {
  var el = document.createElement("div");
  el.className = "me-arrow";
  el.innerHTML = '<img src="arrow.webp" alt="" draggable="false" width="30" style="width:30px">';
  meImg = el.querySelector("img");
  // turns with the map (on the turning map the heading is straight up); the picture itself turns smoothly to the heading
  var m = new maplibregl.Marker({ element: el, rotationAlignment: "map", pitchAlignment: "map", offset: [0, -2], subpixelPositioning: true }).setLngLat(p).addTo(gl);
  updateMe();
  return m;
}
function updateMe() { if (meImg) meImg.style.transform = "rotate(" + Math.round(ME.h) + "deg)"; }
function meAt() { return meMark ? meMark.getLngLat() : null; }

// ---- the layers list (top right) and "Центрирай" (bottom); the corners keep Leaflet's names for the app's styles ----
var corners = {};
function corner(v, h) {
  var k = v + h; if (corners[k]) return corners[k];
  var d = document.createElement("div"); d.className = "leaflet-" + v + " leaflet-" + h;
  gl.getContainer().appendChild(d); return (corners[k] = d);
}
function stopMap(el) { ["click", "dblclick", "mousedown", "touchstart", "wheel", "pointerdown"].forEach(function (t) { el.addEventListener(t, function (e) { e.stopPropagation(); }, { passive: true }); }); }
var LYR = { box: null, btn: null };
function closeLayers() {
  if (!LYR.box || LYR.box.hidden) return;
  LYR.box.hidden = true; LYR.btn.setAttribute("aria-expanded", "false");
  try { if (window.AvtobanApp) AvtobanApp.layersOpen(false); } catch (e) { /* older app */ }
}
function layerControl() {
  var NAMES = [["wx", "Обстановка за времето по пътищата"], ["ok", "Пътища без опасност (зелени)"], ["speed", "Камери за скорост"], ["red", "Камери на светофар"],
               ["avg", "Средна скорост (БГ ТОЛ)"], ["traffic", "Трафик по скорост (БГ ТОЛ)"], ["tcount", "Трафик по брой коли (БГ ТОЛ)"], ["rtemp", "Температура на пътя (БГ ТОЛ)"], ["rep", "Сигнали от шофьори"],
               ["api", "Катастрофи, ремонти, затворени пътища (АПИ)"], ["ukptp", "Участъци с много катастрофи (ДАБДП)"],
               ["river", "Нива на реките (НИМХ)"],
               ["fire", "Пожари (сателит NASA)"], ["air", "Качество на въздуха"]];
  var d = document.createElement("div"); d.className = "leaflet-control";
  d.innerHTML = '<button class="lyr-btn" type="button" title="Какво да се показва" aria-label="Какво да се показва на картата" aria-expanded="false"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/></svg></button>' +
    '<div class="lyr-box" hidden><b>Покажи на картата</b>' + NAMES.map(function (n) {
      return '<label><input type="checkbox" data-l="' + n[0] + '"' + (SHOW[n[0]] ? " checked" : "") + "> " + n[1] + "</label>";
    }).join("") + "</div>";
  stopMap(d);
  corner("top", "right").appendChild(d);
  var btn = LYR.btn = d.querySelector("button"), box = LYR.box = d.querySelector(".lyr-box");
  // the list scrolls inside the map when it is taller than the map (small screens, large text)
  function fit() {
    if (box.hidden) return;
    box.style.marginTop = window.AvtobanApp ? "0px" : Math.max(0, APP_INSET.cover + 8 - btn.getBoundingClientRect().bottom) + "px";
    var m = gl.getContainer().getBoundingClientRect(), b = box.getBoundingClientRect();
    var low = APP_INSET.bottom ? APP_INSET.bottom + (window.AvtobanApp ? 12 : 100) : 12;
    box.style.maxHeight = Math.max(120, m.bottom - b.top - low) + "px";
  }
  function tellApp() { try { if (window.AvtobanApp) AvtobanApp.layersOpen(!box.hidden); } catch (e) { /* older app */ } }
  btn.addEventListener("click", function () { box.hidden = !box.hidden; btn.setAttribute("aria-expanded", String(!box.hidden)); box.style.maxHeight = ""; tellApp(); fit(); });
  window.addEventListener("resize", fit);
  box.addEventListener("change", function (e) {
    var k = e.target.getAttribute("data-l"); if (!k) return;
    SHOW[k] = e.target.checked;
    // 28.12: two pictures of the same roads in different colours: only one of them at a time
    var other = e.target.checked && (k === "traffic" ? "tcount" : k === "tcount" ? "traffic" : null);
    if (other && SHOW[other]) { SHOW[other] = false; box.querySelector('input[data-l="' + other + '"]').checked = false; }
    try { localStorage.setItem("layers", JSON.stringify(SHOW)); } catch (err) { /* not kept, still works now */ }
    if (k === "air" && SHOW.air && !LAYERS.air) loadAir();
    else if ((k === "traffic" || k === "tcount") && SHOW[k] && !LAYERS.traffic) loadTraffic();
    else if (k === "rtemp" && SHOW.rtemp) loadRoadTemp();   // again: the numbers may be old by now
    else showLayer(k);
  });
}
var centerBtn = null;
function showCenter(v) { if (centerBtn) centerBtn.hidden = !v; }
function centerControl() {
  var b = document.createElement("button");
  b.type = "button"; b.hidden = true; b.className = "ctr-btn pic leaflet-control";
  b.innerHTML = '<img src="centrirai.webp" alt="Центрирай" draggable="false">'; b.setAttribute("aria-label", "Върни картата на колата");
  stopMap(b);
  b.addEventListener("click", function () {
    follow = true; showCenter(false);
    if (DRIVE.on && DRIVE.last) window.drive.apply(null, DRIVE.last);
    else if (meMark) gl.easeTo({ center: meAt(), zoom: toGl(Math.max(lz(), 10)), duration: 500 });
  });
  corner("bottom", "left").appendChild(b);
  centerBtn = b;
}

// ---- Drive view (like Google Maps): the app sends the car's position every second while drive mode runs ----
// Zoom follows the kind of road; the car sits in the lower part of the map; heading up. The map glides from one
// second to the next (one continuous move), so it never stops and jumps. Moving the map by hand stops following
// until "Центрирай" is pressed.
var DRIVE = { on: false, z: null, want: null, since: 0, b: 0, last: null };
function canRotate() { return IS_APP; }        // the turning map only in the app
function driveZoom(speed, limit) {
  // in the app the map is closer (the app's own setting since 1.72, map_text.js): town 17, motorway 14, open road 15
  if (IS_APP) { if ((limit && limit <= 60) || speed < 55) return 17; if ((limit && limit >= 120) || speed > 100) return 14; return 15; }
  if ((limit && limit <= 60) || speed < 55) return 15;      // town or village: about 1.5 km on the screen
  if ((limit && limit >= 120) || speed > 100) return 13;    // motorway: about 6 km
  return 14;                                                // open road: about 3 km
}
// the point `east`/`north` screen pixels away from (lat, lon) at (Leaflet) zoom z
function offsetPx(lat, lon, east, north, z) {
  var mpp = 40075016.686 * Math.cos(lat * Math.PI / 180) / (256 * Math.pow(2, z));
  return [lon + east * mpp / (111320 * Math.cos(lat * Math.PI / 180)), lat + north * mpp / 110540];
}
window.drive = function (lat, lon, speed, heading, limit) {
  if (lat == null) {                                        // drive mode switched off: back to the overview
    if (DRIVE.on) {
      DRIVE.on = false; DRIVE.z = null; follow = true; showCenter(false); DRIVE.b = 0; updateMe();
      gl.easeTo({ center: meAt() || gl.getCenter(), zoom: toGl(10), bearing: 0, duration: 600 });
    }
    return;
  }
  var p = [lon, lat];
  if (!meMark) meMark = makeMe(p); else meMark.setLngLat(p);
  var now = Date.now();
  DRIVE.last = [lat, lon, speed, heading, limit];
  if (heading != null && speed > 3) { ME.h = heading; updateMe(); }
  if (!DRIVE.on) { DRIVE.on = true; follow = true; showCenter(false); }
  if (!follow) return;                                      // the driver looks around: stay until "Центрирай"
  var want = driveZoom(speed, limit);
  if (DRIVE.z == null) DRIVE.z = want;
  if (want !== DRIVE.want) { DRIVE.want = want; DRIVE.since = now; }
  if (want !== DRIVE.z && now - DRIVE.since > 5000) DRIVE.z = want;        // changes only after 5 s, no jumping at every slowdown
  var z = DRIVE.z, c = p, sz = { x: gl.getContainer().clientWidth, y: gl.getContainer().clientHeight };
  if (speed > 8 && heading != null) {
    if (canRotate()) {
      // heading up: turn smoothly (half the way each second, the short way round), ignore GPS noise under 3 degrees
      var d = ((heading - DRIVE.b + 540) % 360) - 180;
      if (Math.abs(d) > 3) DRIVE.b = (DRIVE.b + d * 0.5 + 360) % 360;
    }
    // the centre ahead of the car, so the car sits low in the part of the map that is seen (the app's strip covers the top)
    var r = (canRotate() ? DRIVE.b : heading) * Math.PI / 180;
    if (canRotate()) {
      var ahead = Math.max(0, 0.25 * sz.y + 0.25 * APP_INSET.cover - 0.75 * APP_INSET.bottom);
      c = offsetPx(lat, lon, Math.sin(r) * ahead, Math.cos(r) * ahead, z);
    } else c = offsetPx(lat, lon, Math.sin(r) * sz.x * 0.25, Math.cos(r) * sz.y * 0.25, z);
  }
  gl.easeTo({ center: c, zoom: toGl(z), bearing: canRotate() ? DRIVE.b : 0, duration: 1000, easing: function (t) { return t; }, essential: true });
};

// ---- the app's search: one place, or several numbered places ----
var placeMark = null;
window.showPlace = function (lat, lon, name) {
  window.hidePlace();
  var el = document.createElement("div");
  el.style.cssText = "width:22px;height:22px;border-radius:50%;background:#F08C00;border:3px solid #fff;box-sizing:border-box;box-shadow:0 2px 6px rgba(0,0,0,.4)";
  var t = document.createElement("div"); t.className = "place-lbl"; t.textContent = name || ""; el.appendChild(t);
  placeMark = new maplibregl.Marker({ element: el }).setLngLat([lon, lat]).addTo(gl);
  follow = false; showCenter(true);
  gl.jumpTo({ center: [lon, lat], zoom: toGl(16) });
};
window.hidePlace = function () { if (placeMark) { placeMark.remove(); placeMark = null; } };
var placeMarks = [], placeSel = -1;
function placeEl(el, i, on) {
  var s = on ? 38 : 28;
  el.style.cssText = "width:" + s + "px;height:" + s + "px;border-radius:50%;background:" + (on ? "#F08C00" : "#1A2030") + ";color:#fff;border:3px solid " +
    (on ? "#fff" : "#F08C00") + ";display:flex;align-items:center;justify-content:center;font:700 " + (on ? 16 : 13) +
    "px sans-serif;box-sizing:border-box;box-shadow:0 2px 6px rgba(0,0,0,.4);cursor:pointer;z-index:" + (on ? 5 : 1);
  el.textContent = String(i + 1);
}
// 30.12 (Anima's pins): the places of Режим Камион / Автобус. The app (after 1.130) sends the kind as the 4th value; older apps
// send none and keep the circle with a number. The number stays, small, at the top right: it ties the place to its card below.
// The mark's element has no size and lies exactly on the place; the pin (or, until its picture is read, the circle) hangs on it.
var TIR_AT = "low slope curve bridge ban emerg park fuel rest border toll".split(" "), TIR = { url: "pins_tir.webp", state: 0 };
function tirSheet() {
  if (TIR.state) return;
  TIR.state = 1;
  var im = new Image();
  im.onload = function () { TIR.state = 2; placeMarks.forEach(function (m, i) { placeDraw(m.getElement(), i, i === placeSel); }); };
  im.onerror = function () { TIR.state = 0; };                 // the circles stay; the next list tries again
  im.src = TIR.url;
}
function placeDraw(el, i, on) {
  var at = TIR_AT.indexOf(el.dataset.kind || ""), tr = el.style.transform;    // the place on the map (MapLibre's own): kept
  if (at < 0) { placeEl(el, i, on); el.style.transform = tr; return; }
  el.style.cssText = "width:0;height:0;cursor:pointer;z-index:" + (on ? 5 : 1);
  el.style.transform = tr;
  el.textContent = "";
  var b = document.createElement("div"); el.appendChild(b);
  if (TIR.state !== 2) { placeEl(b, i, on); b.style.position = "absolute"; b.style.transform = "translate(-50%,-50%)"; return; }
  var k = on ? 1.3 : 1, w = PIN.w * k, h = PIN.h * k, n = document.createElement("div");
  b.style.cssText = "position:absolute;left:" + -w / 2 + "px;top:" + -h + "px;width:" + w + "px;height:" + h + "px;background:url(" + TIR.url + ") " +
    -(at % PIN.cols) * w + "px " + -Math.floor(at / PIN.cols) * h + "px/" + PIN.cols * w + "px auto no-repeat;filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))";
  n.style.cssText = "position:absolute;right:-3px;top:-3px;min-width:19px;height:19px;padding:0 3px;border-radius:10px;background:" + (on ? "#F08C00" : "#1A2030") +
    ";color:#fff;border:2px solid " + (on ? "#fff" : "#F08C00") + ";font:700 11px/15px sans-serif;text-align:center;box-sizing:border-box";
  n.textContent = String(i + 1);
  b.appendChild(n);
}
window.clearPlaces = function () { placeMarks.forEach(function (m) { m.remove(); }); placeMarks = []; placeSel = -1; };
window.showPlaces = function (list, me) {
  window.clearPlaces();
  if (!list || !list.length) return;
  var b = new maplibregl.LngLatBounds(), pins = false;
  list.forEach(function (p, i) {
    var el = document.createElement("div"); el.title = p[2] || "";
    if (TIR_AT.indexOf(p[3]) >= 0) { el.dataset.kind = p[3]; pins = true; tirSheet(); }
    placeDraw(el, i, false);
    el.addEventListener("click", function (e) { e.stopPropagation(); try { if (window.AvtobanApp) AvtobanApp.placeTap(i); } catch (x) { /* older app */ } window.selectPlace(i); });
    placeMarks.push(new maplibregl.Marker({ element: el }).setLngLat([p[1], p[0]]).addTo(gl));
    b.extend([p[1], p[0]]);
  });
  if (me) b.extend([me[1], me[0]]);
  follow = false; showCenter(true);
  gl.fitBounds(b, { padding: { top: (APP_INSET.cover || 0) + (pins ? 70 : 30), left: 30, right: 30, bottom: (APP_INSET.bottom || 0) + 30 }, maxZoom: toGl(16), duration: 0 });
};
window.selectPlace = function (i) {
  if (placeSel >= 0 && placeMarks[placeSel]) placeDraw(placeMarks[placeSel].getElement(), placeSel, false);
  placeSel = i;
  var m = placeMarks[i]; if (!m) return;
  placeDraw(m.getElement(), i, true);
  var p = gl.project(m.getLngLat()), w = gl.getContainer().clientWidth, h = gl.getContainer().clientHeight;
  if (p.x < w * 0.1 || p.x > w * 0.9 || p.y < h * 0.1 || p.y > h * 0.9) gl.easeTo({ center: m.getLngLat(), duration: 400 });
};
// the app tells the page how much of the map its own buttons cover (top and bottom, in CSS pixels)
window.insets = function (top, bottom, cover) {
  var r = document.documentElement.style;
  r.setProperty("--app-top", top + "px"); r.setProperty("--app-bottom", bottom + "px");
  APP_INSET = { top: top, bottom: bottom, cover: cover == null ? top : cover };
  if (DRIVE.on && follow && DRIVE.last) window.drive.apply(null, DRIVE.last);
};

// ---- the app's own position (not while driving: then the app moves the map) ----
function appMode() {
  document.documentElement.classList.add("app");
  setTimeout(function () { gl.resize(); }, 50);
  // moving, zooming or turning the map by hand means "I look around": stay until "Центрирай"
  var lookAround = function (e) { if (e && e.originalEvent) { follow = false; showCenter(true); } };
  gl.on("dragstart", lookAround); gl.on("zoomstart", lookAround); gl.on("rotatestart", lookAround);
  centerControl();
  if (navigator.geolocation) navigator.geolocation.watchPosition(function (pos) {
    if (DRIVE.on) return;
    var p = [pos.coords.longitude, pos.coords.latitude];
    if (pos.coords.heading != null && !isNaN(pos.coords.heading) && (pos.coords.speed || 0) > 0.8) { ME.h = pos.coords.heading; updateMe(); }
    if (!meMark) { meMark = makeMe(p); gl.jumpTo({ center: p, zoom: toGl(10) }); return; }
    meMark.setLngLat(p);
    if (!follow || gl.isMoving()) return;
    // the map follows only when the position really moved on the screen (GPS noise of a few metres does not move it)
    var a = gl.project(p), c = gl.project(gl.getCenter());
    if (Math.abs(a.x - c.x) > 8 || Math.abs(a.y - c.y) > 8) gl.easeTo({ center: p, duration: 800 });
  }, function () {}, { enableHighAccuracy: true, maximumAge: 5000 });
}

// ---- the base map: our own vector map of Bulgaria (Protomaps build of OpenStreetMap) from Cloudflare R2;
//      if it cannot be read, the OpenStreetMap tiles ----
var BASE_IDS = [];
function rasterStyle() {
  return { version: 8, sources: { osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19, attribution: OSM_ATTR } },
    layers: [{ id: "bg", type: "background", paint: { "background-color": darkScheme() ? "#0F1216" : "#F1F2F4" } },
      { id: "osm", type: "raster", source: "osm", paint: darkScheme() ? { "raster-brightness-max": 0.82, "raster-saturation": -0.3 } : {} }] };
}
function toRaster() {
  // our map file cannot be read: the same map as before from OpenStreetMap's own tiles, under our layers
  BASE_IDS.forEach(function (id) { if (gl.getLayer(id)) gl.removeLayer(id); });
  ["protomaps", "region"].forEach(function (s) { if (gl.getSource(s)) gl.removeSource(s); });
  var st = rasterStyle(), first = OVERLAY_IDS[0];
  gl.addSource("osm", st.sources.osm);
  st.layers.forEach(function (l) { gl.addLayer(l, first); });
}
function localityFilter() {
  var f = ["all", ["==", ["get", "kind"], "locality"], ["!", ["in", ["coalesce", ["get", "kind_detail"], ""], ["literal", NOT_SETTLEMENT]]]];
  if (SETTLEMENTS) f.push(["in", ["coalesce", ["get", "name:bg"], ["get", "name"]], ["literal", Array.from(SETTLEMENTS)]]);
  return f;
}

// ---- start ----
function start() {
  if (!window.maplibregl || !glSupported()) { location.replace("index.html" + location.search); return; }   // no WebGL: the old map
  var vector = !TESTMAP && !!window.pmtiles && !!window.basemaps;
  if (vector) { var pm = new pmtiles.Protocol(); maplibregl.addProtocol("pmtiles", pm.tile); document.documentElement.classList.add("vector"); }
  var style = vector ? glStyle() : rasterStyle();
  if (vector) BASE_IDS = style.layers.map(function (l) { return l.id; });
  var BG = [[21.9, 40.9], [29.0, 44.6]];
  gl = window.glMap = new maplibregl.Map({ container: "map", style: style, center: [25.3, 42.7], zoom: toGl(7),
    minZoom: toGl(TESTMAP ? 3 : 6), maxZoom: toGl(18), maxBounds: TESTMAP ? null : [[BG[0][0] - 1.5, BG[0][1] - 1], [BG[1][0] + 1.5, BG[1][1] + 1]],
    renderWorldCopies: false, attributionControl: false, fadeDuration: 0, pixelRatio: Math.min(window.devicePixelRatio || 1, 2),
    dragRotate: false, pitchWithRotate: false, touchPitch: false, maxPitch: 0, locale: { "AttributionControl.ToggleAttribution": "Източници" } });
  gl.touchZoomRotate.disableRotation();
  gl.keyboard.disableRotation();
  gl.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: vector ? 'OSM_ATTR · <a href="https://protomaps.com">Protomaps</a>'.replace("OSM_ATTR", OSM_ATTR) : null }), "bottom-right");
  if (!IS_APP) gl.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
  gl.on("load", function () {
    addOverlays();
    drawRoads(); ptsSoon();                                  // anything that came before the map was ready
    hoverCursor();
    gl.on("click", onTap);
    // the app looks for places around what the map shows (Leaflet's zoom numbers, as the app expects)
    gl.on("moveend", function () {
      try { if (window.AvtobanApp && AvtobanApp.center) { var c = gl.getCenter(); AvtobanApp.center(c.lat, c.lng, lz()); } } catch (e) { /* older app */ }
    });
    if (vector) {
      loadSettlements().then(function () { try { if (gl.getLayer("places_locality")) gl.setFilter("places_locality", localityFilter()); } catch (e) { /* the app set its own */ } });
      fetch(MAP_FILE, { headers: { Range: "bytes=0-15" } }).then(function (r) { if (!r.ok) throw new Error(r.status); }).catch(toRaster);
    }
    pageStart();
  });
}
function pageStart() {
  document.getElementById("list").addEventListener("click", function (e) {
    var b = e.target.closest("[data-g]"); if (!b) return;
    var g = shown[+b.getAttribute("data-g")];
    var bb = new maplibregl.LngLatBounds();
    g.cells.forEach(function (c) { bb.extend([pts[c].lon, pts[c].lat]); });
    var w = bb.getEast() - bb.getWest(), h = bb.getNorth() - bb.getSouth();      // half as wide again on each side
    bb = new maplibregl.LngLatBounds([bb.getWest() - w / 2, bb.getSouth() - h / 2], [bb.getEast() + w / 2, bb.getNorth() + h / 2]);
    gl.fitBounds(bb, { maxZoom: toGl(10), duration: 0, padding: 20 });
    popup(g.road.ref, g.cells[0]);
  });
  document.querySelectorAll("[data-cls]").forEach(function (b) {
    b.addEventListener("click", function () {
      var k = +b.getAttribute("data-cls");
      showCls[k] = !showCls[k];
      b.setAttribute("aria-pressed", String(!!showCls[k]));
      if (haz) render();
    });
  });
  document.getElementById("b-all").addEventListener("click", function () {
    userPos = null; if (userMark) { userMark.remove(); userMark = null; }
    document.getElementById("h-list").textContent = "Участъци с опасност · сега и до 3 часа";
    gl.jumpTo({ center: [25.3, 42.7], zoom: toGl(7) }); if (haz) render();
  });
  document.getElementById("b-near").addEventListener("click", function () {
    if (!navigator.geolocation) return;
    navigator.geolocation.getCurrentPosition(function (pos) {
      userPos = [pos.coords.latitude, pos.coords.longitude];
      if (userMark) userMark.remove();
      var el = document.createElement("div");
      el.style.cssText = "width:16px;height:16px;border-radius:50%;background:#1E66F5;border:3px solid #fff;box-sizing:content-box;box-shadow:0 1px 4px rgba(0,0,0,.4)";
      userMark = new maplibregl.Marker({ element: el }).setLngLat([userPos[1], userPos[0]]).addTo(gl);
      gl.jumpTo({ center: [userPos[1], userPos[0]], zoom: toGl(9) });
      document.getElementById("h-list").textContent = "Опасности по близост до вас";
      if (haz) render();
    }, function () {
      document.getElementById("upd").innerHTML = "<b>Няма достъп до местоположението.</b> Разрешете го в браузъра.";
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 120000 });
  });
  layerControl();
  if (IS_APP) { appMode(); oldAppStop(); }
  load();
  loadReports();
  setInterval(load, 10 * 60000);
  setInterval(loadReports, 2 * 60000);
  loadAvgSpeed();
  loadCameras();
  loadRivers(); loadFires(); loadUkptp(); if (SHOW.air) loadAir();
  setInterval(function () { loadRivers(); loadFires(); if (SHOW.air) loadAir(); }, 30 * 60000);
  loadApi();
  setInterval(loadApi, 10 * 60000);
  if (SHOW.traffic || SHOW.tcount) loadTraffic();
  if (SHOW.rtemp) loadRoadTemp();
  loadTrafficStats();
  var trafficAt = Date.now(), trafficNow = function () { trafficAt = Date.now(); if (SHOW.traffic || SHOW.tcount) loadTraffic(); if (SHOW.rtemp) loadRoadTemp(); loadTrafficStats(); };
  setInterval(trafficNow, 5 * 60000);   // the source is new every 15 minutes
  // a tab in the background (or the app behind another app) stops its timers: back in view, read the traffic again at once
  document.addEventListener("visibilitychange", function () { if (!document.hidden && Date.now() - trafficAt > 4 * 60000) trafficNow(); });
  setInterval(stamp, 60000);
  if (!IS_APP) areaHover();
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();

// ---- the marks of each kind (the same files, popups and pictures as index.html with the app's road signs) ----
var roads = null, haz = null, pts = {}, shown = [], userPos = null, userMark = null;
// average-speed sections of BG TOLL: a camera mark at each end, one popup per direction
function loadAvgSpeed() {
  fetch("avgspeed.json").then(function (r) { return r.json(); }).then(function (js) {
    var seen = {}, items = [];
    (js.sections || []).forEach(function (s) {
      [[s.a, s.from], [s.b, s.to]].forEach(function (end) {
        var key = end[0].join(",");
        if (seen[key]) return;
        seen[key] = true;
        var mine = js.sections.filter(function (x) { return x.a.join(",") === key; });
        items.push({ lat: end[0][0], lon: end[0][1], img: pinIcon("40", "avg"), sev: 1,
          html: "<b>Средна скорост · " + esc(s.road) + "</b><br>" +
            (mine.length ? mine.map(function (x) { return "→ " + esc(x.to) + ": " + x.len_km.toFixed(1) + " km" + (x.cert ? "" : " (предстои проверка)"); }).join("<br>") : esc(end[1])) +
            "<br><small>Източник: БГ ТОЛ</small>" });
      });
    });
    setGroup("avg", items);
  }).catch(function () { /* optional */ });
}
// ---- 11.12 (app 1.113) „Докладвай проблем“ on a stationary camera (speed, traffic light). Only inside an app that has
//      AvtobanApp.camFix (older apps and the website show no button). One report per phone and camera. The reports are only
//      written to the database for Anima to decide; nothing about them is shown to other users and nothing changes by itself. ----
var CAMFIX = { mine: null, open: {}, sending: {}, err: {} };
var CAMFIX_KINDS = [["gone", "Камерата я няма"], ["limit", "Друго ограничение"], ["dir", "Грешна посока"], ["place", "На друго място е"]];
function camKey(c) { return "k" + Math.round(c.lat * 1e5) + "_" + Math.round(c.lon * 1e5); }
function camFixApp() { try { return IS_APP && window.AvtobanApp && typeof AvtobanApp.camFix === "function"; } catch (e) { return false; } }
function camFixName(k) { for (var i = 0; i < CAMFIX_KINDS.length; i++) if (CAMFIX_KINDS[i][0] === k) return CAMFIX_KINDS[i][1]; return ""; }
function camFixMine() {
  if (CAMFIX.mine) return CAMFIX.mine;
  CAMFIX.mine = {};
  try { if (camFixApp() && typeof AvtobanApp.camFixMine === "function") CAMFIX.mine = JSON.parse(AvtobanApp.camFixMine() || "{}") || {}; } catch (e) { /* older app */ }
  return CAMFIX.mine;
}
function camFixRedraw() { if (popItem && popItem.camId && POP && POP.isOpen()) POP.setHTML(itemHtml(popItem)); }
// the part under a camera's own text: the button (app only); this phone's own report is the only thing it shows
function camFixBlock(id) {
  var h = "";
  if (!camFixApp()) return h;
  var mine = camFixMine()[id], q = "'" + id + "'";
  if (mine) return h + "<br><small>Вашият доклад е записан: „" + camFixName(mine) + "“.</small>";
  if (CAMFIX.sending[id]) return h + "<br>Изпращам…";
  if (CAMFIX.err[id]) h += '<br><b style="color:#FCA5A5">' + esc(CAMFIX.err[id]) + "</b>";
  var btn = "width:100%;margin-top:8px;padding:10px 6px;border-radius:10px;font:700 15px sans-serif;";
  if (!CAMFIX.open[id])
    return h + '<button onclick="event.stopPropagation();camFixOpen(' + q + ')" style="' + btn + 'border:2px solid #F1F4F9;background:transparent;color:#F1F4F9">Докладвай проблем</button>';
  h += '<div style="margin-top:6px">Какъв е проблемът?</div><div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:4px">';
  CAMFIX_KINDS.forEach(function (k) {
    h += '<button onclick="event.stopPropagation();camFixSend(' + q + ",'" + k[0] + "')\" style=\"padding:10px 4px;border:1px solid #3A4760;border-radius:10px;background:#2A3446;color:#fff;font:700 14px sans-serif\">" + k[1] + "</button>";
  });
  return h + "</div>";
}
lockFn("camFixOpen", function (id) { CAMFIX.open[id] = 1; CAMFIX.err[id] = 0; setTimeout(camFixRedraw, 0); });
lockFn("camFixSend", function (id, k) {
  if (CAMFIX.sending[id] || camFixMine()[id] || !camFixName(k)) return;
  CAMFIX.sending[id] = 1; CAMFIX.err[id] = 0; setTimeout(camFixRedraw, 0);
  try { AvtobanApp.camFix(id, k); } catch (x) { CAMFIX.sending[id] = 0; CAMFIX.err[id] = "Докладът не е изпратен."; camFixRedraw(); }
});
// the app's answer: ok, or the reason it was not written
lockFn("camFixed", function (id, ok, k, err) {
  CAMFIX.sending[id] = 0;
  if (ok) { camFixMine()[id] = k; CAMFIX.open[id] = 0; } else CAMFIX.err[id] = err || "Докладът не е записан.";
  camFixRedraw();
});

// stationary speed cameras (OpenStreetMap + Столична община + MapAtlas)
function loadCameras() {
  fetch("cameras.json").then(function (r) { return r.json(); }).then(function (js) {
    var sp = [], red = [];
    (js.cameras || []).forEach(function (c) {
      var isRed = c.t === "red";
      var cid = camKey(c), camHtml = "<b>" + (isRed ? "Камера на светофар" : "Камера за скорост") + "</b>" +
          (c.limit ? "<br>Ограничение " + c.limit + " km/h" : "") + (c.name ? "<br>" + esc(c.name) : "") +
          (c.src === "osm" || c.src === "sofia" || c.src === "mapatlas" ? "<br><small>Източник: " + (c.src === "sofia" ? "Столична община" : c.src === "mapatlas" ? '<a href="https://mapatlas.eu/camera-index" target="_blank" rel="noopener">MapAtlas / MapMetrics driver reports</a> (CC BY 4.0)' : "OpenStreetMap") + "</small>" : "");
      (isRed ? red : sp).push({ lat: c.lat, lon: c.lon, img: pinIcon(isRed ? "39" : "11", isRed ? "lights" : "fixedcam"), sev: 1, camId: cid,
        html: function () { return camHtml + camFixBlock(cid); } });   // 11.12: + „Докладвай проблем“ (app 1.113)
    });
    setGroup("speed", sp); setGroup("red", red);
  }).catch(function () { /* optional */ });
}
function loadReports() {
  // driver reports: a small file the server refreshes every 10 minutes (the app warns live by itself)
  return fetch("reports.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (js) {
    RAW.reports = js.reports || [];
    var items = [];
    (js.reports || []).forEach(function (f) {
      var t = f.t, up = f.up || 0, down = f.down || 0;
      var exp = new Date(f.exp);
      if (!REPORT_NAMES[t] || exp < new Date() || (down >= 2 && down > up)) return;
      var sure = up >= 1, hot = t === "accident" || t === "closed" || t === "closedst";      // unconfirmed ones are paler and not spoken by the app
      items.push({ lat: f.lat, lon: f.lon, img: pinIcon(PIN_KIND[t] || "36", t === "closedst" ? "closed" : t, null, sure ? 1 : 0.6), sev: hot ? 3 : 2, pin: hot,   // 11.12: a closed street/underpass has the sign of a closed road
        html: "<b>Сигнал от шофьор: " + esc(REPORT_NAMES[t]) + "</b>" + (sure ? "" : " <i>(непотвърден)</i>") +
          "<br>Потвърдили: " + up + " · Няма го: " + down + agoText(f.at) +
          "<br>Валиден до " + exp.toLocaleTimeString("bg-BG", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Sofia" }) + " ч." });
    });
    setGroup("rep", items);
  }).catch(function () { /* reports are optional */ });
}

// АПИ (National Access Point): the app downloads the files itself and hands them to this map.
// The app (1.79+) also sends its own Leaflet version of these two functions (map_signs.js): this page keeps its own,
// so they are made read-only (the app's copy is then quietly ignored).
function lockFn(name, fn) { try { Object.defineProperty(window, name, { value: fn, writable: false, configurable: false }); } catch (e) { window[name] = fn; } }
lockFn("apiKind", function (e) {
  var t = e.type, x = e.text || ""; if (e.t > 0) return "weight";
  if (t === "Accident") return "accident"; if (t === "RoadClosed") return "closed";
  if (t === "LaneClosed" || t === "RoadOrCarriagewayOrLaneManagement") return "narrow";
  if (t === "Fog") return "fog"; if (t === "Wind") return "wind"; if (t === "Snow") return "ice"; if (t === "HeavyRain") return "rain"; if (t === "ReversibleLane") return "reverse"; if (t === "SpeedLimit") return "limit";
  if (t === "VehicleObstruction") return "stranded"; if (t === "AbnormalTraffic") return "jam";
  if (t === "EnvironmentalObstruction") return /срутищ|свлачищ|камън/i.test(x) ? "rocks" : "danger";
  if (t === "WeatherRelatedRoadConditions") return "ice";
  if (t === "NonWeatherRelatedRoadConditions") return /габарит/i.test(x) ? "narrow" : "danger";
  if (/Works$/.test(t) || (e.set || "").indexOf("roadworks") === 0) return "roadworks"; return "danger";
});
// 31.12 does an АПИ event speak of snow, ice or fog on the road? By the type, else by the words: a road closed for snow comes as
// "RoadClosed" and older apps have fewer types. Not a rule for winter ("при сняг") and not road works ("обръщало за
// снегопочистваща техника"), not the town of Мъглиж and not "ограничена видимост" in a bend.
function roadWx(e) {
  if (e.type === "Snow" || e.type === "Fog") return true;
  if (/Works$/.test(e.type) || (e.set || "").indexOf("roadworks") === 0) return false;
  var x = ((e.name || "") + ". " + (e.text || "")).toLowerCase().replace(/(^|[^а-я])при (мъгла|сняг|снеговалеж|снегонавяване|лед|поледица|заледяване)[^.]*/g, " ");
  if (/сняг|снеговалеж|снегонавяв|снегопочистван|заснежен|поледиц|заледен|заледяв|(^|[^а-я])(лед|мъгла|мъглата|мъгли|мъгливо)([^а-я]|$)/.test(x)) return true;
  return e.type === "WeatherRelatedRoadConditions" && !/вода|наводн|мокр|дъжд/.test(x);
}
function drawApi(list) {
  var LC = { closed: "#E03131", accident: "#E03131", weight: "#E03131", fog: "#868E96", rain: "#1C7ED6", reverse: "#1E5AA8" };
  var items = [], lines = [];
  (list || []).forEach(function (e) {
    if (e.d && e.d.length) {
      var dp = "<b>Обход</b>" + (e.dfor ? "<br>за път " + esc(e.dfor) : "") + (e.dt ? "<br>" + esc(e.dt) : "") + (e.until ? "<br>До " + esc(e.until) + " ч." : "") +
        "<br><small>Източник: АПИ, Национална точка за достъп · " + esc(e.src) + "</small>";
      e.d.forEach(function (c) { if (c && c.length > 1) lines.push({ kind: "detour", c: c, html: dp, wx: roadWx(e) }); });
    }
  });
  (list || []).forEach(function (e) {
    var k = window.apiKind(e), hot = k === "closed" || k === "accident" || k === "weight", wx = roadWx(e);
    var pop = "<b>" + esc(e.name.charAt(0).toUpperCase() + e.name.slice(1)) + "</b>" + (e.text ? "<br>" + esc(e.text) : "") + (e.until ? "<br>До " + esc(e.until) + " ч." : "") +
      "<br><small>Източник: АПИ, Национална точка за достъп · " + esc(e.src) + "</small>";
    if (e.c && e.c.length > 1) lines.push({ kind: hot ? "apihot" : "api", c: e.c, color: LC[k] || "#F08C00", html: pop, wx: wx });
    items.push({ lat: e.lat, lon: e.lon, img: pinIcon(apiPin(e, k), k, k === "weight" ? String(e.t).replace(".", ",") : (e.v || "!")), sev: hot ? 3 : (k === "roadworks" ? 1 : 2), html: pop, wx: wx });
  });
  setGroup("api", items); setLines("api", lines);
}
// the app's own list (it downloads the files itself): from then on the page does not read api.json, the app's list is used
var API_FROM_APP = false;
lockFn("apiEvents2", function (list, at) { API_FROM_APP = true; drawApi(list); });
// apps before 1.79 send the older list: the same marks
lockFn("apiEvents", function (list, at) { window.apiEvents2(list, at); });
// 18.12 the website: the same events from api.json (build_api.py reads our server's copies of АПИ's files every 10 min,
// in the same way as the app). Only shown on the map: no voice, no navigation. Not in the app, which sends its own list.
function loadApi() {
  if (IS_APP || API_FROM_APP) return;
  fetch("api.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (js) {
    if (!API_FROM_APP) drawApi(js.events || []);
  }).catch(function () { /* optional: without the file the layer stays empty */ });
}

// road sections with a concentration of accidents (УКПТП, ДАБДП): the line on the road plus a warning triangle
function loadUkptp() {
  fetch("ukptp.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (js) {
    RAW.ukptp = js.sections || [];
    var items = [], lines = [];
    (js.sections || []).forEach(function (s) {
      var pop = "<b>Участък с концентрация на ПТП</b><br>Път " + esc(s.road) + ", км " + esc(s.from) + " – " + esc(s.to) +
        (s.len ? " (" + s.len + " м)" : "") + "<br>Област " + esc(s.obl) +
        "<br><small>Източник: ДАБДП, данни за " + esc(js.period) + ". Карайте особено внимателно.</small>";
      lines.push({ kind: "ukptp", c: s.c, html: pop });
      var mid = s.c[Math.floor(s.c.length / 2)];
      items.push({ lat: mid[0], lon: mid[1], img: ukptpIcon(), z: 300, sev: 2, html: pop });
    });
    setGroup("ukptp", items); setLines("ukptp", lines);
  }).catch(function () { /* optional */ });
}
// rivers (NIMH, once a day): every station, coloured by our thresholds
function loadRivers() {
  fetch("rivers.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (js) {
    var C = ["#1C7ED6", "#FAB005", "#F76707", "#E03131"], items = [];
    RAW.rivers = js.stations || [];
    (js.stations || []).forEach(function (s) {
      items.push({ lat: s.lat, lon: s.lon, img: dotIcon(C[s.level], "≈", s.level ? 24 : 16), z: s.level * 100, sev: s.level >= 3 ? 3 : s.level >= 2 ? 2 : 1, pin: s.level >= 3,
        html: "<b>р. " + esc(s.river) + " – " + esc(s.place) + "</b><br>Отток: " + s.q + " m³/s" +
          (s.qavg ? "<br>Средно за станцията: " + s.qavg + " m³/s" : "") + (s.qmax ? "<br>Най-високо измерено: " + s.qmax + " m³/s" : "") +
          (s.dh != null ? "<br>Промяна на нивото за денонощие: " + s.dh + " cm" : "") +
          "<br><small>Източник: НИМХ, " + esc(js.date) + ". Оценката „висока вода“ е наша, не официално предупреждение.</small>" });
    });
    setGroup("river", items);
  }).catch(function () { /* optional */ });
}
// fires seen by satellites in the last 24 hours
function loadFires() {
  fetch("fires.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (js) {
    var items = [];
    RAW.fires = js.fires || [];
    (js.fires || []).forEach(function (f) {
      items.push({ lat: f.lat, lon: f.lon, img: dotIcon(f.n >= 3 ? "#E03131" : "#F76707", "🔥", f.n >= 3 ? 24 : 18), sev: f.n >= 3 ? 2 : 1,
        html: "<b>Пожар, засечен от сателит</b><br>Засичания: " + f.n + "<br>Последно: " +
          new Date(f.t).toLocaleString("bg-BG", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) +
          "<br><small>Източник: NASA FIRMS. Може да е и горене на стърнища или отпадъци.</small>" });
    });
    setGroup("fire", items);
  }).catch(function () { /* optional */ });
}
// live traffic on the toll roads (БГ ТОЛ, 15-minute averages, traffic.json from build_traffic.py): one dot per place,
// coloured by the status of the feed; the popup lists both directions
var TRAFFIC = {
  // 21.12 (Anima): the states are now our own, by the cars' speed against the usual (build_traffic.py, OWN): busy = under 75%,
  // slowdown = under 50%, likely_congestion = under 30%; the number of vehicles alone no longer gives a state
  // 28.12 (Anima): green says only that the speed is the usual one for the hour, not that there are few cars
  normal: ["#22C55E", "Скорост: обичайна за часа", 12, 0], busy: ["#EAB308", "Забавяне", 16, 1],
  slowdown: ["#F97316", "Натоварен трафик", 18, 2], likely_congestion: ["#EF4444", "Силно натоварен", 20, 3],
  unknown: ["#94A3B8", "Няма надеждна оценка", 10, -1]
};
var TRAFFIC_LN = null;                           // bgtoll.bg road pieces (traffic_lines.json, the same all day)
// 28.12 (Anima): "Коли: повече от обичайното", only with really many vehicles: at least 1.3 times the usual for the hour AND
// 75 in 15 minutes in the direction (at night 12 cars instead of 4 were once "300%"). Only a line in the popup: no colour, no voice
var MANY_RATIO = 1.3, MANY_N = 75;
function manyCars(d) {
  return d.s !== "unknown" && !d.held && d.n >= MANY_N && d.eh > 0 && d.n * 4 >= MANY_RATIO * d.eh;
}
function trafficHtml(p) {
  // 13.12 (Anima): blocks with big numbers instead of one plain text; only the numbers traffic.json has, nothing made up
  var pct = function (v) { return Math.round(v * 100) + "%"; }, newest = null, kmh = function (v) { return String(Math.round(v)); };
  var badge = function (s) { return '<span class="tp-badge" style="--c:' + s[0] + '"><i></i>' + s[1] + "</span>"; };
  // 13.12 (Anima): a percentage also as a bar, as long as the percentage (up to 100%), in a colour by its value
  var bar = function (v, col) { return '<div class="tp-bar"><i style="width:' + Math.max(3, Math.min(100, Math.round(v * 100))) + "%;background:" + col + '"></i></div>'; };
  var GR = "#4ADE80", YE = "#FACC15", OR = "#FB923C", RE = "#F87171";
  var tile = function (label, val, unit, sub, b) {
    return '<div class="tp-tile"><small>' + label + "</small><b>" + val + (unit ? " <i>" + unit + "</i>" : "") + "</b>" + (b || "") + (sub ? "<span>" + sub + "</span>" : "") + "</div>";
  };
  var rows = p.dirs.map(function (d) {
    var s = TRAFFIC[d.s] || TRAFFIC.unknown, tiles = [], lt = d.am === "l" && d.la != null, big = d.hour ? d.hv : lt ? d.la : d.v, r = d.hour ? d.hr : d.r;
    if (d.s === "unknown" && !TRAFFIC_LATE) s = [s[0], trafficWhy(d)].concat(s.slice(2));
    if (d.at && (!newest || d.at > newest)) newest = d.at;
    if (d.e != null) tiles.push(tile("Очаквана", kmh(d.e), "km/h", "обичайна за часа"));
    // 21.12 (Anima: "300% with 47 cars an hour is not serious"): vehicles per hour against the usual for this hour, no percentage
    var ph = d.h != null ? d.h : d.n != null ? d.n * 4 : null;
    if (ph != null) tiles.push(tile("Поток", String(ph), "МПС/ч", d.eh != null ? "обичайно ~" + d.eh : ""));
    if (d.n != null || d.h != null) tiles.push(tile("МПС", d.n != null ? String(d.n) : String(d.h), d.n != null ? "за 15 мин." : "за 1 час",
      d.n != null && d.h != null ? d.h + " за 1 час" : ""));
    if (!d.hour && (d.c != null || d.t != null)) tiles.push(tile(d.c != null ? "Надеждност" : "Тенденция", d.c != null ? pct(d.c) : (d.t > 0 ? "+" : "") + (d.t * 100).toFixed(1).replace(".", ",") + "%", "",
      d.c != null && d.t != null ? "тенденция за 15 мин. " + (d.t > 0 ? "+" : "") + (d.t * 100).toFixed(1).replace(".", ",") + "%" : d.c != null ? "на оценката" : "скорост за 15 мин.",
      d.c != null ? bar(d.c, d.c >= 0.8 ? GR : d.c >= 0.5 ? YE : OR) : ""));
    // 12.12 by kind (БГ ТОЛ, the last hour; speeds of the last 15 minutes)
    var kinds = "";
    if (d.k) {
      // 14.12: with "Няма надеждна оценка" bgtoll.bg gives no speed, so no speeds by kind either (only the vehicles)
      var sure = d.s !== "unknown" && !d.held && !d.hour;
      var one = function (x, w) {
        return x && x[0] ? '<div class="tp-k"><small>' + w + "</small><b>" + (sure && x[1] != null ? x[1] + " <i>km/h</i>" : "–") + "</b><span>" + x[0] + " за 1 час</span></div>" : "";
      };
      kinds = [one(d.k.l, "Леки"), one(d.k.t, "ТИР"), one(d.k.b, "Автобуси")].join("");
      if (kinds) kinds = '<div class="tp-kinds">' + kinds + "</div>" + (sure || d.hour ? "" : '<div class="tp-note">Без скорост по видове: БГ ТОЛ няма надеждна оценка за тази посока.</div>');
    }
    // 14.12 (Anima): the heading is the local way, "Към <next camera>", from bgtoll.bg's own road pieces; the road's two ends
    // (e.g. "Калотина → Капитан Андреево" for I-8, also on the Sofia ring road) only in small text below, as the road
    var nx = d.id != null ? TRAFFIC_NEXT[d.id] : null, pv = d.id != null ? TRAFFIC_PREV[d.id] : null;
    var head = nx ? "Към " + nx.map(esc).join(" или ") : pv ? "От " + pv.map(esc).join(" или ") : d.ln ? esc(d.ln) : "Посока " + esc(d.d);
    var chain = (nx || pv) ? "Камери: " + (pv ? pv.map(esc).join(" / ") + " → " : "") + "<b>" + esc(p.name) + "</b>" + (nx ? " → " + nx.map(esc).join(" / ") : "") : "";
    // the colour of this direction: from which place to which place it runs (Anima 14.12, every colour)
    var sr = d.id != null ? trafficStretch(TRAFFIC_G, d.id) : null;
    if (sr && sr.from && sr.to) {
      chain = '<b style="color:' + s[0] + '">' + (d.s === "normal" ? "Участък" : d.s === "unknown" ? "Без оценка" : esc(s[1])) + "</b> " +
        (sr.from === sr.to ? "около " + esc(sr.from) : "от " + esc(sr.from) + " до " + esc(sr.to)) + (sr.km >= 0.5 ? " · ~" + Math.round(sr.km) + " км" : "");
    }
    var road = !(nx || pv) ? "" : p.rd ? "Път " + esc(p.rd) + (d.ln ? " (целият: " + esc(d.ln) + ")" : "") : d.ln ? "Целият път: " + esc(d.ln) : "";
    return '<div class="tp-dir" style="--c:' + s[0] + '"><div class="tp-dh"><b>' + head + "</b>" + badge(s) + "</div>" +
      (chain ? '<div class="tp-note">' + chain + "</div>" : "") +
      (road ? '<div class="tp-note tp-road">' + road + "</div>" : "") +
      // 21.12: the big number is the speed the state is judged by (the cars' one where bgtoll.bg gives it), all vehicles below
      (big != null ? '<div class="tp-big">' + big.toFixed(1).replace(".", ",") + " <i>km/h</i>" + (r != null ? bar(r, s[0]) + "<span>" + pct(r) + " от очакваната" +
        (d.hour ? (d.am === "l" ? " · леки коли" : " · всички МПС") + " за последния час" : lt ? " · леки коли" + (d.v != null ? " (всички МПС: " + d.v.toFixed(1).replace(".", ",") + " km/h)" : "") : "") + "</span>" : "") + "</div>"
        : '<div class="tp-big tp-none">Няма измерена скорост</div>') +
      (manyCars(d) ? '<div class="tp-many"><b>Коли: повече от обичайното</b><span>' + d.n + " за 15 мин., обичайно ~" + Math.round(d.eh / 4) + "</span></div>" : "") +
      (d.hour ? '<div class="tp-note">Малко коли за последните 15 мин. Скоростта и цветът са средно за последния час (' + d.hn + (d.am === "l" ? " леки коли" : " МПС") + ").</div>" : "") +
      (d.held ? '<div class="tp-note">Данните на БГ ТОЛ закъсняват: цветът е по последната оценка, от ' + trafficHm(d.held) + "</div>" : "") +
      (d.few ? '<div class="tp-note">По-бавно от обичайното, но с малко коли или ниска надеждност: без предупреждение.</div>' : "") +
      (tiles.length ? '<div class="tp-grid">' + tiles.join("") + "</div>" : "") + kinds + "</div>";
  }).join("");
  var age = newest ? Math.max(0, Math.round((Date.now() / 1000 - newest) / 60)) : null;
  var when = newest ? new Date(newest * 1000).toLocaleString("bg-BG", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Sofia" }) : "";
  return '<div class="tp"><div class="tp-h"><small>Трафик по скорост</small><b>' + esc(p.name) + "</b></div>" + rows +
    '<div class="tp-f">' + (age != null ? (age > 60 ? '<b style="color:var(--lv3)">Данните са стари. </b>' : "") + "Данни: " + when + " ч. (преди " + age + " мин.) · " : "") +
    "БГ ТОЛ, средно за 15 мин. „Очаквана“ е обичайната скорост в този час, не ограничението. " +
    "Оценката е по скоростта спрямо очакваната: от 75% нагоре обичайна, под 75% забавяне, под 50% натоварен, под 30% силно натоварен.</div></div>";
}
// 12.12 (Anima: the road without gaps, as on bgtoll.bg): traffic_lines.json holds bgtoll.bg's own road pieces, each from one
// toll camera to the next in one direction (f -> t, the cameras' direction numbers). Each half takes the state of its nearer
// camera (traffic.json "st": {camera: [state, place]}), so nothing between two cameras is made up and nothing is left out.
// 14.12: {camera: [names of the next cameras ahead in its direction]} from bgtoll.bg's road pieces (from camera f to
// camera t, in the direction of travel); a fork gives two names; our own pieces (no bgtoll.bg file) give none
var TRAFFIC_NEXT = {}, TRAFFIC_PREV = {}, TRAFFIC_G = null;
// 14.12 (Anima: "Калотина → Капитан Андреево" on the Sofia ring road is the whole road, to the borders; she wants the way
// to where the line is red or orange): bgtoll.bg's road pieces as a graph, camera to camera in the direction of travel.
// fw/bw: {camera: [pieces from / to it]}; back = true in trafficNext gives the cameras behind instead of ahead
function trafficGraph(ln, js) {
  var g = { fw: {}, bw: {}, st: (js && js.st) || {}, name: {} };
  ((js && js.points) || []).forEach(function (p) { g.name[p.id] = p.name; });
  if (!ln || ln.src !== "bgtoll") return g;
  (ln.segs || []).forEach(function (sg) {
    var c = sg.c || [], L = 0;
    for (var i = 1; i < c.length; i++) L += km(c[i - 1][0], c[i - 1][1], c[i][0], c[i][1]);
    var x = { f: String(sg.f), t: String(sg.t), L: L };
    (g.fw[x.f] = g.fw[x.f] || []).push(x);
    (g.bw[x.t] = g.bw[x.t] || []).push(x);
  });
  return g;
}
function trafficNext(g, back) {
  var out = {};
  Object.keys(back ? g.bw : g.fw).forEach(function (me) {
    (back ? g.bw : g.fw)[me].forEach(function (x) {
      var a = g.st[me], b = g.st[back ? x.f : x.t], n = b && g.name[b[1]];
      if (!n || (a && a[1] === b[1])) return;
      var k = me.replace(/^b:/, "");
      out[k] = out[k] || [];
      if (out[k].indexOf(n) < 0) out[k].push(n);
    });
  });
  return out;
}
// 14.12 (Anima: "взима се началната и крайната точка на цвета"): the stretch of one colour around camera id, for every
// colour: from it, back and ahead, while the cameras have the same state; returns {from, to: place names, km} or null.
// Each camera colours the half of the pieces next to it (trafficHalves), so the colour ends half way to the first camera
// with another state (or where bgtoll.bg's pieces end).
function trafficStretch(g, id) {
  var me = g && g.st[String(id)];
  if (!me || !(g.fw[String(id)] || g.bw[String(id)])) return null;   // not on bgtoll.bg's pieces: nothing to say
  var kmv = 0, ends = [], same = function (scp) { return g.st[scp] && g.st[scp][0] === me[0]; };
  [false, true].forEach(function (back) {
    var cur = String(id), seen = {}, last = cur;
    seen[cur] = 1;
    for (var step = 0; step < 60; step++) {
      var nx = ((back ? g.bw : g.fw)[cur] || []).filter(function (x) { return !seen[back ? x.f : x.t]; });
      if (!nx.length) break;
      var on = nx.filter(function (x) { return same(back ? x.f : x.t); });
      if (!on.length) { kmv += nx[0].L / 2; break; }   // half way to the camera of another colour
      var x = on[0], o = back ? x.f : x.t;
      kmv += x.L; seen[o] = 1; cur = last = o;
    }
    ends.push(g.name[g.st[last][1]] || null);
  });
  return { from: ends[1], to: ends[0], km: kmv };
}
// 25.12 (Anima): bgtoll.bg is late from time to time and then gives no state for any place. Up to an hour the map keeps the
// last colours (traffic.json "late", written by build_traffic.py) and says from when they are; after that no road is coloured
// and the note says since when there is no new data. Only the map: the app's voice reads "s" itself, which stays "unknown".
var TRAFFIC_HOLD_MIN = 60, TRAFFIC_LATE = null;   // {kind: "held" | "none", at: seconds}
function trafficLate(js, now) {
  var newest = 0, old = js.late && js.late.at;
  (js.points || []).forEach(function (p) { (p.dirs || []).forEach(function (d) { if (d.at > newest && d.at <= now + 300) newest = d.at; }); });
  if (!js.late) {
    if (!newest || now - newest <= TRAFFIC_HOLD_MIN * 60) return null;
    (js.points || []).forEach(function (p) { p.s = "unknown"; p.dirs.forEach(function (d) { d.s = "unknown"; }); });
    return { kind: "none", ours: true, at: newest };   // bgtoll.bg was in time when our file was made: our file is old
  }
  if (!old || now - old > TRAFFIC_HOLD_MIN * 60) return { kind: "none", at: newest || old || null };
  var names = ["normal", "busy", "slowdown", "likely_congestion"], s = js.late.s || {};
  Object.keys(s).forEach(function (scp) { if (js.st && js.st[scp]) js.st[scp][0] = names[s[scp]] || "unknown"; });
  (js.points || []).forEach(function (p) {
    var top = -1;
    p.dirs.forEach(function (d) {
      var v = s[d.id]; if (v == null || !names[v]) return;
      d.s = names[v]; d.held = old; top = Math.max(top, v);
    });
    if (top >= 0) { p.s = names[top]; if (js.st && js.st["b:" + p.id]) js.st["b:" + p.id][0] = p.s; }
  });
  return { kind: "held", at: old };
}
// 28.12 (Anima): where bgtoll.bg gives no state (few cars, mostly at night) the map takes the speed of the last hour
// (hs, hv, hr, hn from build_traffic.py). Only the map: the app's voice reads "s" itself, which stays "unknown".
function trafficHour(js) {
  var names = ["unknown", "normal", "busy", "slowdown", "likely_congestion"];
  (js.points || []).forEach(function (p) {
    var any = false;
    (p.dirs || []).forEach(function (d) {
      if (d.s !== "unknown" || names.indexOf(d.hs) < 1) return;
      d.s = d.hs; d.hour = any = true;
      if (js.st && js.st[d.id]) js.st[d.id][0] = d.s;
    });
    if (!any) return;
    p.s = names[Math.max.apply(null, p.dirs.map(function (d) { return Math.max(0, names.indexOf(d.s)); }))];
    if (js.st && js.st["b:" + p.id]) js.st["b:" + p.id][0] = p.s;
  });
}
// why a direction has no colour: no new data from its camera, or too few cars
function trafficWhy(d) {
  return d.at == null || d.a == null || d.a > 30 ? "Няма нови данни" : d.n != null && d.n < 10 ? "Малко коли, няма оценка" : TRAFFIC.unknown[1];
}
function trafficHm(at) {
  var o = { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Sofia" }, d = new Date(at * 1000);
  if (Date.now() / 1000 - at > 12 * 3600) { o.day = "2-digit"; o.month = "2-digit"; }
  return d.toLocaleString("bg-BG", o).replace(/\s*ч\.?$/, "") + " ч.";
}
function trafficNote() {
  var box = document.getElementById("tlate"), t = SHOW.traffic ? TRAFFIC_LATE : SHOW.tcount ? COUNT_LATE : null;
  if (!box) {
    if (!t) return;
    box = document.createElement("div"); box.id = "tlate"; box.setAttribute("role", "status");
    stopMap(box);
    document.getElementById("map").appendChild(box);
  }
  box.hidden = !t;
  if (!t) return;
  var txt = t.kind === "held" ? "Трафик: данните на БГ ТОЛ закъсняват. Цветовете са от " + trafficHm(t.at)
    : t.ours ? "Трафик: няма нови данни от " + trafficHm(t.at)
    : t.at ? "Трафик: БГ ТОЛ не подава данни от " + trafficHm(t.at) : "Трафик: БГ ТОЛ не подава данни в момента";
  if (box.textContent !== txt) box.textContent = txt;
}
// ---- 28.12 (Anima): the traffic by NUMBER of vehicles, worked out and coloured as bgtoll.bg's own view „Трафик“ (the numbers
// come ready from build_traffic.py by_count). The colours are bgtoll.bg's: turquoise (few) - green - yellow - red, against the
// 95th percentile of all places at this moment, so there is always something red, also at night. No voice by it. ----
var COUNT_LATE = null, COUNT_NOTE_MIN = 35;
function countT(n, max) { var t = Math.max(0, Math.min(1, n / (max || 1))); return t * t * (3 - 2 * t); }
function countColor(t) {                         // hsl(170..15, 95%, 52..40%) as #rrggbb (the icons need it so)
  var h = 170 - 155 * t, l = (52 - 12 * t) / 100, a = 0.95 * Math.min(l, 1 - l);
  return "#" + [0, 8, 4].map(function (n) { var k = (n + h / 30) % 12; return ("0" + Math.round(255 * (l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)))).toString(16)).slice(-2); }).join("");
}
function countLate(js, now) {
  var at = js.vol && js.vol.at;
  if (!js.vol || !at) return { kind: "none", at: null };
  return now - at > TRAFFIC_HOLD_MIN * 60 ? { kind: "none", at: at } : now - at > COUNT_NOTE_MIN * 60 ? { kind: "held", at: at } : null;
}
function countHtml(p, vol) {
  var n = vol.n[p.id], c = countColor(countT(n, vol.max)), age = vol.at ? Math.max(0, Math.round((Date.now() / 1000 - vol.at) / 60)) : null;
  var rows = p.dirs.map(function (d) {
    var nx = TRAFFIC_NEXT[d.id], pv = TRAFFIC_PREV[d.id], k = d.k || {};
    var head = nx ? "Към " + nx.map(esc).join(" или ") : pv ? "От " + pv.map(esc).join(" или ") : d.ln ? esc(d.ln) : "Посока " + esc(d.d);
    var one = function (x, w) { return x ? '<div class="tp-k"><small>' + w + "</small><b>" + x[0] + "</b><span>за 1 час</span></div>" : ""; };
    var kinds = [one(k.l, "Леки"), one(k.t, "ТИР"), one(k.b, "Автобуси")].join("");
    return '<div class="tp-dir" style="--c:' + c + '"><div class="tp-dh"><b>' + head + '</b></div><div class="tp-big">' + (d.h != null ? d.h : "–") + " <i>МПС за 1 час</i>" +
      (d.n != null ? "<span>" + d.n + " за последните 15 мин.</span>" : "") + "</div>" + (kinds ? '<div class="tp-kinds">' + kinds + "</div>" : "") + "</div>";
  }).join("");
  return '<div class="tp"><div class="tp-h"><small>Трафик по брой коли</small><b>' + esc(p.name) + '</b></div><div class="tp-dir" style="--c:' + c + '"><div class="tp-dh"><b>Общо в двете посоки</b></div>' +
    '<div class="tp-big">' + n + " <i>МПС за 1 час</i></div></div>" + rows +
    '<div class="tp-f">' + (vol.at ? "Данни: " + trafficHm(vol.at) + " (преди " + age + " мин.) · " : "") +
    "БГ ТОЛ. Цветът е по броя коли, както на картата „Трафик“ на БГ ТОЛ: от тюркоазено (малко) до червено (най-натоварените места в страната в момента). Не показва колко бързо се движат.</div></div>";
}
function drawCount(ln, js) {
  COUNT_LATE = countLate(js, Date.now() / 1000);
  var vol = js.vol, items = [], lines = [], byId = {};
  if (vol && COUNT_LATE && COUNT_LATE.kind === "none") vol = null;
  if (vol) {
    js.points.forEach(function (p) {
      var n = vol.n[p.id]; if (n == null) return;
      var t = countT(n, vol.max), size = Math.round(Math.max(18, Math.min(48, 18 + Math.log(n + 1) / Math.LN10 * 10)));
      byId[p.id] = p;
      items.push({ lat: p.lat, lon: p.lon, img: dotIcon(countColor(t), n < 1000 ? n : String(Math.round(n / 100) / 10).replace(".", ",") + "k", size, Math.max(10, Math.round(size * 0.34)), t > 0.75 ? "#fff" : "#0B1220"), z: Math.round(t * 100),
        sev: 0, html: function () { return countHtml(p, vol); } });   // sev 0: the numbers only closer in, zoomed out they hide the coloured roads
    });
    trafficHalves(ln, js).filter(function (h) { return vol.seg[h.id] != null; }).sort(function (x, y) { return vol.seg[x.id] - vol.seg[y.id]; }).forEach(function (h) {
      var p = byId[h.pid];
      lines.push({ kind: "traffic", color: countColor(countT(vol.seg[h.id], vol.max)), c: h.c, lat: h.c[0][0], lon: h.c[0][1],
        html: p ? function () { return countHtml(p, vol); } : "<b>Трафик по брой коли</b><br>" + vol.seg[h.id] + " МПС за 1 час (оценка по съседните места)" });
    });
  }
  setGroup("tcount", items);
  setLines("tcount", lines);
}
function trafficHalves(ln, js) {
  var st = (js && js.st) || {}, out = [];
  ((ln && ln.segs) || []).forEach(function (sg) {
    var c = sg.c || []; if (c.length < 2) return;
    var d = [0];
    for (var i = 1; i < c.length; i++) d.push(d[i - 1] + km(c[i - 1][0], c[i - 1][1], c[i][0], c[i][1]));
    var half = d[d.length - 1] / 2, j = 1;
    while (j < c.length - 1 && d[j] < half) j++;
    var t = d[j] > d[j - 1] ? (half - d[j - 1]) / (d[j] - d[j - 1]) : 0;
    var mid = [c[j - 1][0] + (c[j][0] - c[j - 1][0]) * t, c[j - 1][1] + (c[j][1] - c[j - 1][1]) * t];
    var a = st[sg.f], b = st[sg.t];
    out.push({ id: sg.id, c: c.slice(0, j).concat([mid]), s: a ? a[0] : "unknown", pid: a ? a[1] : b ? b[1] : null });
    out.push({ id: sg.id, c: [mid].concat(c.slice(j)), s: b ? b[0] : "unknown", pid: b ? b[1] : a ? a[1] : null });
  });
  return out;
}
function loadTraffic() {
  var ln = TRAFFIC_LN ? Promise.resolve(TRAFFIC_LN) : fetch("traffic_lines.json", { cache: "no-cache" }).then(function (r) { return r.ok ? r.json() : {}; })
    // 18.12: pieces with "ap" are only for the app's voice (the roads by which one comes to a camera), not drawn
    .then(function (j) { if (j && j.segs) j.segs = j.segs.filter(function (s) { return !s.ap; }); TRAFFIC_LN = j; return j; }).catch(function () { return {}; });
  Promise.all([fetch("traffic.json", { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }), ln]).then(function (a) {
    var js = a[0];
    TRAFFIC_LATE = trafficLate(js, Date.now() / 1000);
    if (!TRAFFIC_LATE) trafficHour(js);
    TRAFFIC_G = trafficGraph(a[1], js);
    TRAFFIC_NEXT = trafficNext(TRAFFIC_G);
    TRAFFIC_PREV = trafficNext(TRAFFIC_G, true);
    var items = [], lines = [], byId = {};
    (js.points || []).forEach(function (p) {
      var st = TRAFFIC[p.s] || TRAFFIC.unknown, html = function () { return trafficHtml(p); };
      byId[p.id] = p;
      items.push({ lat: p.lat, lon: p.lon, img: dotIcon(st[0], "", st[2]), z: st[3] * 10, sev: Math.max(0, st[3]), html: html });
    });
    // the whole road in the colours of its cameras (like "Пътища" on bgtoll.bg); a tap opens the nearer camera's popup;
    // the worse states are drawn last (on top)
    (TRAFFIC_LATE && TRAFFIC_LATE.kind === "none" ? [] : trafficHalves(a[1], js)).sort(function (x, y) { return (TRAFFIC[x.s] || TRAFFIC.unknown)[3] - (TRAFFIC[y.s] || TRAFFIC.unknown)[3]; }).forEach(function (h) {
      var p = byId[h.pid], st = TRAFFIC[h.s] || TRAFFIC.unknown;
      lines.push({ kind: "traffic", color: st[0], c: h.c, lat: p ? p.lat : h.c[0][0], lon: p ? p.lon : h.c[0][1],
        html: p ? function () { return trafficHtml(p); } : "<b>Трафик</b><br>Няма данни от БГ ТОЛ за тази отсечка." });
    });
    setGroup("traffic", items);
    setLines("traffic", lines);
    drawCount(a[1], js);
  }).catch(function () { /* optional: no traffic file yet */ });
}
// ---- 25.12 (Anima „Пускай на живо“): temperatures measured on the roads by БГ ТОЛ's stations (roadtemp.json, build_roadtemp.py) ----
// s: road surface (missing where the station has no sensor in the road), a: air, h: humidity %, w: wind km/h, at: time of the measurement
var RT_OLD = 2 * 3600;                           // seconds: an older temperature is not "now" and is not shown
function rtNum(v) { var r = Math.round(v); return (r === 0 ? 0 : r) + "°"; }
function rtDec(v) { return v.toFixed(1).replace(".", ",").replace(/^-0,0$/, "0,0").replace("-", "−"); }
function rtColor(v) { return v <= 0 ? "#1D3FBB" : v <= 3 ? "#2F7BE0" : v < 35 ? "#0F766E" : "#C2410C"; }
// road surface: a full label; air only: a white one
function rtIcon(p) {
  var road = p.s != null, v = road ? p.s : p.a, col = rtColor(v), txt = rtNum(v).replace("-", "−"), w = 14 + txt.length * 8, P = 4;
  return iconSpec("rt|" + road + "|" + txt + "|" + col, { w: w + 2 * P, h: 22 + 2 * P, draw: function (x) {
    shadow(x, true); x.fillStyle = road ? col : "#fff"; roundRect(x, P + 1, P + 1, w - 2, 20, 7); x.fill(); shadow(x, false);
    x.lineWidth = 2; x.strokeStyle = road ? "#fff" : col; x.stroke();
    x.fillStyle = road ? "#fff" : col; x.textAlign = "center"; x.textBaseline = "middle"; x.font = "700 14px Arial, sans-serif";
    x.fillText(txt, P + w / 2 + 1, P + 12);
  } });
}
function rtHtml(p) {
  var road = p.s != null, v = road ? p.s : p.a, age = Math.max(0, Math.round((Date.now() / 1000 - p.at) / 60));
  var tile = function (label, val, unit) { return '<div class="tp-tile"><small>' + label + "</small><b>" + val + " <i>" + unit + "</i></b></div>"; };
  var tiles = (road && p.a != null ? tile("Въздух", rtDec(p.a), "°C") : "") + (p.h != null ? tile("Влажност", p.h, "%") : "") + (p.w != null ? tile("Вятър", p.w, "km/h") : "");
  var note = road ? (v <= 0 ? "Настилката е на 0 °C или под нула: при влага е възможен лед." : v <= 3 ? "Настилката е близо до 0 °C: внимавай за лед." : "")
    : "Тук няма измерване на настилката, показан е въздухът." + (v <= 3 ? " Възможен е лед: внимавай." : "");
  return '<div class="tp"><div class="tp-h"><small>Температура на пътя</small><b>' + esc(p.n) + '</b></div><div class="tp-dir" style="--c:' + rtColor(v) + '">' +
    '<div class="tp-dh"><b>' + (road ? "Настилка" : "Въздух") + '</b></div><div class="tp-big">' + rtDec(v) + " <i>°C</i></div>" +
    (note ? '<div class="tp-note">' + note + "</div>" : "") + (tiles ? '<div class="tp-grid" style="margin-top:6px">' + tiles + "</div>" : "") + "</div>" +
    '<div class="tp-f">Измерено в ' + trafficHm(p.at) + " (преди " + age + " мин.) · БГ ТОЛ, отворени данни (CC BY 4.0). Важи за мястото на станцията, не за целия път.</div></div>";
}
function loadRoadTemp() {
  var show = function (js) {
    var now = Date.now() / 1000;
    setGroup("rtemp", (js.points || []).filter(function (p) { return now - p.at < RT_OLD && (p.s != null || p.a != null); }).map(function (p) {
      return { lat: p.lat, lon: p.lon, img: rtIcon(p), sev: 1, z: p.s != null ? p.s : p.a + 0.5, html: function () { return rtHtml(p); } };
    }));
  };
  fetch("roadtemp.json", { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (js) { ROADTEMP = js; show(js); }).catch(function () { if (ROADTEMP) show(ROADTEMP); /* no file: the old numbers go by their time */ });
}
var ROADTEMP = null;
// the numbers of the day in the panel (website only): traffic_stats.json from build_traffic.py
function loadTrafficStats() {
  var box = document.getElementById("tstats"); if (!box || IS_APP) return;
  fetch("traffic_stats.json", { cache: "no-cache" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (t) {
    var n = function (v) { return v == null ? "–" : Math.round(v).toLocaleString("bg-BG"); };
    var sl = t.slot ? new Date(t.slot) : null, ago = sl ? Math.max(0, Math.round((Date.now() - sl - 15 * 60000) / 60000)) : null;
    var hm = function (d) { return d.toLocaleTimeString("bg-BG", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Sofia" }); };
    var tile = function (h, v, sub, b) { return '<div class="tc"><small>' + h + "</small><b>" + v + "</b>" + (b || "") + "<span>" + sub + "</span></div>"; };
    // 13.12 (Anima): the shares also as bars (a share is neither good nor bad: one colour per kind of vehicle)
    var bar = function (p, col) { return '<div class="tp-bar"><i style="width:' + Math.max(2, Math.min(100, Math.round(p))) + "%;background:" + col + '"></i></div>'; };
    box.innerHTML = '<div class="th"><b>Трафик по БГ ТОЛ днес</b>' +
      (sl ? "<span>Данни за " + hm(sl) + "–" + hm(new Date(+sl + 15 * 60000)) + " ч." + (ago != null ? " (преди " + ago + " мин.)" : "") + "</span>" : "") + "</div>" +
      '<div class="tg">' +
      tile("Преминавания днес", "~" + n(t.passes), "от 00:00 ч. · " + t.slots_seen + " от " + t.slots_day + " интервала по 15 мин.", t.slots_day ? bar(100 * t.slots_seen / t.slots_day, t.slots_seen === t.slots_day ? "#4ADE80" : "#FACC15") : "") +
      (t.light_speed != null ?
        tile("Текущ трафик", "~" + n(t.per_hour_cls) + " <i>МПС/ч</i>", "за последния час, сбор от " + t.cls_points + " точки") +
        tile("Ср. скорост, леки коли", n(t.light_speed) + " <i>km/h</i>", t.light_share.toFixed(1).replace(".", ",") + "% от трафика", bar(t.light_share, "#60A5FA")) +
        tile("Ср. скорост, ТИР над 12 т", n(t.heavy_speed) + " <i>km/h</i>", t.heavy_share.toFixed(1).replace(".", ",") + "% от трафика", bar(t.heavy_share, "#FB923C")) +
        "</div>" + '<p class="note">Автобуси: ' + t.bus_share.toFixed(1).replace(".", ",") + "% от трафика" + (t.bus_speed != null ? ", " + n(t.bus_speed) + " km/h" : "") +
        ". Скоростите и дяловете са за последния час. Колата се брои на всяка точка на БГ ТОЛ, през която мине. Пропуснат интервал не се добавя, затова „днес“ е приблизително.</p>"
      : tile("Сега", "~" + n(t.per_hour) + " <i>МПС/ч</i>", "сбор от " + t.points + " точки") +
        tile("Ср. скорост, леки", n(t.speed_light) + " <i>km/h</i>", "по " + t.light_points + " точки") +
        tile("Ср. скорост, всички", n(t.speed_all) + " <i>km/h</i>", "по " + t.points + " точки") + "</div>" +
        '<p class="note">Колата се брои на всяка точка на БГ ТОЛ, през която мине. Пропуснат интервал не се добавя, затова „днес“ е приблизително.</p>');
    box.hidden = false;
  }).catch(function () { box.hidden = true; });
}
// air quality per municipality (CAMS forecast), European AQI
function loadAir() {
  Promise.all([fetch("air.json", { cache: "no-cache" }).then(function (r) { return r.json(); }), fetch("munis.json").then(function (r) { return r.json(); })])
    .then(function (a) {
      var air = a[0].m || {}, items = [];
      var band = function (v) { return v > 100 ? ["#7048E8", "Изключително лошо"] : v > 80 ? ["#C2255C", "Много лошо"] : v > 60 ? ["#E03131", "Лошо"] :
        v > 40 ? ["#F59F00", "Умерено"] : v > 20 ? ["#94D82D", "Задоволително"] : ["#37B24D", "Добро"]; };
      a[1].forEach(function (m) {
        var v = air[m.r + "|" + m.n]; if (!v) return;
        var b = band(v.aqi);
        items.push({ lat: m.c[0], lon: m.c[1], img: dotIcon(b[0], v.aqi, 22), sev: v.aqi > 60 ? 2 : 1,
          html: "<b>Въздух – " + esc(m.n.charAt(0).toUpperCase() + m.n.slice(1)) + "</b><br>" + b[1] + " (индекс " + v.aqi + ")" +
            (v.pm10 != null ? "<br>PM10: " + v.pm10 + " µg/m³" : "") + (v.pm25 != null ? "<br>PM2.5: " + v.pm25 + " µg/m³" : "") +
            (v.max24 != null ? "<br>Най-лошо до 24 ч.: " + v.max24 : "") + "<br><small>Прогноза от модел CAMS (Copernicus), а не измерено от станция.</small>" });
      });
      setGroup("air", items);
    }).catch(function () { /* optional */ });
}

// ---- 14.12 (Anima): cameras of an old extra list are removed. Apps up to 1.121 still hand that list in;
//      these locked no-ops take it and draw nothing (the app's own script stops when these names already exist). ----
lockFn("mvrCams", function () { return 1; });
lockFn("mvrOk", function () { return 1; });
lockFn("mvrCounts", function () {});
lockFn("mvrVote", function () {});
lockFn("mvrVoted", function () {});

// the name of the street under the car, read from the map's own data (for the big name in the app's driving strip)
window.streetAt = function (lat, lon) {
  var best = "";
  try {
    var q = gl.project([lon, lat]), ids = gl.getStyle().layers.filter(function (l) { return l["source-layer"] === "roads" && l.type === "line" && !/^r_/.test(l.id); }).map(function (l) { return l.id; });
    if (!ids.length) return "";
    [6, 14, 28].some(function (b) {
      gl.queryRenderedFeatures([[q.x - b, q.y - b], [q.x + b, q.y + b]], { layers: ids }).some(function (f) {
        var p = f.properties || {}, n = p["name:bg"] || p.name;
        if (n && p.kind !== "path" && p.kind !== "rail") { best = String(n); return true; } return false;
      });
      return !!best;
    });
  } catch (e) { /* the map is not ready */ }
  return best;
};

// ---- the website: a tap on an empty place outlines the municipality (or the region when zoomed out) ----
function areaClear() { if (gl && gl.getSource("area")) gl.getSource("area").setData({ type: "FeatureCollection", features: [] }); AREA.bounds = null; }
function areaDraw(ways, at) {
  var shape = ways.map(function (w) { var o = []; for (var i = 0; i < w.length; i += 2) o.push([w[i + 1], w[i]]); return o; });
  var ring = [], lat0 = at.lat * Math.PI / 180;
  for (var a = 0; a <= 72; a++) {
    var t = a / 72 * 2 * Math.PI, dn = Math.cos(t) * AREA_KM / 110.54, de = Math.sin(t) * AREA_KM / (111.32 * Math.cos(lat0));
    ring.push([at.lng + de, at.lat + dn]);
  }
  gl.getSource("area").setData({ type: "FeatureCollection", features: [
    { type: "Feature", properties: { kind: "shape" }, geometry: { type: "MultiLineString", coordinates: shape } },
    { type: "Feature", properties: { kind: "ring" }, geometry: { type: "LineString", coordinates: ring } }] });
  var b = new maplibregl.LngLatBounds();
  shape.forEach(function (l) { l.forEach(function (p) { b.extend(p); }); });
  ring.forEach(function (p) { b.extend(p); });
  AREA.bounds = b;
}
function areaShow(at, m, whole) {
  if (m.r === "SOF") whole = false;                                      // Sofia city is one municipality
  var title = whole ? regionName(m.r) : muniName(m), sub = whole ? "" : regionName(m.r);
  areaDraw(whole ? regionWays(m.r) : m.w, at);
  var warn = nimhWarn(m), list = near(at.lat, at.lng), rows = warn.map(function (w) { return [w[0], w[1], null]; }).concat(list);
  var html = '<div class="ar"><b class="ar-t">' + esc(title) + "</b>" + (sub ? '<small class="ar-sub">' + esc(sub) + "</small>" : "") + weatherHtml(m, at) +
    '<div class="ar-h">Опасности до ' + AREA_KM + " km от точката</div>" +
    (rows.length ? rows.slice(0, 12).map(function (x) {
      return '<div class="ar-i l' + x[0] + '"><div><span class="tag l' + x[0] + '">' + LV[x[0]] + "</span>" + (x[2] != null ? '<small class="ar-km">' + (x[2] < 1 ? "<1" : Math.round(x[2])) + " km</small>" : "") +
        "</div>" + esc(x[1]) + "</div>";
    }).join("") + (rows.length > 12 ? "<small>и още " + (rows.length - 12) + "</small>" : "")
      : '<div class="ar-i ar-ok"><b>✓ Няма опасности</b></div>') +
    (m.r === "SOF" ? "" : '<div class="ar-f">' + (whole ? '<button class="chip" data-ar="m">Само ' + esc(muniName(m).replace("Община", "община")) + "</button>"
      : '<button class="chip" data-ar="r">Цялата ' + esc(m.r === "SFO" ? "Софийска област" : regionName(m.r)) + "</button>") + "</div>") + "</div>";
  var card = areaCard();
  card.innerHTML = '<button class="ar-x" aria-label="Затвори">×</button>' + html;
  card.hidden = false;
  card.scrollTop = 0;
  card.querySelector(".ar-x").addEventListener("click", areaClose);
  var b = card.querySelector("[data-ar]");
  if (b) b.addEventListener("click", function (e) { e.stopPropagation(); areaShow(at, m, b.getAttribute("data-ar") === "r"); });
  // the whole outline in view, beside the card (never zoomed in further than the viewer had it)
  var wide = !(window.matchMedia && matchMedia("(max-width: 820px)").matches);
  gl.fitBounds(AREA.bounds, { maxZoom: gl.getZoom(), duration: 500,
    padding: wide ? { left: card.offsetWidth + 70, top: 20, right: 20, bottom: 20 } : { left: 20, top: 20, right: 20, bottom: card.offsetHeight + 30 } });
}
function areaCard() {
  if (AREA.card) return AREA.card;
  var c = AREA.card = document.createElement("div");
  c.className = "ar-card"; c.hidden = true; c.setAttribute("role", "dialog");
  stopMap(c);
  gl.getContainer().appendChild(c);
  return c;
}
function areaClose() { if (AREA.card) AREA.card.hidden = true; areaClear(); }
function areaTap(e) {
  var at = { lat: e.lngLat.lat, lng: e.lngLat.lng }, whole = lz() <= AREA_REGION_ZOOM;
  Promise.all([areaData(), areaExtra()]).then(function () {
    var m = muniAt(at.lat, at.lng);
    if (!m) { areaClose(); return; }      // outside Bulgaria
    areaShow(at, m, whole);
  }).catch(function () { /* no municipality file: the tap does nothing, as before */ });
}
// a hint with the name under the mouse (computers only; phones have no pointer that rests)
function areaHover() {
  if (!(window.matchMedia && matchMedia("(hover: hover) and (pointer: fine)").matches)) return;
  var tip = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: "ar-tip", offset: 12, focusAfterOpen: false }), t = 0;
  gl.on("mousemove", function (e) {
    clearTimeout(t);
    t = setTimeout(function () {
      if (gl.getCanvas().style.cursor === "pointer") { tip.remove(); return; }       // over a road or a mark: its own popup
      areaData().then(function () {
        var m = muniAt(e.lngLat.lat, e.lngLat.lng);
        if (!m) { tip.remove(); return; }
        var whole = lz() <= AREA_REGION_ZOOM, txt = whole ? regionName(m.r) : muniName(m);
        tip.setLngLat(e.lngLat).setHTML(esc(txt) + "<br><small>Докоснете за времето и опасностите</small>");
        if (!tip.isOpen()) tip.addTo(gl);
      }).catch(function () {});
    }, 150);
  });
  gl.on("movestart", function () { clearTimeout(t); tip.remove(); });
  gl.getCanvas().addEventListener("mouseleave", function () { clearTimeout(t); tip.remove(); });
}
