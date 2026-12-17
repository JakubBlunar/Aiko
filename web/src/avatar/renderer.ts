import { makeBook } from "./book";
import { makeCup, makeSteam, sipAngle } from "./teacup";
import { Mixer, bindChin, decode, bytes, position, type Rig } from "./mixer";
import type { Frame } from "./director";
import { ease } from "./catalogue";
import { expressionDeltas } from "./expressions";
import { bindPonyTip } from "./hair";
import { fingerSkin } from "./fingerSkin";
import { casualFit, hemMotion, type Fit } from "./crossedFit";

import { visibleInOutfit, type Clothing } from "./wardrobe";

interface Mesh extends Clothing {
  name: string;
  mat: string;
  v: string;
  i: string;
  keys: Record<string, string>;
  colors?: number[][];
  src?: string;
  variants?: string[];
  propKey?: string;
  prop?: number;
  eye?: string;
  effect?: string;
  art?: number;
  strength: number;
  sections?: [number, number, number[]][];
  fit?: [number[], string, string];
  elbow?: { ids: number[]; frames: string[] };
}

export interface Bundle extends Rig {
  meshes: Mesh[];
}

export function validate(data: Bundle) {
  const invalid = () => {
    throw Error("Incompatible rig. Select the Aiko motion study preview.json.");
  };
  if (
    !data ||
    data.bones?.length !== 79 ||
    !data.meshes?.length ||
    data.meshes.length > 1200 ||
    data.routes?.length !== 4 ||
    data.seats?.length !== 2 ||
    data.motion?.length !== 121 ||
    data.routes.some((c, i) => c.length !== [55, 75, 67, 49][i])
  )
    invalid();
  for (const k of ["chest", "jaw", "head", "lock.L", "hand.R", "tail.4", "ear.upper.R"]) {
    if (!data.joints?.[k]) invalid();
  }
  for (const s of [data, ...data.seats]) {
    for (const k of ["Resting", "Listening", "Drowsy"]) if (s.idles?.[k]?.length !== 288) invalid();
  }
}

