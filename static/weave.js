(() => {
  const products = {
    scarf: {photo:"scarf-sample", size:[120,397], zoom:[.35,.47,.53,.35], nameZoom:[.12,.67,.76,.28]},
    pillow: {photo:"pillow-sample", size:[245,225], zoom:[.18,.26,.65,.49], nameZoom:[.15,.55,.70,.40]},
    bookmark: {photo:"bookmark-sample", size:[68,277], zoom:[.32,.35,.38,.27], nameZoom:[.22,.68,.56,.30]},
    dress: {photo:"hooded-dress", size:[10,451], zoom:[.30,.02,.40,.30], nameZoom:[.35,.16,.30,.28]},
  };
  const maps = new Map();
  const renders = new WeakMap();

  function canvas(width, height) {
    const result = document.createElement("canvas");
    result.width = width;
    result.height = height;
    return result;
  }

  async function pixels(file) {
    const image = new Image();
    image.src = "/static/" + file;
    await image.decode();
    const context = canvas(image.width, image.height).getContext("2d");
    context.drawImage(image, 0, 0);
    return context.getImageData(0, 0, image.width, image.height);
  }

  function artwork(product, recipe, colors, withName) {
    const [width,height] = products[product].size;
    const piece = canvas(width*4,height*4);
    const ctx = piece.getContext("2d");
    ctx.scale(4,4);
    const yarn = recipe.palette.map(key => colors[key][2]);
    const [base,accent,ground=base,light=accent] = yarn;
    function fill(x,y,w,h,color) {
      ctx.fillStyle=color;
      ctx.fillRect(x,y,w,h);
    }
    function polygon(points,color) {
      ctx.beginPath();
      points.forEach(([x,y],i) => i ? ctx.lineTo(x,y) : ctx.moveTo(x,y));
      ctx.closePath();
      ctx.fillStyle=color;
      ctx.fill();
    }
    function motif(band,x,y,w,h) {
      ctx.save();
      ctx.translate(x+(band.mirror?w:0),y);
      ctx.scale(band.mirror?-w:w,h);
      const ink=yarn[band.color];
      if (band.motif==="diamond") {
        const diamond = (r,color) => polygon([[.5-r,.5],[.5,.5-r],[.5+r,.5],[.5,.5+r]],color);
        diamond(.49,ink); diamond(.31,ground); diamond(.18,accent); diamond(.067,ground);
      } else if (band.motif==="chevron") {
        for (const offset of [0,.49]) polygon([[offset,0],[offset+.47,.5],[offset,1],[offset+.21,1],[offset+.68,.5],[offset+.21,0]],ink);
      } else if (band.motif==="stripe") {
        for (let i=0;i<5;i++) fill(i/5,0,i%2?.045:.105,1,i%2?light:ink);
      } else {
        for(let i=0;i<5;i++) {
          const half=(i+1)*.085;
          fill(i/5,.5-half,.202,half*2,ink);
        }
      }
      ctx.restore();
    }
    fill(0,0,width,height,base);
    function lane(x,w,band,pitch) {
      fill(x,0,w,height,ground);
      fill(x,0,w*.045,height,accent);
      fill(x+w*.955,0,w*.045,height,accent);
      const count=Math.max(1,Math.round(height/pitch));
      for(let i=0;i<count;i++) motif(band,x+w*.10,i*height/count,w*.80,height/count);
    }
    const bands=recipe.bands;
    if (product==="dress") {
      // A single narrow braid runs around the opening and wraps each wrist.
      fill(0,0,width*.11,height,light);
      fill(width*.88,0,width*.12,height,ground);
      fill(width*.76,0,width*.045,height,accent);
      const sequence=bands.flatMap(b=>Array(b.repeat).fill(b));
      const count=Math.max(sequence.length,Math.round(height/7/sequence.length)*sequence.length);
      for(let i=0;i<count;i++) motif(sequence[i%sequence.length],width*.18,i*height/count,width*.52,height/count);
    } else if (product==="pillow") {
      // Horizontal registers span the square, with broad plain-weave intervals.
      const register=height/(bands.length+1);
      bands.forEach((band,i)=>{
        const h=register*(i===Math.floor(bands.length/2)?.78:.45);
        const y=(i+1)*register-h/2;
        fill(0,y-3,width,h+6,accent);
        fill(0,y-2,width,h+4,base);
        fill(0,y,width,h,ground);
        const count=Math.max(3,Math.round(width/(h*.95))+band.repeat-1);
        for(let j=0;j<count;j++) motif(band,j*width/count,y+h*.07,width/count,h*.86);
      });
    } else {
      const margin=width*.09;
      const spacing=(width-2*margin)/bands.length;
      bands.forEach((band,i)=>{
        const w=spacing*(product==="scarf"?.59:.82);
        const x=margin+i*spacing+(spacing-w)/2;
        lane(x,w,band,w*(1.72-.16*band.repeat));
        fill(x-w*.12,0,w*.036,height,accent);
        fill(x+w*1.09,0,w*.036,height,accent);
      });
      for(const side of [.038,.955]) fill(width*side,0,width*.009,height,light);
    }
    if (withName && recipe.inscription) {
      ctx.save();
      ctx.textAlign="center";
      ctx.textBaseline="middle";
      ctx.direction=/[\u0600-\u06ff]/.test(recipe.inscription)?"rtl":"ltr";
      if(product==="dress") {
        ctx.translate(width*.50,height*.30);
        ctx.rotate(Math.PI/2);
      } else {
        ctx.translate(width*.50,height*(product==="pillow"?.93:.935));
      }
      // Keep short names legible on narrow pieces instead of relying on
      // CanvasRenderingContext2D.fillText(maxWidth), which can silently
      // squeeze long text into an unreadable strip.
      const size=product==="dress"?5:product==="pillow"?11:product==="bookmark"?5.6:8;
      const limit=product==="dress"?48:width*.81;
      ctx.font="600 "+size+"px sans-serif";
      const measured=ctx.measureText(recipe.inscription).width;
      const fit=Math.min(1,limit/measured);
      const span=Math.min(measured*fit,limit);
      // Leave a short field of the base yarn between motif picks for the lettering.
      fill(-span/2-2,-size*.62,span+4,size*1.24,base);
      const luminance = hex => [1,3,5].reduce((v,n,i)=>v+parseInt(hex.slice(n,n+2),16)*[.299,.587,.114][i],0);
      ctx.fillStyle=yarn.reduce((best,c)=>Math.abs(luminance(c)-luminance(base))>Math.abs(luminance(best)-luminance(base))?c:best);
      ctx.scale(fit,1);
      ctx.fillText(recipe.inscription,0,0);
      ctx.restore();
    }
    // A restrained warp/weft grain gives the flat specification view the
    // same woven reading as the photographed projection, without obscuring
    // the repeat geometry. The photographic map supplies folds and lighting.
    ctx.save();
    ctx.globalAlpha=.075;
    ctx.lineWidth=.14;
    ctx.strokeStyle="#fff4d8";
    ctx.beginPath();
    for(let y=.65;y<height;y+=1.35){ctx.moveTo(0,y);ctx.lineTo(width,y);}
    ctx.stroke();
    ctx.globalAlpha=.045;
    ctx.strokeStyle="#241b1b";
    ctx.beginPath();
    for(let x=.8;x<width;x+=1.8){ctx.moveTo(x,0);ctx.lineTo(x,height);}
    ctx.stroke();
    ctx.restore();
    return ctx.getImageData(0,0,piece.width,piece.height);
  }

  async function paint(target, recipe, colors, options={}) {
    const product=recipe.product || "bookmark";
    const config=products[product];
    const token={};
    renders.set(target,token);
    target.classList.add("sample-preview");
    if (!maps.has(product)) {
      const assets = Promise.all([pixels(config.photo + ".webp"), pixels(product + "-warp.png")]);
      maps.set(product, assets.catch(error => {
        maps.delete(product);
        throw error;
      }));
    }
    const [photo,map]=await maps.get(product);
    if(renders.get(target)!==token) return;
    const plain=artwork(product,recipe,colors,false);
    const named=recipe.inscription ? artwork(product,recipe,colors,true) : plain;
    const surface=canvas(photo.width,photo.height);
    const ctx=surface.getContext("2d");
    const result=new ImageData(new Uint8ClampedArray(photo.data),photo.width,photo.height);
    const output=result.data, uv=map.data, src=photo.data;
    for(let i=0;i<uv.length;i+=4) {
      if(!uv[i+3]) continue;
      const surfaceId=uv[i+2]>=100?100:uv[i+2]>=80?80:60;
      const tex=surfaceId===100?named:plain;
      const u=Math.round(uv[i]*(tex.width-1)/255);
      const v=Math.min(tex.height-1,Math.floor((uv[i+1]+(uv[i+2]-surfaceId)/8)*tex.height/256));
      const j=(v*tex.width+u)*4;
      const lum=src[i]*.299+src[i+1]*.587+src[i+2]*.114;
      const shade=product==="dress"?.64+lum/110:Math.pow(lum/(product==="pillow"?209:199),1.37);
      const alpha=uv[i+3]/255;
      for(let c=0;c<3;c++) output[i+c]=src[i+c]*(1-alpha)+(tex.data[j+c]*shade+lum*.028)*alpha;
    }
    ctx.putImageData(result,0,0);
    let display=surface;
    if(options.detail) {
      const [x,y,w,h]=recipe.inscription && config.nameZoom ? config.nameZoom : config.zoom;
      display=canvas(Math.round(w*photo.width),Math.round(h*photo.height));
      display.getContext("2d").drawImage(surface,x*photo.width,y*photo.height,w*photo.width,h*photo.height,0,0,display.width,display.height);
    }
    display.setAttribute("role","img");
    display.setAttribute("aria-label",options.label || "Woven "+product);
    target.replaceChildren(display);
  }
  window.SaduWeave={paint};
  document.querySelectorAll("[data-weave]").forEach(target=>{
    const data=JSON.parse(document.getElementById(target.dataset.weave).textContent);
    paint(target,data.recipe,data.colors,{label:target.dataset.label});
  });
})();
