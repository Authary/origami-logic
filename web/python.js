// Calls to the functions of origami_logic/web.py, which run in the background (worker.js).
const worker = new Worker(new URL("worker.js", import.meta.url), { type: "module" });
const waiting = new Map();
let count = 0;
worker.onmessage = ({ data }) => { waiting.get(data.id)(data.result); waiting.delete(data.id); };

/** The result of a function; `error` is a message for the user if there is no result. */
export const python = (call, ...args) => new Promise(done => {
  waiting.set(++count, done);
  worker.postMessage({ id: count, call, args });
});

/** What to do if Python cannot start. */
export const onFailure = report => { worker.onerror = e => report(e.message || "see the browser console"); };
