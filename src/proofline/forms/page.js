/* Injected into the page. Reads controls the way a person does and never depends on IDs.
   Elements are looked up again on every use, so a replaced form cannot leave a stale reference behind. */
window.__proofline = window.__proofline || (() => {
  const edits = new Map();          // key -> value a person typed or chose
  const clean = s => (s || "").replace(/\s+/g, " ").trim();
  // A field in a section that is folded shut has a box and cannot be seen. Only checkVisibility knows.
  const visible = el => !!el && el.getClientRects().length > 0 && el.checkVisibility() && getComputedStyle(el).visibility !== "hidden";
  const written = new Map();        // key -> last value the assistant announced it would write

  const CONTROL = "input:not([type=hidden],[type=submit],[type=button],[type=reset],[type=image]),select,textarea";
  const HEADING = "h1,h2,h3,h4,h5,h6";
  const own = el => {               // text of a label without the text of controls nested in it
    const copy = el.cloneNode(true);
    copy.querySelectorAll("input,select,textarea,button").forEach(n => n.remove());
    return clean(copy.textContent);
  };
  const byIds = (el, attr) => clean((el.getAttribute(attr) || "").split(/\s+/).filter(Boolean)
    .map(id => document.getElementById(id)?.textContent || "").join(" "));
  const legend = el => clean(el.closest("fieldset")?.querySelector(":scope > legend")?.textContent);
  const isChoice = el => el.type === "radio" || el.type === "checkbox";

  let read_before = new Map();
  /* What a box shows, in order: pieces of text and controls. A line break or a new block ends a piece. */
  const pieces = box => {
    if (read_before.has(box)) return read_before.get(box);
    const out = [];
    let text = "";
    const end = (heading = false) => { if (clean(text)) out.push({ text: clean(text), heading }); text = ""; };
    const walk = node => {
      if (node.nodeType === Node.TEXT_NODE) { text += node.data; return; }
      if (node.nodeType !== Node.ELEMENT_NODE || node.matches("script,style,noscript,template,button,datalist,svg,output,legend,details:not([open])")) return;
      if (node.matches(CONTROL)) { if (visible(node)) { end(); out.push({ control: node }); } return; }
      const { display, visibility } = getComputedStyle(node);
      if (display === "none" || visibility === "hidden") return;
      // A complaint about what was entered comes and goes. It must not become the name of a field.
      if (node.matches("[role=alert],[role=status],[aria-live],[class*=error i],[class*=invalid i]") && !node.querySelector(CONTROL)) return;
      const apart = node.tagName === "BR" || !/^(?:inline|contents)/.test(display);
      if (apart) end();
      node.childNodes.forEach(walk);
      if (apart) end(node.matches(HEADING));
    };
    box.childNodes.forEach(walk);
    end();
    read_before.set(box, out);
    return out;
  };

  // The words right before a place in a row, without whole sentences: those explain and do not name.
  const leadingTo = (row, at) => {
    let first = at;
    while (row[first - 1]?.text) first -= 1;
    return row.slice(first, at).map(piece => piece.text).filter(text => text.length <= 80 && !/\w\.$/.test(text));
  };
  const labelled = el => el.labels?.length ? own(el.labels[0]) : "";

  /* The words that belong to a control when the page does not tie them to it. A box that holds this control and no other
     settles it. In a row of several, either every field has its words before it or every field has them after it. Where
     neither is so, nobody can say which words belong to which field, and then the field has no name. */
  const caption = (members, headings = false) => {
    const mine = piece => members.includes(piece.control), several = members.length > 1;
    for (let box = members[0].parentElement; box; box = box.parentElement) {
      const row = pieces(box).filter(piece => headings || !piece.heading), at = row.findIndex(mine), last = row.findLastIndex(mine);
      if (at < 0) return "";
      const before = leadingTo(row, at);
      // "Will you move? Yes ( ) No ( )": the words right before the first choice are its own, and the question comes before
      // those. It can be told from "Do you run? ( ) Yes ( ) No" by whether any words are left for the last choice.
      const left = row[last + 1]?.text && !(row[last + 2]?.control && !isChoice(row[last + 2].control));
      if (several && (before.at(-1) === labelled(members[0]) || !left && row.some((piece, i) => i > at && mine(piece) && row[i - 1].text))) before.pop();
      if (row.every(piece => !piece.control || mine(piece))) {
        const loose = [...box.querySelectorAll("label")].filter(l => !l.control && own(l));
        if (loose.length === 1 && !several) return own(loose[0]);
        const words = before.at(-1) || (several ? "" : row[last + 1]?.text);
        if (words && words.length <= 80) return words;
        continue;
      }
      const side = choices => {
        const kin = row.flatMap((piece, i) => piece.control && isChoice(piece.control) === choices ? [[row[i - 1]?.text, row[i + 1]?.text]] : []);
        return (kin.every(([left]) => left) ? "before" : "") + (kin.every(([, right]) => right) ? "after" : "");
      };
      if (several) return side(false).startsWith("before") ? before.at(-1) || "" : "";
      const where = side(isChoice(members[0]));
      if (where === "before") return row[at - 1].text;
      if (where === "after" || where === "beforeafter" && members[0].type === "checkbox") return row[at + 1].text;      // a box to tick stands before its words
      return where === "beforeafter" && !isChoice(members[0]) && /[:?]$/.test(row[at - 1].text) ? row[at - 1].text : "";
    }
    return "";
  };

  // "ex: name@example.com" or "0300-1234567" shows how an answer looks and does not say what is asked.
  const EXAMPLE = /^\W*(?:e\.?\s?g|ex|example|format|sample)\b|@|:\/\/|www\.|\d{3}|^[\W\d_]*$/i;
  const hintOf = el => { const hint = clean(el.getAttribute("placeholder")); return EXAMPLE.test(hint) ? "" : hint; };
  const labelOf = el => byIds(el, "aria-labelledby") || clean(el.getAttribute("aria-label")) || labelled(el) ||
    caption([el]) || hintOf(el) || (el.type === "radio" ? "" : caption([el], true)) || clean(el.title);

  /* What several fields have in common: "Date of birth" over day, month and year. The words stand before the first of
     them, and not right behind another field, because there they could be that one's. */
  const plain = text => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
  const groupOf = el => {
    for (let box = el.parentElement; box && !box.matches("form,body"); box = box.parentElement) {
      const fields = pieces(box).filter(piece => piece.control);
      if (fields.length > 8) return "";
      if (fields.length < 2) continue;
      const first = fields[0].control, name = plain(labelOf(first));
      for (const row of [pieces(box), pieces(box.parentElement)]) {
        const at = row.findIndex(piece => piece.control === first), lead = leadingTo(row, at).filter(text => plain(text) !== name);
        if (lead.length && !row.slice(0, at).some(piece => piece.control)) return lead.at(-1);
      }
    }
    return "";
  };
  // The last heading before a field. The only big one is the name of the page and not that of a part of it.
  const headingOver = el => {
    const over = [...document.querySelectorAll(HEADING)].filter(h => visible(h) && h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING).at(-1);
    return { [over?.tagName === "H1" && document.querySelectorAll("h1").length === 1 ? "page" : "heading"]: clean(over?.textContent) };
  };

  const controls = () => {
    read_before = new Map();
    const seen = new Map(), out = [];
    for (const el of document.querySelectorAll("input,select,textarea")) {
      const type = el.tagName === "SELECT" ? "select" : el.tagName === "TEXTAREA" ? "textarea" : (el.getAttribute("type") || "text").toLowerCase();
      if (["hidden", "submit", "button", "reset", "image"].includes(type) || el.disabled || el.readOnly || !visible(el)) continue;
      let label = labelOf(el), section = legend(el), members = [el];
      if (type === "radio") {
        members = [...document.querySelectorAll('input[type="radio"]')].filter(r => r.name === el.name && r.form === el.form);
        if (members[0] !== el) continue;
        label = section || clean(el.closest('[role="radiogroup"]')?.getAttribute("aria-label")) || caption(members) || caption(members, true) || label;
      }
      const base = [type, section, label].join("|");
      const n = (seen.get(base) || 0) + 1;
      seen.set(base, n);
      out.push({ key: n > 1 ? `${base}#${n}` : base, el, members, type, label, section });
    }
    return out;
  };
  // How to tell a person which field is meant when it has no name.
  const placeOf = (all, i) => {
    const named = all.slice(0, i).findLastIndex(c => c.label), n = i - named;
    return `${n === 1 ? "the" : `the ${n}${{ 2: "nd", 3: "rd" }[n] || "th"}`} field ${named < 0 ? "of the page" : `after “${all[named].label}”`}`.replace(/^the field of/, "the first field of");
  };
  const optionText = r => labelOf(r) || r.value;
  // "Please select" is not an answer, whatever value the page gave it.
  const isPrompt = option => option.value === "" || option.index === 0 && /^\W*(?:(?:please )?(?:select|choose|pick)\b.*)?$/i.test(clean(option.textContent));
  const read = c => {
    if (c.type === "radio") { const on = c.members.find(m => m.checked); return on ? optionText(on) : ""; }
    if (c.type === "checkbox") return c.el.checked ? "checked" : "";
    if (c.type === "password") return c.el.value ? "(entered)" : "";       // what it is stays in the page
    if (c.type === "select") return !c.el.selectedOptions[0] || isPrompt(c.el.selectedOptions[0]) ? "" : clean(c.el.selectedOptions[0].textContent);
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
    snapshot: () => controls().map((c, i, all) => ({
      key: c.key, label: c.label, type: c.type, section: c.section, help: byIds(c.el, "aria-describedby"),
      group: c.type === "radio" ? "" : groupOf(c.el), ...headingOver(c.el), hint: hintOf(c.el), purpose: clean(c.el.getAttribute("autocomplete")), code: c.el.name || "", place: c.label ? "" : placeOf(all, i),
      options: c.type === "radio" ? c.members.map(optionText) : c.type === "select" ? [...c.el.options].filter(o => !isPrompt(o)).map(o => clean(o.textContent)) : [],
      value: read(c), checked: c.type === "checkbox" && c.el.checked, step: c.el.getAttribute("step") || "",
      required: c.el.required || c.el.getAttribute("aria-required") === "true",
      invalid: c.type !== "radio" && c.type !== "checkbox" && c.el.value !== "" && c.el.willValidate && !c.el.validity.valid ? clean(c.el.title) || c.el.validationMessage || "wrong format" : "",
    })),
    edits: () => Object.fromEntries(edits),
    folded: () => [...document.querySelectorAll("details:not([open])")].filter(d => d.querySelector(CONTROL) && visible(d)).map(d => clean(d.querySelector("summary")?.textContent)),
    announce: (key, value) => { written.set(key, value); },
    element: key => find(key)?.el || null,
    /* Of several ways to write the same answer, the first that this control takes. */
    fits: (key, ways) => {
      const el = find(key)?.el;
      if (!el) return { found: false };
      const probe = el.cloneNode(true);
      const way = ways.find(text => { probe.value = text; return probe.value === text && probe.validity.valid && (!(probe.maxLength >= 0) || text.length <= probe.maxLength); });
      return { found: true, way: way ?? null, says: clean(el.title) || probe.validationMessage };
    },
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
