/**
 * Character studio: Felipe on his own, framed exactly like the reference illustration so
 * the two can be compared side by side (dev tool, open /studio.html).
 */
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { applyHostLook } from './hostLook';
import { setupStudioRig } from './lighting';
import { applyHostToon } from './toon';

const params = new URLSearchParams(location.search);
const canvas = document.getElementById('studio-canvas') as HTMLCanvasElement;
const panel = document.getElementById('view') as HTMLElement;
const refPanel = document.getElementById('ref') as HTMLElement;
const overlay = document.getElementById('overlay') as HTMLImageElement;

if (params.get('solo')) {
  refPanel.style.display = 'none';
  document.body.classList.add('solo');
}
overlay.style.opacity = params.get('overlay') ?? '0';

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.setClearColor(0x000000, 0);

const scene = new THREE.Scene();

// ?style=toon shows the flat illustration version (handy for checking proportions against
// the 2D reference); the default is the lit 3D look used in the game.
const toon = params.get('style') === 'toon';
if (!toon) setupStudioRig(renderer, scene, { shadowSize: 4.5, shadowMapSize: 2048, target: new THREE.Vector3(0, 1.5, 0) });

// Reference crop in host units: 350 px per unit, split line at px x=845, eye line (px y=810) at 1.86.
const REF = { left: (0 - 845) / 350, right: (1513 - 845) / 350, top: 1.86 + 810 / 350, bottom: 1.86 + (810 - 2000) / 350 };
const cx = (REF.left + REF.right) / 2;
const cy = (REF.top + REF.bottom) / 2;

let zoomX = cx;
let zoomY = cy;
let zoomK = 1;
const zoom = params.get('zoom');
if (zoom) {
  // zoom=px_x,px_y,scale in reference pixels
  const [zx, zy, zk] = zoom.split(',').map(Number);
  zoomX = (zx - 845) / 350;
  zoomY = 1.86 + (810 - zy) / 350;
  zoomK = zk || 1;
}
const halfW = (REF.right - REF.left) / 2 / zoomK;
const halfH = (REF.top - REF.bottom) / 2 / zoomK;

const ortho = new THREE.OrthographicCamera(-halfW, halfW, halfH, -halfH, 0.1, 100);
const persp = new THREE.PerspectiveCamera(28, 1513 / 2000, 0.1, 100);
const orbit = params.get('view') === 'orbit';
const camera: THREE.Camera = orbit ? persp : ortho;

const yaw = THREE.MathUtils.degToRad(Number(params.get('yaw') ?? 0));
const pitch = THREE.MathUtils.degToRad(Number(params.get('pitch') ?? 0));
const dist = orbit ? Number(params.get('dist') ?? 12.5) : 30;
const target = new THREE.Vector3(
  orbit ? Number(params.get('tx') ?? 0) : zoomX,
  orbit ? Number(params.get('ty') ?? 1.4) : zoomY,
  0,
);
camera.position.set(
  target.x + dist * Math.sin(yaw) * Math.cos(pitch),
  target.y + dist * Math.sin(pitch),
  target.z + dist * Math.cos(yaw) * Math.cos(pitch),
);
camera.lookAt(target);

const controls = new OrbitControls(camera, canvas);
controls.target.copy(target);
controls.update();
controls.enabled = orbit;

function resize(): void {
  const w = panel.clientWidth;
  const h = panel.clientHeight;
  renderer.setSize(w, h, false);
  persp.aspect = w / h;
  persp.updateProjectionMatrix();
}
window.addEventListener('resize', resize);
resize();

new GLTFLoader().load('./models/felipe_host.glb', (gltf) => {
  const host = gltf.scene;
  scene.add(host);
  if (toon) applyHostToon(host, { distGrow: 0 });
  else applyHostLook(host);
  document.title = 'Felipe Character Studio (ready)';
});

function tick(): void {
  requestAnimationFrame(tick);
  if (orbit) controls.update();
  renderer.render(scene, camera);
}
tick();
