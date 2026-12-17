// 3D view of a folding. Python gives the flat sheet and the angle of every crease at a few steps of
// the folding (FoldingModel.scene); the panels are placed here, which takes milliseconds.
// Nothing is computed or drawn unless something changes.

// ---------- geometry

/** Positions of all points at each step, the first one flat: Float32Array(3 * points) each. */
export function poses(scene) {
  const { points, faces, creases } = scene, n = points.length;
  const side = new Map();  // directed edge -> face on its left
  faces.forEach((f, i) => f.forEach((b, k) => side.set(f.at(k - 1) * n + b, i)));
  const crease = new Map();
  creases.forEach(([a, b], i) => { crease.set(a * n + b, i); crease.set(b * n + a, i); });

  // order in which to place the faces, each one from a neighbour; start from the middle
  const middle = faces.reduce((best, f, i) => {
    const d = Math.hypot(...[0, 1].map(k => f.reduce((s, v) => s + points[v][k], 0) / f.length));
    return d < best[0] ? [d, i] : best;
  }, [Infinity, 0])[1];
  const order = [[middle, -1]], seen = new Set([middle]);
  for (const [i] of order) {
    faces[i].forEach((b, k) => {
      const a = faces[i].at(k - 1), j = side.get(b * n + a);
      if (j === undefined || seen.has(j)) return;
      seen.add(j);
      order.push([j, i, b, a, crease.get(a * n + b)]);
    });
  }

  const flat = new Float32Array(3 * n);
  points.forEach((p, i) => flat.set([p[0], p[1], 0], 3 * i));
  return [flat, ...scene.angles.map(angles => {
    const place = [], X = new Float32Array(3 * n);
    for (const [j, from, b, a, c] of order) {
      const M = from < 0 ? [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0]
        : c === undefined ? place[from] : times(place[from], hinge(points[b], points[a], angles[c] * Math.PI / 180));
      place[j] = M;
      for (const v of faces[j]) {
        const [x, y] = points[v];
        for (let k = 0; k < 3; k++) X[3 * v + k] = M[4 * k] * x + M[4 * k + 1] * y + M[4 * k + 3];
      }
    }
    return level(X, faces);
  })];
}

/** Rotation about the line from p to q in the plane, as the rows of a 3 x 4 matrix. */
function hinge(p, q, angle) {
  let x = q[0] - p[0], y = q[1] - p[1];
  const l = Math.hypot(x, y), c = Math.cos(angle), s = Math.sin(angle), o = 1 - c;
  x /= l; y /= l;
  const r = [c + x * x * o, x * y * o, y * s, x * y * o, c + y * y * o, -x * s, -y * s, x * s, c];
  return [0, 1, 2].flatMap(k => [r[3 * k], r[3 * k + 1], r[3 * k + 2],
    [p[0], p[1], 0][k] - r[3 * k] * p[0] - r[3 * k + 1] * p[1]]);
}

function times(A, B) {
  const out = [];
  for (let i = 0; i < 3; i++) for (let j = 0; j < 4; j++)
    out.push(A[4 * i] * B[j] + A[4 * i + 1] * B[4 + j] + A[4 * i + 2] * B[8 + j] + (j === 3 ? A[4 * i + 3] : 0));
  return out;
}

/** Turn the sheet so that it faces up on average, and centre it. */
function level(X, faces) {
  const N = [0, 0, 0];
  for (const f of faces) for (let i = 1; i < f.length - 1; i++) {
    const [a, b, c] = [f[0], f[i], f[i + 1]].map(v => X.subarray(3 * v, 3 * v + 3));
    const u = [0, 1, 2].map(k => b[k] - a[k]), w = [0, 1, 2].map(k => c[k] - a[k]);
    for (let k = 0; k < 3; k++) N[k] += u[(k + 1) % 3] * w[(k + 2) % 3] - u[(k + 2) % 3] * w[(k + 1) % 3];
  }
  const l = Math.hypot(...N) || 1, [x, y, z] = N.map(v => v / l), o = 1 / (1 + Math.max(z, -0.99));
  // the smallest rotation taking (x, y, z) to the vertical
  const r = [1 - x * x * o, -x * y * o, -x, -x * y * o, 1 - y * y * o, -y, x, y, z], sum = [0, 0, 0];
  for (let i = 0; i < X.length; i += 3) {
    const p = [X[i], X[i + 1], X[i + 2]];
    for (let k = 0; k < 3; k++) sum[k] += X[i + k] = r[3 * k] * p[0] + r[3 * k + 1] * p[1] + r[3 * k + 2] * p[2];
  }
  for (let i = 0; i < X.length; i++) X[i] -= sum[i % 3] / (X.length / 3);
  return X;
}

