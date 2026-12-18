// The sunglasses on the home page. The page shows a still picture first; this replaces it once the 3D is ready,
// and the picture stays if WebGL is missing. Nothing animates in a loop: it only draws when something changes.
import { MathUtils } from 'three';
import { makeGlasses } from './glasses.js';
import { makeStage } from './stage.js';

const box = document.querySelector('[data-glasses]');
const calm = window.matchMedia('(prefers-reduced-motion: reduce)');
const REST = { x: 0.1, y: -0.5 };

function start() {
  const canvas = box.querySelector('canvas');
  const { renderer, scene, camera } = makeStage(canvas);
  const glasses = makeGlasses();
  scene.add(glasses);

  const now = { x: REST.x, y: calm.matches ? REST.y : REST.y - 0.9 };
  const goal = { ...REST };
  let frame = 0, last = 0, drag = null;

  function draw(time) {
    const step = Math.min((time - last) / 1000 || 0.016, 0.05);
    last = time;
    const ease = calm.matches ? 1 : 1 - Math.exp(-step * 5);
    now.x += (goal.x - now.x) * ease;
    now.y += (goal.y - now.y) * ease;
    glasses.rotation.set(now.x, now.y, 0);
    renderer.render(scene, camera);
    const moving = Math.abs(goal.x - now.x) + Math.abs(goal.y - now.y) > 0.0008;
    frame = moving ? requestAnimationFrame(draw) : 0;
  }
  function redraw() {
    if (!frame) {
      last = performance.now();
      frame = requestAnimationFrame(draw);
    }
  }
  function resize() {
    const { width, height } = box.getBoundingClientRect();
    if (!width || !height) return;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.fov = camera.aspect < 1.25 ? MathUtils.clamp(32 / camera.aspect, 26, 46) : 26;
    camera.updateProjectionMatrix();
    redraw();
  }

  canvas.addEventListener('pointerdown', (e) => {
    drag = { x: e.clientX, y: e.clientY, from: { ...goal } };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!drag) return;
    goal.y = drag.from.y + (e.clientX - drag.x) * 0.009;
    goal.x = MathUtils.clamp(drag.from.x + (e.clientY - drag.y) * 0.004, -0.12, 0.45);
    redraw();
  });
  for (const type of ['pointerup', 'pointercancel']) canvas.addEventListener(type, () => { drag = null; });
  canvas.addEventListener('keydown', (e) => {
    const turn = { ArrowLeft: -0.3, ArrowRight: 0.3 }[e.key];
    if (!turn) return;
    e.preventDefault();
    goal.y += turn;
    redraw();
  });

  for (const input of box.querySelectorAll('input[name="lens"]')) {
    const apply = () => {
      if (!input.checked) return;
      glasses.userData.setLens(input.dataset.color);
      redraw();
    };
    input.addEventListener('change', apply);
    apply();
  }

  new ResizeObserver(resize).observe(box);
  resize();
  glasses.rotation.set(now.x, now.y, 0);
  renderer.render(scene, camera);
  box.classList.add('is-3d');
}

if (box && !navigator.connection?.saveData) {
  try {
    start();
  } catch (error) {
    console.warn('3D preview is not available, showing the picture instead.', error.message);
  }
}
