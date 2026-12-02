import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

export interface StudioRigOptions {
  /** Half-size of the key light's shadow frustum, in world units. */
  shadowSize?: number;
  shadowMapSize?: number;
  /** Point the rig aims at. */
  target?: THREE.Vector3;
}

/**
 * Soft "designer toy" studio rig shared by the game and the character studio: gentle
 * room reflections, a warm key from the viewer's right (the lit half of Felipe's face),
 * an electric cyan rim from the left and a lavender fill.
 */
export function setupStudioRig(renderer: THREE.WebGLRenderer, scene: THREE.Scene, opts: StudioRigOptions = {}): void {
  const target = opts.target ?? new THREE.Vector3();
  const d = opts.shadowSize ?? 9.5;

  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;

  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.32;
  pmrem.dispose();

  scene.add(new THREE.HemisphereLight(0xd6ecff, 0x7460d0, 0.55));

  const key = new THREE.DirectionalLight(0xfff3f7, 2.5);
  key.position.set(target.x + 8.5, target.y + 11.0, target.z + 9.0);
  key.target.position.copy(target);
  key.castShadow = true;
  key.shadow.mapSize.set(opts.shadowMapSize ?? 4096, opts.shadowMapSize ?? 4096);
  key.shadow.camera.near = 1;
  key.shadow.camera.far = 42;
  key.shadow.camera.left = -d;
  key.shadow.camera.right = d;
  key.shadow.camera.top = d;
  key.shadow.camera.bottom = -d;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.03;
  key.shadow.radius = 5;
  scene.add(key, key.target);

  const rim = new THREE.DirectionalLight(0x35e6ff, 2.6);
  rim.position.set(target.x - 10.0, target.y + 4.5, target.z - 5.5);
  rim.target.position.copy(target);
  scene.add(rim, rim.target);

  const fill = new THREE.DirectionalLight(0xa890ff, 0.65);
  fill.position.set(target.x - 6.0, target.y + 3.5, target.z + 10.0);
  fill.target.position.copy(target);
  scene.add(fill, fill.target);
}
