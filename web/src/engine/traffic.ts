import * as THREE from 'three';
import { COMMON_FRAG, COMMON_VERT, U } from './env.ts';

/**
 * The simulated street cars, standing on the road as small 3D bodies. They are where the ground shader (ground.ts) has
 * always put them: the same lanes, gaps, speeds and hash, so its shadows and head and tail lamps on the road stay under
 * them. Nothing new is baked: each road quad of a ground tile (a pair of left and right vertices and the next pair, see
 * ribbon() in tools/bake/bake.py) becomes a few instances, one per lane and per gap that can fall inside it, and the
 * vertex shader places a car on the instance, or folds it away when no car is there now.
 */

/** Cars are drawn this close to the camera and no further; past it the ground's lamps are enough. */
export const TRAFFIC_REACH = 2400;
/** the gap between cars on street, avenue and highway (ground.ts) */
const GAP: Record<number, number> = { 30: 74, 31: 38, 32: 42 };

/** Instances for the road quads of one tile section: positions in metres from the tile centre. */
export function trafficGeometry(p: Int16Array, a: Uint8Array): THREE.InstancedBufferGeometry | null {
  const A: number[] = [], B: number[] = [], C: number[] = [], D: number[] = [], n = a.length / 4;
  for (let j = 0; j + 3 < n; j++) {
    const o = j * 4, m = a[o];
    if (m < 30 || m > 32 || a[o + 1] !== 0 || a[o + 5] !== 255 || a[o + 9] !== 0 || a[o + 13] !== 255) continue;
    const w8 = a[o + 2], info = a[o + 3];
    if (info >= 250 || a[o + 8] !== m || a[o + 10] !== w8 || a[o + 11] !== info || a[o + 4] !== m) continue;
    const mid = (k: number, c: number) => (p[k * 4 + c] + p[(k + 1) * 4 + c]) / 32;
    const x0 = mid(j, 0), y0 = mid(j, 1), z0 = mid(j, 2), x1 = mid(j + 2, 0), y1 = mid(j + 2, 1), z1 = mid(j + 2, 2);
    const a0 = p[o + 3] / 4, a1 = p[o + 11] / 4, len = Math.hypot(x1 - x0, z1 - z0);
    // the next pair belongs to the same ribbon only if the distance along it matches the ground covered
    if (!(a1 > a0) || Math.abs(len - (a1 - a0)) > 0.5 + 0.05 * len) continue;
    const lanes = Math.max(1, info & 15), slots = Math.floor((a1 - a0) / GAP[m] + 0.7) + 1;
    for (let ln = 0; ln < lanes; ln++) for (let k = 0; k < slots; k++) { A.push(x0, y0, z0, a0); B.push(x1, y1, z1, a1); C.push(m, w8, info, ln); D.push(k); }
  }
  if (!C.length) return null;
  const g = new THREE.InstancedBufferGeometry(), box = carBox();
  g.setAttribute('position', box.getAttribute('position')); g.setAttribute('normal', box.getAttribute('normal')); g.setAttribute('part', box.getAttribute('part'));
  g.setAttribute('iA', new THREE.InstancedBufferAttribute(new Float32Array(A), 4)); g.setAttribute('iB', new THREE.InstancedBufferAttribute(new Float32Array(B), 4));
  g.setAttribute('iC', new THREE.InstancedBufferAttribute(new Float32Array(C), 4)); g.setAttribute('iD', new THREE.InstancedBufferAttribute(new Float32Array(D), 1)); g.instanceCount = C.length / 4;
  g.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 20, 0), 760);
  return g;
}

let shared: THREE.BufferGeometry | null = null;
/** Two open-bottomed unit boxes (x across, y up from 0 to 1, z along): the body, then the cabin. */
function carBox(): THREE.BufferGeometry {
  if (shared) return shared;
  const P: number[] = [], N: number[] = [], Q: number[] = [];
  for (const part of [0, 1]) {
    const b = new THREE.BoxGeometry(2, 1, 2).toNonIndexed(); b.translate(0, 0.5, 0);
    const pos = b.getAttribute('position'), nor = b.getAttribute('normal');
    for (let i = 0; i < pos.count; i++) { if (nor.getY(i) < -0.5) continue; P.push(pos.getX(i), pos.getY(i), pos.getZ(i)); N.push(nor.getX(i), nor.getY(i), nor.getZ(i)); Q.push(part); }
    b.dispose();
  }
  shared = new THREE.BufferGeometry();
  shared.setAttribute('position', new THREE.Float32BufferAttribute(P, 3)); shared.setAttribute('normal', new THREE.Float32BufferAttribute(N, 3)); shared.setAttribute('part', new THREE.Float32BufferAttribute(Q, 1));
  return shared;
}

/** The traffic's dice, shared by the ground (ground.ts) and the cars here. Integer maths, so both shader stages on every
 *  GPU throw the same numbers: the float hashes elsewhere differ in their last bits between stages, and a car then
 *  stands where the ground has no shadow for it. */
export const TRAFFIC_HASH = /* glsl */ `
uint thi(uint x){ x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; x^=x>>16; return x; }
float th(float a,float b){ return float(thi(thi(uint(int(a)))*0x9e3779b1u+uint(int(b)))>>8)/16777216.; }
${'' /* a truck: now and then on a motorway, rarely on a main road, never in a side street */}
float tbig(float cell,float ln,int m){ return step(m==32?.955:m==31?.988:2.,th(cell,ln+109.)); }
`;

