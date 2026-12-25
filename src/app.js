"use strict";
(() => {
const D = document, $ = id => D.getElementById(id);
const MONTHS = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split(" ");
const WEEK = ["domingo", "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado"];
const PAGE = 10;               // dias por lote nas listas longas
const PREFIX = "IA e tecnologia | ";

// Datas como texto AAAA-MM-DD, calculadas em UTC para não depender do fuso do aparelho.
const toDate = s => new Date(s + "T00:00:00Z");
const iso = d => d.toISOString().slice(0, 10);
const addDays = (s, n) => { const d = toDate(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
const weekday = s => toDate(s).getUTCDay();   // 0 é domingo, o primeiro dia da semana
const weekStart = s => addDays(s, -weekday(s));
const dayNum = s => Number(s.slice(8));
const monthName = m => `${MONTHS[Number(m.slice(5, 7)) - 1]} de ${m.slice(0, 4)}`;
const longDate = s => `${WEEK[weekday(s)]}, ${dayNum(s)} de ${monthName(s)}`;
const shortDate = s => `${s.slice(8)}/${s.slice(5, 7)}`;
const addMonth = (m, n) => { const d = toDate(m + "-01"); d.setUTCMonth(d.getUTCMonth() + n); return iso(d).slice(0, 7); };
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const stories = n => plural(n, "matéria", "matérias");
const fold = s => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

// Todo texto editorial entra por nós de texto, nunca como HTML.
function el(tag, attrs, ...children) {
  const node = D.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat().filter(c => c !== null && c !== undefined && c !== false && c !== ""));
  return node;
}
function sourceLink(s) {
  let ok = false;
  try { ok = ["http:", "https:"].includes(new URL(s.url).protocol); } catch {}
  return ok ? el("a", {href: s.url, target: "_blank", rel: "noopener noreferrer", class: "src"}, s.label)
            : el("span", {class: "src"}, `${s.label} (link inválido)`);
}

// Marcas no aparelho. Sem armazenamento disponível, valem até fechar a página.
const SCOPE = "ia-news:" + location.pathname.replace(/index\.html$/, "") + ":";
function marks(name) {
  let set = new Set();
  const read = () => { try { const v = JSON.parse(localStorage.getItem(SCOPE + name)); if (Array.isArray(v)) set = new Set(v); } catch {} };
  read();
  return {
    has: k => set.has(k), all: () => [...set], read,
    toggle(k) {
      read();
      set.has(k) ? set.delete(k) : set.add(k);
      try { localStorage.setItem(SCOPE + name, JSON.stringify([...set])); }
      catch { $("status").textContent = "Este navegador não deixou gravar a marca. Ela vale só até fechar a página."; }
      return set.has(k);
    }
  };
}
const readMarks = marks("lidas"), savedMarks = marks("salvas");

let index, indexText = "", days = [], byDay = new Map();
const cache = new Map();       // arquivo -> Promise
let route, token = 0, limit = PAGE, calendarMonth = null, calendarOpen = false, anchor = null, beforeSearch = "#/";

// Um pedido pode falhar ou ficar sem resposta: cada tentativa tem prazo, e são três.
// Os prazos crescem para que uma conexão lenta ainda consiga terminar.
const WAITS = [8000, 15000, 30000];
async function getText(url, attempt = 0) {
  const limiter = new AbortController();
  const timer = setTimeout(() => limiter.abort(), WAITS[attempt]);
  try {
    const r = await fetch(url, {cache: "no-cache", signal: limiter.signal});
    if (!r.ok) throw new Error(r.status);
    return await r.text();             // o prazo também vale para o corpo da resposta
  } catch (error) {
    if (attempt + 1 >= WAITS.length) throw error;
    await new Promise(done => setTimeout(done, 300 * (attempt + 1)));
    return getText(url, attempt + 1);
  } finally {
    clearTimeout(timer);
  }
}
async function loadIndex() {
  const body = await getText("data/index.json");
  if (body === indexText) return false;
  indexText = body;
  index = JSON.parse(body);
  days = index.days.map(x => x.d);
  byDay = new Map(index.days.map(x => [x.d, x]));
  return true;
}
function file(path) {
  if (!cache.has(path)) {
    const p = getText(path).then(JSON.parse);
    p.catch(() => cache.delete(path));
    cache.set(path, p);
  }
  return cache.get(path);
}
// Baixa só os meses das datas pedidas.
async function editions(dates) {
  const months = [...new Set(dates.map(d => d.slice(0, 7)))];
  const files = await Promise.all(months.map(m => file(index.months[m])));
  const found = new Map(files.flat().map(e => [e.id, e]));
  return dates.map(d => found.get(d)).filter(Boolean);
}

function parse(hash) {
  const [path, query] = hash.replace(/^#\/?/, "").split("?");
  const [view = "", a, b] = path.split("/");
  const p = new URLSearchParams(query || "");
  const g = Number(p.get("g") ?? -1);
  return {view, a, b, q: p.get("q") || "", g: Number.isInteger(g) && g >= 0 && g < 6 ? g : -1};
}
function link(view, a, q = route.q, g = route.g) {
  const p = new URLSearchParams();
  if (q) p.set("q", q);
  if (g >= 0) p.set("g", g);
  const tail = p.toString();
  return `#/${view}${a ? "/" + a : ""}${tail ? "?" + tail : ""}`;
}
const validDate = s => /^\d{4}-\d{2}-\d{2}$/.test(s || "") && !isNaN(toDate(s)) && iso(toDate(s)) === s;
const validMonth = s => /^\d{4}-(0[1-9]|1[0-2])$/.test(s || "");

// Chips, período, faixa da semana e calendário.
function chips(dates) {
  const box = $("groups");
  const counts = [0, 0, 0, 0, 0, 0, 0];
  dates.forEach(d => byDay.get(d)?.g.forEach(g => counts[g]++));
  box.replaceChildren(...index.groups.map((name, i) => (counts[i] || route.g === i) && el("button", {
    type: "button", class: "k" + i, "aria-pressed": String(route.g === i),
    onclick: () => { location.hash = link(route.view || "dia", route.a, route.q, route.g === i ? -1 : i); }
  }, el("u"), name, el("small", null, String(counts[i])))).filter(Boolean));
  box.hidden = !box.children.length;
}
function arrow(label, target, symbol) {
  return target ? el("a", {href: target, "aria-label": label, title: label, class: "arrow"}, symbol)
                : el("span", {class: "arrow off", "aria-hidden": "true"}, symbol);
}
function periodBar(label, prev, next, dates) {
  const box = $("period");
  box.hidden = false;
  const used = [...box.querySelectorAll(".arrow")].indexOf(D.activeElement);   // teclado: o foco fica na seta usada
  const total = dates.reduce((n, d) => n + byDay.get(d).n, 0);
  box.replaceChildren(
    prev ? arrow(...prev, "←") : arrow("", null, "←"),
    el("p", null, el("strong", null, label), el("small", null, `${plural(dates.length, "edição", "edições")} · ${stories(total)}`)),
    next ? arrow(...next, "→") : arrow("", null, "→"),
    el("button", {type: "button", class: "cal", "aria-expanded": String(calendarOpen), "aria-haspopup": "dialog", "aria-controls": "calendar",
      onclick: () => toggleCalendar(!calendarOpen)}, calendarIcon(), el("span", {class: "wide"}, "Calendário")));
  if (used >= 0) {
    const arrows = box.querySelectorAll(".arrow");
    (arrows[used].href ? arrows[used] : arrows[1 - used]).focus({preventScroll: true});
  }
}
function calendarIcon() {
  const svg = D.createElementNS("http://www.w3.org/2000/svg", "svg"), path = D.createElementNS(svg.namespaceURI, "path");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "M2 3.5h12V14H2zM2 7h12M5 1.5v3M11 1.5v3");
  svg.append(path);
  return svg;
}
// O calendário abre por cima da página. Fecha ao escolher, tocar fora, sair com Tab ou apertar Esc.
function toggleCalendar(open, refocus) {
  if (open === calendarOpen) return;
  calendarOpen = open;
  calendarMonth = null;
  const button = $("period").querySelector(".cal");
  button?.setAttribute("aria-expanded", String(open));
  drawCalendar();
  if (open) ($("calendar").querySelector("[aria-current]") || $("calendar").querySelector("a")).focus({preventScroll: true});
  else if (refocus) button?.focus();
}
const dots = x => el("span", {class: "dots"}, x.g.slice(0, 6).map(g => el("u", {class: "k" + g})));
function dayCell(d, selected, top) {
  const x = byDay.get(d);
  const inner = [top ? el("i", null, top) : null, el("b", null, String(dayNum(d))), x ? dots(x) : el("span", {class: "dots"})];
  return x ? el("a", {href: link("dia", d, "", route.g), "aria-current": d === selected ? "date" : false,
                      "aria-label": `${longDate(d)}, ${stories(x.n)}`}, inner)
           : el("span", {class: "off"}, inner);
}
function drawStrip(selected) {
  const start = weekStart(selected);
  $("strip").hidden = false;
  $("strip").replaceChildren(...WEEK.map((name, i) => dayCell(addDays(start, i), selected, name.slice(0, 3))));
}
function drawCalendar() {
  const box = $("calendar");
  box.hidden = !calendarOpen || $("period").hidden;
  if (box.hidden || !days.length) return;
  const first = days[0].slice(0, 7), last = days.at(-1).slice(0, 7);
  const m = calendarMonth || (anchor || days.at(-1)).slice(0, 7);
  const go = n => () => {
    calendarMonth = addMonth(m, n);
    drawCalendar();
    const [back, forward] = box.querySelectorAll(".head button");   // o foco continua na seta usada
    (n < 0 ? (back.disabled ? forward : back) : (forward.disabled ? back : forward)).focus();
  };
  const cells = [];
  for (let d = m + "-01"; d.slice(0, 7) === m; d = addDays(d, 1)) cells.push(d);
  box.replaceChildren(...[
    el("div", {class: "head"},
      el("button", {type: "button", "aria-label": "Mês anterior", disabled: m <= first, onclick: go(-1)}, "←"),
      el("a", {href: link("mes", m, "", route.g)}, monthName(m)),
      el("button", {type: "button", "aria-label": "Próximo mês", disabled: m >= last, onclick: go(1)}, "→")),
    el("div", {class: "g month"},
      WEEK.map(w => el("em", {"aria-hidden": "true"}, w.slice(0, 3))),
      Array.from({length: weekday(m + "-01")}, () => el("span")),
      cells.map(d => dayCell(d, route.view === "mes" ? null : anchor))),
    anchor !== days.at(-1) && el("a", {class: "last", href: link("dia", days.at(-1), "", route.g)}, "Ir para a edição mais recente")].filter(Boolean));
}

// Matérias
function splitLead(summary) {
  const re = /[.!?]\s+(?=\p{Lu})/gu;
  let m;
  while ((m = re.exec(summary))) if (m.index >= 39) return [summary.slice(0, m.index + 1), summary.slice(m.index + m[0].length)];
  return [summary, ""];
}
const keyOf = (ed, item) => `${ed.id}/${item.k}`;
function story(ed, item) {
  const key = keyOf(ed, item);
  const g = item.group ? index.groups.indexOf(item.group) : 6;
  const [lead, rest] = splitLead(item.summary);
  const when = item.event_date === ed.id ? "" : ` · ${item.event_date.split("-").reverse().join("/")}`;
  const flags = el("span", {class: "flags"});
  const note = el("p", {class: "k copy", hidden: true});
  const readButton = el("button", {type: "button", onclick: () => { readMarks.toggle(key); paint(); }});
  const saveButton = el("button", {type: "button", onclick: () => {
    savedMarks.toggle(key); paint(); if (route.view === "salvas") render();
  }});
  const url = () => new URL(`#/dia/${key}`, location.href).href;
  const card = el("details", {class: "n k" + g, id: "m-" + item.k + "-" + ed.id},
    el("summary", null,
      el("span", {class: "c"}, el("u"), el("span", null,
        item.group && item.group.toLowerCase() !== item.category.toLowerCase()
          ? [el("b", null, item.group), item.category + when] : [el("b", null, item.category), when.slice(3)]), flags),
      el("h3", null, item.title),
      el("span", {class: "r"}, lead)),
    el("div", {class: "b"},
      rest && el("p", null, rest),
      el("p", {class: "w"}, el("b", null, "Por que importa"), item.significance),
      item.caveat && el("p", {class: "k"}, el("b", null, "Ressalva: "), item.caveat),
      item.sources.length ? el("p", {class: "f"}, el("b", null, item.sources.length === 1 ? "Fonte" : "Fontes"), item.sources.map(sourceLink)) : null,
      el("div", {class: "actions"}, readButton, saveButton,
        el("button", {type: "button", onclick: async () => {
          note.hidden = false;
          try { await navigator.clipboard.writeText(url()); note.textContent = "Link copiado."; }
          catch { note.textContent = url(); }
        }}, "Copiar link"), note)));
  function paint() {
    const read = readMarks.has(key), saved = savedMarks.has(key);
    card.classList.toggle("read", read);
    readButton.textContent = read ? "✓ Lida" : "Marcar como lida";
    readButton.setAttribute("aria-pressed", String(read));
    saveButton.textContent = saved ? "★ Salva" : "☆ Salvar para depois";
    saveButton.setAttribute("aria-pressed", String(saved));
    flags.textContent = [saved && "★ Salva", read && "✓ Lida"].filter(Boolean).join("  ");
  }
  paint();
  return card;
}
const matches = (item, words) => {
  if (route.g >= 0 && item.group !== index.groups[route.g]) return false;
  if (!words.length) return true;
  const hay = item.hay ??= fold([item.title, item.category, item.group || "", item.summary, item.significance,
    item.caveat || "", ...item.sources.map(s => s.label)].join(" "));
  return words.every(w => hay.includes(w));
};
function section(ed, items, single) {
  const d = ed.id;
  const title = ed.title.startsWith(PREFIX) ? ed.title.slice(PREFIX.length) : ed.title;
  const g = ed.items[0]?.group ? index.groups.indexOf(ed.items[0].group) : 6;
  const clock = s => `${shortDate(s.slice(0, 10))} às ${s.slice(11, 13)}h${s.slice(14, 16)}`;
  const heading = el("h2", null, single ? title : el("a", {href: link("dia", d, "", route.g)}, title));
  return el("section", {class: `s k${g}${single ? "" : " compact"}`},
    el("div", {class: "h"}, el("b", {"aria-hidden": "true"}, String(dayNum(d))),
      el("div", null, el("p", {class: "d"}, longDate(d)), heading)),
    single && el("div", {class: "m"}, ed.items.length ? [el("span", null, `${stories(ed.items.length)} · ${ed.reading_minutes} min de leitura`), openAll()] : "Sem matérias"),
    single && ed.note && el("p", {class: "a"}, ed.note),
    ed.items.length ? items.map(i => story(ed, i)) : el("p", {class: "a"}, "Nenhuma notícia nesta edição."),
    single && el("p", {class: "e"}, `Apuração de ${clock(ed.window_start)} a ${clock(ed.window_end)}, horário de São Paulo.`),
    single && nearby(d));
}
function openAll() {
  const cards = () => [...$("view").querySelectorAll("details.n")];
  return el("button", {type: "button", class: "all", onclick: e => {
    const open = cards().some(c => !c.open);
    cards().forEach(c => c.open = open);
    e.currentTarget.textContent = open ? "Fechar todas" : "Abrir todas";
  }}, "Abrir todas");
}
const empty = (message, ...extra) => el("div", {class: "a"}, el("p", null, message), extra);

// Resumo da semana
function summaryBlock(data) {
  return el("article", {class: "digest"},
    el("h2", null, data.title),
    data.intro && el("p", {class: "intro"}, data.intro),
    data.highlights.map(h => el("section", null,
      el("h3", null, h.title), el("p", null, h.text),
      h.days.length ? el("p", {class: "days"}, "Na edição de ", h.days.map(d =>
        byDay.has(d) ? el("a", {href: link("dia", d, "", -1)}, shortDate(d)) : el("span", null, shortDate(d)))) : null,
      h.sources.length ? el("p", {class: "f"}, el("b", null, "Fontes"), h.sources.map(sourceLink)) : null)));
}
// "21 a 27 de dezembro" ou "28 de dez. a 3 de jan."; o ano só aparece quando não é o da última edição.
function weekLabel(w) {
  const end = addDays(w, 6), month = s => MONTHS[Number(s.slice(5, 7)) - 1];
  const year = end.slice(0, 4) === (days.at(-1) || end).slice(0, 4) ? "" : ` de ${end.slice(0, 4)}`;
  return w.slice(0, 7) === end.slice(0, 7) ? `${dayNum(w)} a ${dayNum(end)} de ${month(end)}${year}`
    : `${dayNum(w)} de ${month(w).slice(0, 3)}. a ${dayNum(end)} de ${month(end).slice(0, 3)}.${year}`;
}
// Edição da semana no mesmo dia da semana ou, se não houver, no dia mais próximo.
function sameWeekday(w, day) {
  const far = d => Math.abs(weekday(d) - weekday(day));
  return days.filter(d => weekStart(d) === w).reduce((a, b) => far(b) <= far(a) ? b : a);
}
// Setas de dia e semana: a semana anterior e a próxima que têm edições.
function weekArrows(w, weeks, target) {
  const before = weeks.filter(x => x < w).at(-1), after = weeks.find(x => x > w);
  return [before && [`Semana anterior: ${weekLabel(before)}`, target(before)], after && [`Próxima semana: ${weekLabel(after)}`, target(after)]];
}
// No fim da leitura do dia, leva à edição vizinha.
function nearby(day) {
  const before = days.filter(d => d < day).at(-1), after = days.find(d => d > day);
  const item = (d, label, name) => d && el("a", {href: link("dia", d, "", -1), class: name}, el("small", null, label), `${WEEK[weekday(d)]}, ${dayNum(d)} de ${MONTHS[Number(d.slice(5, 7)) - 1]}`);
  return (before || after) && el("nav", {class: "near", "aria-label": "Outras edições"}, item(before, "← Edição anterior", "before"), item(after, "Próxima edição →", "after"));
}

async function render(focus) {
  const mine = ++token;
  const stale = () => mine !== token;
  const view = $("view"), status = $("status");
  const latest = days.at(-1);
  const name = ["semana", "mes", "tudo", "resumo", "salvas"].includes(route.view) ? route.view : "dia";
  status.textContent = "";
  $("period").hidden = true; $("strip").hidden = true; $("groups").hidden = true;
  if ($("q").value.trim() !== route.q) $("q").value = route.q;

  // Período e datas
  const weeksWithDays = [...new Set(days.map(weekStart))];
  const inWeek = w => days.filter(d => weekStart(d) === w);
  let dates = [...days].reverse(), label = "", prev = null, next = null, wanted = null;
  if (name === "dia") {
    wanted = validDate(route.a) ? route.a : latest;
    if (wanted) {
      anchor = wanted;
      dates = byDay.has(wanted) ? [wanted] : [];
      label = weekLabel(weekStart(wanted));
      [prev, next] = weekArrows(weekStart(wanted), weeksWithDays, w => link("dia", sameWeekday(w, wanted), "", route.g));
    }
  } else if (name === "semana" || name === "mes") {
    const month = name === "mes";
    const bucket = month ? d => d.slice(0, 7) : weekStart;
    const valid = month ? validMonth(route.a) : validDate(route.a);
    if (latest) {
      wanted = valid ? (month ? route.a : weekStart(route.a)) : bucket(anchor || latest);
      dates = dates.filter(d => bucket(d) === wanted);
      if (dates.length && (!anchor || bucket(anchor) !== wanted)) anchor = dates[0];
      if (month) {
        const all = [...new Set(days.map(bucket))];
        const before = all.filter(x => x < wanted).at(-1), after = all.find(x => x > wanted);
        label = monthName(wanted);
        prev = before && [`Mês anterior: ${monthName(before)}`, link(name, before)];
        next = after && [`Próximo mês: ${monthName(after)}`, link(name, after)];
      } else {
        label = weekLabel(wanted);
        [prev, next] = weekArrows(wanted, weeksWithDays, w => link(name, w));
      }
    }
  }
  if (name === "tudo") label = "Todo o histórico";

  D.querySelectorAll("#tabs a").forEach(a => {
    const tab = a.dataset.tab;
    a.setAttribute("aria-current", tab === name ? "page" : "false");
    const at = anchor || latest;
    const target = !at || tab === "salvas" || tab === "resumo" ? "" : tab === "dia" ? at : tab === "mes" ? at.slice(0, 7) : tab === "semana" ? weekStart(at) : "";
    a.href = tab === "resumo" ? "#/resumo" : link(tab, target);
  });

  if (name === "resumo") {
    $("calendar").hidden = true;
    const weeks = Object.keys(index.weeks).sort();
    const w = validDate(route.a) ? weekStart(route.a) : weeks.at(-1) || (latest && weekStart(latest));
    view.replaceChildren();
    if (!w) return view.replaceChildren(empty("Ainda não há edições."));
    const all = [...new Set([...weeks, ...days.map(weekStart)])].sort();
    periodBar(weekLabel(w), ...weekArrows(w, all, x => `#/resumo/${x}`), inWeek(w));
    $("period").querySelector(".cal").remove();
    D.title = "Resumo da semana · IA Destilada";
    let data = null;
    if (index.weeks[w]) data = await file(index.weeks[w]);
    if (stale()) return;
    view.replaceChildren(data ? summaryBlock(data)
      : empty("Ainda não há resumo desta semana. A semana vai de domingo a sábado.",
              el("p", null, el("a", {href: link("semana", w, "", -1)}, "Ver as matérias da semana"))));
    return;
  }

  if (name === "salvas") {
    $("calendar").hidden = true;
    const keys = savedMarks.all();
    dates = dates.filter(d => keys.some(k => k.startsWith(d + "/")));
    D.title = "Salvas · IA Destilada";
  } else {
    periodBar(label, prev, next, name === "dia" && wanted ? inWeek(weekStart(wanted)) : dates);
    if (name === "tudo") $("period").querySelectorAll(".arrow").forEach(a => a.remove());
    drawCalendar();
    if (name === "dia" && wanted) drawStrip(wanted);
    D.title = name === "dia" && wanted && route.a ? `${shortDate(wanted)} · IA Destilada` : "IA Destilada";
  }
  chips(dates);
  if (name === "dia" && route.g < 0) $("groups").hidden = true;   // poucas matérias: o cartão já mostra o grupo
  if (!latest) return view.replaceChildren(empty("Aguardando a primeira edição."));

  const words = fold(route.q).split(/\s+/).filter(Boolean);
  const filtering = words.length || route.g >= 0 || name === "salvas";
  // Só a busca precisa de tudo. O filtro por grupo usa o índice para pular dias.
  let candidates = route.g >= 0 ? dates.filter(d => byDay.get(d).g.includes(route.g)) : dates;
  if (words.length || (name === "salvas" && route.g >= 0)) {
    if (candidates.some(d => !cache.has(index.months[d.slice(0, 7)]))) status.textContent = "Carregando o histórico…";
  }
  if (!view.children.length) view.replaceChildren(el("p", {class: "e"}, "Carregando…"));
  const list = words.length ? await editions(candidates) : await editions(candidates.slice(0, limit));
  if (stale()) return;

  let found = 0;
  const results = [];
  for (const ed of list) {
    const items = ed.items.filter(i => (name !== "salvas" || savedMarks.has(keyOf(ed, i))) && matches(i, words));
    if (filtering && !items.length) continue;
    found += items.length;
    results.push([ed, items]);
  }
  const single = name === "dia" && !filtering;
  const shown = results.slice(0, words.length ? limit : results.length);
  const more = words.length ? results.length > limit : candidates.length > limit;
  status.textContent = words.length ? (found ? `${stories(found)} ${found === 1 ? "encontrada" : "encontradas"}` : "")
    : route.g >= 0 && name !== "salvas" ? stories(candidates.reduce((n, d) => n + byDay.get(d).g.filter(g => g === route.g).length, 0)) + ` em ${index.groups[route.g]}` : "";

  const nodes = shown.map(([ed, items]) => section(ed, items, single));
  if (!nodes.length) {
    nodes.push(name === "salvas" && !savedMarks.all().length
      ? empty("Nada salvo ainda. Abra uma matéria e toque em “Salvar para depois”. As matérias salvas ficam só neste aparelho.")
      : name === "dia" && !filtering
      ? empty("Não há edição nesta data.", el("p", null, el("a", {href: "#/"}, "Ir para a mais recente")))
      : empty("Nenhuma matéria encontrada neste período.",
              name !== "tudo" && name !== "salvas" ? el("p", null, el("a", {href: link("tudo")}, "Procurar em todo o histórico")) : null));
  }
  const top = [];
  if (name === "semana" && index.weeks[wanted]) top.push(el("p", {class: "a"}, el("a", {href: `#/resumo/${wanted}`}, "Ler o resumo desta semana")));
  if (!single && nodes.some(n => n.querySelector("details.n"))) top.push(openAll());
  const moreButton = more && el("button", {type: "button", class: "more", onclick: () => { limit += PAGE; render(); }}, "Mostrar mais");
  view.replaceChildren(...[...top, ...nodes, moreButton].filter(Boolean));

  if (name === "dia" && route.b) {
    const card = $(`m-${route.b}-${route.a}`);
    if (card) { card.open = true; card.classList.add("target"); card.querySelector("summary").focus({preventScroll: true}); card.scrollIntoView({block: "start"}); }
    else status.textContent = "A matéria deste link não está mais nesta edição.";
  } else if (focus) {
    scrollTo(0, 0);
  }
}

function fail(error) {
  console.error(error);
  $("status").textContent = "";
  $("view").replaceChildren(empty("Não foi possível carregar as notícias. Verifique a conexão.",
    el("button", {type: "button", onclick: () => location.reload()}, "Tentar de novo")));
}
// Se um arquivo sumiu porque o site foi atualizado, relê o índice uma vez.
async function show(focus) {
  try { await render(focus); }
  catch {
    try { cache.clear(); await loadIndex(); await render(focus); } catch (error) { fail(error); }
  }
}
function navigate() {
  route = parse(location.hash);
  limit = PAGE;
  calendarOpen = false;
  show(true);
}

async function start() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  $("view").replaceChildren(empty("Carregando as notícias…"));
  try { await loadIndex(); } catch (error) { return fail(error); }
  addEventListener("hashchange", navigate);
  D.addEventListener("pointerdown", e => { if (!$("bar").contains(e.target)) toggleCalendar(false); });
  D.addEventListener("keydown", e => { if (e.key === "Escape") toggleCalendar(false, true); });
  $("bar").addEventListener("focusout", e => { if (e.relatedTarget && !$("bar").contains(e.relatedTarget)) toggleCalendar(false); });
  $("calendar").addEventListener("click", e => { if (e.target.closest("a")) toggleCalendar(false); });   // também quando o dia já é o atual
  let timer;
  $("q").addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const q = $("q").value.trim();
      if (q === route.q) return;
      if (q && !route.q) {                       // começa a busca em todo o histórico
        beforeSearch = location.hash || "#/";
        location.hash = link("tudo", "", q);
      } else if (q) {
        history.replaceState(null, "", link(route.view || "dia", route.a, q));
        navigate();
      } else {
        location.hash = beforeSearch;
      }
    }, 250);
  });
  // Ao voltar para o aplicativo aberto, busca edições novas.
  D.addEventListener("visibilitychange", async () => {
    if (D.visibilityState !== "visible") return;
    try { if (await loadIndex()) show(); } catch {}
  });
  addEventListener("storage", () => { readMarks.read(); savedMarks.read(); show(); });
  navigate();
}
start();
})();
