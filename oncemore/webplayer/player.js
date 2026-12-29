// The web version of a disc made with oncemore: follows the disc's links as
// a player does (the rules of oncemore/simulate.py), with window.DISC from
// disc.js. Keys: arrows and Enter in menus, number keys, M = Menu key,
// T = Title key, PageUp / PageDown = previous / next chapter, Space = pause,
// A = Angle key (a title with angles: the next one, at the same moment).
"use strict";
(() => {
  const D = window.DISC;
  const $ = (id) => document.getElementById(id);
  const screen = $("screen"), menuBox = $("menu"), image = $("menu-image"), mvideo = $("menu-video"),
    normal = $("menu-normal"), highlight = $("menu-highlight"), hotspots = $("hotspots"),
    tvideo = $("title"), trans = $("transition"), stopped = $("stopped"),
    angleKey = $("angle-key");
  const S = {
    domain: "stopped", menu: null, button: 0, title: null, chapter: 1, playall: false,
    playlist: null, item: 0, queue: null, pos: 0, endAt: null, override: null, lastMenu: null, menuKey: null,
    remember: {}, resume: null, loops: 0, subtitle: null, angle: 1, log: [],
  };
  window.oncemorePlayer = { state: S, press, disc: D };
  let timer = null;
  let ja = navigator.language?.toLowerCase().startsWith("ja");
  const language = $("language");
  function buttonName(b) {
    if (b.label?.trim()) return b.label;
    const [kind, target, num] = parse(b.action);
    const title = D.titles[target]?.name || (ja ? "タイトル " : "Title ") + (D.order.indexOf(target) + 1);
    const names = ja
      ? { title, chapter: title + " チャプター " + num, playall:"すべて再生", menu:"メニュー", playlist:"プレイリスト", resume:"再生を再開", lastmenu:"前のメニュー", stop:"停止", subtitle:num ? "字幕 " + num : "字幕オフ", audio:"音声 " + num, angle:"アングル " + num }
      : { title, chapter: title + " Chapter " + num, playall:"Play all", menu:"Menu", playlist:"Playlist", resume:"Resume", lastmenu:"Previous menu", stop:"Stop", subtitle:num ? "Subtitles " + num : "Subtitles off", audio:"Audio " + num, angle:"Angle " + num };
    const name = names[kind];
    if (["menu", "playlist"].includes(kind)) return name + " " + (Object.keys(kind === "menu" ? D.menus : D.playlists).indexOf(target) + 1);
    return name || (ja ? "ボタン " : "Button ") + b.number;
  }
  function setLanguage() {
    document.documentElement.lang = ja ? "ja" : "en";
    language.textContent = ja ? "English" : "日本語";
    language.lang = ja ? "en" : "ja";
    $("remote").setAttribute("aria-label", ja ? "リモコン" : "Remote");
    screen.setAttribute("aria-label", D.name || D.label || (ja ? "ディスク" : "Disc"));
    const keys = ja ? { title: "タイトル", menu: "メニュー", prev: "前のチャプター", next: "次のチャプター", angle: "アングル" }
      : { title: "Title", menu: "Menu", prev: "Previous chapter", next: "Next chapter", angle: "Angle" };
    for (const [key, name] of Object.entries(keys)) {
      const button = document.querySelector(`#remote [data-key="${key}"]`);
      button.setAttribute("aria-label", name);
      if (!["prev", "next"].includes(key)) button.textContent = name;
    }
    $("restart").setAttribute("aria-label", ja ? "最初から" : "Restart");
    if (S.domain === "menu") D.menus[S.menu].buttons.forEach((b, i) =>
      hotspots.children[i].setAttribute("aria-label", buttonName(b)));
  }
  setLanguage();
  language.onclick = () => { ja = !ja; setLanguage(); };
  const selected = new Image();
  selected.alt = "";
  selected.style.pointerEvents = "none";

  function note(text) { S.log.push(text); if (S.log.length > 50) S.log.shift(); }
  function parse(a) {
    a = a || "stop";
    if (["stop", "playall", "resume", "lastmenu"].includes(a)) return [a, null, null];
    const i = a.indexOf(":"), kind = a.slice(0, i), rest = a.slice(i + 1);
    if (kind === "chapter") { const j = rest.lastIndexOf(":"); return ["chapter", rest.slice(0, j), +rest.slice(j + 1)]; }
    if (kind === "audio" || kind === "subtitle" || kind === "angle") return [kind, null, rest === "off" ? 0 : +rest];
    if (kind === "menu") { const j = rest.indexOf(":"); return j < 0 ? ["menu", rest, null] : ["menu", rest.slice(0, j), rest.slice(j + 1)]; }
    return [kind, rest, null];
  }
  const play = (v) => { const p = v.play(); if (p && p.catch) p.catch(() => {}); };
  // A host returning the entire file for a Range request can accept a
  // currentTime assignment, then actually play from zero. Check the clock.
  let seekingChapter = null;
  const seekMessage = document.createElement("div");
  seekMessage.setAttribute("role", "status");
  seekMessage.id = "chapter-status";
  seekMessage.hidden = true;
  screen.after(seekMessage);
  function checkChapter() {
    if (!seekingChapter || tvideo.seeking || tvideo.readyState < 2) return;
    const { chapter, target } = seekingChapter;
    seekingChapter = null;
    if (Math.abs(tvideo.currentTime - target) <= .35) {
      S.chapter = chapter;
      note(`chapter ${chapter}`);
      return;
    }
    S.chapter = chapterAt(tvideo.currentTime);
    seekMessage.textContent = ja
      ? `第${chapter}章に移動できませんでした。配信サーバーの動画の部分取得（HTTP Range、206）を確認してください。`
      : `Could not jump to chapter ${chapter}. Check that the server supports byte ranges for video (HTTP 206).`;
    seekMessage.hidden = false;
    note(seekMessage.textContent);
  }
  function jump(chapter, target) {
    seekMessage.hidden = true;
    S.chapter = chapter;  // pending remote input follows this destination until the clock answers
    seekingChapter = { chapter, target };
    const ranges = tvideo.seekable;
    let available = false;
    for (let i = 0; i < ranges.length; ++i) {
      if (ranges.start(i) <= target && ranges.end(i) >= target) available = true;
    }
    if (available || !tvideo.readyState || !target) {
      try { tvideo.currentTime = target; } catch (e) { /* checked when loaded */ }
    }
    checkChapter();
  }
  for (const event of ["seeked", "canplay", "playing"]) tvideo.addEventListener(event, checkChapter);
  function hideAll() {
    seekingChapter = null; seekMessage.hidden = true;
    clearTimeout(timer);
    for (const v of [mvideo, tvideo, trans]) v.pause();
    menuBox.hidden = true; tvideo.hidden = true; trans.hidden = true; stopped.hidden = true;
    angleKey.hidden = true;
  }

  // -- menus -------------------------------------------------------------------
  function enterMenu(id, button) {
    const m = D.menus[id];
    if (!m) return stop();
    hideAll();
    Object.assign(S, { domain: "menu", menu: id, title: null, loops: 0, lastMenu: id, endAt: null });
    const ids = m.buttons.map((b) => b.id);
    let k = m.default ? ids.indexOf(m.default) : 0;
    if (m.remember && S.remember[id] != null) k = S.remember[id];
    if (button && ids.includes(button)) k = ids.indexOf(button);
    S.button = Math.max(0, k);
    const [w, h] = m.size;
    screen.style.setProperty("--ratio", `${w} / ${h}`);
    image.src = m.image;
    normal.hidden = !m.normal;
    if (m.normal) normal.src = m.normal;
    highlight.src = m.highlight;
    if (m.select) selected.src = m.select;
    hotspots.replaceChildren(...m.buttons.map((b, i) => {
      const el = document.createElement("button");
      const [x0, y0, x1, y1] = b.rect;
      Object.assign(el.style, { left: `${(x0 / w) * 100}%`, top: `${(y0 / h) * 100}%`,
        width: `${((x1 - x0) / w) * 100}%`, height: `${((y1 - y0) / h) * 100}%` });
      el.type = "button"; el.dataset.id = b.id; el.title = String(b.number);
      el.setAttribute("aria-label", buttonName(b));
      el.onfocus = () => select(i);
      el.onmouseenter = () => select(i);
      el.onclick = (e) => { e.preventDefault(); select(i); activate(); };
      return el;
    }));
    menuBox.hidden = false;
    if (m.video) {
      mvideo.hidden = false; mvideo.src = m.video; mvideo.currentTime = 0; play(mvideo);
    } else {
      mvideo.hidden = true; mvideo.removeAttribute("src");
      // (a still menu that times out: each play is what the disc plays
      // before it holds, then the hold; DECISIONS §221)
      const each = m.still && m.hold != null ? m.clip + m.hold : m.duration;
      if (m.loop != null) timer = setTimeout(() => timeout(id), each * Math.max(1, m.loop) * 1000);
    }
    showHighlight();
    note(`menu ${id}`);
    screen.focus({ preventScroll: true });
  }
  function showHighlight() {
    const m = D.menus[S.menu], b = m && m.buttons[S.button];
    if (!b) { highlight.style.clipPath = "inset(100%)"; return; }
    const [w, h] = m.size, [x0, y0, x1, y1] = b.rect;
    highlight.style.clipPath = `inset(${(y0 / h) * 100}% ${(1 - x1 / w) * 100}% ${(1 - y1 / h) * 100}% ${(x0 / w) * 100}%)`;
  }
  function select(i) {
    if (S.domain !== "menu" || i === S.button) return;
    S.button = i;
    showHighlight();
    if (D.menus[S.menu].buttons[i].auto) activate();
  }
  function timeout(id) {
    if (S.domain !== "menu" || S.menu !== id) return;
    note(`menu ${id} timed out`);
    menuCommand(D.menus[id].end_action);
  }
  mvideo.addEventListener("ended", () => {
    const m = D.menus[S.menu];
    if (S.domain !== "menu" || !m) return;
    if (m.still) return hold(S.menu);
    S.loops += 1;
    if (m.loop != null && S.loops >= m.loop) return timeout(S.menu);
    mvideo.currentTime = m.loop_point || 0; play(mvideo);
  });
  // a still menu has played: its last picture stays, the buttons work; until
  // the viewer acts, or, with a loop count, for its hold each play (§221)
  function hold(id) {
    const m = D.menus[id];
    note(`menu ${id} holds`);
    if (m.hold == null) return;
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (S.domain !== "menu" || S.menu !== id) return;
      S.loops += 1;
      if (S.loops >= m.loop) return timeout(id);
      mvideo.currentTime = 0; play(mvideo);
    }, m.hold * 1000);
  }
  function activate() {
    const m = D.menus[S.menu], b = m && m.buttons[S.button];
    if (!b) return;
    // Keep the press visible over the first frame without delaying play() or
    // losing the browser's user activation, even for an immediate link.
    if (m.select) {
      const flash = selected.cloneNode();
      flash.style.clipPath = highlight.style.clipPath;
      screen.append(flash);
      setTimeout(() => flash.remove(), 150);
    }
    note(`button ${b.id} -> ${b.action}`);
    const kind = parse(b.action)[0];
    if (m.remember && kind !== "audio" && kind !== "subtitle" && kind !== "angle") S.remember[S.menu] = S.button;
    const go = () => {
      if (b.subtitle != null) S.subtitle = b.subtitle;
      menuCommand(b.action);
      if (b.override && (kind === "title" || kind === "chapter")) S.override = b.override;
    };
    if (b.transition) {
      hideAll(); trans.hidden = false; trans.src = b.transition; trans.currentTime = 0;
      trans.onended = () => { trans.onended = null; go(); };
      note(`transition ${b.transition}`);
      play(trans);
    } else go();
  }

  // -- titles ------------------------------------------------------------------
  function playTitle(id, chapter = 1, at = null) {
    const t = D.titles[id];
    if (!t) return stop();
    hideAll();
    Object.assign(S, { domain: "title", menu: null, title: id, chapter, loops: 0 });
    S.menuKey = t.menu_key;
    screen.style.setProperty("--ratio", "16 / 9");
    const src = angleSrc(t);
    if (tvideo.dataset.title !== id || tvideo.dataset.src !== src) {
      tvideo.dataset.title = id; tvideo.dataset.src = src;
      tvideo.src = src;
      const initial = t.subtitles.some((s) => s.default)
        ? t.subtitles.findIndex((s) => s.default)
        : t.subtitles.findIndex((s) => s.forced);
      tvideo.replaceChildren(...t.subtitles.map((s, i) => {
        const tr = document.createElement("track");
        Object.assign(tr, { kind: "subtitles", src: s.src, srclang: s.lang || "und", label: s.lang || `${i + 1}`, default: i === initial });
        return tr;
      }));
    }
    tvideo.hidden = false;
    angleKey.hidden = !(t.angles && t.angles.length > 1);    // (shown for a title with angles)
    const start = at != null ? at : t.chapters[Math.min(chapter, t.chapters.length) - 1] || 0;
    tvideo.dataset.start = start;
    if (start > 0 && at == null) jump(chapter, start);
    else tvideo.currentTime = start;
    applySubtitle();
    play(tvideo);
    note(`title ${id}`);
    screen.focus({ preventScroll: true });
  }
  // the angle a title plays: the angle register when it has that many, else
  // its first (as a DVD player; simulate.py's Simulator.angle)
  function angleOf(t) { const n = (t.angles || []).length; return S.angle >= 1 && S.angle <= n ? S.angle : 1; }
  function angleSrc(t) { return t.angles ? t.angles[angleOf(t) - 1] : t.src; }
  // the Angle key: the next angle, from the same moment
  function nextAngle() {
    const t = D.titles[S.title], n = (t.angles || []).length;
    if (n < 2) { note("no angles here"); return; }
    S.angle = angleOf(t) % n + 1;
    const at = tvideo.currentTime, paused = tvideo.paused;
    tvideo.dataset.src = t.angles[S.angle - 1];
    tvideo.dataset.start = at;
    tvideo.src = t.angles[S.angle - 1];
    try { tvideo.currentTime = at; } catch (e) { /* not loaded yet */ }
    if (!paused) play(tvideo);
    note(`angle ${S.angle} of ${n}`);
  }
  // Keep native captions (including the viewer's controls). A ::cue rule
  // applies to the video, so replace it on native track changes as well.
  const cueSheet = document.createElement("style");
  document.head.append(cueSheet);
  function styleCues() {
    const i = Array.from(tvideo.textTracks).findIndex(tr => tr.mode === "showing");
    const look = D.titles[tvideo.dataset.title]?.subtitles?.[i]?.look;
    const height = Math.min(tvideo.clientHeight, tvideo.clientWidth * tvideo.videoHeight / tvideo.videoWidth);
    const rules = [];
    const colour = c => /^#[0-9a-f]{6}([0-9a-f]{2})?$/i.test(c);
    if (look && height > 0) {
      if (colour(look.color)) rules.push(`color:${look.color}`);
      if (Number.isFinite(look.size)) rules.push(`font-size:${height * look.size}px`);
      if (colour(look.outline) && Number.isFinite(look.width)) {
        const w = height * look.width;
        const shadows = Array.from({ length: 24 }, (_, k) => {
          const a = k * Math.PI / 12;
          return `${(w * Math.cos(a)).toFixed(2)}px ${(w * Math.sin(a)).toFixed(2)}px 0 ${look.outline}`;
        });
        rules.push("text-shadow:" + (w ? shadows.join(",") : "none"));
      }
    }
    cueSheet.textContent = rules.length ? `#title::cue { ${rules.join(";")} }` : "";
  }
  tvideo.textTracks.addEventListener("change", styleCues);
  if (window.ResizeObserver) new ResizeObserver(styleCues).observe(tvideo);
  else window.addEventListener("resize", styleCues);
  function applySubtitle() {
    if (S.subtitle == null) {
      const tracks = D.titles[S.title]?.subtitles || [];
      if (!tracks.some((s) => s.default)) {
        const forced = tracks.findIndex((s) => s.forced);
        if (forced >= 0 && tvideo.textTracks[forced]) tvideo.textTracks[forced].mode = "showing";
      }
    } else [...tvideo.textTracks].forEach((tr, i) => { tr.mode = i + 1 === S.subtitle ? "showing" : "disabled"; });
    styleCues();
  }
  tvideo.addEventListener("loadedmetadata", () => {
    const s = +tvideo.dataset.start || 0;
    if (seekingChapter) jump(seekingChapter.chapter, seekingChapter.target);
    else if (s && Math.abs(tvideo.currentTime - s) > 0.5) tvideo.currentTime = s;
    applySubtitle();
  });
  function chapterAt(time) {
    const ch = D.titles[S.title].chapters;
    let k = 1;
    ch.forEach((c, i) => { if (time + 0.05 >= c) k = i + 1; });
    return k;
  }
  tvideo.addEventListener("timeupdate", () => {
    if (S.domain !== "title") return;
    if (!seekingChapter) S.chapter = chapterAt(tvideo.currentTime);
    if (S.endAt != null && tvideo.currentTime >= S.endAt) post();
  });
  tvideo.addEventListener("ended", () => { if (S.domain === "title") post(); });
  function single() { S.override = null; S.playall = false; S.playlist = null; S.endAt = null; }
  function stop() {
    hideAll();
    Object.assign(S, { domain: "stopped", menu: null, title: null, endAt: null });
    stopped.hidden = false;
    note("stop");
  }
  // the items in the order they play: as listed, shuffled (each once) or
  // random (as many picks as there are items, one may come again)
  function itemOrder(pl) {
    const n = pl.items.length, out = [...Array(n).keys()];
    if (pl.order === "random") return out.map(() => Math.floor(Math.random() * n));
    if (pl.order === "shuffle") for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
  }
  function playlistStart(pid, pos = 0, queue = null) {
    const pl = D.playlists[pid];
    if (!pl) return stop();
    queue = queue || itemOrder(pl);
    const index = queue[pos];
    if (index == null || !pl.items[index]) return stop();
    const it = pl.items[index], t = D.titles[it.title];
    S.override = null; S.playall = false; S.playlist = pid; S.item = index; S.queue = queue; S.pos = pos;
    S.endAt = it.last && t && it.last < t.chapters.length ? t.chapters[it.last] : null;
    playTitle(it.title, it.first || 1);
  }

  // -- what buttons, menus and titles do -----------------------------------------
  function menuCommand(action) {
    const [kind, target, num] = parse(action);
    if (kind === "menu") enterMenu(target, num);
    else if (kind === "playlist") playlistStart(target);
    else if (kind === "playall") { single(); S.playall = true; playTitle(D.order[0]); }
    else if (kind === "title") { single(); playTitle(target); }
    else if (kind === "chapter") { single(); playTitle(target, num); }
    else if (kind === "resume") {
      const r = S.resume;
      if (r) { S.resume = null; playTitle(r.title, r.chapter, r.time); note(`resume ${r.title}`); }
      else { single(); playTitle(D.order[0]); }
    } else if (kind === "subtitle") { S.subtitle = num; applySubtitle(); note(`subtitle ${num || "off"}`); }
    else if (kind === "angle") { S.angle = num; note(`angle ${num}`); }
    else if (kind === "audio") note(`audio ${num} (the web version has one sound track)`);
    else stop();
  }
  function endCommand(action) {
    const [kind, target, num] = parse(action);
    if (kind === "menu") enterMenu(target, num);
    else if (kind === "lastmenu") enterMenu(S.lastMenu || S.menuKey || D.root);
    else if (kind === "title") { S.endAt = null; playTitle(target); }
    else if (kind === "chapter") { S.endAt = null; playTitle(target, num); }
    else if (kind === "playlist") playlistStart(target);
    else if (kind === "playall") { S.playall = true; playTitle(D.order[0]); }
    else stop();
  }
  function post() {
    const id = S.title;
    note(`title ${id} ended`);
    S.resume = null; S.endAt = null;
    if (S.override) { const a = S.override; S.override = null; return endCommand(a); }
    if (S.playlist) {
      const pl = D.playlists[S.playlist];
      if (S.pos + 1 < S.queue.length) return playlistStart(S.playlist, S.pos + 1, S.queue);
      S.playlist = null;
      return endCommand(pl.end_action);
    }
    if (S.playall) {
      const i = D.order.indexOf(id);
      if (i + 1 < D.order.length) return playTitle(D.order[i + 1]);
      S.playall = false;
    }
    endCommand(D.titles[id].end_action);
  }

  // -- the remote ----------------------------------------------------------------
  const DIRS = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right" };
  let digits = "", digitTimer = null;
  function press(key) {
    const here = S.domain === "title" ? D.titles[S.title] : S.domain === "menu" ? D.menus[S.menu] : null;
    if (["menu", "title", "next", "prev"].includes(key) && here && here.prohibit.includes(key)) {
      note(`${key} not allowed here`); return;
    }
    if (S.domain === "title" && (key === "menu" || key === "title") && D.root) {
      S.resume = { title: S.title, chapter: S.chapter, time: tvideo.currentTime };
    }
    if (key === "title") {
      if (!D.root) return;
      const [kind, target, num] = parse(D.title_key);
      if (kind === "playlist") return playlistStart(target);
      if (kind === "playall") { single(); S.playall = true; return playTitle(D.order[0]); }
      if (kind === "title") { single(); return playTitle(target); }
      return enterMenu(target, num);
    }
    if (S.domain === "menu") {
      const m = D.menus[S.menu], b = m.buttons[S.button];
      if (["up", "down", "left", "right"].includes(key) && b) { const to = m.buttons.findIndex((x) => x.id === b.nav[key]); if (to >= 0) select(to); }
      else if (key === "enter") activate();
      else if (key === "menu") enterMenu(D.root);
      else if (key.startsWith("number:")) {
        const n = +key.slice(7) - (m.buttons[0] ? m.buttons[0].number - 1 : 0);
        if (n >= 1 && n <= m.buttons.length) { S.button = n - 1; showHighlight(); activate(); }
        else note(`no button ${key.slice(7)} here`);
      }
      return;
    }
    if (S.domain !== "title") return;
    const t = D.titles[S.title];
    if (key === "menu" && D.root) enterMenu(S.menuKey || D.root);
    else if (key === "next") {
      if (S.chapter < t.chapters.length) { jump(S.chapter + 1, t.chapters[S.chapter]); }
      else post();
    } else if (key === "prev") {
      const k = Math.max(1, S.chapter - 1); jump(k, t.chapters[k - 1]);
    } else if (key === "angle") nextAngle();
    else if (key === "pause") { if (tvideo.paused) play(tvideo); else tvideo.pause(); }
  }
  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest?.("button") && ["Enter", " "].includes(e.key)) return;
    let key = DIRS[e.key] || null;
    if (e.key === "Enter") key = "enter";
    else if (e.key === "m" || e.key === "M") key = "menu";
    else if (e.key === "t" || e.key === "T") key = "title";
    else if (e.key === "a" || e.key === "A") key = "angle";
    else if (e.key === "PageDown") key = "next";
    else if (e.key === "PageUp") key = "prev";
    else if (e.key === " " && S.domain === "title") key = "pause";
    else if (/^[0-9]$/.test(e.key) && S.domain === "menu") {
      // number keys: two typed together are one number, as on a remote
      e.preventDefault();
      digits = (digits + e.key).slice(-2);
      clearTimeout(digitTimer);
      digitTimer = setTimeout(() => { const n = digits; digits = ""; press(`number:${+n}`); }, 700);
      return;
    }
    if (!key) return;
    e.preventDefault();
    press(key);
  });
  for (const b of document.querySelectorAll("#remote [data-key]")) b.onclick = () => press(b.dataset.key);
  $("restart").onclick = start;

  function start() {
    S.log = [];
    document.title = D.name || D.label || document.title;
    const [kind, target, num] = parse(D.first_play);
    note(`first play: ${D.first_play}`);
    if (kind === "menu") enterMenu(target, num);
    else if (kind === "playlist") playlistStart(target);
    else if (kind === "playall") { S.playall = true; playTitle(D.order[0]); }
    else if (kind === "title") playTitle(target);
    else if (D.root) enterMenu(D.root);
    else stop();
  }
  start();
})();
