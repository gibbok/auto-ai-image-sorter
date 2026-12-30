"use strict";
const $ = (selector) => document.querySelector(selector);
const view = $("#view"),
  dialog = $("dialog");
const reduce = matchMedia("(prefers-reduced-motion: reduce)");
let data, all, selected, ranked, cats, scope;
const format = (n) => n.toLocaleString();
const thumb = (p) => "thumbnails/" + p.id + ".webp";
const statusOf = (p) => (p.export ? "Selected" : p.similarTo ? "Similar" : "Outside quota");
const label = (p) => p.export || p.file;
const topScore = (a, b) => b.score - a.score;
function add(parent, tag, text = "", cls = "") {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  parent.append(node);
  return node;
}
const box = (parent, cls = "") => add(parent, "div", "", cls);
function button(parent, text, action, cls = "") {
  const b = add(parent, "button", text, cls);
  b.onclick = action;
  return b;
}
function select(parent, title, labels, change) {
  const el = add(parent, "select");
  el.setAttribute("aria-label", title);
  labels.forEach((v, i) => el.add(new Option(v, i)));
  el.onchange = () => change(el.selectedIndex);
  return el;
}
function picture(parent, p) {
  const img = add(parent, "img");
  img.alt = label(p);
  img.loading = "lazy";
  img.src = thumb(p);
  return img;
}
function bar(parent, percent) {
  box(box(parent, "track")).style.width = percent + "%";
}
function tile(parent, p, list, index) {
  const el = button(parent, "", () => show(list, index), "tile");
  picture(el, p);
  add(el, "span", Math.round(p.score) + "/100", "tag");
  add(el, "span", label(p), "name").title = label(p);
  add(
    el,
    "small",
    p.day + " · " + (p.export ? (p.folder === "." ? "Source folder" : p.folder) : statusOf(p)),
  );
  return el;
}
function strip(parent, list) {
  const row = box(parent, "strip");
  list.forEach((p, i) => tile(row, p, list, i));
}
function heading(parent, title, cls = "panel") {
  const section = box(parent, cls);
  add(section, "h2", title);
  return section;
}
function observe(node, callback) {
  const observer = new ResizeObserver(callback);
  observer.observe(node);
  scope.signal.addEventListener("abort", () => observer.disconnect());
}
function canvas(parent, height) {
  const el = add(parent, "canvas");
  el.style.height = height + "px";
  el.style.width = "100%";
  return el;
}
function context(el) {
  const scale = Math.min(2, window.devicePixelRatio || 1);
  const w = el.clientWidth,
    h = el.clientHeight;
  el.width = w * scale;
  el.height = h * scale;
  const c = el.getContext("2d");
  c.scale(scale, scale);
  c.font = "12px system-ui";
  c.fillStyle = "#49625b";
  return [c, w, h];
}
function animate(duration, draw) {
  const signal = scope.signal,
    start = performance.now();
  function frame(t) {
    if (signal.aborted) return;
    const step = reduce.matches || document.hidden ? 1 : Math.min(1, (t - start) / duration);
    draw(Math.max(0, step));
    if (step < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}
function visit(name, photo) {
  scope?.abort();
  scope = new AbortController();
  view.replaceChildren();
  for (const b of $("nav").children) {
    if (b.textContent === name) {
      b.setAttribute("aria-current", "page");
      b.scrollIntoView({ block: "nearest", inline: "nearest" });
    } else b.removeAttribute("aria-current");
  }
  views[name](photo);
  window.scrollTo(0, 0);
}
function boot(report) {
  data = report;
  cats = data.categories;
  all = data.photos.map((p, id) => ({ ...p, id, filtered: [] }));
  for (const p of all) if (p.similarTo) all[p.similarTo[0]].filtered.push([p.id, p.similarTo[1]]);
  for (const p of all) p.filtered.sort((a, b) => b[1] - a[1]);
  selected = data.selected.map((i) => all[i]);
  ranked = selected.slice().sort(topScore);
  document.title = $("#title").textContent = data.title;
  $("#date").textContent = data.created;
  const stats = [
    ["Selected", selected.length],
    ["Analyzed", all.length],
    ["Similar shots", data.similar],
    ["Skipped", data.skipped],
  ];
  const numbers = stats.map(([name]) => {
    const el = box($("#metrics"));
    const num = add(el, "span", "0", "number");
    add(el, "small", name);
    return num;
  });
  const paths = [
    "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "M12 2l10 7-4 12H6L2 9z M12 7l5 4-2 6H9l-2-6z",
    "M3 4h18v16H3z M3 17l6-6 4 4 3-3 5 5 M15 8h1",
    "M12 2l2 8 8 2-8 2-2 8-2-8-8-2 8-2z M4 3v4 M2 5h4",
    "M14 12a6 6 0 1 1-12 0 6 6 0 1 1 12 0 M22 12a6 6 0 1 1-12 0 6 6 0 1 1 12 0",
    "M4 20V9 M12 20V3 M20 20v-6",
    "M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16",
  ];
  Object.keys(views).forEach((name, i) => {
    const b = button($("nav"), name, () => visit(name));
    b.insertAdjacentHTML(
      "afterbegin",
      '<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="' +
        paths[i] +
        '"/></svg>',
    );
  });
  add(
    $("footer"),
    "span",
    "Target " +
      data.target +
      " · Similarity cutoff " +
      data.cutoff +
      " · Selection and export " +
      data.seconds.toFixed(1) +
      " s",
  );
  add($("footer"), "span", "MobileCLIP-S0 · Processed locally");
  visit("Overview");
  // Header counts outlive the overview. Finish them if navigation interrupts the animation.
  scope.signal.addEventListener("abort", () => {
    numbers.forEach((node, i) => (node.textContent = format(stats[i][1])));
  });
  animate(620, (t) =>
    numbers.forEach((node, i) => (node.textContent = format(Math.round(stats[i][1] * (1 - (1 - t) ** 3))))),
  );
}

// One reusable viewer, including for unselected photos reached from the map.
let list = [],
  current = 0,
  slideTimer;
function stop() {
  clearInterval(slideTimer);
  slideTimer = null;
  $("#play").textContent = "Play";
}
function show(items, index) {
  list = items;
  current = (index + list.length) % list.length;
  const p = list[current],
    panel = $("article");
  panel.replaceChildren();
  $("#position").textContent = current + 1 + " / " + list.length;
  $("#large").src = thumb(p);
  $("#large").alt = label(p);
  add(panel, "div", statusOf(p) + " · " + p.score + " / 100", "label");
  add(panel, "h3", label(p));
  add(panel, "p", p.day + " · " + (p.folder === "." ? "Source folder" : p.folder));
  cats.forEach((cat, i) => {
    const row = box(panel, "row");
    add(row, "span", cat.name);
    add(row, "span", p.ranks[i]);
    bar(panel, p.ranks[i]);
    add(panel, "small", "Closest positive prompt · “" + cat.positive[p.matches[i]] + "”");
  });
  const actions = box(panel, "row");
  if (p.export) {
    const link = add(actions, "a", "Open full resolution ↗");
    link.href = "original/" + p.id;
    link.target = "_blank";
    link.rel = "noopener";
  } else add(panel, "p", "This is a small center crop used for analysis.");
  if (p.similarTo || p.nearest?.length || p.filtered.length)
    button(
      actions,
      "Compare similar photos",
      () => {
        dialog.close();
        visit("Similarity", p);
      },
      "primary",
    );
  for (const id of ["#prev", "#next", "#play"]) $(id).disabled = list.length < 2;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
}
$("#next").onclick = () => show(list, current + 1);
$("#prev").onclick = () => show(list, current - 1);
$("#play").onclick = () => {
  if (slideTimer) return stop();
  $("#play").textContent = "Pause";
  slideTimer = setInterval(() => show(list, current + 1), 3500);
};
$("#close").onclick = () => dialog.close();
dialog.onkeydown = (e) => {
  if (e.key === "ArrowRight") show(list, current + 1);
  if (e.key === "ArrowLeft") show(list, current - 1);
};
dialog.onclose = () => {
  stop();
  $("#large").removeAttribute("src");
  $("article").replaceChildren();
  list = [];
  if (document.fullscreenElement) document.exitFullscreen();
};
$("#expand").hidden = !document.fullscreenEnabled;
$("#expand").onclick = () =>
  document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
document.onfullscreenchange = () =>
  ($("#expand").textContent = document.fullscreenElement ? "Exit full screen" : "Full screen");
document.onvisibilitychange = () => {
  if (document.hidden) stop();
};

function overview() {
  const row = box(view, "split");
  const panel = box(row, "dark"),
    head = box(panel, "row");
  add(head, "h2", "Before & after");
  button(head, "Browse gallery →", () => visit("Gallery"));
  // Include both outcomes even for very selective runs. Only the overlay changes.
  const excluded = all.filter((p) => !p.export);
  const count = Math.min(12, all.length);
  const kept = Math.min(selected.length, Math.max(Math.floor(count / 2), count - excluded.length));
  function spread(items, size) {
    return Array.from({ length: size }, (_, i) => items[Math.floor((i * items.length) / size)]);
  }
  const sample = [...spread(selected, kept), ...spread(excluded, count - kept)].sort((a, b) => a.id - b.id);

  const labels = box(panel, "row comparison-labels");
  button(labels, "Before · Original", () => setSplit(100));
  button(labels, "After · Selected ✓", () => setSplit(0));
  const stage = box(panel);
  stage.id = "montage";
  const columns = Math.min(count, Math.ceil(Math.sqrt(count * 1.3)));
  stage.style.setProperty("--columns", columns);
  stage.style.setProperty("--rows", Math.ceil(count / columns));
  const before = box(stage, "mosaic");
  const after = box(stage, "mosaic after");
  after.setAttribute("aria-hidden", "true");
  for (const p of sample) {
    const original = picture(before, p);
    original.alt = label(p) + (p.export ? ", selected" : ", not selected");
    if (p.export) picture(box(after, "pick"), p);
    else picture(after, p).className = "dimmed";
  }
  box(stage, "divider");
  const slider = add(stage, "input");
  slider.type = "range";
  slider.setAttribute("aria-label", "Before and after split");
  let interacting = false;
  function setSplit(value) {
    interacting = true;
    slider.value = value;
    updateSplit();
  }
  function updateSplit() {
    stage.style.setProperty("--pos", slider.value + "%");
    slider.setAttribute(
      "aria-valuetext",
      slider.value + "% original, " + (100 - slider.value) + "% selection",
    );
  }
  slider.onpointerdown = () => (interacting = true);
  slider.oninput = () => setSplit(slider.value);
  updateSplit();
  animate(1100, (t) => {
    if (interacting) return;
    slider.value = 25 + 75 * (1 - t) ** 3;
    updateSplit();
  });
  const caption =
    kept === count
      ? "Every photo was selected. Drag to reveal the green checkmarks."
      : "Drag left to reveal the picks in green. Unselected photos fade to gray.";
  add(panel, "p", caption + " Sample of " + count + ".");
  const summary = heading(row, "Selection funnel");
  const funnel = box(summary, "funnel"),
    total = all.length + data.skipped;
  for (const [key, n] of [
    ["Files found", total],
    ["Readable photos", all.length],
    ["Distinct shots", all.length - data.similar],
    ["Selected", selected.length],
  ]) {
    const el = box(funnel),
      line = box(el, "row");
    add(line, "span", key);
    add(line, "b", format(n));
    bar(el, (100 * n) / total);
  }
  const title = box(summary, "row");
  add(title, "h3", "Color palette");
  const hex = add(title, "small", "Selected photos");
  const swatches = box(summary, "swatches");
  for (const [color, n] of data.palette) {
    const chip = button(swatches, "", () => (hex.textContent = color));
    chip.title = color;
    chip.setAttribute("aria-label", color);
    chip.style.background = color;
    chip.style.flex = n;
  }
  const top = heading(view, "Highest scores");
  strip(top, ranked.slice(0, 6));
}

function gallery() {
  const tools = box(view, "row"),
    count = add(tools, "h2"),
    controls = box(tools, "controls");
  const filter = add(controls, "input");
  filter.type = "search";
  filter.placeholder = "File or folder";
  filter.setAttribute("aria-label", "Filter by filename or folder");
  const order = select(
    controls,
    "Sort photos",
    ["Chronological", "Highest score", ...cats.map((c) => "Highest " + c.name)],
    refresh,
  );
  const size = select(controls, "Tile size", ["Medium", "Small", "Large"], refresh);
  const play = button(
    controls,
    "Slideshow",
    () => {
      show(items, 0);
      if (items.length > 1) $("#play").click();
    },
    "primary",
  );
  const gallery = box(view);
  gallery.id = "gallery";
  gallery.tabIndex = 0;
  const spacer = box(gallery),
    pool = new Map();
  let items = [],
    lastWidth = 0;
  function paint() {
    const w = gallery.clientWidth;
    if (!w || !gallery.isConnected) return;
    const cols = Math.max(1, Math.min(8, Math.floor(w / [240, 160, 340][size.selectedIndex])));
    const width = (w - 14 * (cols - 1)) / cols,
      height = Math.floor(width * 0.7),
      pitch = height + 78;
    if (lastWidth !== w) {
      for (const node of pool.values()) node.remove();
      pool.clear();
      lastWidth = w;
    }
    spacer.style.height = Math.ceil(items.length / cols) * pitch + "px";
    const start = Math.max(0, Math.floor(gallery.scrollTop / pitch) - 1) * cols;
    const end = Math.min(
      items.length,
      (Math.ceil((gallery.scrollTop + gallery.clientHeight) / pitch) + 1) * cols,
    );
    for (const [i, node] of pool)
      if (i < start || i >= end) {
        node.remove();
        pool.delete(i);
      }
    for (let i = start; i < end; i++)
      if (!pool.has(i)) {
        const node = tile(gallery, items[i], items, i);
        pool.set(i, node);
        node.style.width = width + "px";
        node.style.left = (i % cols) * (width + 14) + "px";
        node.style.top = Math.floor(i / cols) * pitch + "px";
        node.querySelector("img").style.height = height + "px";
      }
  }
  function refresh() {
    const query = filter.value.toLowerCase();
    items = selected.filter((p) => (p.folder + "/" + p.export).toLowerCase().includes(query));
    const i = order.selectedIndex;
    if (i) items.sort(i === 1 ? topScore : (a, b) => b.ranks[i - 2] - a.ranks[i - 2]);
    play.disabled = !items.length;
    count.textContent = items.length ? format(items.length) + " selected" : "No matches";
    lastWidth = 0;
    gallery.scrollTop = 0;
    paint();
  }
  filter.oninput = refresh;
  gallery.onscroll = paint;
  observe(gallery, paint);
  refresh();
}

function galaxy() {
  const panel = box(view, "dark"),
    head = box(panel, "row");
  add(head, "h2", "Photo galaxy");
  const controls = box(head, "controls"),
    phase = add(controls, "small");
  const holder = box(panel, "space"),
    el = canvas(holder, Math.max(350, Math.min(innerHeight * 0.55, 680)));
  el.setAttribute("aria-label", "Photo projection. Drag to pan, scroll to zoom, click a point for details.");
  const tip = box(holder, "tip");
  tip.hidden = true;
  const key = box(panel, "controls");
  for (const [text, color] of [
    ["Selected", "#cfff96"],
    ["Similar", "#ffb47c"],
    ["Outside quota", "#a0bcb8"],
  ]) {
    add(key, "span", "", "key").style.background = color;
    add(key, "small", text);
  }
  add(
    panel,
    "p",
    "Each point represents one photo. Nearby points may look alike. This 2D projection is approximate. Drag to pan, scroll to zoom and select a point to inspect it.",
  );
  const order = all.slice().sort((a, b) => Number(!!a.export) - Number(!!b.export));
  let scale = 1,
    dx = 0,
    dy = 0,
    drag,
    hover,
    progress = 0,
    ctx,
    w,
    h;
  const x = (p) => w / 2 + dx + p.xy[0] * w * 0.45 * scale,
    y = (p) => h / 2 + dy + p.xy[1] * h * 0.44 * scale;
  const opacity = (p) =>
    p.export ? 1 : Math.max(0.035, 1 - Math.max(0, progress - (p.similarTo ? 0 : 0.5)) * 2);
  // Thumbnail sprites are limited to a small visible set, even after repeated zooms.
  const sprites = new Map();
  function paint() {
    if (!ctx || !el.isConnected || w < 64 || !h) return;
    ctx.clearRect(0, 0, w, h);
    if (hover) {
      ctx.strokeStyle = "#c9ef9a65";
      ctx.setLineDash([3, 5]);
      for (const [id] of [...(hover.nearest || []), ...hover.filtered.slice(0, 5)]) {
        ctx.beginPath();
        ctx.moveTo(x(hover), y(hover));
        ctx.lineTo(x(all[id]), y(all[id]));
        ctx.stroke();
      }
      ctx.setLineDash([]);
    }
    const showImages = selected.length <= 24 || scale >= 5;
    let shown = 0;
    for (const p of order) {
      const px = x(p),
        py = y(p);
      if (px < 0 || px > w || py < 0 || py > h) continue;
      const sprite = showImages && p.export && shown++ < 24;
      const r = sprite ? Math.min(23, w / 24) : p === hover ? 8 : p.export ? 4 : 2.6;
      ctx.globalAlpha = opacity(p);
      if (p.export) {
        ctx.fillStyle = "#ccff9f28";
        ctx.beginPath();
        ctx.arc(px, py, r + (sprite ? 4 : r), 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.fillStyle = p === hover ? "white" : p.export ? "#ccff9f" : p.similarTo ? "#ffb47c" : "#a0bcb89c";
      ctx.beginPath();
      ctx.arc(px, py, r, 0, Math.PI * 2);
      ctx.fill();
      if (sprite) {
        let img = sprites.get(p);
        if (!img) {
          if (sprites.size >= 32) sprites.delete(sprites.keys().next().value);
          img = new Image();
          sprites.set(p, img);
          img.onload = () => {
            if (el.isConnected && sprites.get(p) === img) paint();
          };
          img.src = thumb(p);
        }
        if (img.naturalWidth) {
          const side = Math.min(img.naturalWidth, img.naturalHeight);
          ctx.save();
          ctx.beginPath();
          ctx.arc(px, py, r - 2, 0, Math.PI * 2);
          ctx.clip();
          ctx.drawImage(
            img,
            (img.naturalWidth - side) / 2,
            (img.naturalHeight - side) / 2,
            side,
            side,
            px - r,
            py - r,
            2 * r,
            2 * r,
          );
          ctx.restore();
        }
      }
    }
    ctx.globalAlpha = 1;
  }
  function zoom(mult, px = w / 2, py = h / 2) {
    const next = Math.max(1, Math.min(40, scale * mult));
    dx = px - w / 2 - ((px - w / 2 - dx) * next) / scale;
    dy = py - h / 2 - ((py - h / 2 - dy) * next) / scale;
    scale = next;
    tip.hidden = true;
    paint();
  }
  button(controls, "−", () => zoom(0.7));
  button(controls, "+", () => zoom(1.45));
  button(controls, "Reset", () => {
    scale = 1;
    dx = dy = progress = 0;
    phase.textContent = "";
    paint();
  });
  const replay = button(
    controls,
    "Replay selection",
    () => {
      replay.disabled = true;
      tip.hidden = true;
      animate(4600, (t) => {
        progress = Math.min(1, t * 1.35);
        phase.textContent =
          t < 0.37 ? "Filter similar shots" : t < 0.75 ? "Balance folders" : selected.length + " selected";
        if (t === 1) {
          progress = 0;
          replay.disabled = false;
          phase.textContent = "";
        }
        paint();
      });
    },
    "primary",
  );
  observe(el, () => {
    [ctx, w, h] = context(el);
    paint();
  });
  function closest(e) {
    let result = null,
      best = 24 ** 2;
    for (const p of order) {
      const distance = (x(p) - e.offsetX) ** 2 + (y(p) - e.offsetY) ** 2;
      if (distance <= best && (distance <= 14 ** 2 || sprites.has(p)) && opacity(p) > 0.2) {
        result = p;
        best = distance;
      }
    }
    return result;
  }
  el.onwheel = (e) => {
    e.preventDefault();
    zoom(Math.exp(-e.deltaY * 0.002), e.offsetX, e.offsetY);
  };
  el.onpointerdown = (e) => {
    el.setPointerCapture(e.pointerId);
    drag = [e.clientX, e.clientY, dx, dy];
    tip.hidden = true;
  };
  el.onpointermove = (e) => {
    if (drag) {
      dx = drag[2] + e.clientX - drag[0];
      dy = drag[3] + e.clientY - drag[1];
      paint();
      return;
    }
    const p = closest(e);
    if (p === hover) return;
    hover = p;
    paint();
    tip.hidden = !p;
    el.style.cursor = p ? "pointer" : "grab";
    if (!p) return;
    tip.replaceChildren();
    picture(tip, p);
    add(tip, "div", label(p), "name");
    add(tip, "div", statusOf(p) + " · " + p.score);
    tip.style.left = Math.max(0, Math.min(w - 155, x(p) + 14)) + "px";
    tip.style.top = Math.max(0, Math.min(h - 170, y(p) - 85)) + "px";
  };
  el.onpointerup = (e) => {
    if (drag && Math.hypot(e.clientX - drag[0], e.clientY - drag[1]) < 5) {
      const p = closest(e);
      if (p) show(all, p.id);
    }
    drag = null;
  };
  el.onpointercancel = () => (drag = null);
  el.onpointerleave = () => {
    hover = null;
    tip.hidden = true;
    paint();
  };
}

function similarity(initial) {
  const panel = box(view, "dark"),
    head = box(panel, "row");
  add(head, "h2", "Similarity explorer");
  const controls = box(head, "controls");
  const first = selected.find((p) => p.filtered.length) || selected[0];
  let focus = initial?.similarTo ? all[initial.similarTo[0]] : initial || first;
  const prev = button(controls, "←", () => step(-1)),
    name = add(controls, "span"),
    next = button(controls, "→", () => step(1));
  prev.disabled = next.disabled = selected.length === 1;
  const body = box(panel, "two"),
    orbit = box(body, "orbit"),
    compare = box(body);
  const caption = add(
    panel,
    "p",
    "Choose a circle to compare it with the center. Orange outlines mark filtered shots. Use the gallery to explore a specific selection.",
  );
  function step(delta) {
    const index = selected.indexOf(focus);
    focus = selected[(index + delta + selected.length) % selected.length];
    draw();
  }
  function draw() {
    name.textContent = label(focus);
    name.className = "name";
    name.style.maxWidth = "45vw";
    orbit.replaceChildren();
    compare.replaceChildren();
    const pairs = [...focus.filtered.slice(0, 3), ...(focus.nearest || [])].slice(0, 6);
    if (initial?.similarTo && !pairs.some(([i]) => i === initial.id))
      pairs.unshift([initial.id, initial.similarTo[1]]);
    pairs.length = Math.min(6, pairs.length);
    if (!pairs.length) {
      caption.textContent = "This selection has no other photos to compare.";
      return;
    }
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 540 300");
    orbit.append(svg);
    function shape(tag, attrs) {
      const node = document.createElementNS(svg.namespaceURI, tag);
      for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
      svg.append(node);
      return node;
    }
    for (const r of [0.65, 1, 1.22]) shape("ellipse", { cx: 270, cy: 150, rx: 216 * r, ry: 118 * r });
    function node(p, x, y, action, cls) {
      const b = button(orbit, "", action, cls);
      b.style.left = x / 5.4 + "%";
      b.style.top = y / 3 + "%";
      picture(b, p);
      b.title = label(p);
      return b;
    }
    node(focus, 270, 150, () => show([focus], 0), "center");
    const nodes = pairs.map(([id, value], i) => {
      const a = (i * 2 * Math.PI) / pairs.length,
        x = 270 + 216 * Math.cos(a),
        y = 150 + 118 * Math.sin(a);
      const line = shape("line", { x1: 270, y1: 150, x2: x, y2: y });
      const b = node(all[id], x, y, () => choose(i), all[id].similarTo ? "filtered" : "");
      b.style.animationDelay = i * 40 + "ms";
      add(b, "span", value.toFixed(2));
      return [line, b];
    });
    function choose(i) {
      nodes.forEach((els, j) => els.forEach((el) => el.classList.toggle("active", i === j)));
      compare.replaceChildren();
      const [id, value] = pairs[i],
        other = all[id];
      const row = box(compare, "two pair");
      for (const p of [focus, other]) {
        const col = box(row);
        picture(col, p);
        add(col, "div", label(p), "name").title = p.folder + "/" + p.file;
        add(col, "small", statusOf(p) + " · " + p.score + "/100");
      }
      const line = box(compare, "row");
      add(line, "span", "Cosine similarity", "label");
      add(line, "b", value.toFixed(4), "accent");
      add(
        compare,
        "p",
        other.similarTo
          ? "At or above the " + data.cutoff + " cutoff. The first shot ranked earlier."
          : "Below the " + data.cutoff + " cutoff. Both photos were selected.",
      );
    }
    choose(
      Math.max(
        0,
        pairs.findIndex(([i]) => i === initial?.id),
      ),
    );
    initial = null;
  }
  draw();
  const matches = selected
    .filter((p) => p.filtered.length)
    .sort((a, b) => b.filtered.length - a.filtered.length);
  if (matches.length) {
    const below = heading(view, "Similar shots");
    add(below, "p", "Selections with the most filtered matches. Choose one to compare.");
    const row = box(below, "strip");
    for (const p of matches.slice(0, 6)) {
      const b = button(
        row,
        "",
        () => {
          focus = p;
          draw();
          panel.scrollIntoView({ block: "center" });
        },
        "tile",
      );
      picture(b, p);
      add(b, "span", p.filtered.length + " filtered", "tag");
      add(b, "div", label(p), "name");
    }
  }
}

function plot(parent, draw, height = 245) {
  const el = canvas(box(parent, "chart"), height);
  el.redraw = () => draw(...context(el));
  observe(el, el.redraw);
  return el;
}
function histogram(parent, bins, titles, stacked = false) {
  const el = plot(parent, (c, w, h) => {
    const max = Math.max(1, ...bins.map(([a, b]) => (stacked ? a + b : Math.max(a, b))));
    const step = (w - 42) / bins.length;
    const ticks = Math.min(4, max);
    for (let i = 0; i <= ticks; i++) {
      const tick = Math.round((max * (ticks - i)) / ticks);
      const y = h - 28 - ((h - 40) * tick) / max;
      c.fillStyle = "#e7eae6";
      c.fillRect(38, y, w - 38, 1);
      c.fillStyle = "#607269";
      c.fillText(format(tick), 0, y + 3, 34);
    }
    bins.forEach(([a, b], i) => {
      const x = 38 + i * step,
        unit = (h - 40) / max;
      c.fillStyle = "#bbc9c6";
      c.fillRect(x, h - 28 - b * unit, step * (stacked ? 0.82 : 0.4), b * unit);
      c.fillStyle = "#167657";
      c.fillRect(
        x + (stacked ? 0 : step * 0.41),
        h - 28 - (a + (stacked ? b : 0)) * unit,
        step * (stacked ? 0.82 : 0.4),
        a * unit,
      );
      if (i % Math.ceil((stacked ? 86 : 44) / step) === 0 && x + c.measureText(titles[i]).width < w) {
        c.fillStyle = "#4b635b";
        c.fillText(titles[i], x, h - 7);
      }
    });
  });
  const note = add(parent, "p", "Green · Selected      /      Gray · Not selected");
  el.onpointermove = (e) => {
    const i = Math.floor(((e.offsetX - 38) / (el.clientWidth - 42)) * bins.length);
    if (bins[i])
      note.textContent = titles[i] + " · " + bins[i][0] + " selected · " + bins[i][1] + " not selected";
  };
  return el;
}
function drawProfile(c, w, h, values, reference) {
  const n = cats.length;
  if (n < 3) {
    values.forEach((v, j) => {
      c.fillStyle = "#264b40";
      c.fillText(cats[j].name + " · " + v, 0, 50 + j * 85, w);
      c.fillStyle = "#e8eee8";
      c.fillRect(0, 65 + j * 85, w, 15);
      c.fillStyle = "#167657";
      c.fillRect(0, 65 + j * 85, (w * v) / 100, 15);
      if (reference) {
        c.fillStyle = "#cb7c35";
        c.fillRect(0, 82 + j * 85, (w * reference[j]) / 100, 5);
      }
    });
    return;
  }
  const r = Math.min(w * 0.32, h * 0.36);
  function polygon(values, stroke, fill) {
    c.beginPath();
    for (let j = 0; j < n; j++) {
      const angle = (j * 2 * Math.PI) / n;
      const point = (d) => [w / 2 + Math.sin(angle) * d, h / 2 - Math.cos(angle) * d];
      c.lineTo(...point((values[j] * r) / 100));
      if (fill && (n <= 9 || j % Math.ceil(n / 9) === 0)) {
        c.textAlign = "center";
        c.fillStyle = "#234d42";
        const [x, y] = point(r + 18);
        c.fillText(
          cats[j].name + " " + Math.round(values[j]),
          Math.max(w * 0.15, Math.min(w * 0.85, x)),
          y + 4,
          w * 0.29,
        );
      }
    }
    c.closePath();
    c.strokeStyle = stroke;
    c.stroke();
    if (fill) {
      c.fillStyle = fill;
      c.fill();
    }
  }
  for (const level of [25, 50, 75, 100]) polygon(Array(n).fill(level), "#cddbd6");
  c.lineWidth = 2;
  polygon(values, "#12644f", "#51b78e4d");
  if (reference) {
    c.setLineDash([4, 3]);
    polygon(reference, "#cb7c35");
  }
}

function insights() {
  const { original, selected: picks, contribution, themes } = data.insights;
  const total = contribution.reduce((sum, value) => sum + Math.abs(value), 0);
  const factors = cats
    .map((cat, i) => ({
      ...cat,
      delta: contribution[i],
      share: total ? (100 * contribution[i]) / total : 0,
      original: original[i],
      selected: picks[i],
    }))
    .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
  const lead = factors[0];
  const folders = new Set(selected.map((p) => p.folder)).size;
  const days = new Set(selected.map((p) => p.day)).size;
  const summary = box(view, "dark insight-summary");
  add(summary, "div", "Selection summary", "label");
  const unit = (n, singular) => format(n) + " " + singular + (n === 1 ? "" : "s");
  add(
    summary,
    "h2",
    format(selected.length) +
      " of " +
      unit(all.length, "photo") +
      " selected across " +
      unit(folders, "folder") +
      " and " +
      unit(days, "day") +
      ".",
  );
  const change = total
    ? "The largest contribution came from “" +
      lead.name +
      "”. Its mean percentile moved from " +
      lead.original.toFixed(1) +
      " to " +
      lead.selected.toFixed(1) +
      "."
    : "The average weighted scores were unchanged.";
  const theme = themes[0];
  add(
    summary,
    "p",
    change +
      (theme
        ? " The most frequent theme match was “" +
          theme.name +
          "” with " +
          unit(theme.ids.length, "photo") +
          "."
        : ""),
  );
  const panels = box(view, "two");
  const dna = heading(panels, "Selection DNA");
  add(dna, "p", "Mean percentile in each category, relative to all readable photos.");
  plot(dna, (c, w, h) => drawProfile(c, w, h, picks, original));
  const key = box(dna, "controls");
  for (const [name, color] of [
    ["Selected", "#12644f"],
    ["Original collection", "#cb7c35"],
  ]) {
    add(key, "span", "", "key").style.background = color;
    add(key, "small", name);
  }

  const why = heading(panels, "Why these photos?");
  add(
    why,
    "p",
    "Bar lengths show each category’s share of the score differences between selected photos and the full collection.",
  );
  const list = box(why, "contributions");
  for (const factor of factors) {
    const row = box(list, "factor");
    const title = box(row, "row");
    add(title, "b", factor.name);
    add(
      title,
      "strong",
      (factor.share > 0 ? "+" : "") + factor.share.toFixed(1) + "%",
      factor.delta < 0 ? "negative" : "accent",
    );
    const track = box(row, "track");
    const fill = box(track);
    fill.style.width = Math.abs(factor.share) + "%";
    if (factor.delta < 0) fill.className = "decrease";
    add(
      row,
      "small",
      "Mean percentile " +
        factor.original.toFixed(1) +
        " → " +
        factor.selected.toFixed(1) +
        " · Weight " +
        (100 * factor.weight).toFixed(1) +
        "%",
    );
  }
  add(
    why,
    "p",
    "Green raises the average score. Orange lowers it. Similarity filtering and folder quotas also affect the final picks.",
  );
  const section = heading(view, "Visual themes");
  add(
    section,
    "p",
    "Each pick is grouped under its closest theme prompt. These are estimates. Choose a bubble to see the strongest matches.",
  );
  const bubbles = box(section, "bubbles");
  const caption = box(section, "row");
  const examples = box(section);
  function choose(group) {
    [...bubbles.children].forEach((el, i) => el.setAttribute("aria-pressed", String(themes[i] === group)));
    examples.replaceChildren();
    caption.replaceChildren();
    const items = group.ids.map((id) => all[id]);
    add(caption, "h3", group.name + " · " + unit(items.length, "photo"));
    button(caption, "Browse group →", () => show(items, 0));
    add(examples, "p", "Closest to “" + group.prompt + "”");
    strip(examples, items.slice(0, 6));
  }
  for (const group of themes) {
    const bubble = button(bubbles, "", () => choose(group));
    bubble.style.setProperty(
      "--size",
      Math.round(64 + 60 * Math.sqrt(group.ids.length / theme.ids.length)) + "px",
    );
    add(bubble, "strong", format(group.ids.length));
    add(bubble, "span", group.name);
    bubble.title = group.name;
  }
  if (theme) choose(theme);
}

function quality() {
  const controls = box(view, "row");
  add(controls, "h2", "Quality analysis");
  let i = 0,
    category = -1;
  const actions = box(controls, "controls");
  button(actions, "←", () => move(-1));
  const currentPhoto = button(actions, "", () => show(ranked, i));
  button(actions, "→", () => move(1));
  const split = box(view, "two");
  const radar = heading(split, "Category profile");
  const compare = button(radar, "Compare with highest score", () => {
    overlay = !overlay;
    if (overlay && !i) i = 1;
    compare.textContent = overlay ? "Hide comparison" : "Compare with highest score";
    move(0);
  });
  let overlay = false;
  compare.hidden = ranked.length < 2;
  const hist = heading(split, "Score distribution");
  add(hist, "p", "Photo counts by percentile range. Scores are relative to all readable photos.");
  const pick = select(hist, "Score category", ["Overall", ...cats.map((c) => c.name)], (n) => {
    category = n - 1;
    update();
  });
  const bars = box(hist);
  const best = heading(view, "Highest scores by category");
  const leaders = box(best);
  const prompts = heading(view, "Scoring guide");
  add(
    prompts,
    "p",
    "Each category compares the average positive and negative prompt matches. The overall percentile ranks the weighted sum of standardized scores. Equal scores share a middle rank.",
  );
  for (const cat of cats) {
    const details = add(prompts, "details");
    add(details, "summary", cat.name + " · " + (cat.weight * 100).toFixed(1) + "%");
    for (const k of ["positive", "negative"]) {
      add(details, "b", k);
      const list = add(details, "ul");
      cat[k].forEach((t) => add(list, "li", t));
    }
  }
  const graph = plot(radar, drawRadar);
  const desc = add(radar, "p");
  function drawRadar(c, w, h) {
    drawProfile(c, w, h, ranked[i].ranks, overlay ? ranked[0].ranks : null);
  }
  function move(delta) {
    i = (i + delta + ranked.length) % ranked.length;
    currentPhoto.textContent = label(ranked[i]);
    desc.textContent =
      "Selected photo " +
      (i + 1) +
      " of " +
      ranked.length +
      " · Overall percentile " +
      ranked[i].score +
      " · Click the filename for details.";
    if (overlay) desc.textContent += " Orange shows " + label(ranked[0]) + ".";
    drawRadar(...context(graph));
  }
  // Reuse a single canvas as the chosen score changes.
  const bins = Array.from({ length: 10 }, () => [0, 0]);
  const titles = bins.map((_, j) => j * 10 + "–" + (j + 1) * 10);
  const chart = histogram(bars, bins, titles);
  function update() {
    const value = (p) => (category < 0 ? p.score : p.ranks[category]);
    for (const bin of bins) bin.fill(0);
    for (const p of all) bins[Math.min(9, Math.floor(value(p) / 10))][p.export ? 0 : 1]++;
    chart.redraw();
    leaders.replaceChildren();
    best.querySelector("h2").textContent = "Top selections · " + pick.options[pick.selectedIndex].text;
    strip(
      leaders,
      selected
        .slice()
        .sort((a, b) => value(b) - value(a))
        .slice(0, 6),
    );
  }
  update();
  move(0);
}

function coverage() {
  const selectionByDay = new Map(),
    selectionByFolder = new Map();
  for (const p of selected) {
    selectionByDay.set(p.day, 1 + (selectionByDay.get(p.day) || 0));
    selectionByFolder.set(p.folder, 1 + (selectionByFolder.get(p.folder) || 0));
  }
  const timeline = heading(view, "Photo timeline");
  const days = Object.keys(data.days).sort();
  const dates = days.map((day) => Date.parse(day + "T00:00:00Z"));
  const span = dates.at(-1) - dates[0],
    count = Math.min(36, Math.round(span / 86400000) + 1);
  const bins = Array.from({ length: count }, () => [0, 0]),
    labels = [];
  const interval = (span + 86400000) / count;
  for (let i = 0; i < count; i++)
    labels.push(
      new Date(dates[0] + Math.ceil((i * interval) / 86400000) * 86400000).toISOString().slice(0, 10),
    );
  days.forEach((d, i) => {
    const b = bins[Math.min(count - 1, Math.floor((dates[i] - dates[0]) / interval))];
    const n = selectionByDay.get(d) || 0;
    b[0] += n;
    b[1] += data.days[d] - n;
  });
  add(
    timeline,
    "p",
    days[0] +
      " to " +
      days.at(-1) +
      " · " +
      selectionByDay.size +
      " of " +
      days.length +
      " active days represented · Dates use file times when capture dates are unavailable.",
  );
  histogram(timeline, bins, labels, true);
  const split = box(view, "two"),
    tree = heading(split, "Folder coverage"),
    calendar = heading(split, "Calendar");
  add(tree, "p", "Area shows how many photos were analyzed. Darker green means a larger share was selected.");
  const folders = Object.entries(data.folders).sort((a, b) => b[1] - a[1]);
  const regions = [];
  const map = plot(tree, (c, w, h) => {
    regions.length = 0;
    function partition(items, x, y, width, height, total) {
      if (items.length === 1) {
        const [name, n] = items[0],
          kept = selectionByFolder.get(name) || 0;
        regions.push({ name, n, kept, x, y, width, height });
        c.fillStyle = "hsl(160 38% " + (87 - (62 * kept) / n) + "%)";
        c.fillRect(x, y, Math.max(0.5, width - 2), Math.max(0.5, height - 2));
        if (width > 56 && height > 40) {
          c.fillStyle = kept / n > 0.56 ? "white" : "#15332c";
          c.fillText(name === "." ? "Source" : name, x + 6, y + 17, width - 14);
          c.fillText(kept + " / " + n, x + 6, y + 34, width - 14);
        }
        return;
      }
      let cut = 1,
        left = items[0][1];
      while (left < total / 2 && cut < items.length - 1) {
        left += items[cut++][1];
      }
      const wide = width > height,
        dx = wide ? (width * left) / total : 0,
        dy = wide ? 0 : (height * left) / total;
      partition(items.slice(0, cut), x, y, wide ? dx : width, wide ? height : dy, left);
      partition(items.slice(cut), x + dx, y + dy, width - dx, height - dy, total - left);
    }
    partition(folders, 0, 0, w, h, all.length);
  });
  const note = add(tree, "p", format(folders.length) + " folders · Point to a region to see counts.");
  map.onpointermove = (e) => {
    const f = regions.find(
      (r) => e.offsetX >= r.x && e.offsetX < r.x + r.width && e.offsetY >= r.y && e.offsetY < r.y + r.height,
    );
    if (f)
      note.textContent =
        f.name + " · " + f.kept + " of " + f.n + " selected (" + Math.round((100 * f.kept) / f.n) + "%)";
  };
  const months = [...new Set(days.map((day) => day.slice(0, 7)))];
  let m = months.indexOf(selected[0].day.slice(0, 7));
  const calendarControls = box(calendar, "controls");
  button(calendarControls, "←", () => move(-1));
  const month = add(calendarControls, "b");
  button(calendarControls, "→", () => move(1));
  const grid = plot(calendar, paint, 225);
  const detail = add(calendar, "p");
  let offset, maxDay;
  function paint(c, w, h) {
    const [year, num] = months[m].split("-").map(Number);
    offset = (new Date(year, num - 1, 1).getDay() + 6) % 7;
    maxDay = new Date(year, num, 0).getDate();
    const cell = w / 7;
    c.textAlign = "center";
    ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"].forEach((v, j) => c.fillText(v, cell * (j + 0.5), 12));
    for (let d = 1; d <= maxDay; d++) {
      const k = offset + d - 1,
        x = (k % 7) * cell,
        y = Math.floor(k / 7) * 33 + 22;
      const key = months[m] + "-" + String(d).padStart(2, "0"),
        n = data.days[key] || 0;
      c.fillStyle = n ? "hsl(160 39% " + (84 - (55 * (selectionByDay.get(key) || 0)) / n) + "%)" : "#f3f5f2";
      c.fillRect(x + 1, y, cell - 3, 30);
      c.fillStyle = n && (selectionByDay.get(key) || 0) / n > 0.55 ? "white" : "#344e45";
      c.fillText(d, x + cell / 2, y + 20);
    }
  }
  function move(delta) {
    m = (m + delta + months.length) % months.length;
    month.textContent = months[m];
    detail.textContent = "Darker days have a higher selection rate. Point to a day for counts.";
    paint(...context(grid));
  }
  grid.onpointermove = (e) => {
    const d =
      Math.floor((e.offsetY - 22) / 33) * 7 + Math.floor((e.offsetX * 7) / grid.clientWidth) - offset + 1;
    if (d < 1 || d > maxDay) return;
    const day = months[m] + "-" + String(d).padStart(2, "0");
    detail.textContent =
      day + " · " + (selectionByDay.get(day) || 0) + " of " + (data.days[day] || 0) + " selected";
  };
  move(0);
}

const views = {
  Overview: overview,
  Insights: insights,
  Gallery: gallery,
  Galaxy: galaxy,
  Similarity: similarity,
  Quality: quality,
  Coverage: coverage,
};
fetch("data.json")
  .then((response) => response.json())
  .then(boot)
  .catch((error) => {
    $("#title").textContent = "Could not load the dashboard";
    view.textContent = "Start the local server with the serve command. " + error.message;
  });
