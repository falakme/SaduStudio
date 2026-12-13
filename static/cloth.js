import * as T from "./three-core.js";

const {sin,cos,PI,exp,sqrt} = Math;
const tau = 2*PI;
const bell = x => exp(-x*x);


// A seamless height field for a plain weave. Each pick goes above one warp
// yarn and under the next. Diagonal ridges describe the twist of the plies.
let relief;
function yarnRelief() {
  if (relief) return relief;
  const tile = document.createElement("canvas");
  const size = tile.width = tile.height = 384;
  const heights = new Float32Array(size*size);
  const context = tile.getContext("2d");
  const image = context.createImageData(size,size);
  for (let row=0; row<size; row++) {
    for (let col=0; col<size; col++) {
      const x = col/24 + .036*sin(tau*row/96);
      const y = row/24 + .042*sin(tau*col/192);
      const crossing = sin(PI*x)*sin(PI*y);
      const warp = Math.abs(sin(PI*x))**.6 + .46*crossing + .08*sin(tau*(3*x+y));
      const weft = Math.abs(sin(PI*y))**.6 - .46*crossing + .08*cos(tau*(3*y-x));
      heights[row*size+col] = Math.max(warp,weft);
    }
  }
  const h = (x,y)=>heights[((y+size)%size)*size+(x+size)%size];
  for (let y=0;y<size;y++) {
    for (let x=0;x<size;x++) {
      const dx = 3*(h(x-1,y)-h(x+1,y));
      const dy = 3*(h(x,y+1)-h(x,y-1));
      const k = 127/Math.hypot(dx,dy,1);
      image.data.set([128+k*dx,128+k*dy,128+k,255],4*(y*size+x));
    }
  }
  context.putImageData(image,0,0);
  relief = tile;
  return tile;
}

function fabric(color, across, down, artwork) {
  const normalMap = new T.CanvasTexture(yarnRelief());
  normalMap.wrapS = normalMap.wrapT = T.RepeatWrapping;
  normalMap.repeat.set(across/16,down/16);
  normalMap.anisotropy = 4;
  const material = new T.MeshStandardMaterial({color,normalMap,side:T.DoubleSide,roughness:.86});
  material.normalScale.setScalar(.72);
  if (artwork) {
    material.map = new T.CanvasTexture(artwork);
    material.map.colorSpace = T.SRGBColorSpace;
    material.map.anisotropy = 8;
  }
  return material;
}

function add(group,geometry,material) {
  const mesh = new T.Mesh(geometry,material);
  mesh.castShadow = mesh.receiveShadow = true;
  group.add(mesh);
  return mesh;
}

function surface(group, material, point, nx, ny, mapping) {
  const geometry = new T.PlaneGeometry(1,1,nx,ny);
  const {position,uv} = geometry.attributes;
  for (let i=0; i<position.count; i++) {
    const u = uv.getX(i), v = 1-uv.getY(i);
    position.setXYZ(i,...point(u,v));
    if (mapping) uv.setXY(i,...mapping(u,v));
  }
  geometry.computeVertexNormals();
  return add(group,geometry,material);
}

function seam(group,material,point,radius) {
  const points = Array.from({length:65},(_,i)=>new T.Vector3(...point(i/64)));
  const curve = new T.CatmullRomCurve3(points);
  add(group,new T.TubeGeometry(curve,96,radius,6),material);
}

