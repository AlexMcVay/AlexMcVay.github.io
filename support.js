// Asks for a tip after someone finishes something, never on arrival.
//
//   <script src="https://alexmcvay.icu/support.js" defer></script>
//   window.support?.milestone({ title: "Your list is ready", text: "...", after: 1 });
//
// "after" is how many milestones to wait for. It shows at most once every 30 days,
// and never again after "I already did".
(() => {
  // Change READY to true once the Ko-fi page can take payments. Until then, every
  // prompt and tip link on every site stays hidden.
  const READY = false;
  const PAGE = READY ? "https://ko-fi.com/alexmcvay" : "";
  const KEY = "support-prompt";
  const DAYS = 30;

  const read = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
  const write = changes => { try { localStorage.setItem(KEY, JSON.stringify({ ...read(), ...changes })); } catch { /* storage is blocked */ } };
  let shownHere = false;

  // Tip links in the pages: <a data-tip hidden>Support this site</a>
  const showLinks = () => document.querySelectorAll("[data-tip]").forEach(link => {
    link.hidden = !PAGE;
    if (PAGE) Object.assign(link, { href: PAGE, target: "_blank", rel: "noopener" });
  });
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", showLinks) : showLinks();

  const css = `
    .support-prompt { box-sizing: border-box; margin: auto; width: min(400px, calc(100vw - 32px)); padding: 28px; border: 0; border-radius: 16px;
      background: light-dark(#fff, #1c2430); color: light-dark(#22303c, #e8eef3); color-scheme: light dark;
      font: 17px/1.5 system-ui, sans-serif; text-align: center; box-shadow: 0 12px 40px rgb(0 0 0 / .35); }
    .support-prompt::backdrop { background: rgb(0 0 0 / .5); }
    .support-prompt svg { width: 64px; height: 64px; }
    .support-prompt h2 { margin: 8px 0 6px; font: 700 23px/1.2 system-ui, sans-serif; color: inherit; }
    .support-prompt p { margin: 0 0 18px; color: inherit; }
    .support-prompt a, .support-prompt button { box-sizing: border-box; display: block; width: 100%; min-height: 46px; margin-top: 8px; padding: 10px 16px;
      border: 0; border-radius: 10px; font: 600 16px/1.5 system-ui, sans-serif; text-decoration: none; cursor: pointer; }
    .support-prompt a { background: #ffd43b; color: #1c1a10; }
    .support-prompt a:hover { background: #ffc800; }
    .support-prompt button { background: light-dark(#e9eef2, #303d4c); color: inherit; }
    .support-prompt .plain { background: none; font-weight: 400; text-decoration: underline; }
    .support-prompt :focus-visible { outline: 3px solid light-dark(#1f6698, #7fc1ee); outline-offset: 2px; }`;

  function open({ title, text }) {
    shownHere = true;
    write({ last: Date.now(), counts: {} });
    const box = document.createElement("dialog");
    box.className = "support-prompt";
    box.setAttribute("aria-labelledby", "support-title");
    box.innerHTML = `
      <style>${css}</style>
      <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M14 24h34l-4 32H18z" fill="#c98b4a"/><path d="M11 17h40v8H11z" fill="#7a4a22"/><path d="M17 34h28l-1.600 12H18.600z" fill="#fff3dc"/><path d="M31 44c-9-6-5-11 0-7 5-4 9 1 0 7z" fill="#e4572e"/></svg>
      <h2 id="support-title"></h2>
      <p></p>
      <a href="${PAGE}" target="_blank" rel="noopener">Leave a tip</a>
      <button type="button" class="later">Maybe later</button>
      <button type="button" class="plain done">I already did</button>`;
    box.querySelector("h2").textContent = title;
    box.querySelector("p").textContent = text;
    box.querySelector("a").addEventListener("click", () => box.close());
    box.querySelector(".later").addEventListener("click", () => box.close());
    box.querySelector(".done").addEventListener("click", () => { write({ never: true }); box.close(); });
    box.addEventListener("click", e => { if (e.target === box) box.close(); });
    box.addEventListener("close", () => box.remove());
    document.body.append(box);
    box.showModal();
  }

  window.support = {
    page: PAGE,
    milestone({ title, text, after = 1, delay = 1500 }) {
      if (!PAGE) return;
      const saved = read();
      if (saved.never || shownHere || (saved.last && Date.now() - saved.last < DAYS * 864e5)) return;
      const count = (saved.counts?.[location.pathname] || 0) + 1; // each project counts its own
      write({ counts: { ...saved.counts, [location.pathname]: count } });
      if (count >= after) setTimeout(() => { if (!shownHere) open({ title, text }); }, delay);
    }
  };
})();
