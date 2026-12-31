/* Injected into the page. Reads controls the way a person does and never depends on IDs.
   Elements are looked up again on every use, so a replaced form cannot leave a stale reference behind. */
window.__proofline = window.__proofline || (() => {
  const edits = new Map();          // key -> value a person typed or chose
  const clean = s => (s || "").replace(/\s+/g, " ").trim();
  const visible = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  const written = new Map();        // key -> last value the assistant announced it would write

  const own = (el, control) => {    // text of a label without the text of controls nested in it
    const copy = el.cloneNode(true);
    copy.querySelectorAll("input,select,textarea,button").forEach(n => n.remove());
    return clean(copy.textContent);
  };
  const byIds = (el, attr) => clean((el.getAttribute(attr) || "").split(/\s+/).filter(Boolean)
    .map(id => document.getElementById(id)?.textContent || "").join(" "));
  const legend = el => clean(el.closest("fieldset")?.querySelector(":scope > legend")?.textContent);
  const labelOf = el => byIds(el, "aria-labelledby") || clean(el.getAttribute("aria-label")) ||
    (el.labels && el.labels.length ? own(el.labels[0]) : "") || clean(el.getAttribute("placeholder")) ||
    clean(el.closest("td,div,p")?.previousElementSibling?.textContent);

  const controls = () => {
    const seen = new Map(), out = [];
    for (const el of document.querySelectorAll("input,select,textarea")) {
      const type = el.tagName === "SELECT" ? "select" : el.tagName === "TEXTAREA" ? "textarea" : (el.getAttribute("type") || "text").toLowerCase();
      if (["hidden", "submit", "button", "reset", "image"].includes(type) || el.disabled || !visible(el)) continue;
      let label = labelOf(el), section = legend(el), members = [el];
      if (type === "radio") {
        members = [...document.querySelectorAll('input[type="radio"]')].filter(r => r.name === el.name && r.form === el.form);
        if (members[0] !== el) continue;
        label = section || clean(el.closest('[role="radiogroup"]')?.getAttribute("aria-label")) || label;
      }
      const base = [type, section, label].join("|");
      const n = (seen.get(base) || 0) + 1;
      seen.set(base, n);
      out.push({ key: n > 1 ? `${base}#${n}` : base, el, members, type, label, section });
    }
    return out;
  };
  const optionText = r => labelOf(r) || r.value;
  const read = c => {
    if (c.type === "radio") { const on = c.members.find(m => m.checked); return on ? optionText(on) : ""; }
    if (c.type === "checkbox") return c.el.checked ? "checked" : "";
    if (c.type === "password") return c.el.value ? "(entered)" : "";       // what it is stays in the page
    if (c.type === "select") return c.el.value === "" ? "" : clean(c.el.selectedOptions[0]?.textContent);
    return c.el.value;
  };
  const find = key => controls().find(c => c.key === key);
  const holding = el => controls().find(c => c.members.includes(el));

  // Playwright's own typing arrives as trusted input, so trust alone cannot tell a person from the assistant.
  // The assistant announces each write first. A trusted change to any other value belongs to a person. The value is
  // remembered rather than the moment, because browsers fire `change` later, when focus has already moved on.
  for (const kind of ["input", "change"]) {
    document.addEventListener(kind, event => {
      if (!event.isTrusted && event.target.type !== "file") return;      // the assistant never attaches a file, so somebody else did
      const c = holding(event.target);
      if (!c || (written.get(c.key) === read(c) && !edits.has(c.key))) return;
      edits.set(c.key, read(c));
    }, true);
  }

  const BUSY = /\b(?:loading|please wait|updating|fetching|saving|processing)\b/i;
  const settled = () => document.readyState === "complete" && !document.querySelector('[aria-busy="true"]') &&
    ![...document.querySelectorAll('[role="status"],[role="progressbar"],[aria-live],progress')]
      .some(el => visible(el) && (el.tagName === "PROGRESS" || BUSY.test(el.textContent)));

  const previewButton = () => [...document.querySelectorAll("button,input[type=submit],input[type=button]")]
    .find(b => visible(b) && !b.disabled && b.form && /\b(?:preview|review)\b/i.test(b.textContent || b.value) && !/\b(?:submit|send|apply)\b/i.test(b.textContent || b.value));

  return {
    settled,
    snapshot: () => controls().map(c => ({
      key: c.key, label: c.label, type: c.type, section: c.section, help: byIds(c.el, "aria-describedby"),
      options: c.type === "radio" ? c.members.map(optionText) : c.type === "select" ? [...c.el.options].filter(o => o.value !== "").map(o => clean(o.textContent)) : [],
      value: read(c), checked: c.type === "checkbox" && c.el.checked, step: c.el.getAttribute("step") || "",
      required: c.el.required || c.el.getAttribute("aria-required") === "true",
      invalid: c.type !== "radio" && c.type !== "checkbox" && c.el.value !== "" && c.el.willValidate && !c.el.validity.valid ? clean(c.el.title) || c.el.validationMessage || "wrong format" : "",
    })),
    edits: () => Object.fromEntries(edits),
    announce: (key, value) => { written.set(key, value); },
    element: key => find(key)?.el || null,
    choose: (key, text) => {
      const c = find(key), radio = c?.members.find(m => optionText(m) === text);
      if (!radio) return false;
      radio.click();
      return radio.checked;
    },
    hasPreview: () => !!previewButton(),
    buttons: () => [...document.querySelectorAll("button,input[type=submit]")].filter(visible).map(b => clean(b.textContent || b.value)),
    /* Check and click inside one task. No timer or handler can run between the two, so what was checked is what is sent. */
    previewIfIntact: (expected, protectedState) => {
      if (!settled()) return { ok: false, reason: "busy" };
      const now = controls(), changed = [];
      for (const [key, value] of Object.entries(expected)) {
        const c = now.find(x => x.key === key);
        if (!c || read(c) !== value) changed.push(key);
      }
      for (const [key, value] of Object.entries(protectedState)) {
        const c = now.find(x => x.key === key);
        if (!c || (read(c) !== value && !edits.has(key))) changed.push(key);
      }
      const unknown = now.map(c => c.key).filter(k => !(k in expected) && !(k in protectedState));
      if (changed.length || unknown.length) return { ok: false, reason: "changed", changed, unknown };
      const button = previewButton();
      if (!button) return { ok: false, reason: "no-preview" };
      const names = Object.fromEntries(now.map(c => [c.key, c.el.name]));
      button.click();
      return { ok: true, names };
    },
  };
})();
