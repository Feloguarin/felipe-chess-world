import * as THREE from 'three';

/**
 * Flat illustration shading for Felipe (two-tone colour, cyan back-light on screen-left
 * edges, inverted-hull ink outlines). The game uses the lit 3D look in hostLook.ts; this
 * mode exists for the character studio (studio.html?style=toon), where it makes it easy to
 * check proportions and palette against the 2D reference.
 */

export const INK = '#6369B6';
export const RIM_CYAN = '#4DCCE0';

const TOON_VERT = /* glsl */ `
attribute float aRestX;
varying float vRestX;
varying vec3 vNormalV;
varying vec3 vViewPos;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vViewPos = mv.xyz;
  vNormalV = normalMatrix * normal;
  vRestX = aRestX;
  gl_Position = projectionMatrix * mv;
}
`;

const TOON_FRAG = /* glsl */ `
uniform vec3 uLit;
uniform vec3 uShadow;
uniform vec3 uRimColor;
uniform float uSplit;
uniform float uRim;
uniform float uRimEdge;
uniform float uSpec;
varying float vRestX;
varying vec3 vNormalV;
varying vec3 vViewPos;

float edge(float e, float x) {
  float w = fwidth(x) * 0.75 + 1e-5;
  return smoothstep(e - w, e + w, x);
}

void main() {
  vec3 n = normalize(vNormalV);
  if (!gl_FrontFacing) n = -n;
  vec3 v = normalize(-vViewPos);

  // the split is painted on, exactly like the illustration
  vec3 col = mix(uShadow, uLit, edge(uSplit, vRestX));

  // cyan back-light hugging edges that face screen-left
  float rim = edge(uRimEdge, -n.x) * uRim;
  col = mix(col, uRimColor, rim);

  // small hard gloss
  vec3 h = normalize(normalize(vec3(0.42, 0.62, 0.66)) + v);
  col = mix(col, vec3(1.0), edge(0.992, dot(n, h)) * uSpec);

  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}
`;

const OUTLINE_VERT = /* glsl */ `
uniform float uWidth;
uniform float uRefDist;
uniform float uDistGrow;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vec3 n = normalize(normalMatrix * normal);
  float dist = max(-mv.z, 0.05);
  float w = uWidth * mix(1.0, dist / uRefDist, uDistGrow);
  mv.xyz += n * w;
  gl_Position = projectionMatrix * mv;
}
`;

const OUTLINE_FRAG = /* glsl */ `
uniform vec3 uInk;
void main() {
  gl_FragColor = vec4(uInk, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}
`;

export interface ToonSpec {
  lit: THREE.ColorRepresentation;
  shadow: THREE.ColorRepresentation;
  split?: number;
  rim?: number;
  rimEdge?: number;
  spec?: number;
}

export function makeSplitMaterial(spec: ToonSpec): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: TOON_VERT,
    fragmentShader: TOON_FRAG,
    uniforms: {
      uLit: { value: new THREE.Color(spec.lit) },
      uShadow: { value: new THREE.Color(spec.shadow) },
      uRimColor: { value: new THREE.Color(RIM_CYAN) },
      uSplit: { value: spec.split ?? 0 },
      uRim: { value: spec.rim ?? 0 },
      uRimEdge: { value: spec.rimEdge ?? 0.9 },
      uSpec: { value: spec.spec ?? 0 },
    },
  });
}

const outlineCache = new Map<string, THREE.ShaderMaterial>();

export function makeOutlineMaterial(
  width: number,
  distGrow = 0.5,
  refDist = 9,
  ink: THREE.ColorRepresentation = INK,
  side: THREE.Side = THREE.BackSide,
): THREE.ShaderMaterial {
  const key = `${width.toFixed(4)}|${distGrow}|${refDist}|${new THREE.Color(ink).getHexString()}|${side}`;
  let mat = outlineCache.get(key);
  if (!mat) {
    mat = new THREE.ShaderMaterial({
      vertexShader: OUTLINE_VERT,
      fragmentShader: OUTLINE_FRAG,
      side,
      uniforms: {
        uInk: { value: new THREE.Color(ink) },
        uWidth: { value: width },
        uRefDist: { value: refDist },
        uDistGrow: { value: distGrow },
      },
    });
    outlineCache.set(key, mat);
  }
  return mat;
}

/** Adds an inverted-hull ink outline as a child of the mesh (shares its geometry). */
export function addOutline(
  mesh: THREE.Mesh,
  width: number,
  distGrow = 0.5,
  refDist = 9,
  ink: THREE.ColorRepresentation = INK,
): THREE.Mesh {
  const hull = new THREE.Mesh(mesh.geometry, makeOutlineMaterial(width, distGrow, refDist, ink));
  hull.name = `${mesh.name}__ink`;
  hull.castShadow = false;
  hull.receiveShadow = false;
  hull.raycast = () => {};
  hull.userData.isOutline = true;
  mesh.add(hull);
  return hull;
}

export interface HostToonOptions {
  /** Ink width in host units (the reference line is ~9 px of a 350 px unit). */
  outlineWidth?: number;
  distGrow?: number;
  refDist?: number;
}

/**
 * Swaps every material of the Blender-built host for the split toon shader and adds ink
 * outlines to the meshes flagged for them. Call once, before any animation moves parts.
 */
export function applyHostToon(root: THREE.Object3D, opts: HostToonOptions = {}): void {
  const outlineWidth = opts.outlineWidth ?? 0.032;
  root.updateMatrixWorld(true);
  const rootInv = new THREE.Matrix4().copy(root.matrixWorld).invert();
  const rootScale = new THREE.Vector3().setFromMatrixScale(root.matrixWorld).x;
  const rest = new THREE.Matrix4();
  const p = new THREE.Vector3();
  const cache = new Map<string, THREE.ShaderMaterial>();

  const meshes: THREE.Mesh[] = [];
  root.traverse((o) => {
    if ((o as THREE.Mesh).isMesh && !o.userData.isOutline) meshes.push(o as THREE.Mesh);
  });

  for (const mesh of meshes) {
    const src = mesh.material as THREE.MeshStandardMaterial;
    const extras = src.userData ?? {};
    let mat = cache.get(src.name);
    if (!mat) {
      const fallback = `#${src.color.getHexString()}`;
      mat = makeSplitMaterial({
        lit: extras.lit ?? fallback,
        shadow: extras.shadow ?? extras.lit ?? fallback,
        split: extras.split ?? 0,
        rim: extras.rim ?? 0,
        rimEdge: extras.rim_edge ?? 0.9,
        spec: extras.spec ?? 0,
      });
      mat.name = src.name;
      cache.set(src.name, mat);
    }

    // Bake each vertex's rest-pose X (root space) so the light/shadow split stays painted
    // on the character while the head turns.
    rest.multiplyMatrices(rootInv, mesh.matrixWorld);
    const pos = mesh.geometry.getAttribute('position');
    const restX = new Float32Array(pos.count);
    for (let i = 0; i < pos.count; i++) {
      p.fromBufferAttribute(pos, i).applyMatrix4(rest);
      restX[i] = p.x;
    }
    mesh.geometry.setAttribute('aRestX', new THREE.BufferAttribute(restX, 1));
    mesh.material = mat;

    const outline = Number(mesh.userData.outline ?? 0);
    if (outline > 0) {
      addOutline(mesh, outlineWidth * outline * rootScale, opts.distGrow ?? 0.5, opts.refDist ?? 9);
    }
  }
}
