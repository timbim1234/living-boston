import * as THREE from 'three';
import { CITY } from '../../../shared/city.ts';
import { toX, toZ } from '../../../shared/geo.ts';
import { COMMON_FRAG, COMMON_VERT, U } from '../engine/env.ts';
import type { Engine } from '../engine/engine.ts';

/** The city file's `signs`: pictures on facades, lit by the sun like the walls they hang on and, when `glow`, after dark. */
export function signs(en: Engine) {
  for (const g of CITY.signs ?? []) void put(en, g).catch((e) => console.warn('sign', g.image, e));
}

async function put(en: Engine, g: NonNullable<typeof CITY.signs>[number]) {
  const img = new Image(); img.src = g.image; await img.decode();
  // drawn large on a canvas, so a vector picture stays sharp up close
  const w = 2048, h = Math.max(8, Math.round((w * (img.naturalHeight || 1)) / (img.naturalWidth || 1))), cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  cv.getContext('2d')!.drawImage(img, 0, 0, w, h);
  const tex = new THREE.CanvasTexture(cv); tex.anisotropy = 8; tex.colorSpace = THREE.NoColorSpace; tex.generateMipmaps = true; tex.minFilter = THREE.LinearMipmapLinearFilter;
  const b = (g.facing * Math.PI) / 180, n = new THREE.Vector3(Math.sin(b), 0, -Math.cos(b)), x = toX(g.lon) + n.x * 0.3, z = toZ(g.lat) + n.z * 0.3;
  const mat = new THREE.ShaderMaterial({
    uniforms: { ...U, map: { value: tex }, nrm: { value: n }, glow: { value: g.glow ? 1 : 0 } }, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2,
    vertexShader: COMMON_VERT + 'varying vec2 vUv; varying vec3 vW; void main(){ vUv=uv; vec4 w=modelMatrix*vec4(position,1.); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }',
    fragmentShader: COMMON_FRAG + `uniform sampler2D map; uniform vec3 nrm; uniform float glow; varying vec2 vUv; varying vec3 vW;
void main(){ REFLCLIP vec4 t=texture2D(map,vUv); if(t.a<.03) discard; vec3 alb=pow(t.rgb,vec3(2.2)); vec3 c=lit(alb,nrm,vW,1.)+alb*uLamps*glow*2.2; gl_FragColor=vec4(fog(c,vW,cameraPosition),t.a); }`,
  });
  const width = g.width, height = (width * h) / w, m = new THREE.Mesh(new THREE.PlaneGeometry(width, height), mat);
  m.position.set(x, en.city.height(x, z) + g.up, z); m.rotation.y = Math.atan2(n.x, n.z); m.renderOrder = 9; m.matrixAutoUpdate = false; m.updateMatrix();
  en.scene.add(m); m.updateMatrixWorld(true);
}