export async function build(canvas: HTMLCanvasElement, data: Bundle, signal: AbortSignal) {
  validate(data);
  const mixer = new Mixer(data);
  const context = canvas.getContext("webgl2", {
    alpha: true,
    antialias: true,
    // The blend function below stores RGB multiplied by coverage. Keep that
    // convention when the browser composites partially covered edge pixels.
    premultipliedAlpha: true,
  });
  if (!context) throw Error("WebGL2 unavailable");
  const gl = context;
  const dispose = () => gl.getExtension("WEBGL_lose_context")?.loseContext();
  signal.throwIfAborted();
  signal.addEventListener("abort", dispose, { once: true });
  const fail = (msg: string | null) => {
    throw Error(msg ?? "WebGL setup failed");
  };
  const prog = gl.createProgram()!;
  function shader(kind: number, src: string) {
    const s = gl.createShader(kind)!;
    gl.shaderSource(s, "#version 300 es\n" + src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) fail(gl.getShaderInfoLog(s));
    gl.attachShader(prog, s);
    gl.deleteShader(s);
  }
  shader(
    gl.VERTEX_SHADER,
    `
layout(location=0) in vec3 p;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 uv;
layout(location=3) in vec4 joints;
layout(location=4) in vec4 weights;
layout(location=5) in float shade;
centroid out float shadeAmount;
uniform vec4 bone[166];
uniform vec4 arms[2], elbows[2];
uniform float armWidth;
uniform vec3 incoming[2], outgoing[2];
vec3 rotateQ(vec4 r,vec3 p){
 return p+2.*cross(r.xyz,cross(r.xyz,p)+r.w*p);
}
// A quadratic bend through the elbow replaces the flat band left by the
// rigid helper on the inside of a deep fold. Match position and tangent
// to the straight segments at either end of the bend.
vec3 arc(vec3 a,vec3 b,float t,float radius){
  return (a+b)*(.5*t)+(b-a)*(.25*(radius+t*t/radius));
}
uniform vec4 stage;uniform vec3 travel;uniform vec4 view;uniform vec2 rot;uniform vec3 pitch;
// Restore the volume lost as both thighs turn out. Work in posed space so
// the body, seams and fitted layers all follow the same contact surface.
vec3 sitCrossed(vec3 v){
 float hip=(1.-smoothstep(.15,.26,abs(v.x)))*smoothstep(-.17,-.03,v.y)
          *(1.-smoothstep(.112,.195,v.y))*(1.-smoothstep(1.019,1.13,v.z));
 float rear=smoothstep(-.064,.095,v.y);
 float drop=.011+.058*rear;
 float pressure=hip*stage.y;
 v.y+=.053*pressure*smoothstep(-.038,.075,v.y)*smoothstep(.96,1.06,v.z);
 v.z-=pressure*drop;
 return v;
}
centroid out vec3 N;centroid out vec2 st;centroid out vec3 lap;
void main(){
 // Blend rigid transforms as unit dual quaternions to retain elbow volume.
 vec4 realQ=vec4(0.),dualQ=vec4(0.);
 vec4 reference=bone[int(joints.x)*2];
 for(int i=0;i<4;i++){
  int index=int(joints[i])*2;
  float w=weights[i]*(dot(reference,bone[index])<0.?-1.:1.);
  realQ+=bone[index]*w;
  dualQ+=bone[index+1]*w;
 }
 float inv=inversesqrt(max(dot(realQ,realQ),1.e-9));
 realQ*=inv;dualQ*=inv;
 vec3 offset=2.*(realQ.w*dualQ.xyz-dualQ.w*realQ.xyz+cross(realQ.xyz,dualQ.xyz));
 bool steam=stage.x==-2.;
 vec3 point=steam?vec3(0.,0.,.056):p;
 // Only the tea surface has the liquid flag. Counter the vessel tilt.
 if(stage.x<0. && normal.x>0.)point.z+=stage.y*p.y;
 vec4 q=vec4(rotateQ(realQ,point)+offset,1.);
 vec3 n=rotateQ(realQ,normal);
 for(int i=0;i<2;++i){
   vec4 armIds=arms[i], elbowPivot=elbows[i];
   if(elbowPivot.w<=0. || !any(equal(armIds,vec4(joints.x))))continue;
   vec3 intoElbow=incoming[i], outOfElbow=outgoing[i];
   vec3 local=p-elbowPivot.xyz;
   float t=dot(local,normalize(intoElbow+outOfElbow));
   vec4 upper=bone[2*int(armIds.x)], lower=bone[2*int(armIds.y)];
   vec3 a=rotateQ(upper,intoElbow), b=rotateQ(lower,outOfElbow);
   float inside=dot(rotateQ(realQ,local),b-a);
   float radius=mix(.047,.065,smoothstep(-.032,.034,inside))*armWidth;
   if(abs(t)<radius){
     vec4 part=normalize(mix(upper, dot(upper,lower)<0.?-lower:lower,.5+.5*t/radius));
     vec4 d=bone[2*int(armIds.y)+1];
     vec3 elbow=rotateQ(lower,elbowPivot.xyz)+2.*(lower.w*d.xyz-d.w*lower.xyz+cross(lower.xyz,d.xyz));
     vec3 surface=elbow+arc(a,b,t,radius)+rotateQ(part,local-arc(intoElbow,outOfElbow,t,radius));
     // Keep a small point at the back of the joint under the skin.
     float tip=smoothstep(.008,.028,-inside)*exp(-t*t/.00038);
     surface+=.0035*tip*(a-b)/armWidth;
     float w=elbowPivot.w*(1.-smoothstep(.76,1.,abs(t)/radius));
     q.xyz=mix(q.xyz,surface,w);
     n=mix(n,rotateQ(part,normal),w);
   }
 }
 if(stage.x==0. && stage.y>0. && abs(q.x)<.265 && q.y>-.175 && q.y<.2 && q.z<1.14){
   // Transport the shading normal along the two surface tangents.
   vec3 tangent=normalize(cross(n,abs(n.z)<.9?vec3(0,0,1):vec3(1,0,0)));
   vec3 a=sitCrossed(q.xyz+.001*tangent), b=sitCrossed(q.xyz+.001*cross(n,tangent));
   q.xyz=sitCrossed(q.xyz);
   n=normalize(cross(a-q.xyz,b-q.xyz));
 }
 if(stage.x>0.){
   if(stage.z>0.){q.x*=1.24;q.y=q.y*1.08+.028;}
   q.x*=1.+.44*stage.y;
   // Leave the front of the cushion behind the heel of the tucked foot.
   q.y=q.y*(1.+.07*stage.y)+.023*stage.y;
   if(stage.x==1.)q.z=.937+(q.z-.937)*(1.+.5875*stage.y)+.022*stage.y;
   else q.z=.825+(q.z-.825)*(1.-smoothstep(.48,.998,stage.y));
   q.xyz-=travel;
 }
 lap=q.xyz;
 mat2 orbit=mat2(rot.x,-rot.y,rot.y,rot.x);
 q.xy=orbit*q.xy;
 mat2 incline=mat2(pitch.x,pitch.y,-pitch.y,pitch.x);
 q.yz=incline*(q.yz-vec2(pitch.z,view.y))+vec2(0.,view.y);
 if(steam)q.xz+=p.xz;
 gl_Position=vec4((q.xz-view.xy)*view.zw,q.y,1.);
 shadeAmount=shade;st=steam?p.xz:uv; N=n;N.xy=orbit*N.xy;N.yz=incline*N.yz;
 if(stage.x==1.)st=lap.xy+travel.xy;
}`,
  );
  shader(
    gl.FRAGMENT_SHADER,
    `
precision highp float;
centroid in float shadeAmount;centroid in vec3 N;centroid in vec2 st;centroid in vec3 lap;
uniform vec3 palette[6];
uniform float alpha;uniform vec4 stage;
uniform sampler2D img;uniform sampler2D violet;uniform sampler2D star;uniform sampler2D spiral;
uniform vec3 style;
uniform int mode;uniform vec3 expression;
out vec4 outColor;
// MSAA covers triangle edges. The three iris reflections are drawn inside
// triangles, so give each a one-pixel transition in screen space.
float reflection(vec2 p,vec2 center,float radius){
 float d=distance(p,center);
 float w=max(.5*fwidth(d),.00001);
 return 1.-smoothstep(radius-w,radius+w,d);
}
void main(){
 if(stage.x>0. && stage.w<1. && fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))>stage.w)discard;
 if(mode==9){
   float t=stage.y,h=st.y/.134;
   float veil=smoothstep(.0,.13,h)*(1.-smoothstep(.24,1.,h));
   float fog=0.;
   for(int i=0;i<2;++i){
     float s=i==0?-1.:1.;
     float phase=8.*h-3.1*t+2.6*s;
     float x=s*.014+(.004+.008*h)*sin(phase)+.013*h*sin(t*1.4);
     float width=.004+.009*h;
     float d=(st.x-x)/width;
     fog+=exp(-d*d)*(.67+.33*cos(phase*.56));
   }
   outColor=vec4(1.,.962,.89,.34*alpha*veil*fog);return;
 }
 if(mode==8){
   outColor=vec4(st,shadeAmount,alpha);return;
 }
 if(mode==6||mode==7){
   vec4 pigment=texture(img,st);
   if(pigment.a<.025)discard;
   outColor=vec4(pigment.rgb,(mode==6?.68:alpha)*pigment.a);return;
 }
 if(mode==1){
  vec2 pos=vec2(st.x,mix(st.y,.7727273,alpha))+vec2(-.18,.112)*expression.xy;
  vec4 c=mix(texture(img,pos),texture(violet,pos),style.x);
  if(any(lessThan(pos,vec2(0)))||any(greaterThan(pos,vec2(1))))c.a=0.;
  vec3 iris=mix(vec3(1.,.98,.97),c.rgb,c.a);
  float shine=max(reflection(pos,vec2(.33,.27),.079),
                  max(reflection(pos,vec2(.47,.33),.031),reflection(pos,vec2(.76,.62),.04)));
  iris=mix(iris,vec3(1.),shine);
  if(all(greaterThanEqual(pos,vec2(0)))&&all(lessThanEqual(pos,vec2(1)))){
   vec4 a=texture(star,pos),b=texture(spiral,pos);
   iris=mix(iris,a.rgb,a.a*style.y);
   iris=mix(iris,mix(vec3(1.,.98,.97),b.rgb,b.a),style.z);
  }else if(style.z>.5)iris=vec3(1.,.98,.97);
  outColor=vec4(iris*mix(vec3(1.),vec3(.48,.39,.45),shadeAmount),1.);return;
 }
 vec3 n=normalize(N);
 float f=clamp(dot(n,vec3(-.38,-.55,.59))+.19,0.,1.);
 vec3 col=mix(palette[0],palette[1],smoothstep(0.,.09,f));
 col=mix(col,palette[2],smoothstep(.09,.24,f));
 col=mix(col,palette[3],smoothstep(.24,.51,f));
 col=mix(col,palette[4],smoothstep(.51,.84,f));
 col=mix(col,palette[5],smoothstep(.84,1.,f));
 if(stage.x==1. && stage.y>0.){
   // Soft contact under the hips and the two diverging thighs.
   vec2 r=vec2(abs(st.x),st.y);
   vec2 leg=vec2(.235,-.215);
   vec2 d=r-vec2(.059,-.035);
   float dist=length(d-leg*clamp(dot(d,leg)/dot(leg,leg),0.,1.));
   col*=1.-stage.y*.32*(1.-smoothstep(.054,.173,dist))*smoothstep(.1,.8,n.z);
 }
 if(mode==2){
  col=mix(col,vec3(.96,.46,.45),st.x*(.10+expression.z*.52)+max(0.,st.y)*.23);
  if(st.y<0.)col=mix(col,vec3(.976,.435,.532),-st.y);
 }
 if(mode==3){
  float phase=13.*sin(st.x*6.2831853)+3.*st.y;
  float fine=sin(phase*3.8);
  float glint=max(0.,1.-abs(st.y+.018*fine-.33)*9.)*(sin(phase)*.36+.71);
  col=mix(col,vec3(.54,.46,.47),.033*sin(phase)+.019*fine+.07);
  col=mix(col,vec3(1.),glint);
 }
 col*=mix(mode==2?.93:.71,1.,smoothstep(0.,.15,abs(n.y)));
 if(mode!=4)col*=mix(vec3(1.),(mode==2||mode==5)?vec3(.79,.5,.4):vec3(.57,.50,.53),shadeAmount);
 if(mode==4&&all(greaterThanEqual(st,vec2(0)))&&all(lessThanEqual(st,vec2(1)))){
   vec4 art=texture(img,st);col=mix(col,art.rgb,art.a*alpha*(style.x<0.?shadeAmount:1.));
 }
 // A single soft fold spans the three illustrations where the inner
 // thighs meet the seat. Keep the print and shin detailing outside it.
 if(mode==4 && style.x>0. && stage.y>0.){
   float d=abs(lap.x-.008)-(.012+.82*max(0.,lap.z-1.024));
   float contact=(1.-smoothstep(.006,.044,abs(d)))*
       (1.-smoothstep(.02,.076,abs(lap.y+.108)))*smoothstep(.975,1.03,lap.z);
   col=mix(col,palette[1],contact*stage.y*.9);
 }
 outColor=vec4(col,1.);
}`,
  );
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) fail(gl.getProgramInfoLog(prog));
  gl.useProgram(prog);
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND);
  gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  const u = Object.fromEntries(
    [
      "stage",
      "travel",
      "style",
      "pitch",
      "view",
      "bone",
      "armWidth",
      "rot",
      "expression",
      "mode",
      "palette",
      "alpha",
    ].map((k) => [k, gl.getUniformLocation(prog, k)]),
  );
  for (const [i, name] of ["img", "violet", "star", "spiral"].entries())
    gl.uniform1i(gl.getUniformLocation(prog, name), i);
  async function texture(src: string) {
    const img = new Image();
    img.src = "data:image/png;base64," + src;
    await img.decode();
    signal.throwIfAborted();
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.generateMipmap(gl.TEXTURE_2D);
    return tex;
  }
  function geometry(base: Float32Array, ix: Uint16Array) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, base, gl.DYNAMIC_DRAW);
    [3, 3, 2, 4, 4, 1].forEach((size, n) => {
      gl.enableVertexAttribArray(n);
      gl.vertexAttribPointer(n, size, gl.FLOAT, false, 68, [0, 12, 24, 32, 48, 64][n]);
    });
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, ix, gl.STATIC_DRAW);
    return { vao, buffer, count: ix.length };
  }
  const crossedPose = decode(data.seats[1].idles.Resting[0][0]);
  const fitFingers = fingerSkin(data);
  async function upload({ v, i, elbow, keys, src, variants, fit: encoded, ...m }: Mesh) {
    const base = decode(v);
    fitFingers(base);
    bindPonyTip(base, data);
    if (m.name === "Face | jaw, cheeks, nose") bindChin(base, data);
    const raw: Fit | null = encoded ? [encoded[0], decode(encoded[1]), decode(encoded[2])] : null;
    const fit = m.garment === 1 ? casualFit(m.name, base, raw, data, crossedPose) : raw;
    const delta = Object.entries(keys).map(([k, d]) => [k, decode(d)] as const);
    expressionDeltas(base, delta, m.effect === "Blush");
    return {
      ...m,
      ...geometry(base, new Uint16Array(bytes(i))),
      base,
      delta,
      palette: m.colors?.flat() ?? [],
      texture: src ? await texture(src) : null,
      alternates: await Promise.all((variants ?? []).map(texture)),
      fit,
      elbow: elbow
        ? { ids: elbow.ids, frames: elbow.frames.map(decode), root: data.bones.length }
        : null,
      lastChair: -1,
      lastFloor: -1,
      temp: elbow || delta.length || fit ? base.slice() : base,
    };
  }
  const book = makeBook(data.bones.length + 3);
  const pages = geometry(book.vertices, book.indices);
  const cup = makeCup(data.bones.length + 3);
  const porcelain = geometry(cup.vertices, cup.indices);
  const plume = makeSteam(data.bones.length + 3);
  const steam = geometry(plume.vertices, plume.indices);
  const meshes = await Promise.all(data.meshes.map(upload));
  signal.throwIfAborted();
  if (gl.isContextLost() || gl.getError()) fail("Failed to load the 3D assets");
  // Bind both bend regions once. Two-handed gestures use both at the same time.
  const elbows = [".L", ".R"].map((arm, k) => {
    const j = data.joints,
      elbow = j["forearm" + arm],
      upper = j["upper_arm" + arm];
    const uniform = (name: string) => gl.getUniformLocation(prog, name + "[" + k + "]");
    const direction = (a: number[], b: number[]) => {
      const v = b.map((value, i) => value - a[i]),
        len = Math.hypot(...v);
      return v.map((x) => x / len);
    };
    gl.uniform4f(
      uniform("arms"),
      upper.index,
      elbow.index,
      j["elbow" + arm].index,
      j["roll" + arm].index,
    );
    gl.uniform3fv(uniform("incoming"), direction(upper.pivot, elbow.pivot));
    gl.uniform3fv(uniform("outgoing"), direction(elbow.pivot, j["hand" + arm].pivot));
    return { location: uniform("elbows"), pivot: elbow.pivot };
  });
  function draw(
    f: Frame,
    angle = 0,
    zoom: number | "portrait" = 1,
    fixedSeat = false,
    bareFeet = false,
  ) {
    const { palette, offset, fit, face } = mixer.evaluate(f);
    const [chair, floor] = fit,
      down = chair + floor;
    const bare = bareFeet || floor > 0.022;
    const a = (angle * Math.PI) / 180,
      ratio = canvas.width / canvas.height;
    const width = 1.15 + 0.17 * chair + 0.31 * floor;
    const height = 2.32 - 0.31 * chair - 0.75 * floor;
    const size =
      zoom === "portrait"
        ? Math.max(0.54 / ratio, 0.66)
        : Math.max(width / ratio, height) / Math.max(0.3, zoom);
    const center =
      0.855 +
      0.185 * chair +
      0.425 * floor +
      0.16 * Math.sin(Math.PI * down) +
      Math.max(0, (height - size) * 0.49);
    const pitch = ((8 * chair + 14 * floor) * Math.PI) / 180;
    gl.viewport(0, 0, canvas.width, canvas.height);
    if (zoom === "portrait") {
      // Orbit the base of the skull at eye level, even mid-transition.
      const { index, pivot } = data.joints.head;
      const [x, y, z] = position(palette.subarray(index * 8, index * 8 + 8), pivot);
      gl.uniform3f(u.pitch, 1, 0, 0);
      gl.uniform4f(
        u.view,
        x * Math.cos(a) + y * Math.sin(a),
        z + 0.025,
        2 / (size * ratio),
        2 / size,
      );
    } else {
      gl.uniform3f(u.pitch, Math.cos(pitch), Math.sin(pitch), -0.134 * down * Math.cos(a));
      gl.uniform4f(u.view, -0.134 * down * Math.sin(a), center, 2 / (size * ratio), 2 / size);
    }
    gl.uniform2f(u.rot, Math.cos(a), Math.sin(a));
    gl.uniform3f(u.expression, face["Look X"], face["Look Y"], face.Blush);
    gl.uniform3fv(u.travel, offset);
    gl.uniform4fv(u.bone, palette);
    gl.uniform1f(u.armWidth, f.outfit === "day" ? 1 : 1.38);
    elbows.forEach(({ location, pivot }, i) => {
      const hip =
        (i === 0 ? f.handOnHip : -f.handOnHip) *
        f.standing *
        (1 - f.fold) *
        (i === 1 ? 1 - f.waveBlend : 1);
      gl.uniform4f(
        location,
        pivot[0],
        pivot[1],
        pivot[2],
        Math.max(
          hip,
          f.gesture?.lift[i] ?? 0,
          f.book,
          f.rub[i],
          f.stretch[i],
          f.interaction.cup,
          i === 1 ? f.interaction.giggle : 0,
        ),
      );
    });
    gl.depthMask(true);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    for (const m of meshes) {
      if (m.propKey && !(face[m.propKey] >= 0.5)) continue;
      const eyeSide = m.name.includes(".L") ? 0 : 1;
      const blink = Math.max(face.Blink, f.blink[eyeSide] || 0);
      if (m.prop && !fixedSeat && (!down || (m.prop === 2 && floor > 0.995))) continue;
      if (!visibleInOutfit(m, f.outfit, bare)) continue;

      gl.uniform4f(
        u.stage,
        m.prop || 0,
        fixedSeat ? 0 : floor,
        +fixedSeat,
        fixedSeat ? 1 : ease(down * 3.6),
      );
      if (m.effect && face[m.effect] <= 0) continue;
      gl.bindVertexArray(m.vao);
      if (
        m.delta.length ||
        m.elbow ||
        (m.fit && (m.lastChair !== chair || m.lastFloor !== floor))
      ) {
        m.lastChair = chair;
        m.lastFloor = floor;
        m.temp.set(m.base);
        for (const [k, d] of m.delta) {
          const negative = k.endsWith(" -");
          const key = negative ? k.slice(0, -2) : k;
          let value = face[key];
          if (key === "Blink") value = blink;
          if (key === "Arc" && eyeSide === 0 && f.facial) value += f.facial.wink;
          if (key === "Sleepy") value = (value + (f.facial?.lid[eyeSide] ?? 0)) * (1 - blink);
          if (key === "Brow") value += f.facial?.brow[eyeSide] ?? 0;
          if (key === "Brow lift") value += f.facial?.lift[eyeSide] ?? 0;
          if (negative) value = -value;
          // Negative sleepy weights widen the eye. Brows have separate inverse keys.
          if (!value || (value < 0 && key !== "Sleepy")) continue;
          for (let i = 0, j = 0; i < d.length; i += 3, j += 17) {
            m.temp[j] += value * d[i];
            m.temp[j + 1] += value * d[i + 1];
            m.temp[j + 2] += value * d[i + 2];
          }
        }
        if (m.fit && down) {
          const [ids, a, b, hem] = m.fit;
          const movement = hem && hemMotion(hem.left, data, palette, floor);
          for (let i = 0; i < ids.length; i++) {
            const start = 17 * ids[i];
            if (hem && movement && i >= hem.first) {
              for (let k = 0; k < 6; k++)
                m.temp[start + k] +=
                  movement.fold * b[i * 6 + k] +
                  movement.lift * hem.raised[(i - hem.first) * 6 + k];
            } else {
              for (let k = 0; k < 6; k++)
                m.temp[start + k] += chair * a[i * 6 + k] + floor * b[i * 6 + k];
            }
          }
        } else if (
          m.elbow &&
          f.waveWeight === 1 &&
          f.wave >= 12 &&
          f.wave <= 108 &&
          !down &&
          f.fold < 0.005
        ) {
          const frame = Math.round(f.wave);
          const sample = m.elbow.frames[frame];
          for (let i = 0; i < m.elbow.ids.length; i++) {
            const start = m.elbow.ids[i] * 17;
            for (let k = 0; k < 6; k++) m.temp[start + k] = sample[i * 6 + k];
            // These vertices already include the corrective shape and joint smoothing.
            m.temp[start + 8] = m.elbow.root;
            m.temp[start + 12] = 1;
            m.temp[start + 13] = m.temp[start + 14] = m.temp[start + 15] = 0;
          }
        }
        gl.bindBuffer(gl.ARRAY_BUFFER, m.buffer);
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, m.temp);
      }
      gl.depthMask(true);
      if (m.art) {
        gl.uniform3f(
          u.style,
          m.mat.startsWith("Flannel") ? -1 : +m.name.startsWith("Joggers / "),
          0,
          0,
        );
        gl.uniform1i(u.mode, 4);
        gl.uniform3fv(u.palette, m.palette);
        gl.uniform1f(u.alpha, m.art);
        gl.bindTexture(gl.TEXTURE_2D, m.texture);
      } else if (m.texture) {
        gl.uniform1i(u.mode, m.effect ? 7 : m.mat.startsWith("Rose wash") ? 6 : 1);
        if (m.eye) {
          gl.uniform3f(u.style, face["Violet " + m.eye], face.Stars, face.Dizzy);
          m.alternates.forEach((tex, i) => {
            gl.activeTexture(gl.TEXTURE1 + i);
            gl.bindTexture(gl.TEXTURE_2D, tex);
          });
          gl.activeTexture(gl.TEXTURE0);
        }
        gl.bindTexture(gl.TEXTURE_2D, m.texture);
        gl.uniform1f(u.alpha, m.effect ? face[m.effect] * m.strength : blink);
        if (m.effect) gl.depthMask(false);
      } else {
        gl.uniform1i(
          u.mode,
          m.mat === "Face"
            ? 2
            : ["Pearl silk", "Pearl light"].includes(m.mat)
              ? 3
              : m.mat === "Porcelain"
                ? 5
                : 0,
        );
        gl.uniform3fv(u.palette, m.palette);
      }
      if (m.sections) {
        m.sections.forEach(([offset, count, colors], slot) => {
          gl.uniform1i(u.mode, slot === 0 ? 2 : 0);
          gl.uniform3fv(u.palette, colors);
          gl.drawElements(gl.TRIANGLES, count, gl.UNSIGNED_SHORT, offset);
        });
      } else gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_SHORT, 0);
    }
    // Fade only the visible surface. Resolve depth first during a fade so the
    // inside of the cup and the book's pages don't show through their covers.
    const { cup, sip, tip } = f.interaction;
    const opacity = cup ? ease((cup - 0.785) / 0.2) : ease((f.book - 0.68) / 0.31);
    if (opacity) {
      const held = cup ? porcelain : pages;
      gl.depthMask(true);
      gl.bindVertexArray(held.vao);
      gl.uniform4f(u.stage, cup ? -1 : 0, Math.tan(sipAngle * tip), 0, 1);
      gl.uniform1i(u.mode, 8);
      gl.uniform1f(u.alpha, opacity);
      if (opacity < 1) {
        gl.colorMask(false, false, false, false);
        gl.drawElements(gl.TRIANGLES, held.count, gl.UNSIGNED_SHORT, 0);
        gl.colorMask(true, true, true, true);
        gl.depthFunc(gl.EQUAL);
      }
      gl.drawElements(gl.TRIANGLES, held.count, gl.UNSIGNED_SHORT, 0);
      if (opacity < 1) gl.depthFunc(gl.LESS);
    }
    if (cup > 0.85 && sip < 0.9) {
      gl.depthMask(false);
      gl.bindVertexArray(steam.vao);
      gl.uniform4f(u.stage, -2, f.armTime % 4096, 0, 1);
      gl.uniform1i(u.mode, 9);
      gl.uniform1f(u.alpha, ease((cup - 0.85) / 0.15) * ease((0.9 - sip) / 0.7));
      gl.drawElements(gl.TRIANGLES, steam.count, gl.UNSIGNED_SHORT, 0);
    }
  }
  return draw;
}
