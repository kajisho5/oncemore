// The style guide page (the app's CSP forbids inline scripts).
for (const box of document.querySelectorAll("[data-tokens]")) {
  box.innerHTML = box.dataset.tokens.split(" ").map((v) =>
    `<div class="sw"><i style="background:var(${v})"></i><code>${v}</code></div>`).join("");
}
document.getElementById("theme").onclick = () => {
  const r = document.documentElement;
  if (r.dataset.theme === "light") delete r.dataset.theme; else r.dataset.theme = "light";
};
document.getElementById("skin").onclick = (e) => {
  const r = document.documentElement;
  if (r.dataset.skin === "classic") delete r.dataset.skin; else r.dataset.skin = "classic";
  e.target.textContent = `Skin: ${r.dataset.skin === "classic" ? "Classic" : "Modern"}`;
};
// the icons as the app has them: read from app.js, so that the page never shows old ones
fetch("app.js").then((r) => r.text()).then((js) => {
  const at = js.indexOf("const svg = (d"), end = js.indexOf("\n};\n", at);
  const draw = (d) => `<svg viewBox="0 0 16 16" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
  const fill = 'fill="currentColor" stroke="none"';
  document.getElementById("sg-icons").innerHTML = [...js.slice(at, end).matchAll(/^ {2}(\w+): svg\(['`](.*)['`]\),$/gm)]
    .map((m) => `<span title="${m[1]}">${draw(m[2].replaceAll("${FILL}", fill))}</span>`).join("");
});
