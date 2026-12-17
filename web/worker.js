// Runs the Python package in the background, so that the page never freezes.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";

const ready = (async () => {
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const py = await loadPyodide({ indexURL: PYODIDE });
  await py.loadPackage(["micropip", "numpy", "python-sat"], { messageCallback: () => {} });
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
