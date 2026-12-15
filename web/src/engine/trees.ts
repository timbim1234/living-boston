import * as THREE from 'three';
import { COMMON_FRAG, COMMON_VERT, U } from './env.ts';

const V_BODY = /* glsl */ `
attribute vec4 inst; varying vec3 vW; varying vec3 vN; varying float vR; varying float vY; varying vec3 vLp; uniform float uKeep,uLeaf;
float hh(vec3 p){return fract(sin(dot(p,vec3(12.9898,78.233,37.719)))*43758.5453);}
void main(){
  vec4 I=inst*32767.; float r=hh(I.xyz*.01); float W=floor(I.w+.5); float H=W*.1; float rad=min(H*(.30+.14*r),6.4); bool con=r>.86;
  ${'' /* a measured tree (a city's AHN bake): 2000 + 400 x crown radius in half metres + height in decimetres; its crown as measured, a conifer only when it is narrow */}
  if(W>=2000.){ W-=2000.; float k=floor(W/400.); H=(W-k*400.)*.1; rad=k*.5; con=rad<H*.17&&r>.5; if(con) r=.87+.13*r; else r*=.86; }
  vec3 p=position; if(!con) rad*=mix(.84,1.,uLeaf); vR=r; vY=position.y;
  if(con){ float t=clamp((p.y-.12)/.88,0.,1.); p.xz*=mix(1.25,.18,t)*.62; rad*=.85; H*=1.08; }
  else { float w=.82+.36*hh(position*3.1+I.xyz*.01); p.xz*=w; p.y*=.92+.16*hh(position+I.zxy*.013); }
  float a=r*40.; p.xz=mat2(cos(a),-sin(a),sin(a),cos(a))*p.xz; vec3 q=vec3(p.x*rad,p.y*H,p.z*rad); q.x+=sin(uTime*1.3+I.x*.02+I.z*.013)*.02*H*p.y*p.y; vLp=position;
  if(hh(I.zyx*.017)>uKeep) q*=0.;
  vec4 w=modelMatrix*vec4(I.xyz*.0625+q,1.); vW=w.xyz; vN=normalize(vec3(p.x/max(rad*.4,.1),(position.y-.55)*1.6,p.z/max(rad*.4,.1)));
  gl_Position=projectionMatrix*viewMatrix*w; }`;
const FRAG = COMMON_FRAG + /* glsl */ `
uniform float uA2C; varying vec3 vW; varying vec3 vN; varying float vR; varying float vY; varying vec3 vLp;
void main(){
  bool con=vR>.86; float r2=fract(vR*13.7), r3=fract(vR*31.3); vec3 N=normalize(vN); float bare=con?0.:1.-uLeaf;
  float alpha=1.;
  if(bare>.02){
    ${'' /* winter: limbs and twigs up close, a faint haze of branches from afar */}
    float px=length(dFdx(vW)), ang=atan(vLp.x,vLp.z), crown=smoothstep(.14,.36,vLp.y);
    float l1=abs(fract(ang*3.5+vR*9.)-.5), reach=.62+.6*h11(floor(ang*3.5+vR*9.)+vR*31.);
    float limb=smoothstep(.17,.06,l1)*step(vLp.y,reach), l2=abs(fract(ang*9.3+vR*3.+vLp.y*1.7)-.5), twig=smoothstep(.22,.08,l2)*.55*smoothstep(.3,.62,vLp.y);
    float a=mix(max(limb,twig)*.9+.05,.2,smoothstep(.05,.28,px)); alpha=mix(1.,a,bare*crown);
    if(alpha<.1||(uA2C<.5&&alpha<fract(52.9829*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715)))))) discard;
  }
  vec3 g=mix(vec3(.115,.170,.070),vec3(.185,.225,.095),r2); if(con) g=mix(vec3(.060,.112,.072),vec3(.092,.140,.084),r2);
  vec3 fall=r3<.28?vec3(.62,.20,.07):r3<.55?vec3(.70,.40,.08):r3<.78?vec3(.66,.52,.12):vec3(.42,.30,.12); vec3 spr=mix(vec3(.42,.50,.20),vec3(.82,.55,.60),step(.9,r3));
  if(!con){ g=mix(g,fall,uAutumn*smoothstep(0.,.35,uAutumn+.35-r2*.5)); g=mix(g,spr,uSpring*.6); g=mix(g,mix(vec3(.20,.17,.15),vec3(.27,.23,.20),r2),bare); }
  float ao=mix(.42,1.,smoothstep(.05,.85,vY)); vec3 alb=mix(g,vec3(.86,.89,.93),uSnow*smoothstep(.1,.8,N.y)*(con?.75:.5)); alb*=.9+.2*h21(floor(vLp.xy*9.)+vR*77.);
  vec3 c=lit(alb,N,vW,ao); float back=pow(max(dot(normalize(vW-cameraPosition),uSunDir),0.),3.); c+=g*uSunCol*back*.35*(1.-bare);
  c+=vec3(1.,.72,.42)*alb*uLamps*.10*(1.-vY);
  if(uXray>.01) c=mix(c,c*.25,uXray);
  gl_FragColor=vec4(fog(c,vW,cameraPosition),alpha);
}`;
export const treeUniforms = { uKeep: { value: 1 }, uA2C: { value: 1 } };
export const treeMaterial = new THREE.ShaderMaterial({ uniforms: { ...U, ...treeUniforms }, vertexShader: COMMON_VERT + V_BODY, fragmentShader: FRAG, alphaToCoverage: true });
export const treeDepth = new THREE.ShaderMaterial({
  uniforms: { ...U, ...treeUniforms }, vertexShader: COMMON_VERT + V_BODY,
  fragmentShader: 'precision highp float; uniform float uLeaf; varying vec3 vLp; varying float vR; void main(){ if(vR<=.86&&vLp.y>.2&&fract(52.9829*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))<(1.-uLeaf)*.72) discard; }', colorWrite: false,
});
export function treeGeometry(detail: number): THREE.BufferGeometry {
  const g = new THREE.IcosahedronGeometry(detail ? 0.62 : 0.68, detail), p = g.getAttribute('position') as THREE.BufferAttribute;
  for (let i = 0; i < p.count; i++) { const y = p.getY(i); p.setXYZ(i, p.getX(i) * 1.55, 0.58 + y * 0.68, p.getZ(i) * 1.55); }
  const t = new THREE.CylinderGeometry(0.07, 0.11, 0.34, 5, 1, true).toNonIndexed(); t.translate(0, 0.1, 0);
  if (!detail) return new THREE.BufferGeometry().setAttribute('position', p);
  const a = p.array as Float32Array, b = t.getAttribute('position').array as Float32Array, out = new Float32Array(a.length + b.length); out.set(a); out.set(b, a.length);
  const r = new THREE.BufferGeometry(); r.setAttribute('position', new THREE.BufferAttribute(out, 3)); return r;
}