/** Triangles of a polygon whose corners are in counterclockwise order. */
export function triangulate(face, points) {
  const left = [...face], out = [];
  const area = (a, b, c) => (points[b][0] - points[a][0]) * (points[c][1] - points[a][1])
    - (points[b][1] - points[a][1]) * (points[c][0] - points[a][0]);
  while (left.length > 3) {
    const i = left.findIndex((b, k) => {
      const a = left.at(k - 1), c = left[(k + 1) % left.length];
      return area(a, b, c) > 1e-9 && left.every(p => p === a || p === b || p === c
        || area(a, b, p) < 0 || area(b, c, p) < 0 || area(c, a, p) < 0);
    });
    const k = Math.max(i, 0);
    out.push([left.at(k - 1), left[k], left[(k + 1) % left.length]]);
    left.splice(k, 1);
  }
  return [...out, left];
}

// ---------- drawing

const COMMON = `#version 300 es
precision highp float;
uniform mat4 view; uniform float heights; uniform float nearer;`;
const PANELS = [COMMON + `
in vec3 at; in vec3 colour; out vec3 c; out vec3 p;
void main() { p = vec3(at.xy, at.z * heights); c = colour; gl_Position = view * vec4(p, 1.); }`, COMMON + `
in vec3 c; in vec3 p; out vec4 o;
void main() {
  vec3 n = normalize(cross(dFdx(p), dFdy(p)));
  const vec3 light = normalize(vec3(-.45, .7, .55));
  o = vec4(c * (1. + .8 * (abs(dot(n, light)) - light.z)), 1.);
}`];
const LINES = [COMMON + `
in vec3 at;
void main() { gl_Position = view * vec4(at.xy, at.z * heights, 1.); gl_Position.z -= nearer * gl_Position.w; }`, COMMON + `
out vec4 o;
void main() { o = vec4(.23, .21, .19, 1.); }`];

let webgl;
/** Tested once: browsers allow few WebGL contexts, and drop the oldest ones. */
export const supported = () => webgl ??= (() => {
  const gl = document.createElement("canvas").getContext("webgl2");
  gl?.getExtension("WEBGL_lose_context")?.loseContext();
  return !!gl;
})();