// All twisted cords share a single draw call. Each bundle gathers at the
// woven edge, splits into three plies, then frays slightly at the tip.
function fringe(group,edge,count,length) {
  const segments = 38, sides = 5, cords = count*3;
  const geometry = new T.PlaneGeometry(1,1,sides,cords*(segments+1)-1);
  const positions = geometry.attributes.position;
  const indices = [];
  const radius = .0055*17/count;
  for (let cord=0;cord<cords;cord++) {
    const n = Math.floor(cord/3);
    const [x,y,z] = edge((n+.5)/count);
    for (let j=0;j<=segments;j++) {
      const t = j/segments;
      const twist = tau*(t*5.5+cord/3)+n;
      const spread = radius*(.88+1.1*t**14);
      const px = x + spread*cos(twist)+.007*sin(2*t+n)*t+.009*t*sin(n*17);
      const pz = z + spread*sin(twist)+.009*t*cos(3*n+t);
      const py = y+.003-t*(length+.009*sin(n*18)+.004*cos(cord));
      for (let k=0;k<=sides;k++) {
        const i = (cord*(segments+1)+j)*(sides+1)+k;
        const a = tau*k/sides;
        positions.setXYZ(i,px+radius*cos(a),py,pz+radius*sin(a));
        if (j && k) indices.push(i-sides-2,i-1,i,i-sides-2,i,i-sides-1);
      }
    }
  }
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  add(group,geometry,new T.MeshStandardMaterial({color:0xedd6ae,side:T.DoubleSide,roughness:1}));
}

function bookmark(group,cloth,plain) {
  // Wrap the binding around the full stack of warp threads. The two faces
  // and four curved edges share the same cross-section at every station.
  const halfDepth = .021;
  function point(u,v,depth=0) {
    const twist = .095*sin(4.5*v)-.035;
    const x = (u-.5)*.423;
    const bow = .045*sin(5*v)+.006*cos(10*u+v)+.003*sin(23*u-v);
    return [x*cos(twist)-depth*sin(twist)+.012*sin(5*v),.99-1.78*v+.008*x,
      x*sin(twist)+depth*cos(twist)+bow];
  }
  surface(group,cloth,(u,v)=>point(u,v,halfDepth),48,80);
  surface(group,plain,(u,v)=>point(1-u,v,-halfDepth),48,80);
  // Sample the outermost band for the turned edge so it follows palette edits.
  const binding = plain.clone();
  binding.map = plain.map.clone();
  binding.map.repeat.set(.032,1);
  binding.normalMap = plain.normalMap.clone();
  binding.normalMap.repeat.set(.6,15);
  for (const side of [0,1]) {
    const direction = side===0 ? -1 : 1;
    surface(group,binding,(u,v)=>{
      const a = PI*u;
      return point(side+direction*.032*sin(a),v,halfDepth*cos(a));
    },12,80);
    surface(group,plain,(u,v)=>{
      const a = PI*v;
      const across = u+(2*u-1)*.032*sin(a);
      return point(across,side+direction*.005*sin(a)*sin(PI*u),halfDepth*cos(a));
    },48,10,(u,v)=>[u,.004+v*.009]);
  }
  fringe(group,u=>point(u,1),11,.19);
}

// Sculta exports the scarf as a single sheet. Each grid point stores both
// skins, the warp/weft coordinates and the shadow cast by neighboring folds.
function scarfGeometry(data) {
  const [rows, columns, shoulder] = new Uint16Array(data, 0, 3);
  const packed = new Int16Array(data, 6);
  if (packed.length !== rows * columns * 9 || !shoulder || shoulder >= rows) {
    throw new Error("Invalid scarf sheet");
  }
  const count = rows * columns * 2;
  const position = new T.BufferAttribute(new Float32Array(count * 3), 3);
  const uv = new T.BufferAttribute(new Float32Array(count * 2), 2);
  const color = new T.BufferAttribute(new Float32Array(count * 3), 3);
  for (let i = 0; i < count; i++) {
    const start = Math.floor(i / 2) * 9;
    const xyz = start + (i % 2) * 3;
    position.setXYZ(i, packed[xyz] / 8192, packed[xyz + 1] / 8192, packed[xyz + 2] / 8192);
    uv.setXY(i, packed[start + 6] / 16384, packed[start + 7] / 4096);
    const light = ((packed[start + 8] + 32768) >> (8 * (i % 2)) & 255) / 255;
    color.setXYZ(i, light, light, light);
  }

  const indices = [];
  const stride = columns * 2;
  const face = [];
  const quad = (a,b,c,d, target = indices) => target.push(a,b,c,a,c,d);
  const geometry = new T.BufferGeometry();
  for (let row = 0; row < rows - 1; row++) {
    // Keep the inscription on the outside of the long drop. The reverse
    // continues the woven pattern so a rotated name never reads backwards.
    const outside = row >= shoulder ? face : indices;
    const left = row * stride;
    const right = left + stride - 2;
    for (let i = left; i < right; i += 2) {
      quad(i, i+2, i+stride+2, i+stride);
      quad(i+1, i+stride+1, i+stride+3, i+3, outside);
    }
    quad(left, left+stride, left+stride+1, left+1);
    quad(right, right+1, right+stride+1, right+stride);
  }
  for (let i = 0; i < stride - 2; i += 2) {
    quad(i, i+1, i+3, i+2);
    const end = count - stride + i;
    quad(end, end+2, end+3, end+1);
  }
  geometry.setAttribute("position", position);
  geometry.setAttribute("uv", uv);
  geometry.setAttribute("color", color);
  geometry.setIndex(indices.concat(face));
  geometry.addGroup(0, indices.length, 0);
  geometry.addGroup(indices.length, face.length, 1);
  geometry.computeVertexNormals();
  geometry.userData.columns = columns;
  return geometry;
}

