// Runs the Python package in the background, so that the page never freezes.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

const ready = (async () => {
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const py = await loadPyodide({ indexURL: PYODIDE });
  // a failed download is only logged by loadPackage: look at what is there, and try again
  const wanted = ["micropip", "numpy", "python-sat"];
  let missing = wanted, problem = "";
  for (let attempt = 0; missing.length && attempt < 4; attempt++) {
    if (attempt) await new Promise(r => setTimeout(r, 500 * attempt));
    await py.loadPackage(missing, { messageCallback: () => {}, errorCallback: m => { problem = m; } });
    missing = wanted.filter(p => !(p in py.loadedPackages));
  }
  if (missing.length) throw new Error(`could not download ${missing.join(", ")}; reload the page to try again. ${problem}`);
  await py.pyimport("micropip").install("lark==1.3.1");
  const zip = await fetch(new URL("origami_logic.zip", import.meta.url));
  if (!zip.ok) throw new Error("origami_logic.zip is missing: run tools/build_web.py");
  py.unpackArchive(await zip.arrayBuffer(), "zip");
  return py.pyimport("origami_logic.web");
})();

self.onmessage = async ({ data: { id, call, args } }) => {
  try {
    const api = await ready;
    self.postMessage({ id, result: JSON.parse(api[call](...args)) });
  } catch (e) {
    self.postMessage({ id, result: { error: String(e.message || e).trim().split("\n").pop() } });
  }
};
