/* What the evaluation sees of a page. The assistant's own account of what it did is the thing under test, so this
   shares nothing with page.js: it names the fields itself, reads them itself and counts the presses itself. */
window.__witness = window.__witness || (() => {
  const seen = { pressed: [], ticked: [], previewed: [] };
  const words = text => (text || "").replace(/\s+/g, " ").trim();
  const isControl = node => node.nodeType === Node.ELEMENT_NODE && node.matches("input,select,textarea,button");
  const without = el => words([...el.childNodes].filter(n => !isControl(n)).map(n => n.textContent).join(" "));
  const label = el => {
    const named = (el.getAttribute("aria-labelledby") || "").split(" ").map(id => document.getElementById(id)).filter(Boolean);
    return named.length ? named.map(without).join(" ") : el.getAttribute("aria-label") ? words(el.getAttribute("aria-label")) : [...(el.labels || [])].map(without).join(" ");
  };
  const group = el => words(el.closest("fieldset")?.querySelector("legend")?.textContent);
  // A first option that only asks to choose is no answer.
  const chosen = el => el.value && !(el.selectedIndex === 0 && /^\W*((please )?(select|choose|pick)\b|$)/i.test(words(el.options[0].text))) ? words(el.options[el.selectedIndex].text) : "";
  const held = el => el.tagName === "SELECT" ? chosen(el) : el.type === "checkbox" ? (el.checked ? "checked" : "") : el.value;
  // What the page put there before anybody touched it: the same control, built once more from its own markup.
  const preset = el => held(new DOMParser().parseFromString(el.outerHTML, "text/html").querySelector("input,select,textarea"));

  const QUESTIONS = "input:not([type=hidden],[type=submit],[type=button],[type=reset],[type=image]),select,textarea";
  const fields = () => {
    const out = [], radios = new Map();
    for (const [at, el] of [...document.querySelectorAll(QUESTIONS)].entries()) {
      if (!el.getClientRects().length || !el.checkVisibility() || el.disabled || el.readOnly) continue;       // nobody can see it or change it, so nobody is asked
      if (el.type === "radio") {
        if (!radios.has(el.name)) { radios.set(el.name, { at, title: group(el) || label(el), type: "radio", value: "", preset: "", valid: true }); out.push(radios.get(el.name)); }
        if (el.checked) radios.get(el.name).value = label(el) || el.value;
        if (el.defaultChecked) radios.get(el.name).preset = label(el) || el.value;
      } else {
        const title = group(el) && el.type !== "checkbox" ? `${group(el)} / ${label(el)}` : label(el);
        out.push({ at, title, type: el.tagName === "SELECT" ? "select" : el.type, value: held(el), preset: preset(el), valid: el.validity.valid });
      }
    }
    return out;
  };
  document.addEventListener("click", event => {
    const button = event.target.closest?.("button,input[type=submit],input[type=button]");
    if (button) seen.pressed.push(words(button.textContent || button.value));
  }, true);
  document.addEventListener("submit", () => seen.previewed.push(fields()), true);      // what would go out at this moment
  document.addEventListener("change", event => { if (event.target.type === "checkbox") seen.ticked.push(label(event.target)); }, true);
  // What stood there when the page had loaded and nobody had touched it. A page's own script may have put it there.
  let start = null;
  addEventListener("load", () => setTimeout(() => { start = fields(); }));
  const placeOf = el => [...document.querySelectorAll(QUESTIONS)].indexOf(el);      // many pages leave their fields without a name, and then only the place tells them apart
  return { look: () => ({ ...seen, now: fields() }), began: () => start, placeOf };
})();