// Slightly irregular yarn edges, slubs and the pale nap of wool at grazing
// angles. Anchor the fibers to the weave so they follow the cloth on rotation.
function wool(shader) {
  shader.fragmentShader = shader.fragmentShader.replace("#include <common>", `
    #include <common>
    float yarnNoise(vec2 cell) {
      vec3 p = fract(vec3(cell.xyx) * vec3(.1031,.1030,.0973));
      p += dot(p,p.yzx + 33.33);
      return fract((p.x+p.y)*p.z) - .5;
    }
  `).replace("#include <map_fragment>", `
    vec2 thread = vMapUv * vec2(120., 412.);
    float tuft = yarnNoise(floor(thread * vec2(2., 1.)));
    float ply = yarnNoise(floor(thread * vec2(5., 4.)));
    float warp = yarnNoise(floor(thread * vec2(1., .095)));
    vec2 waviness = vec2(tuft + .6*ply, warp + ply) * vec2(.0019,.0006);
    vec4 dye = textureGrad(map,vMapUv + waviness,dFdx(vMapUv),dFdy(vMapUv));
    dye.rgb *= 1.03 + .24*tuft + .24*ply + .14*warp;
    diffuseColor *= dye;
  `).replace("#include <opaque_fragment>", `
    float nap = pow(max(0., 1. - abs(dot(normalize(vViewPosition),normal))), 3.);
    outgoingLight += (diffuseColor.rgb + .10) * (.32 + .15*tuft) * nap;
    #include <opaque_fragment>
  `);
}

function scarf(group, source, cloth, plain) {
  for (const material of [plain, cloth]) {
    material.vertexColors = true;
    material.map.wrapT = T.RepeatWrapping;
    material.normalScale.setScalar(.46);
    material.onBeforeCompile = wool;
  }
  add(group, source.clone(), [plain, cloth]);
  // A change of yarn, letters or pattern only affects the woven fabric.
  if (!fringes.has(source)) fringes.set(source, scarfHems(source));
  const yarn = new T.MeshStandardMaterial({vertexColors:true,roughness:1,side:T.DoubleSide});
  yarn.onBeforeCompile = fringeFibers;
  for (const hem of fringes.get(source)) add(group, hem.clone(), yarn);
}

