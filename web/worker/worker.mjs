// Runs Proofline's typed checks in the visitor's browser. Nothing typed on the page leaves it.
import { loadPyodide } from "./pyodide.mjs";

const PYTHON = `
import json, sys
sys.path.insert(0, "/home/pyodide")
from proofline.additions import additions
from proofline.engine import verify
from proofline.model import source_version

def answer(request):
    ask = json.loads(request)
    if ask["kind"] == "additions":
        from dataclasses import asdict
        result = [asdict(a) for a in additions(ask["original"], ask["text"], ask["evidence"], list(ask["evidence"]))]
    elif ask["kind"] == "versions":
        result = {source: source_version(text) for source, text in ask["evidence"].items()}
    else:
        result = verify(ask["case"]).to_dict()
    return json.dumps(result)
`;

const ready = (async () => {
  const [python, files] = await Promise.all([loadPyodide(), fetch(new URL("./proofline.json", import.meta.url)).then((r) => r.json())]);
  for (const [name, text] of Object.entries(files)) {
    const target = `/home/pyodide/proofline/${name}`;
    python.FS.mkdirTree(target.slice(0, target.lastIndexOf("/")));
    python.FS.writeFile(target, text);
  }
  python.runPython(PYTHON);
  return python.globals.get("answer");
})();
ready.then(() => postMessage({ ready: true }), (error) => postMessage({ failed: String(error) }));

onmessage = async ({ data }) => {
  try {
    const answer = await ready;
    const started = performance.now();
    postMessage({ id: data.id, result: JSON.parse(answer(JSON.stringify(data.ask))), ms: performance.now() - started });
  } catch (error) {
    postMessage({ id: data.id, error: String(error) });
  }
};