export const lampMaterial = new THREE.ShaderMaterial({
  uniforms: { ...U }, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  vertexShader: COMMON_VERT + `uniform float uPx; varying float vA; void main(){ vec4 w=modelMatrix*vec4(position.xyz,1.); w.y+=7.5; vec4 mv=viewMatrix*w; gl_Position=projectionMatrix*mv; float s=2.4/(uPx*-mv.z); gl_PointSize=clamp(s,1.6,22.); vA=min(1.,s/1.6); }`,
  fragmentShader: `precision highp float; uniform float uLamps; varying float vA; void main(){ vec2 p=gl_PointCoord*2.-1.; float d=dot(p,p); if(d>1.) discard; gl_FragColor=vec4(vec3(1.,.70,.40)*(exp(-d*5.)*1.2+exp(-d*28.)*3.2)*uLamps*vA,1.); }`,
});

/* Street lamp posts under the lamps' glow: a slim mast with a lantern on top, one per lamp in the tile's `l` list. Round all
   the way up, so which way a post faces does not matter; the lantern's glass lights up with the lamps. Drawn only close by. */
const POLE_V = /* glsl */ `
attribute vec4 inst; attribute float part; varying vec3 vW; varying vec3 vN; varying float vP;
void main(){
  vec3 I=inst.xyz*32767.; vN=normal; vP=part;
  vec4 w=modelMatrix*vec4(I*.0625+position,1.); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`;
export const poleMaterial = new THREE.ShaderMaterial({
  uniforms: { ...U }, vertexShader: COMMON_VERT + POLE_V,
  fragmentShader: COMMON_FRAG + /* glsl */ `varying vec3 vW; varying vec3 vN; varying float vP;
void main(){ REFLCLIP vec3 N=normalize(vN); vec3 alb=mix(vec3(.045,.05,.05),vec3(.07,.075,.075),step(.5,vP)); alb=mix(alb,vec3(.86,.89,.93),uSnow*smoothstep(.6,.9,N.y)*.7);
  vec3 c=lit(alb,N,vW,1.)+vec3(1.,.70,.40)*uLamps*step(1.5,vP)*2.6; if(uXray>.01) c=mix(c,c*.25,uXray); gl_FragColor=vec4(fog(c,vW,cameraPosition),1.); }`,
});
export const poleDepth = new THREE.ShaderMaterial({ uniforms: { ...U }, vertexShader: COMMON_VERT + POLE_V, fragmentShader: 'precision highp float; void main(){}', colorWrite: false });
/** a mast of 7.2 m with a round lantern on top, its glass around the lamp's glow (lampMaterial, 7.5 m); `part` 0 mast, 1 lantern, 2 its glass */
export function poleGeometry(): THREE.BufferGeometry {
  const parts: [THREE.BufferGeometry, number][] = [];
  const mast = new THREE.CylinderGeometry(0.06, 0.09, 7.2, 8, 1, true); mast.translate(0, 3.6, 0); parts.push([mast, 0]);
  const foot = new THREE.CylinderGeometry(0.13, 0.15, 0.7, 8, 1, true); foot.translate(0, 0.35, 0); parts.push([foot, 0]);
  const collar = new THREE.CylinderGeometry(0.2, 0.08, 0.12, 10); collar.translate(0, 7.26, 0); parts.push([collar, 1]);
  const glass = new THREE.CylinderGeometry(0.21, 0.19, 0.36, 10, 1, true); glass.translate(0, 7.5, 0); parts.push([glass, 2]);
  const cap = new THREE.ConeGeometry(0.3, 0.22, 10); cap.translate(0, 7.79, 0); parts.push([cap, 1]);
  const pos: number[] = [], nor: number[] = [], part: number[] = [];
  for (const [g0, k] of parts) { const g = g0.index ? g0.toNonIndexed() : g0, p = g.getAttribute('position'), n = g.getAttribute('normal'); for (let i = 0; i < p.count; i++) { pos.push(p.getX(i), p.getY(i), p.getZ(i)); nor.push(n.getX(i), n.getY(i), n.getZ(i)); part.push(k); } }
  const r = new THREE.BufferGeometry(); r.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); r.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); r.setAttribute('part', new THREE.Float32BufferAttribute(part, 1)); return r;
}
