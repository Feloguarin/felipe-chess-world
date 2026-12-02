import * as THREE from 'three';

/**
 * Felipe's 3D look: soft, glossy "designer toy" materials in the spirit of a Cinema 4D
 * render. Colours and surface finish come from the GLB (material extras written by
 * tools/blender/build_felipe.py); the illustration's signature light/shadow split is
 * painted into the base colour and then shaded by the real lights.
 */

interface HostExtras {
  lit?: string;
  shadow?: string;
  split?: number;
  rough?: number;
  coat?: number;
  sheen?: number;
}

function makeMaterial(name: string, x: HostExtras, fallback: THREE.Color): THREE.MeshPhysicalMaterial {
  const lit = new THREE.Color(x.lit ?? fallback);
  const shadow = new THREE.Color(x.shadow ?? x.lit ?? fallback);
  const sheen = x.sheen ?? 0;
  const mat = new THREE.MeshPhysicalMaterial({
    name,
    color: lit,
    roughness: x.rough ?? 0.5,
    metalness: 0,
    clearcoat: x.coat ?? 0,
    clearcoatRoughness: 0.2,
    // Sheen only softens fabric; kept in the surface's own hue so pastels stay saturated
    sheen: sheen * 0.4,
    sheenRoughness: 0.6,
    sheenColor: lit,
  });

  if (!lit.equals(shadow)) {
    const uniforms = { uShadowColor: { value: shadow }, uSplit: { value: x.split ?? 0 } };
    mat.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, uniforms);
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nattribute float aRestX;\nvarying float vRestX;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvRestX = aRestX;');
      shader.fragmentShader = shader.fragmentShader
        .replace(
          '#include <common>',
          '#include <common>\nuniform vec3 uShadowColor;\nuniform float uSplit;\nvarying float vRestX;',
        )
        .replace(
          '#include <color_fragment>',
          `#include <color_fragment>
          {
            float w = fwidth(vRestX) * 0.75 + 1e-5;
            diffuseColor.rgb = mix(uShadowColor, diffuseColor.rgb, smoothstep(uSplit - w, uSplit + w, vRestX));
          }`,
        );
    };
    mat.customProgramCacheKey = () => 'felipe-two-tone';
  }
  return mat;
}

/** Thin painted-on details (decals, drawn lines): they sit a hair above the surface. */
const DETAIL = /^(Blush|Face_|Hair_Ink|Body_Ink|Patch_|Pupil_|Eye_Ink_|Sweater_Ribs)/;

/**
 * Replaces the exported placeholder materials with the finished look. Call once, before
 * any animation moves parts (the two-tone split is baked from the rest pose).
 */
export function applyHostLook(root: THREE.Object3D): void {
  root.updateMatrixWorld(true);
  const rootInv = new THREE.Matrix4().copy(root.matrixWorld).invert();
  const rest = new THREE.Matrix4();
  const p = new THREE.Vector3();
  const cache = new Map<string, THREE.MeshPhysicalMaterial>();

  const meshes: THREE.Mesh[] = [];
  root.traverse((o) => {
    if ((o as THREE.Mesh).isMesh) meshes.push(o as THREE.Mesh);
  });

  for (const mesh of meshes) {
    // Flat-illustration helpers (painted highlights, ink beads) have no place in a lit 3D render
    if (mesh.name.startsWith('Toon_')) {
      mesh.visible = false;
      continue;
    }
    const src = mesh.material as THREE.MeshStandardMaterial;
    let mat = cache.get(src.name);
    if (!mat) {
      mat = makeMaterial(src.name, (src.userData ?? {}) as HostExtras, src.color);
      cache.set(src.name, mat);
    }

    // Rest-pose X in root space drives the painted split, so it turns with the head
    rest.multiplyMatrices(rootInv, mesh.matrixWorld);
    const pos = mesh.geometry.getAttribute('position');
    const restX = new Float32Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      p.fromBufferAttribute(pos, i).applyMatrix4(rest);
      restX[i] = p.x;
    }
    mesh.geometry.setAttribute('aRestX', new THREE.BufferAttribute(restX, 1));
    mesh.material = mat;

    const detail = DETAIL.test(mesh.name);
    mesh.castShadow = !detail;
    mesh.receiveShadow = !detail;
  }
}