// Oval sections of the tailor's form, in the same millimeters as the Sculta
// sheet. Smooth the shoulders and waist, keep the turned trim edges crisp.
function formPart(profile, curved = false) {
  const sides = 96;
  const vertices = [], indices = [];
  const curve = new T.CatmullRomCurve3(profile.map(([y,x,z=x]) => new T.Vector3(x,y,z)));
  const steps = (profile.length-1) * (curved ? 4 : 1);
  for (let row = 0; row <= steps; row++) {
    const {x,y,z} = curve.getPoint(row/steps);
    for (let i = 0; i < sides; i++) {
      const angle = tau*i/sides;
      const a = row*sides + i, b = row*sides + (i+1)%sides;
      vertices.push(x*sin(angle)/316, (y+8)/316, z*cos(angle)/316);
      if (row) indices.push(a-sides,b-sides,b, a-sides,b,a);
    }
  }
  for (let i = 1; i < sides-1; i++) {
    const end = steps*sides;
    indices.push(0,i+1,i, end,end+i,end+i+1);
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position",new T.BufferAttribute(new Float32Array(vertices),3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

// Pin the grain and the tailoring seams to the form as it rotates.
function linen(shader) {
  shader.vertexShader = "varying vec3 dressForm;\n" + shader.vertexShader.replace(
    "#include <begin_vertex>", "#include <begin_vertex>\ndressForm = position;");
  shader.fragmentShader = "varying vec3 dressForm;\n" + shader.fragmentShader.replace(
    "#include <color_fragment>", `
      #include <color_fragment>
      float angle = atan(abs(dressForm.x),abs(dressForm.z));
      float seam = angle - 1.05;
      float pixel = max(.002,fwidth(angle));
      float stitch = .5 + .5 * sin(396.*dressForm.y);
      diffuseColor.rgb *= 1. - .42*(1.-smoothstep(.003,.007+pixel,abs(seam)))
        + .28*stitch*(1.-smoothstep(.003,.009+pixel,abs(abs(seam)-.018)));
      vec2 cell = floor(vec2(angle * 256., dressForm.y * 395.));
      diffuseColor.rgb *= .92 + .16*fract(52.982*fract(dot(cell,vec2(.06711,.00584))));
    `);
}

let formParts;
function mannequin(group) {
  if (!formParts) {
    const body = formPart([
      [-204,137,89],[-203,141,92],[-198,143,94],[-153,133,88],[-110,129,85],
      [-62,137,91],[9,161,101],[60,172,105],[97,183,97],[128,188,82],
      [145,183,70],[158,167,60],[170,129,54],[181,90,51],[196,62,49],
      [219,51,48],[257,49,48],[321,51,50],[336,52,51],[340,51,50]
    ], true);
    const cap = formPart([[339,51],[340,54],[342,55],[351,55],[353,54],[355,49],[356,38],[357,4]]);
    const trim = formPart([[342,55],[343,55.5],[345,55.5],[346,55]]);
    const base = formPart([[-218,125,82],[-216,134,88],[-209,141,92],[-203,141,92],[-202,138,90]]);
    const stem = formPart([[-373,17],[-366,12],[-231,12],[-228,15],[-222,16],[-217,26]]);
    const foot = formPart([[-390,90],[-389,94],[-381,94],[-379,92],[-377,82],[-376,45],[-372,24],[-371,15]]);
    formParts = [body, cap, trim, base, stem, foot];
  }
  const canvas = new T.MeshStandardMaterial({color:0x423e3c,roughness:.96});
  canvas.onBeforeCompile = linen;
  const walnut = new T.MeshStandardMaterial({color:0x513528,roughness:.48});
  const brass = new T.MeshStandardMaterial({color:0xc99b5e,metalness:.48,roughness:.36});
  const finishes = [canvas, walnut, brass, walnut, brass, walnut];
  formParts.forEach((part,i) => add(group,part.clone(),finishes[i]));
}

const fringes = new WeakMap();
function scarfHems(source) {
  const {position, uv} = source.attributes;
  const {columns} = source.userData;
  // Distribute yarn bundles along the actual curved hem on each end.
  return [0, position.count - columns * 2].map(start => {
    const hem = u => {
      let i = start;
      while (i < start + (columns - 2)*2 && uv.getX(i+2) < u) i += 2;
      const t = (u - uv.getX(i)) / (uv.getX(i+2) - uv.getX(i));
      const mid = j => new T.Vector3().fromBufferAttribute(position, j)
        .lerp(new T.Vector3().fromBufferAttribute(position, j+1), .5);
      return mid(i).lerp(mid(i+2), t);
    };
    return scarfFringe(hem, start === 0 ? .237 : .264);
  });
}

// Fine strands follow the slant of the spun yarn. Fade the ridges when
// zooming out so the high-frequency detail doesn't shimmer on phones.
function fringeFibers(shader) {
  shader.vertexShader = "varying vec3 fiber;\n" + shader.vertexShader.replace(
    "#include <begin_vertex>", "#include <begin_vertex>\nfiber = position;");
  shader.fragmentShader = "varying vec3 fiber;\n" + shader.fragmentShader.replace(
    "#include <color_fragment>", `
      #include <color_fragment>
      float strand = (fiber.x + fiber.z * .78 + fiber.y * .43) * 1230.;
      float contrast = .18 * (1. - smoothstep(1., 4., fwidth(strand)));
      diffuseColor.rgb *= 1. + contrast * sin(strand + sin(240.*fiber.y));
    `);
}

// Each twisted ply has a loose halo of finer fibers.
// Use tapered ribbons for the flyaways and share a draw call across the hem.
function scarfFringe(hem, length) {
  const bundles = 32, plies = 3, sides = 5, segments = 24;
  const vertices = [], colors = [], indices = [];
  const random = n => .5 + .5*sin(n*123.41 + 17*cos(3.4*n));
  function vertex(x, y, z, tone) {
    vertices.push(x, y, z);
    colors.push(Math.min(1, tone), tone*.84, tone*.63);
  }
  for (let i = 0; i < bundles; i++) {
    const u = (i + .5 + .22*(random(i+4)-.5)) / bundles;
    const root = hem(u);
    const drift = .026*(u-.5) + .011*(random(i)-.5);
    const height = length*(.945+.076*random(i+35));
    for (let ply = 0; ply < plies; ply++) {
      const phase = tau*ply/plies + i;
      const radius = .0044 + .0008*random(i*plies+ply);
      const turns = 2.2 + random(i+52);
      const shade = .7 + .26*random(phase);
      function center(t) {
        const angle = phase + tau*t*turns;
        const spread = radius * (.68 + .36*sin(PI*t) + .67*t**9);
        return [
          root.x + drift*t + spread*cos(angle) + .003*sin(7*t+i)*t,
          root.y + .001 - t*(height + .006*sin(phase)),
          root.z + spread*sin(angle) + t*.009*cos(5*t+2*i)
        ];
      }
      for (let j = 0; j <= segments; j++) {
        const t = j/segments;
        const [x,y,z] = center(t);
        const tone = shade * (.51 + .49*Math.min(1, t*8));
        const r = radius * (1 - .66*t**32);
        for (let k = 0; k < sides; k++) {
          const a = tau*k/sides + phase + t*5;
          const index = vertices.length/3;
          vertex(x+r*cos(a), y, z+r*sin(a), tone*(.84 + .24*random(index)));
          if (j) {
            const next = k === sides-1 ? index+1-sides : index+1;
            indices.push(index-sides,next-sides,index, next-sides,next,index);
          }
        }
      }
      for (let strand = 0; strand < 3; strand++) {
        const seed = 11*phase + strand;
        const start = strand === 2 ? .8 : random(seed)*.6;
        const end = strand === 2 ? 1 + .052*random(seed+3) : start+.36;
        const a = seed + i;
        for (let j = 0; j <= 10; j++) {
          const v = j/10;
          const t = start + v*(end-start);
          const [x,y,z] = center(t);
          const lift = radius * (.66 + .82*sin(PI*v) + .28*sin(v*13+seed));
          const width = .00008 + .00084*sin(PI*v);
          const index = vertices.length/3;
          for (const side of [-1, 1]) {
            vertex(x+lift*cos(a)+side*width*sin(a), y,
                   z+lift*sin(a)-side*width*cos(a), shade);
          }
          if (j) indices.push(index-2,index-1,index, index-1,index+1,index);
        }
      }
    }
  }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", new T.BufferAttribute(new Float32Array(vertices),3));
  geometry.setAttribute("color", new T.BufferAttribute(new Float32Array(colors),3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

function addHood(group) {
  const black = fabric(0x302e31,210,96);
  // The lining receives less light as it recedes into the hood.
  const satin = document.createElement("canvas");
  satin.width = satin.height = 256;
  const ctx = satin.getContext("2d");
  const shade = ctx.createRadialGradient(128,106,8,128,106,156);
  shade.addColorStop(0,"#4c3229");
  shade.addColorStop(.65,"#b29976");
  shade.addColorStop(1,"#f4e2c1");
  ctx.fillStyle = shade;
  ctx.fillRect(0,0,256,256);
  const lining = fabric(0xfff6e6,145,110,satin);
  const piping = new T.MeshStandardMaterial({color:0x211f23,roughness:.85});
  // The outer crown and lining share a rolled lip. Ease the opening into
  // the shoulders below the neckline so there is no free-floating rim.
  const hood = (u,v,inner=false)=>{
    const opening = 1.06*sqrt(Math.max(0,sin(PI*v)));
    const a = opening+(tau-2*opening)*u;
    const front = (.5+.5*cos(a))**3;
    const crown = sqrt(1-(1-v)**3.8);
    const tuck = Math.min(1,Math.max(0,(v-.61)/.39));
    const neck = tuck*tuck*(3-2*tuck);
    const r = (.205-.097*neck)*crown*(inner ? .94 : 1);
    const ripple = .006*sin(7*a+3*v)*v;
    // Bring the inner back panel forward over the existing neck seam.
    const recess = inner ? .72*bell((v-.82)/.23)*sin(PI*u)**2 : 0;
    return [(r+ripple)*sin(a)*(1-recess),1.018-.466*v-.018*front*v-(inner ? .007 : 0),
      (r+ripple)*cos(a)*(1.06-.26*neck)*(1-recess)-.064+.055*front+.025*neck];
  };
  surface(group,black,hood,96,64);
  surface(group,lining,(u,v)=>hood(u,v,true),96,64);
  for (const side of [0,1]) {
    surface(group,black,(u,v)=>{
      const outer = hood(side,v);
      const inner = hood(side,v,true);
      return outer.map((x,k)=>x+(inner[k]-x)*u);
    },4,64);
    seam(group,piping,v=>hood(side,v),.008);
  }

}

// Dress source (CC0) mint.gg/free-3d-models/black-abaya.
// Welded positions in 1/30000 units followed by the original triangle indices.
const garments = new Map();
export function loadGarment(product) {
  if (!["scarf","scarf-worn","dress"].includes(product)) return null;
  if (!garments.has(product)) {
    const source = fetch(new URL(product+".mesh",import.meta.url)).then(async response=>{
      if (!response.ok) throw new Error("Garment unavailable");
      const data = await response.arrayBuffer();
      if (product !== "dress") {
        const geometry = scarfGeometry(data);
        geometry.userData.onForm = product === "scarf-worn";
        return geometry;
      }
      const count = new Uint16Array(data,0,1)[0];
      const stride = 3;
      const points = new Int16Array(data,2,count*stride);
      const geometry = new T.BufferGeometry();
      const positions = new T.BufferAttribute(new Float32Array(count*3),3);
      for (let i=0;i<count;i++) {
        const j = i*stride;
        positions.setXYZ(i,points[j]/30000,points[j+1]/30000,points[j+2]/30000);
      }
      geometry.setAttribute("position",positions);
      geometry.setIndex(new T.BufferAttribute(new Uint16Array(data,2+count*stride*2),1));
      return geometry;
    }).catch(error=>{
      garments.delete(product);
      throw error;
    });
    garments.set(product,source);
  }
  return garments.get(product);
}

function dress(group,source,recipe,colors) {
  addHood(group);
  const geo = source.clone();
  const pos = geo.attributes.position;
  const uv = new T.BufferAttribute(new Float32Array(pos.count*2),2);
  const original = pos.clone();
  geo.setAttribute("cut",original);
  geo.setAttribute("uv",uv);
  for (let i=0;i<pos.count;i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const skirt = Math.max(0,.25-y);
    const pleat = .023*sin(34*x+1.5*y)+.013*sin(59*x-2*y)+.006*sin(101*x+y);
    // Tuck the original raised collar beneath the lining, including the
    // back edge that is visible looking down into the hood.
    const neckline = .553+.12*(1-bell((x/.17)**3));
    const height = Math.min(y*.91-.13,neckline);
    const flare = 1+.42*skirt**2-.105*bell((y+.39)/.19);
    pos.setXYZ(i,x*flare,height,z+pleat*(.22+skirt));
    uv.setXY(i,x,y);
  }
  geo.computeVertexNormals();
  const texture = window.SaduWeave.texture(recipe,colors);
  const plain = window.SaduWeave.texture({...recipe,inscription:""},colors);
  const atlas = document.createElement("canvas");
  atlas.width = texture.width*3;
  atlas.height = texture.height;
  const context = atlas.getContext("2d");
  context.drawImage(texture,0,0);
  context.drawImage(plain,texture.width,0);
  context.drawImage(window.SaduWeave.texture(recipe,colors,true),texture.width*2,0);
  const material = fabric(0xffffff,175,200,atlas);
  material.onBeforeCompile = shader=>{
    shader.vertexShader = "attribute vec3 cut; varying vec3 piece;\n"+shader.vertexShader.replace(
      "#include <begin_vertex>","#include <begin_vertex>\npiece = cut;");
    shader.fragmentShader = "varying vec3 piece;\n"+shader.fragmentShader.replace(
      "#include <map_fragment>",dressPrint);
  };
  add(group,geo,material);
}

const dressPrint = `
  float x = abs(piece.x);
  float y = piece.y;
  diffuseColor.rgb = vec3(.031,.028,.031);
  if (piece.z > .025 && x < .051 && y < .805) {
    float u = clamp((x-.003)/.048,.01,.99);
    if (piece.x<0.) u = 2.+u;
    diffuseColor.rgb = texture2D(map,vec2(u/3.,clamp((y+.92)/1.725,0.,1.))).rgb;
  }
  float wrist = y-.52*(x-.35);
  if (x>.305 && wrist<.132 && wrist>.065) {
    float u = (wrist-.065)/.067;
    diffuseColor.rgb = texture2D(map,vec2((1.+u)/3.,.46+x*.9)).rgb;
  }
`;

export function textile(group,recipe,colors,source) {
  if (recipe.product==="dress") return dress(group,source,recipe,colors);
  const {product} = recipe;
  const [across,down] = {scarf:[120,412],bookmark:[52,222],pillow:[214,208]}[product];
  const woven = design=>fabric(0xffffff,across,down,window.SaduWeave.texture(design,colors));
  const cloth = woven(recipe);
  const plain = recipe.inscription ? woven({...recipe,inscription:""}) : cloth;
  if (product==="pillow") {
    const cushion = (u,v,side)=>{
      const x = -cos(PI*u), y = cos(PI*v);
      const puff = sin(PI*u)*sin(PI*v);
      return [side*x*(.925+.075*y*y),y*(.925+.075*x*x),
        side*(.012+puff*(.37+.007*cos(x*19)))];
    };
    // Blend projected and arc distance to maintain yarn spacing at the welt.
    const across = u=>.22*u+.39*(1-cos(PI*u));
    for (const side of [-1,1]) {
      const panel = side>0 ? cloth : plain;
      panel.side = T.FrontSide;
      surface(group,panel,(u,v)=>cushion(u,v,side),112,112,
        (u,v)=>[across(u),1-across(v)]);
    }
    const welt = new T.MeshStandardMaterial({color:colors[recipe.palette[0]][2],roughness:1});
    for (const side of [0,1]) {
      for (const vertical of [true,false]) {
        seam(group,welt,t=>{
          const [x,y] = vertical ? cushion(side,t,1) : cushion(t,side,1);
          return [x,y,0];
        },.018);
      }
    }
  } else if (product==="scarf") {
    scarf(group,source,cloth,plain);
    if (source.userData.onForm) {
      mannequin(group);
      // Center the whole stand rather than the scarf's two hems.
      for (const part of group.children) part.position.y += .026;
    }
  } else {
    bookmark(group,cloth,plain);
  }
}
