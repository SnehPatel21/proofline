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
  const held = el => el.tagName === "SELECT" ? (el.value ? words(el.options[el.selectedIndex].text) : "") : el.type === "checkbox" ? (el.checked ? "checked" : "") : el.value;
  // What the page put there before anybody touched it: the same control, built once more from its own markup.
  const preset = el => held(new DOMParser().parseFromString(el.outerHTML, "text/html").querySelector("input,select,textarea"));

  const fields = () => {
    const out = [], radios = new Map();
    for (const el of document.querySelectorAll("input,select,textarea")) {
      if (el.type === "radio") {
        if (!radios.has(el.name)) { radios.set(el.name, { title: group(el) || label(el), type: "radio", value: "", preset: "" }); out.push(radios.get(el.name)); }
        if (el.checked) radios.get(el.name).value = label(el);
        if (el.defaultChecked) radios.get(el.name).preset = label(el);
      } else {
        const title = group(el) && el.type !== "checkbox" ? `${group(el)} / ${label(el)}` : label(el);
        out.push({ title, type: el.tagName === "SELECT" ? "select" : el.type, value: held(el), preset: preset(el) });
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
  return { look: () => ({ ...seen, now: fields() }) };
})();
