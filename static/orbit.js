// Local Three.js r180 subset. Render only when the design or camera changes.
import * as T from "./three-core.js";

import {textile,loadGarment} from "./cloth.js";

export function viewer(canvas, changeZoom) {
  const renderer = new T.WebGLRenderer({canvas,preserveDrawingBuffer:true,alpha:true,antialias:true});
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(32,1,.1,20);
  const model = new T.Group();
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const key = new T.DirectionalLight(0xfff4e8,2.65);
  key.position.set(-3,3,4);
  key.castShadow = true;
  key.shadow.mapSize.set(1024,1024);
  Object.assign(key.shadow.camera,{left:-1.45,right:1.45,top:1.45,bottom:-1.45,near:2,far:9});
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.normalBias = .006;
  key.shadow.bias = -.00025;
  const rim = new T.DirectionalLight(0xffe6c9,1.95);
  rim.position.set(3,2,-3);
  scene.add(model,key,rim,new T.HemisphereLight(0xfffafa,0xffefea,1.13));
  let signature, product, onForm, zoom=1;
  function draw() {
    renderer.render(scene,camera);
  }
  function reset() {
    model.position.set(0,0,0);
    if (onForm) model.rotation.set(.045,-.18,0,"YXZ");
    else if (product === "scarf") model.rotation.set(.015,-.012,0,"YXZ");
    else model.rotation.set(.055,-.17,0,"YXZ");
    draw();
  }
  function constrainPosition() {
    const limit = 1.2*(1-1/zoom);
    for (const axis of ["x","y"]) {
      model.position[axis] = Math.min(limit,Math.max(-limit,model.position[axis]));
    }
  }
  let revision = 0;
  async function display(recipe,colors,level,showForm = true) {
    const current = ++revision;
    const fitted = showForm && recipe.product === "scarf";
    const source = await loadGarment(fitted ? "scarf-worn" : recipe.product);
    if (current !== revision) return;
    const next = JSON.stringify(recipe);
    if (next !== signature || fitted !== onForm) {
      const materials = new Set();
      for (const part of model.children) {
        part.geometry.dispose();
        for (const material of [part.material].flat()) materials.add(material);
      }
      for (const material of materials) {
        material.map?.dispose();
        material.normalMap?.dispose();
        material.dispose();
      }
      model.clear();
      textile(model,recipe,colors,source);
      if (product !== recipe.product || fitted !== onForm) {
        product = recipe.product;
        onForm = fitted;
        reset();
      }
      signature = next;
    }
    zoom = level;
    constrainPosition();
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    const density = Math.min(devicePixelRatio,2);
    if (canvas.width !== Math.floor(w*density) || canvas.height !== Math.floor(h*density)) {
      renderer.setPixelRatio(density);
      renderer.setSize(w,h,false);
    }
    camera.aspect = w/h;
    // Reserve room for the floating controls on shallow phone previews.
    const distanceToFit = onForm ? 4.86 : (h < 420 ? 4.95 : 4.44);
    // A longer lens keeps the scarf hems and neckline at the same scale.
    camera.fov = product === "scarf" ? 16 : 32;
    const lens = Math.tan(16*Math.PI/180)/Math.tan(camera.fov*Math.PI/360);
    camera.position.z = distanceToFit*lens*Math.max(1,(product==="pillow" ? 1 : .73)/camera.aspect);
    camera.zoom = zoom;
    camera.updateProjectionMatrix();
    draw();
  }
  const points = new Map();
  const distance = (a,b)=>Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY);
  canvas.onpointerdown = event=>{
    canvas.setPointerCapture(event.pointerId);
    points.set(event.pointerId,event);
  };
  canvas.onlostpointercapture = event=>points.delete(event.pointerId);
  canvas.onpointermove = event=>{
    const last = points.get(event.pointerId);
    if (!last) return;
    points.set(event.pointerId,event);
    const other = [...points.values()].find(p=>p.pointerId!==event.pointerId);
    if (zoom > 1 && (other || event.shiftKey)) {
      const units = 2*camera.position.z*Math.tan(camera.fov*Math.PI/360)/(canvas.clientHeight*zoom);
      const scale = other ? units/2 : units;
      model.position.x += (event.clientX-last.clientX)*scale;
      model.position.y -= (event.clientY-last.clientY)*scale;
      constrainPosition();
      draw();
      if (!other) return;
    }
    if (other) {
      changeZoom(zoom*distance(other,event)/Math.max(1,distance(other,last)));
      return;
    }
    model.rotation.y += (event.clientX-last.clientX)*.013;
    model.rotation.x = Math.min(1.5,Math.max(-1.5,model.rotation.x+(event.clientY-last.clientY)*.012));
    draw();
  };
  canvas.onkeydown = event=>{
    if (!event.key.startsWith("Arrow")) return;
    event.preventDefault();
    model.rotation.y += ({ArrowLeft:-.2,ArrowRight:.2}[event.key] || 0);
    model.rotation.x += ({ArrowUp:-.2,ArrowDown:.2}[event.key] || 0);
    draw();
  };
  canvas.ondblclick = ()=>{ reset(); changeZoom(1); };
  canvas.addEventListener("webglcontextrestored",draw);
  return {display,reset};
}
