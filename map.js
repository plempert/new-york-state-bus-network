// Zooming and panning for the network maps (.net-map), on phones and computers.
//
// How it works: the map is one SVG whose viewBox says which part of the map
// is visible. Zooming in by k shows a part 1/k as wide and 1/k as tall, so
// everything inside looks k times bigger. Lines keep their thickness because
// of vector-effect="non-scaling-stroke" (set in the SVG). Dots and names
// would grow with the zoom, so this script divides their size by k.
//
// Which names show at which zoom was worked out by build_site.py: each name
// has data-z (1, 2, 4 or 8), and it shows once the zoom reaches that number.
//
// Ways to zoom: the + and − buttons, double-click / double-tap, pinching
// with two fingers, and pinching on a trackpad (which browsers report as a
// wheel event with ctrlKey set). Once zoomed in, drag to move around.

for (const box of document.querySelectorAll(".net-map")) setUpMap(box);

function setUpMap(box) {
  const svg = box.querySelector("svg");
  const [, , W, H] = svg.getAttribute("viewBox").split(" ").map(Number);
  const MAX = 8;
  // The visible part of the map, in map units: left, top, width, height.
  let view = { x: 0, y: 0, w: W, h: H };

  const dotsAndRings = svg.querySelectorAll("[data-r]");
  const names = svg.querySelectorAll("text[data-z]");
  const zoomOut = box.querySelector('[data-zoom="0.5"]');

  function draw() {
    const k = W / view.w;
    svg.setAttribute("viewBox", `${view.x} ${view.y} ${view.w} ${view.h}`);
    svg.style.setProperty("--k", k);           // style.css divides font sizes by this
    for (const c of dotsAndRings) c.setAttribute("r", c.dataset.r / k);
    for (const t of names) t.style.display = Number(t.dataset.z) <= k + 0.01 ? "" : "none";
    box.classList.toggle("zoomed", k > 1.01);
    zoomOut.disabled = k <= 1.01;
  }

  // Zoom by `factor`, keeping the map point under (px, py) where it is on screen.
  function zoomAt(px, py, factor) {
    const k = Math.min(MAX, Math.max(1, (W / view.w) * factor));
    const p = toMap(px, py);
    const fx = (p.x - view.x) / view.w;         // where p is across the view, 0..1
    const fy = (p.y - view.y) / view.h;
    const w = W / k, h = H / k;
    view = { x: p.x - fx * w, y: p.y - fy * h, w, h };
    keepInside();
    draw();
  }

  // Move the view by (dx, dy) screen pixels.
  function panBy(dx, dy) {
    const perPixel = view.w / svg.getBoundingClientRect().width;
    view.x -= dx * perPixel;
    view.y -= dy * perPixel;
    keepInside();
    draw();
  }

  // Don't let the view slide off the map.
  function keepInside() {
    view.x = Math.min(Math.max(view.x, 0), W - view.w);
    view.y = Math.min(Math.max(view.y, 0), H - view.h);
  }

  // Screen position -> map units, using the SVG's own conversion.
  function toMap(px, py) {
    const pt = svg.createSVGPoint();
    pt.x = px;
    pt.y = py;
    return pt.matrixTransform(svg.getScreenCTM().inverse());
  }

  function center() {
    const r = svg.getBoundingClientRect();
    return [r.left + r.width / 2, r.top + r.height / 2];
  }

  // + and − buttons zoom around the middle of the map.
  for (const button of box.querySelectorAll("[data-zoom]")) {
    button.addEventListener("click", () => zoomAt(...center(), Number(button.dataset.zoom)));
  }

  svg.addEventListener("dblclick", (e) => {
    e.preventDefault();
    zoomAt(e.clientX, e.clientY, 2);
  });

  // Trackpad pinch (ctrlKey wheel). A plain mouse wheel keeps scrolling the page.
  svg.addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY / 100));
  }, { passive: false });

  // Fingers and mouse: one pointer drags (when zoomed in), two pinch.
  const pointers = new Map();                  // pointerId -> {x, y}
  let moved = 0;                               // how far this gesture has moved

  svg.addEventListener("pointerdown", (e) => {
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.size === 1) moved = 0;
  });

  svg.addEventListener("pointermove", (e) => {
    const before = pointers.get(e.pointerId);
    if (!before) return;
    const now = { x: e.clientX, y: e.clientY };

    if (pointers.size === 2) {
      // Pinch: zoom by how much the distance between the fingers changed,
      // around the point between them, and follow that point as it moves.
      const [other] = [...pointers].filter(([id]) => id !== e.pointerId).map(([, p]) => p);
      const oldDist = Math.hypot(before.x - other.x, before.y - other.y);
      const newDist = Math.hypot(now.x - other.x, now.y - other.y);
      if (oldDist > 0) zoomAt((now.x + other.x) / 2, (now.y + other.y) / 2, newDist / oldDist);
      panBy((now.x - before.x) / 2, (now.y - before.y) / 2);
    } else if (pointers.size === 1 && box.classList.contains("zoomed")) {
      panBy(now.x - before.x, now.y - before.y);
    }
    moved += Math.abs(now.x - before.x) + Math.abs(now.y - before.y);
    pointers.set(e.pointerId, now);
  });

  for (const type of ["pointerup", "pointercancel", "pointerleave"]) {
    svg.addEventListener(type, (e) => pointers.delete(e.pointerId));
  }

  // After a drag, the release isn't a tap: don't open the town under it.
  svg.addEventListener("click", (e) => {
    if (moved > 6) {
      e.preventDefault();
      e.stopPropagation();
    }
  }, true);

  // Stop the browser from dragging a town's link when the mouse drags the map.
  svg.addEventListener("dragstart", (e) => e.preventDefault());

  draw();
}
