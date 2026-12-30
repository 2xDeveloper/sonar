"use strict";
const $ = (s) => document.querySelector(s),
  key = new URLSearchParams(location.search).get("k") || "",
  still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const api = (path, o = {}) => `${path}?${new URLSearchParams({ k: key, ...o })}`,
  pic = (u) => api("/pic", { u });
const ICON = {
  user: '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5c.8-4 3.6-6 7.5-6s6.7 2 7.5 6"/>',
  globe:
    '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c5 5 5 12 0 17M12 3.5c-5 5-5 12 0 17"/>',
  server:
    '<rect x="4" y="4.5" width="16" height="6.5" rx="1.6"/><rect x="4" y="13" width="16" height="6.5" rx="1.6"/><path d="M8 7.8h.01M8 16.2h.01"/>',
  mail: '<rect x="3.5" y="5.5" width="17" height="13" rx="2"/><path d="M4 7l8 6 8-6"/>',
  star: '<path d="M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.7-5.1-2.7-5.1 2.7 1-5.7-4.1-4 5.7-.8z"/>',
  camera: '<path d="M4 8h3.5l1.6-2.5h5.8L16.5 8H20v11H4z"/><circle cx="12" cy="13" r="3.4"/>',
  coin: '<path d="M4 8.5A2.5 2.5 0 016.5 6H17v3"/><rect x="4" y="9" width="16.5" height="10.5" rx="2"/><path d="M4 8.5V17M16 14.2h.01"/>',
  yes: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  no: '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
};
const COLOR = {
  me: "#7CC6FF",
  Social: "#7CC6FF",
  Code: "#6BDB9A",
  Games: "#FFC857",
  "Music and art": "#FF9BC4",
  Hobbies: "#C3A6FF",
  Website: "#C3A6FF",
  "Part of the site": "#C3A6FF",
  Server: "#FFC857",
  Email: "#6BDB9A",
  People: "#FF9BC4",
  Company: "#FFC857",
  Name: "#C3A6FF",
  Wallet: "#6BDB9A",
  Camera: "#FFC857",
  Place: "#FF9BC4",
};

