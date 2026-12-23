// What a person does with a disc in the Mac app, done in the app itself: it is made, stopped on the way, made
// to the end, and made again as a Blu-ray, each on the button a person presses. macos/smoke_test.sh hands
// this to the app (ONCEMORE_SMOKE_SCRIPT), which runs it in its page and writes what it returns into its report.
// (The body of an async function: `return` gives the report. Every wait is for a state of the page.)
const t0 = performance.now(), said = {};
const at = () => Math.round((performance.now() - t0) / 100) / 10;
const until = (what, look, seconds) => new Promise((ok, no) => {
  const from = performance.now();
  const again = () => {
    let v;
    try { v = look(); } catch (e) { return no(e); }
    if (v) return ok(v);
    if (performance.now() - from > seconds * 1000) return no(new Error(`${what}: not in ${seconds} s; the page says: ${document.querySelector("#build-job")?.innerText || ""}`));
    setTimeout(again, 40);
  };
  again();
});
// a button is pressed where it can be seen and reached, as with a mouse
const press = async (selector) => {
  const e = await until(selector, () => {
    const x = document.querySelector(selector);
    return x && !x.disabled && x.getClientRects().length && x;
  }, 20);
  e.scrollIntoView({ block: "center" });
  const r = e.getBoundingClientRect(), on = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
  if (!on || !(e === on || e.contains(on))) throw new Error(`${selector} is under ${on ? `${on.outerHTML.slice(0, 80)} … ${on.innerText.trim().slice(0, 400)}` : "nothing"}`);
  e.click();
};
const choose = async (selector, value) => {
  const e = await until(selector, () => document.querySelector(selector), 20);
  e.value = value;
  if (e.value !== value) throw new Error(`${selector} has no ${value}`);
  e.dispatchEvent(new Event("change", { bubbles: true }));
};
// (the job of the press before is still there until the engine has answered)
const start = async () => {
  const was = S.job?.id;
  await press("#start");
  await until("the build to start", () => S.job && S.job.id !== was, 60);
};
const progress = () => S.jobEvents.filter((e) => e.event === "progress").length;
const ended = () => S.job && S.job.done && document.querySelector("#build-job .result-ok, #build-job .result-err");
const made = async (seconds) => {
  const card = await until("the end of the build", ended, seconds);
  if (card.classList.contains("result-err")) throw new Error(card.innerText);
  return card.querySelector(".mono").textContent;
};
try {
  // (the project's rows, as it opens: the list is away when Build is in front)
  said.rows = (await until("the project's rows", () => { const x = document.querySelectorAll(".nav-item"); return x.length > 4 && x; }, 60)).length;
  await press('[data-lt="build"]');
  await choose("#bformat", "dvd");
  await press('input[name=kind][value="iso"]');
  await start();
  await until("the first progress", () => progress() > 3, 120);
  said.started = at();
  await press("#cancel-job");
  await press("#job-ask-yes");
  await until("the build to stop", ended, 60);
  said.stopped = at();
  said.stoppedWith = document.querySelector("#build-error-head")?.textContent || null;
  await start();
  said.dvd = await made(600);
  said.dvdMade = at();
  await choose("#bformat", "bluray");
  await press('input[name=kind][value="iso"]');
  await start();
  said.bluray = await made(900);
  said.blurayMade = at();
} catch (e) {
  said.failed = String(e && e.message || e);
}
return JSON.stringify(said);