export class View3D {
  /** In `box`, an element with a size of its own. */
  constructor(box) {
    this.canvas = Object.assign(document.createElement("canvas"), { tabIndex: 0 });
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", "The folded sheet in 3D. Drag or use the arrow keys to turn it.");
    this.text = document.createElement("canvas");
    box.append(this.canvas, this.text);
    this.fold = 1; this.heights = 1;
    this.home();
    this.start();
    this.canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); this.gl = null; });
    this.canvas.addEventListener("webglcontextrestored", () => { this.start(); this.upload(); });
    new ResizeObserver(() => this.draw()).observe(box);
    this.controls();
  }

  home() { this.yaw = 0; this.tilt = 0.75; this.zoom = 1; this.draw(); }

  start() {
    const gl = this.gl = this.canvas.getContext("webgl2", { antialias: true, alpha: true });
    this.programs = [PANELS, LINES].map(sources => {
      const program = gl.createProgram();
      sources.forEach((source, i) => {
        const shader = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        gl.attachShader(program, shader);
      });
      gl.bindAttribLocation(program, 0, "at");
      gl.bindAttribLocation(program, 1, "colour");
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
      return Object.assign(program, Object.fromEntries(["view", "heights", "nearer"].map(
        name => [name + "At", gl.getUniformLocation(program, name)])));
    });
    this.buffers = [gl.createBuffer(), gl.createBuffer(), gl.createBuffer()];
    gl.enable(gl.DEPTH_TEST);
  }

  show(scene) {
    this.scene = scene;
    this.poses = poses(scene);
    this.corners = []; this.colours = [];
    scene.faces.forEach((f, i) => {
      for (const t of triangulate(f, scene.points)) {
        this.corners.push(...t);
        for (let k = 0; k < 3; k++) this.colours.push(...scene.colours[i]);
      }
    });
    const n = scene.points.length, count = new Map();
    for (const f of scene.faces) f.forEach((b, k) => {
      const a = f.at(k - 1), key = Math.min(a, b) * n + Math.max(a, b);
      count.set(key, (count.get(key) || 0) + 1);
    });
    const rim = [...count].filter(([, c]) => c === 1).flatMap(([key]) => [Math.floor(key / n), key % n]);
    this.ends = [...scene.creases.flat(), ...rim];
    this.measure();
    this.upload();
  }

  upload() {
    if (!this.gl || !this.scene) return;
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buffers[1]);
    gl.bufferData(gl.ARRAY_BUFFER, new Uint8Array(this.colours), gl.STATIC_DRAW);
    this.moved = true;
    this.draw();
  }

  setFold(t) { this.fold = t; this.moved = true; this.draw(); }
  setHeights(h) { this.heights = h; this.measure(); this.draw(); }

  /** Radius of a ball holding the sheet at every step, so that it stays in view however it is turned. */
  measure() {
    this.size = 0;
    for (const X of this.poses ?? []) for (let i = 0; i < X.length; i += 3)
      this.size = Math.max(this.size, Math.hypot(X[i], X[i + 1], X[i + 2] * this.heights));
  }

  /** Unfold or fold, then resolve. A later call replaces this one. */
  animate(to, ms) {
    const from = this.fold, me = this.animation = {};
    if (matchMedia("(prefers-reduced-motion: reduce)").matches || from === to) {
      this.setFold(to);
      return Promise.resolve();
    }
    return new Promise(done => {
      let start;
      const step = now => {
        if (this.animation !== me) return done();
        const t = Math.min(1, (now - (start ??= now)) / ms);
        this.setFold(from + (to - from) * t * t * (3 - 2 * t));
        t < 1 ? requestAnimationFrame(step) : done();
      };
      requestAnimationFrame(step);
    });
  }

  /** Draw at the next frame, once, however many changes there are before it. */
  draw() {
    this.waiting ??= requestAnimationFrame(() => { this.waiting = null; this.paint(); });
  }

  move() {
    const last = this.poses.length - 1, x = this.fold * last, i = Math.min(Math.floor(x), last - 1), t = x - i;
    const [A, B] = [this.poses[i], this.poses[i + 1]], X = this.X = new Float32Array(A.length);
    for (let k = 0; k < X.length; k++) X[k] = A[k] + (B[k] - A[k]) * t;
    const gl = this.gl;
    [[this.corners, 0], [this.ends, 2]].forEach(([list, buffer]) => {
      const out = new Float32Array(3 * list.length);
      list.forEach((v, k) => { out[3 * k] = X[3 * v]; out[3 * k + 1] = X[3 * v + 1]; out[3 * k + 2] = X[3 * v + 2]; });
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buffers[buffer]);
      gl.bufferData(gl.ARRAY_BUFFER, out, gl.DYNAMIC_DRAW);
    });
    this.moved = false;
  }

  paint() {
    const { gl, canvas } = this, w = canvas.clientWidth, h = canvas.clientHeight;
    if (!gl || !this.scene || !w || !h) return;
    if (this.moved) this.move();
    const ratio = Math.min(devicePixelRatio || 1, 2), W = Math.round(w * ratio), H = Math.round(h * ratio);
    for (const c of [canvas, this.text]) if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    const view = this.matrix(w / h);
    gl.viewport(0, 0, W, H);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    this.programs.forEach((program, i) => {
      gl.useProgram(program);
      gl.uniformMatrix4fv(program.viewAt, false, view);
      gl.uniform1f(program.heightsAt, this.heights);
      gl.uniform1f(program.nearerAt, 0.0006);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buffers[2 * i]);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      if (i) gl.disableVertexAttribArray(1);
      else {
        gl.bindBuffer(gl.ARRAY_BUFFER, this.buffers[1]);
        gl.enableVertexAttribArray(1);
        gl.vertexAttribPointer(1, 3, gl.UNSIGNED_BYTE, true, 0, 0);
      }
      gl.drawArrays(i ? gl.LINES : gl.TRIANGLES, 0, (i ? this.ends : this.corners).length);
    });
    this.labels(view, W, H);
  }

  /** Column by column: turn, tilt, then look at the sheet from a distance. */
  matrix(aspect) {
    const a = this.yaw + this.scene.turn * Math.PI / 180, s = 1 / this.size;
    const [ca, sa, ct, st] = [Math.cos(a), Math.sin(a), Math.cos(this.tilt), Math.sin(this.tilt)];
    const far = 3.4, f = 3.1 * this.zoom * Math.min(1, aspect), [near, end] = [far - 2, far + 2];
    const d = (end + near) / (near - end), e = 2 * end * near / (near - end);
    const column = (x, y, z, w) => [x * f / aspect, y * f, z * d + w * e, -z];
    const m = [column(ca * s, sa * ct * s, -sa * st * s, 0), column(-sa * s, ca * ct * s, -ca * st * s, 0),
      column(0, st * s, ct * s, 0), [0, 0, -far * d + e, far]].flat();
    return new Float32Array(m);
  }

  labels(view, W, H) {
    const c = this.text.getContext("2d"), X = this.X, all = this.scene.labels;
    c.clearRect(0, 0, W, H);
    c.fillStyle = "#3b3630"; c.textAlign = "center"; c.textBaseline = "middle";
    const project = p => {
      const q = [0, 1, 3].map(k => view[k] * p[0] + view[4 + k] * p[1] + view[8 + k] * p[2] * this.heights + view[12 + k]);
      return [(q[0] / q[2] + 1) * W / 2, (1 - q[1] / q[2]) * H / 2];
    };
    const middle = list => [0, 1, 2].map(k => list.reduce((s, v) => s + X[3 * v + k], 0) / list.length);
    const ratio = W / this.canvas.clientWidth;
    const size = Math.min(17, 60 * this.zoom / Math.sqrt(all.length)) * ratio;
    if (size < 7 * ratio) return;  // too many to read: they appear when zooming in
    c.font = `italic ${size}px Georgia, serif`;
    for (const [text, tip, behind] of all) {
      const p = project(middle(tip)), q = project(middle(behind)), l = Math.hypot(p[0] - q[0], p[1] - q[1]) || 1;
      const away = size * 0.5 + Math.min(text.length, 12) * size * 0.2 * Math.abs(p[0] - q[0]) / l;
      c.fillText(text.length > 12 && this.zoom < 1.5 ? text.slice(0, 11) + "…" : text,
        p[0] + (p[0] - q[0]) / l * away, p[1] + (p[1] - q[1]) / l * away);
    }
  }

  controls() {
    const fingers = new Map(), el = this.canvas;
    const turn = (dx, dy) => {
      this.yaw += dx;
      this.tilt = Math.min(1.5, Math.max(0, this.tilt + dy));
      this.draw();
    };
    const zoom = by => { this.zoom = Math.min(12, Math.max(0.5, this.zoom * by)); this.draw(); };
    const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
    el.addEventListener("pointerdown", e => { el.setPointerCapture(e.pointerId); fingers.set(e.pointerId, [e.clientX, e.clientY]); });
    for (const end of ["pointerup", "pointercancel"]) el.addEventListener(end, e => fingers.delete(e.pointerId));
    el.addEventListener("pointermove", e => {
      const last = fingers.get(e.pointerId);
      if (!last) return;
      const before = fingers.size === 2 && spread();
      fingers.set(e.pointerId, [e.clientX, e.clientY]);
      if (before) zoom(spread() / before);
      else if (fingers.size === 1) turn((e.clientX - last[0]) * 0.008, (last[1] - e.clientY) * 0.008);
    });
    el.addEventListener("wheel", e => { e.preventDefault(); zoom(Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) * 0.003)); }, { passive: false });
    el.addEventListener("dblclick", () => this.home());
    el.addEventListener("keydown", e => {
      const by = { ArrowLeft: [-.1, 0], ArrowRight: [.1, 0], ArrowUp: [0, -.1], ArrowDown: [0, .1] }[e.key];
      if (by) turn(...by);
      else if (e.key === "+" || e.key === "-") zoom(e.key === "+" ? 1.15 : 1 / 1.15);
      else return;
      e.preventDefault();
    });
  }
}
