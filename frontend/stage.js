// Light, camera and the sunlit floor that the glasses stand on. Shared by the hero and the product pictures.
import {
  DirectionalLight, Mesh, NeutralToneMapping, PCFShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, Scene,
  ShadowMaterial, WebGLRenderer,
} from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

export function makeStage(canvas, { shadow = 0.32, preserveDrawingBuffer = false } = {}) {
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, preserveDrawingBuffer });
  renderer.toneMapping = NeutralToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;

  const scene = new Scene();
  scene.environment = new PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.03).texture;
  scene.environmentIntensity = 0.85;

  const sun = new DirectionalLight('#fff3d6', 2.6);
  sun.position.set(-9, 17, 13);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.radius = 5;
  Object.assign(sun.shadow.camera, { left: -16, right: 16, top: 16, bottom: -16, near: 1, far: 60 });
  scene.add(sun);

  const floor = new Mesh(new PlaneGeometry(120, 120), new ShadowMaterial({ opacity: shadow }));
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -3.15;
  floor.receiveShadow = true;
  scene.add(floor);

  const camera = new PerspectiveCamera(26, 1, 1, 200);
  camera.position.set(0, 9, 37);
  camera.lookAt(0, -2.4, -2); // a little below the glasses, which leaves room for the title
  return { renderer, scene, camera, floor };
}

// Fill the frame: at least this much floor is visible across, so a phone shows the whole pair too
const WIDTH = 23, HEIGHT = 17.5, DISTANCE = 38.8;
export function frame(camera, aspect) {
  camera.aspect = aspect;
  const half = Math.max(HEIGHT / 2, WIDTH / 2 / aspect);
  camera.fov = (Math.atan(half / DISTANCE) * 360) / Math.PI;
  camera.updateProjectionMatrix();
}
