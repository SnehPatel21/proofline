/* Shared by the sandbox forms. A preview prints the values and counts itself. Nothing leaves the tab. */
window.sandbox = (() => {
  let previews = 0;
  const attach = form => {
    form.addEventListener("submit", event => {
      event.preventDefault();
      previews += 1;
      const values = {};
      for (const [name, value] of new FormData(form)) values[name] = value;
      document.querySelector("output").textContent = JSON.stringify({ previews, ...values }, null, 2);
    });
  };
  const status = text => { document.querySelector("#state").textContent = text; };
  const randomId = () => "f" + Math.random().toString(36).slice(2, 9);
  return { attach, status, randomId };
})();