/** Builds an element. Text always goes in as text, so nothing from another site can run here. */
function el(tag, o = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(o))
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v != null) e.setAttribute(k, v);
  e.append(...kids.filter((x) => x != null && x !== ""));
  return e;
}
function icon(n) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.setAttribute("class", "i");
  s.innerHTML = ICON[n];
  return s;
}
function img(u, cls, instead) {
  const i = el("img", { src: pic(u), class: cls || "", alt: "", loading: "lazy" });
  i.onerror = () => (instead ? i.replaceWith(instead()) : i.remove());
  return i;
}
const web = (u) => (/^https?:\/\//i.test(u || "") ? u : null);
const link = (o, cls, ...kids) =>
  o.q
    ? el("button", { class: cls, title: "Look this up", onclick: () => run(o.q, o.kind || "") }, ...kids)
    : web(o.url)
      ? el("a", { class: cls, href: o.url, target: "_blank", rel: "noopener noreferrer" }, ...kids)
      : el("span", { class: cls }, ...kids);
let hush;
function toast(s) {
  $("#toast").textContent = s;
  $("#toast").classList.add("on");
  clearTimeout(hush);
  hush = setTimeout(() => $("#toast").classList.remove("on"), 5200);
}

// ------------------------------------------------------------------ start page
const TILES = [
  ["user", "A username", "Try nasa", "nasa"],
  ["globe", "A website", "Try wikipedia.org", "wikipedia.org"],
  ["star", "Somebody famous", "Try Marie Curie", "Marie Curie", "famous"],
  ["camera", "A photo", "See what's hidden inside", null],
  ["server", "An IP address", "Try 8.8.8.8", "8.8.8.8"],
  ["coin", "A crypto wallet", "Try the very first one", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"],
];
TILES.forEach(([i, t, s, q, kind], n) =>
  $("#tiles").append(
    el(
      "button",
      { style: `animation-delay:${n * 45}ms`, onclick: () => (q ? run(q, kind || "") : $("#file").click()) },
      icon(i),
      el("span", {}, el("b", {}, t), el("span", {}, s)),
    ),
  ),
);
async function lately() {
  const h = await fetch(api("/history"))
      .then((r) => r.json())
      .catch(() => []),
    box = $("#lately");
  box.replaceChildren();
  if (h.length)
    box.append(
      "Lately",
      ...h.slice(0, 7).map(([t, k]) => el("button", { class: "chip", onclick: () => run(t, k) }, t)),
      el(
        "button",
        { class: "wipe", onclick: () => fetch(api("/history"), { method: "DELETE" }).then(lately) },
        "Clear",
      ),
    );
}

// ------------------------------------------------------------------ searching
let stop,
  id = "",
  now = null,
  photo = null;
/** Changes the page with a smooth slide. The change always happens exactly once, even if the animation never
 *  gets to start. */
async function swap(f) {
  let ran = false;
  const once = () => {
    if (!ran) {
      ran = true;
      f();
    }
  };
  if (document.startViewTransition && !still && document.visibilityState === "visible") {
    const t = document.startViewTransition(once);
    t.ready.catch(() => 0);
    t.finished.catch(() => 0);
    await Promise.race([t.updateCallbackDone.catch(() => 0), new Promise((r) => setTimeout(r, 250))]);
  }
  once();
}
function home(push = true) {
  stop?.abort();
  if (push) history.pushState(null, "", api("/"));
  document.title = "Sonar";
  swap(() => {
    document.body.className = "home";
    $("#start").hidden = false;
    $("#result").hidden = true;
    $("#q").value = "";
    grow(false);
    $("#q").focus();
  });
  lately();
}
function run(q, as = "", push = true) {
  q = q.trim();
  if (!q) return;
  if (push) history.pushState(null, "", api("/", as ? { q, as } : { q }));
  photo = null;
  go(q, fetch.bind(null, api("/search", { q, as })));
}
function check(f) {
  if (!f) return;
  if (f.size > 75e6) return toast("That file is too big. 75 MB is the limit.");
  photo = f;
  history.pushState(null, "", api("/"));
  go("", fetch.bind(null, api("/search", { name: f.name }), { method: "POST", body: f }));
}

async function go(q, ask) {
  stop?.abort();
  const me = (stop = new AbortController());
  id = "";
  now = { cells: {}, cards: {}, facts: null, at: "" };
  await swap(() => {
    document.body.className = "busy";
    $("#start").hidden = true;
    $("#result").hidden = false;
    $("#q").value = q;
    $("#q").blur();
    for (const s of ["#head", "#first", "#wall", "#hits", "#wide"]) $(s).replaceChildren();
    for (const c of $("#cols").children) c.replaceChildren();
    $("#map").hidden = true;
    $("aside").hidden = false;
    grow(false);
    graph.clear();
    scrollTo(0, 0);
  });
  if (me.signal.aborted) return;
  $("#line").style.cssText = "width:4%;opacity:1";
  document.title = (q || "Photo") + " - Sonar";
  try {
    const r = await ask({ ...(photo ? { method: "POST", body: photo } : {}), signal: me.signal }),
      read = r.body.getReader(),
      text = new TextDecoder();
    let rest = "";
    for (;;) {
      const { done, value } = await read.read();
      if (done || me.signal.aborted) break;
      const lines = (rest + text.decode(value, { stream: true })).split("\n");
      rest = lines.pop();
      for (const l of lines) if (l) draw(JSON.parse(l));
    }
  } catch (e) {
    if (e.name !== "AbortError") {
      document.body.classList.remove("busy");
      toast("Sonar isn't running anymore. Open it again with sonar.py.");
    }
  }
}

function draw(e) {
  switch (e.t) {
    case "id":
      id = e.id;
      break;
    case "start":
      now.others = e.others;
      break;
    case "head":
      head(e);
      break;
    case "sub": {
      const s = $("#head .sub");
      s.textContent = e.text;
      s.className = "sub " + (e.tone || "");
      break;
    }
    case "fact":
      now.facts.append(
        el("dt", {}, e.k),
        el(
          "dd",
          {},
          web(e.url) ? el("a", { href: e.url, target: "_blank", rel: "noopener noreferrer" }, e.v) : e.v,
        ),
      );
      break;
    case "wall":
      for (const [n, , h] of e.sites)
        $("#wall").append(
          (now.cells[n] = el(
            "span",
            { title: n },
            img("icon:" + h, "", () => document.createTextNode(n[0])),
          )),
        );
      break;
    case "cell": {
      const c = now.cells[e.site];
      c.className = e.state;
      c.title =
        e.site + (e.state === "yes" ? ": found" : e.state === "no" ? ": not here" : ": not sure, " + e.why);
      break;
    }
    case "hit":
      hit(e);
      break;
    case "teams":
      teams(e);
      break;
    case "list":
      list(e);
      break;
    case "text":
      put(
        el(
          "div",
          { class: "card list" },
          el("h2", {}, e.title),
          el("p", {}, e.body),
          e.by
            ? el(
                "div",
                { class: "note" },
                web(e.url)
                  ? el("a", { href: e.url, target: "_blank", rel: "noopener noreferrer" }, e.by)
                  : e.by,
              )
            : null,
        ),
        e.id === "story",
      );
      break;
    case "no":
      put(el("div", { class: "card list" }, el("h2", {}, e.title), el("p", {}, e.why)), true);
      $("aside").hidden = true;
      break;
    case "map":
      map(e);
      break;
    case "node":
      graph.add(e);
      break;
    case "progress":
      $("#line").style.width = Math.max(4, (100 * e.done) / e.total) + "%";
      break;
    case "fail":
      put(
        el(
          "div",
          { class: "card list" },
          el("h2", {}, e.what),
          el("div", { class: "note" }, "Couldn't get this one: " + e.why + "."),
        ),
      );
      break;
    case "end":
      document.body.classList.remove("busy");
      $("#line").style.cssText = "width:100%;opacity:0";
      if (e.sent)
        $("#head .took")?.replaceChildren(`${e.sent} request${e.sent === 1 ? "" : "s"} in ${e.secs} seconds`);
      break;
  }
}
function head(e) {
  now.at = e.title;
  const old = now.facts,
    big = !!e.pic,
    box = el("div", { class: "face" + (big ? (e.mark ? " mark" : " tall") : e.host ? " logo" : "") });
  if (photo) {
    const u = URL.createObjectURL(photo),
      i = el("img", { src: u, alt: "" });
    box.className = "face tall";
    i.onerror = () => {
      box.className = "face";
      box.replaceChildren(icon("camera"));
    };
    box.append(i);
  } else
    box.append(
      big
        ? img(e.pic, "", () => icon(e.icon))
        : e.host
          ? img("icon:" + e.host, "", () => icon(e.icon))
          : icon(e.icon),
    );
  now.facts = old || el("dl");
  const body = el(
    "div",
    { style: "min-width:0;flex:1" },
    el("h1", {}, e.title),
    el("div", { class: "sub" }, e.sub),
    now.facts,
    el(
      "div",
      { class: "swap" },
      el("span", { class: "took" }),
      photo ? el("button", { class: "chip", onclick: clean }, "Save a clean copy") : null,
      now.others.length ? "Not what you meant?" : null,
      ...now.others.map(([k, n]) =>
        el("button", { class: "chip", onclick: () => run(e.title.replace(/^@/, ""), k) }, n),
      ),
    ),
  );
  $("#head").replaceChildren(box, body);
  if (!$("#q").value) $("#q").value = "";
}
function hit(e) {
  const letter = () => el("span", {}, (e.name || e.site)[0].toUpperCase()),
    facts = e.facts
      .filter(([k]) => k !== "Proved they own")
      .slice(0, 3)
      .map(([k, v]) => `${k} ${v}`)
      .join(", ");
  const a = (now.cards[e.site] = el(
    "a",
    { class: "card hit", href: web(e.url), target: "_blank", rel: "noopener noreferrer" },
    el("div", { class: "pic" }, e.pic ? img(e.pic, "", letter) : letter(), img("icon:" + e.host, "tag")),
    el(
      "div",
      {},
      el("b", {}, e.name || now.at),
      el("div", { class: "site" }, e.site),
      facts ? el("p", { class: "facts" }, facts) : null,
      e.bio ? el("p", {}, e.bio) : null,
    ),
  ));
  $("#hits").append(a);
  const c = now.cells[e.site];
  if (c) {
    const l = el(
      "a",
      {
        class: "yes",
        href: web(e.url),
        target: "_blank",
        rel: "noopener noreferrer",
        title: e.site + ": found",
      },
      ...c.childNodes,
    );
    c.replaceWith(l);
    now.cells[e.site] = l;
  }
}
/** Moves the accounts that match each other to the front, and slides every card to its new spot. */
function teams(e) {
  const all = Object.values(now.cards),
    was = new Map(all.map((c) => [c, c.getBoundingClientRect()])),
    used = new Set(),
    title = (t, s) => $("#hits").append(el("h2", {}, t, el("small", {}, s)));
  for (const t of e.teams) {
    title(t.title, `${t.sites.length} accounts that look like the same owner`);
    for (const s of t.sites)
      if (now.cards[s]) {
        $("#hits").append(now.cards[s]);
        used.add(s);
      }
  }
  const rest = Object.keys(now.cards).filter((s) => !used.has(s));
  if (rest.length) {
    title("Everybody else", "Same username, but it could be anybody");
    for (const s of rest) $("#hits").append(now.cards[s]);
  }
  if (!still)
    for (const c of all) {
      const a = was.get(c),
        b = c.getBoundingClientRect();
      c.style.animation = "none";
      if (a.top < innerHeight || b.top < innerHeight)
        c.animate(
          [{ transform: `translate(${a.left - b.left}px,${a.top - b.top}px)` }, { transform: "none" }],
          { duration: 650, easing: "cubic-bezier(.2,.8,.2,1)" },
        );
    }
  if (e.pic) {
    $("#head .face").replaceChildren(img(e.pic, "", () => icon("user")));
    graph.face(e.pic);
  }
}
function put(c, wide) {
  if (wide) $("#wide").append(c);
  else {
    const [a, b] = $("#cols").children;
    (b.offsetHeight < a.offsetHeight ? b : a).append(c);
  }
}
function list(e) {
  const c = el("div", { class: "card list" + (e.tone ? " tone " + e.tone : "") }, el("h2", {}, e.title)),
    it = e.items;
  if (e.style === "chips" || e.style === "years")
    c.append(el("div", { class: "chips" }, ...it.map((i) => link(i, "chip", i.text))));
  else if (e.style === "checks")
    c.append(
      ...it.map((i) => {
        const s = icon(i.tone === "good" ? "yes" : "no");
        s.classList.add(i.tone);
        return el("div", { class: "check" }, s, i.text);
      }),
    );
  else if (e.style === "plain")
    c.append(el("div", { class: "plain" }, ...it.map((i) => el("div", {}, i.text))));
  else
    c.append(
      el(
        "div",
        { class: "rows" },
        ...it.map((i) =>
          link(
            i,
            "row " + (i.tone || ""),
            i.pic ? img(i.pic, "shot") : el("i"),
            el("span", {}, i.text, i.sub ? el("small", {}, i.sub) : null),
          ),
        ),
      ),
    );
  if (e.note) c.append(el("div", { class: "note" }, e.note));
  if (e.first || e.id === "line") $("#first").append(c);
  else put(c, e.wide || e.style === "years");
}

// ------------------------------------------------------------------ the map
function map(e) {
  let z = e.zoom,
    n,
    x,
    y;
  const box = el("div", { class: "tiles" }),
    lay = el("div"),
    m = $("#map");
  const at = () => {
    n = 2 ** z;
    x = ((e.lon + 180) / 360) * n * 256;
    const s = Math.sin((e.lat * Math.PI) / 180);
    y = (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n * 256;
  };
  at();
  let dx = 0,
    dy = 0;
  const show = () => {
    const w = box.clientWidth || 438,
      h = 230,
      cx = x + dx,
      cy = y + dy,
      want = new Map();
    for (let i = Math.floor((cx - w / 2) / 256); i * 256 < cx + w / 2; i++)
      for (let j = Math.floor((cy - h / 2) / 256); j * 256 < cy + h / 2; j++)
        if (j >= 0 && j < n)
          want.set(`${z}/${((i % n) + n) % n}/${j}`, [i * 256 - cx + w / 2, j * 256 - cy + h / 2]);
    for (const t of [...lay.children]) if (!want.has(t.dataset.t)) t.remove();
    for (const [t, [l, p]] of want) {
      let i = [...lay.children].find((q) => q.dataset.t === t);
      if (!i) {
        i = el("img", { src: pic("tile:" + t), alt: "", "data-t": t });
        i.onerror = () => i.remove();
        lay.append(i);
      }
      i.style.transform = `translate(${l}px,${p}px)`;
    }
    pin.style.transform = `translate(${-dx}px,${-dy}px)`;
  };
  const pin = el("div", { class: "pin" }, e.label ? el("b", {}, e.label) : null),
    zoom = (d) => {
      z = Math.max(2, Math.min(17, z + d));
      dx *= 2 ** d;
      dy *= 2 ** d;
      lay.replaceChildren();
      at();
      show();
    };
  box.append(
    lay,
    pin,
    el(
      "div",
      { class: "zoom" },
      el("button", { title: "Zoom in", onclick: () => zoom(1) }, "+"),
      el("button", { title: "Zoom out", onclick: () => zoom(-1) }, "−"),
    ),
    el("span", { class: "osm" }, "© OpenStreetMap"),
  );
  let grab = null;
  box.onpointerdown = (p) => {
    if (p.target.closest("button")) return;
    grab = [p.clientX + dx, p.clientY + dy];
    box.setPointerCapture(p.pointerId);
  };
  box.onpointermove = (p) => {
    if (grab) {
      dx = grab[0] - p.clientX;
      dy = grab[1] - p.clientY;
      show();
    }
  };
  box.onpointerup = box.onpointercancel = () => (grab = null);
  m.replaceChildren(box, el("div", { class: "note" }, e.note));
  m.hidden = false;
  show();
}

// ------------------------------------------------------------------ how it connects
const graph = (() => {
  const c = $("#web canvas"),
    g = c.getContext("2d");
  let all = [],
    over = null,
    tick = 0,
    w = 0,
    h = 0;
  const size = () => {
    const d = devicePixelRatio || 1;
    w = c.clientWidth;
    h = c.clientHeight;
    if (c.width !== Math.round(w * d) || c.height !== Math.round(h * d)) {
      c.width = Math.round(w * d);
      c.height = Math.round(h * d);
    }
    g.setTransform(d, 0, 0, d, 0, 0);
  };
  /** Every dot gets its own seat: kinds sit together, and big crowds spread over three rings. */
  function seats() {
    const me = all[0];
    if (!me) return;
    size();
    me.tx = w / 2;
    me.ty = h / 2;
    const outer = all.filter((n) => n.up && n.up !== me),
      ring = all.filter((n) => n.up === me).sort((a, b) => a.group.localeCompare(b.group)),
      k = ring.length,
      far = Math.min(w, h) / 2 - (k > 16 ? 26 : 44),
      rows = k > 28 ? 3 : k > 13 ? 2 : 1;
    ring.forEach((n, i) => {
      const a = -Math.PI / 2 + (i / k) * Math.PI * 2,
        r = far * (rows === 1 ? (k > 9 && i % 2 ? 0.62 : 0.92) : 1 - (i % rows) * (rows === 3 ? 0.27 : 0.34));
      n.a = a;
      n.tx = w / 2 + Math.cos(a) * r * Math.min(1.25, w / h > 1.3 ? 1.5 : 1.02);
      n.ty = h / 2 + Math.sin(a) * r;
    });
    outer.forEach((n, i) => {
      const a = (n.up.a || 0) + ((i % 3) - 1) * 0.32;
      n.a = a;
      n.tx = Math.max(24, Math.min(w - 24, n.up.tx + Math.cos(a) * 46));
      n.ty = Math.max(24, Math.min(h - 24, n.up.ty + Math.sin(a) * 46));
    });
    wake();
  }
  const wake = () => {
    if (!tick) tick = requestAnimationFrame(step);
  };
  function step() {
    tick = 0;
    let busy = false;
    for (const n of all) {
      const q = still ? 1 : 0.14;
      n.x += (n.tx - n.x) * q;
      n.y += (n.ty - n.y) * q;
      n.s += (1 - n.s) * q;
      if (Math.abs(n.tx - n.x) + Math.abs(n.ty - n.y) > 0.3 || n.s < 0.99) busy = true;
    }
    size();
    g.clearRect(0, 0, w, h);
    g.lineWidth = 1.4;
    for (const n of all)
      if (n.up) {
        const on = over && (over === n || (over === n.up && over !== all[0]));
        g.strokeStyle = on ? COLOR[n.group] || "#9BA3AE" : "#2A2F38";
        g.beginPath();
        g.moveTo(n.up.x, n.up.y);
        g.lineTo(n.x, n.y);
        g.stroke();
      }
    const few = all.length <= 15;
    for (const n of [...all].reverse()) {
      const col = COLOR[n.group] || "#9BA3AE",
        r = (n === all[0] ? 30 : few ? 15 : 13) * n.s * (n === over ? 1.2 : 1);
      g.beginPath();
      g.arc(n.x, n.y, Math.max(0, r), 0, 7);
      g.fillStyle = n === all[0] ? "#7CC6FF" : "#1D2026";
      g.fill();
      g.lineWidth = 2;
      g.strokeStyle = col;
      g.stroke();
      if (n.img?.naturalWidth) {
        g.save();
        const i = n === all[0] ? r - 1 : r * 0.62;
        g.beginPath();
        g.arc(n.x, n.y, Math.max(0, i), 0, 7);
        g.clip();
        const s = Math.min(n.img.naturalWidth, n.img.naturalHeight);
        g.drawImage(n.img, (n.img.naturalWidth - s) / 2, 0, s, s, n.x - i, n.y - i, i * 2, i * 2);
        g.restore();
      } else if (n !== all[0]) {
        g.fillStyle = col;
        g.beginPath();
        g.arc(n.x, n.y, 4 * n.s, 0, 7);
        g.fill();
      }
      if (few && n !== over && n !== all[0]) word(n, r, false);
    }
    if (over) word(over, 17, true);
    else if (all[0] && !all[0].img?.naturalWidth) word(all[0], 30, false);
    if (busy) wake();
  }
  function word(n, r, hot) {
    g.font = `${hot ? 650 : 500} ${hot ? 15 : 13}px "Segoe UI", sans-serif`;
    const t = n.label.length > 26 ? n.label.slice(0, 24) + "..." : n.label,
      m = g.measureText(t).width,
      x = Math.max(m / 2 + 9, Math.min(w - m / 2 - 9, n.x)),
      y = n.y + r + 16 > h - 6 ? n.y - r - 12 : n.y + r + 15;
    g.fillStyle = hot ? "#F3F5F7" : "#14161AE0";
    g.beginPath();
    g.roundRect(x - m / 2 - 7, y - 11, m + 14, 22, 7);
    g.fill();
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillStyle = hot ? "#0A0B0D" : "#C9CFD7";
    g.fillText(t, x, y);
  }
  const find = (e) => {
    const b = c.getBoundingClientRect(),
      x = e.clientX - b.left,
      y = e.clientY - b.top;
    let best = null,
      d = 20;
    for (const n of all) {
      const q = Math.hypot(n.x - x, n.y - y) - (n === all[0] ? 14 : 0);
      if (q < d) {
        d = q;
        best = n;
      }
    }
    return best;
  };
  c.onpointermove = (e) => {
    const n = find(e);
    if (n !== over) {
      over = n;
      c.style.cursor = n && (n.q || n.url) ? "pointer" : "";
      wake();
    }
  };
  c.onpointerleave = () => {
    over = null;
    wake();
  };
  c.onclick = (e) => {
    const n = find(e);
    if (n?.q) run(n.q);
    else if (web(n?.url)) open(n.url, "_blank", "noopener,noreferrer");
  };
  addEventListener("resize", () => all.length && seats());
  return {
    face(u) {
      if (all[0]) {
        all[0].img = new Image();
        all[0].img.onload = wake;
        all[0].img.src = pic(u);
      }
    },
    clear() {
      all = [];
      over = null;
      $("#key").replaceChildren();
      wake();
    },
    seats,
    add(e) {
      if (all.some((n) => n.id === e.id)) return;
      size();
      const up = all.find((n) => n.id === e.to) || (all.length ? all[0] : null),
        n = { ...e, up, x: up?.x ?? w / 2, y: up?.y ?? h / 2, s: 0 };
      if (e.pic) {
        n.img = new Image();
        n.img.onload = wake;
        n.img.src = pic(e.pic);
      }
      all.push(n);
      if (up && ![...$("#key").children].some((k) => k.textContent === e.group))
        $("#key").append(el("span", { style: `--c:${COLOR[e.group] || "#9BA3AE"}` }, e.group));
      seats();
    },
  };
})();

// ------------------------------------------------------------------ buttons
async function clean() {
  const r = await fetch(api("/clean", { id }), { method: "POST" })
    .then((r) => r.json())
    .catch(() => ({ error: "That didn't work." }));
  toast(r.error || "Saved to " + r.path);
}
$("#bar").onsubmit = (e) => {
  e.preventDefault();
  run($("#q").value);
};
$("#logo").onclick = () => home();
$("#cam").onclick = () => $("#file").click();
$("#file").onchange = (e) => {
  check(e.target.files[0]);
  e.target.value = "";
};
$("#copy").onclick = async () => {
  const r = await fetch(api("/report", { id }), { method: "POST" }).then((r) => r.json());
  await navigator.clipboard.writeText(r.text);
  toast("Copied. You can paste it anywhere.");
};
$("#save").onclick = async () => {
  const r = await fetch(api("/report", { id, save: 1 }), { method: "POST" }).then((r) => r.json());
  toast("Saved to " + r.path);
};
function grow(on) {
  $("#web").classList.toggle("big", on);
  $("#grow").textContent = on ? "Smaller" : "Bigger";
  graph.seats();
}
$("#grow").onclick = () => grow(!$("#web").classList.contains("big"));
addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if ($("#web").classList.contains("big")) $("#grow").click();
    else if (!$("#result").hidden) home();
  } else if (e.key === "/" && document.activeElement !== $("#q")) {
    e.preventDefault();
    $("#q").select();
  }
});
let inside = 0;
addEventListener("dragenter", (e) => {
  e.preventDefault();
  if (e.dataTransfer?.types.includes("Files")) {
    inside++;
    document.body.classList.add("over");
  }
});
addEventListener("dragleave", () => {
  if (--inside <= 0) {
    inside = 0;
    document.body.classList.remove("over");
  }
});
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", (e) => {
  e.preventDefault();
  inside = 0;
  document.body.classList.remove("over");
  check(e.dataTransfer?.files[0]);
});
addEventListener("paste", (e) => {
  const f = [...(e.clipboardData?.files || [])][0];
  if (f) {
    e.preventDefault();
    check(f);
  }
});
addEventListener("popstate", () => {
  const p = new URLSearchParams(location.search);
  p.get("q") ? run(p.get("q"), p.get("as") || "", false) : home(false);
});
new WebSocket(`ws://${location.host}${api("/live")}`);
const first = new URLSearchParams(location.search);
if (first.get("q")) run(first.get("q"), first.get("as") || "", false);
else {
  lately();
  $("#q").focus();
}