const VERT = COMMON_VERT + TRAFFIC_HASH + /* glsl */ `
uniform float uTraffic,uTrafficOn;
attribute float part,iD; attribute vec4 iA,iB,iC;
varying vec3 vW,vN,vCol,vEm;
void main(){
  gl_Position=vec4(2.,2.,2.,1.); vW=vec3(0.); vN=vec3(0.,1.,0.); vCol=vec3(0.); vEm=vec3(0.);
  if(uTrafficOn<.5) return;
  ${'' /* the lane and its traffic, as ground.ts works them out */}
  int m=int(iC.x+.5); float info=floor(iC.z+.5), ln=floor(iC.w+.5), k=floor(iD+.5);
  float n=max(1.,floor(mod(info,16.)+.5)), one=step(15.5,mod(info,32.)), hw=iC.y*.125, lw=(hw*2.-(m==32?2.4:m==31?1.6:2.))/n;
  float dir=one>.5?1.:(ln>=n*.5?1.:-1.), spd=(m==32?24.:m==31?10.:7.5)*(.9+.2*th(ln,3.)), gap=m==32?42.:m==31?38.:74.;
  float a0=iA.w, a1=iB.w, sLo=min(dir*a0,dir*a1)-uTime*spd, cell=floor(sLo/gap)+k;
  if(th(cell,ln*17.+info*64.+7.)>=uTraffic*(m==32?.95:m==31?.7:.42)) return;
  ${'' /* the car's centre, which belongs to this quad only if it falls inside it */}
  float sc=cell*gap+gap*.5-(th(cell,ln+101.)-.5)*gap*.4;
  if(sc<sLo||sc>=sLo+(a1-a0)) return;
  float f=(dir*(sc+uTime*spd)-a0)/(a1-a0); vec3 c=mix(iA.xyz,iB.xyz,f);
  vec3 u=normalize(vec3(iB.x-iA.x,0.,iB.z-iA.z)), left=vec3(u.z,0.,-u.x), fwd=u*dir, side=vec3(fwd.z,0.,-fwd.x);
  c-=left*((ln+.5)*lw-lw*n*.5);
  vec4 w=modelMatrix*vec4(c,1.); if(distance(w.xyz,cameraPosition)>${TRAFFIC_REACH}.) return;
  ${'' /* a car is a body and a cabin; a truck is a cargo box and, ahead of it, a cab */}
  float big=tbig(cell,ln,m), L=2.2+big*2.4, W=.92+big*.25;
  vec3 q=position; float z01=q.z*.5+.5;
  if(big<.5){ if(part<.5) q=vec3(q.x*W,mix(.18,.82,q.y),q.z*L); else q=vec3(q.x*W*.84,mix(.82,1.42,q.y),q.z*1.1-.2); }
  else if(part<.5) q=vec3(q.x*W,mix(.45,3.15,q.y),mix(-L,L*.5,z01));
  else q=vec3(q.x*W*.98,mix(.4,2.7,q.y),mix(L*.57,L,z01));
  vW=w.xyz+side*q.x+vec3(0.,q.y,0.)+fwd*q.z; vN=side*normal.x+vec3(0.,normal.y,0.)+fwd*normal.z;
  ${'' /* the colours cars come in here: white, black, silver and grey, now and then a dark red or blue */}
  float h=th(cell,ln+201.); vec3 cc=h<.26?vec3(.80,.80,.79):h<.48?vec3(.08,.085,.095):h<.70?vec3(.55,.56,.57):h<.86?vec3(.30,.31,.33):h<.93?vec3(.30,.07,.06):vec3(.09,.13,.24);
  ${'' /* glass on the cabin's sides, lamps on the body's ends */}
  vCol=part>.5&&abs(normal.y)<.5?vec3(.05,.06,.08):cc;
  float band=step(.35,q.y)*step(q.y,.7);
  vEm=part<.5?(normal.z>.5?vec3(1.,.92,.76)*band:normal.z<-.5?vec3(1.,.06,.03)*band:vec3(0.)):vec3(0.);
  if(big>.5){
    ${'' /* the box in a pale livery over a dark chassis, the cab in the car colours with its windscreen and side windows high up */}
    float lv=th(cell,ln+202.); vec3 box=lv<.55?vec3(.86,.86,.84):lv<.75?vec3(.62,.63,.64):lv<.88?vec3(.55,.12,.09):vec3(.12,.22,.40);
    vCol=part<.5?(q.y<.95&&normal.y<.5?vec3(.07,.07,.08):box):(abs(normal.y)<.5&&q.y>1.55&&normal.z>-.5?vec3(.05,.06,.08):cc);
    float lo=step(.55,q.y)*step(q.y,.95);
    vEm=part>.5&&normal.z>.5?vec3(1.,.92,.76)*lo:part<.5&&normal.z<-.5?vec3(1.,.06,.03)*lo:vec3(0.);
  }
  gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.);
}`;

const FRAG = COMMON_FRAG + /* glsl */ `
varying vec3 vW,vN,vCol,vEm;
void main(){
  REFLCLIP
  vec3 N=normalize(vN), c=lit(vCol,N,vW,1.);
  vec3 V=normalize(cameraPosition-vW); c+=sky(reflect(-V,N))*(.04+.25*pow(1.-max(dot(N,V),0.),4.))*(vCol.r<.1?1.6:.6);
  c+=vEm*max(uLamps,uWet*.35)*2.2;
  gl_FragColor=vec4(fog(c,vW,cameraPosition),1.);
}`;

export const trafficMaterial = () => new THREE.ShaderMaterial({ uniforms: { ...U }, vertexShader: VERT, fragmentShader: FRAG });
