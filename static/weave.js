(() => {
  const products = {
    scarf: {photo:"scarf-sample", size:[120,397], zoom:[.35,.47,.53,.35], nameZoom:[.12,.67,.76,.28]},
    pillow: {photo:"pillow-sample", size:[245,225], zoom:[.18,.26,.65,.49], nameZoom:[.15,.55,.70,.40]},
    bookmark: {photo:"bookmark-sample", size:[68,277], zoom:[.32,.35,.38,.27], nameZoom:[.22,.68,.56,.30]},
    dress: {photo:"hooded-dress", size:[10,451], zoom:[.30,.02,.40,.30], nameZoom:[.35,.16,.30,.28]},
  };
  const yarnPitch = {bookmark: .88, scarf: .97, pillow: 1.08, dress: .39};
  // Coordinates in the original photographs, ordered from the top edge to the tips.
  const fringeRegions = {
    bookmark: [{root: [[148, 669], [277, 666]], tip: [[139, 753], [287, 754]], bundles: 8}],
    scarf: [
      {root: [[40, 632], [165, 652]], tip: [[27, 730], [159, 742]], bundles: 9},
      {root: [[170, 851], [413, 843]], tip: [[157, 963], [418, 963]], bundles: 16},
    ],
  };
  const fringeStrokes = [
    {width: .38, color: "rgba(107, 77, 49, .12)"},
    {width: .22, color: "rgba(111, 83, 57, .11)"},
    {width: .33, color: "rgba(255, 250, 234, .27)"},
    {width: .19, color: "rgba(255, 251, 238, .25)"},
  ];
  const maxPreviewPixels = 4_000_000;
  const fringePaths = new Map();
  let weaveTile;
  const maps = new Map();
  const renders = new WeakMap();

  function canvas(width, height) {
    const result = document.createElement("canvas");
    result.width = width;
    result.height = height;
    return result;
  }

  async function loadImage(file) {
    const image = new Image();
    image.src = "/static/" + file;
    await image.decode();
    return image;
  }

  function readMap(image) {
    const {width, height} = image;
    const ctx = canvas(width, height).getContext("2d");
    ctx.drawImage(image, 0, 0);
    const {data} = ctx.getImageData(0, 0, width, height);
    const surface = new Uint8Array(width * height);
    const v = new Uint16Array(width * height);
    for (let pixel = 0; pixel < surface.length; pixel++) {
      const blue = data[pixel * 4 + 2];
      const id = blue >= 100 ? 100 : blue >= 80 ? 80 : 60;
      surface[pixel] = id;
      v[pixel] = Math.max(0, Math.min(2047, data[pixel * 4 + 1] * 8 + blue - id));
    }
    return {width, height, data, surface, v};
  }

  function motifPainter(ctx, yarn, scale) {
    const [base, accent, ground = base, light = accent] = yarn;
    function fill(x, y, w, h, color) {
      ctx.fillStyle = color;
      ctx.fillRect(x, y, w, h);
    }
    function polygon(points,color) {
      ctx.beginPath();
      points.forEach(([x,y],i) => i ? ctx.lineTo(x,y) : ctx.moveTo(x,y));
      ctx.closePath();
      ctx.fillStyle=color;
      ctx.fill();
    }
    return function motif(band,x,y,w,h) {
      ctx.save();
      ctx.translate(x+(band.mirror?w:0),y);
      ctx.scale(band.mirror?-w:w,h);
      const ink=yarn[band.color];
      if (band.motif==="diamond") {
        const diamond = (r,color) => polygon([[.5-r,.5],[.5,.5-r],[.5+r,.5],[.5,.5+r]],color);
        diamond(.49,ink); diamond(.31,ground); diamond(.18,accent); diamond(.067,ground);
      } else if (band.motif==="chevron") {
        // Overlap adjacent repeats by a texel to prevent antialiasing seams.
        const overlap = .75 / (h * scale);
        for (const offset of [0,.49]) {
          polygon([[offset,-overlap],[offset+.47,.5],[offset,1+overlap],
            [offset+.21,1+overlap],[offset+.68,.5],[offset+.21,-overlap]],ink);
        }
      } else if (band.motif==="stripe") {
        for (let i=0;i<5;i++) fill(i/5,0,i%2?.045:.105,1,i%2?light:ink);
      } else {
        for(let i=0;i<5;i++) {
          const half=(i+1)*.085;
          fill(i/5,.5-half,.202,half*2,ink);
        }
      }
      ctx.restore();
    };
  }

  function brightness(hex) {
    return [1, 3, 5].reduce((value, index, channel) =>
      value + parseInt(hex.slice(index, index + 2), 16) * [.299, .587, .114][channel], 0);
  }

  function contrastingYarn(yarn, against) {
    const reference = brightness(against);
    return yarn.reduce((best, color) =>
      Math.abs(brightness(color) - reference) > Math.abs(brightness(best) - reference) ? color : best);
  }

  function letteringGround(yarn, ink) {
    const ground = yarn[2] || yarn[0];
    return Math.abs(brightness(ground) - brightness(ink)) >= 55 ? ground : contrastingYarn(yarn, ink);
  }

  function orientVerticalText(ctx, leftTrim) {
    ctx.rotate(Math.PI / 2);
    // The photo map reflects the left trim. Flip the baseline so that side reads upward.
    if (leftTrim) ctx.scale(-1, 1);
  }

  function drawBandText(ctx, text, {x, y, length, depth, ink, vertical = false, leftTrim = false}) {
    ctx.save();
    ctx.translate(x, y);
    if (vertical) orientVerticalText(ctx, leftTrim);
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.direction = /[؀-ۿ]/.test(text) ? "rtl" : "ltr";
    const initialSize = depth * .92;
    ctx.font = `600 ${initialSize}px sans-serif`;
    const metrics = ctx.measureText(text);
    const fit = Math.min(1, length / Math.max(1, metrics.width),
      depth / Math.max(1, metrics.actualBoundingBoxAscent + metrics.actualBoundingBoxDescent));
    const size = initialSize * fit;
    ctx.font = `600 ${size}px sans-serif`;
    ctx.fillStyle = ink;
    const baseline = (metrics.actualBoundingBoxAscent - metrics.actualBoundingBoxDescent) * fit / 2;
    ctx.fillText(text, 0, baseline);
    ctx.restore();
  }

  function dressBandPosition(bands, index) {
    const total = bands.reduce((sum, band) => sum + band.repeat, 0);
    const start = bands.slice(0, index).reduce((sum, band) => sum + band.repeat, 0) / total;
    return {start, length: bands[index].repeat / total};
  }

  function bandSwatch(band, palette, colors, text = "") {
    const width = 96;
    const height = 52;
    const scale = 2;
    const sample = canvas(width * scale, height * scale);
    sample.setAttribute("aria-hidden", "true");
    const ctx = sample.getContext("2d");
    ctx.scale(scale, scale);
    const yarn = palette.map(key => colors[key][2]);
    const ground = yarn[2] || yarn[0];
    // Use the base yarn for contrast when the shape matches the ground yarn.
    const swatchYarn = [...yarn];
    if (yarn[band.color] === ground) swatchYarn[2] = yarn[0];
    const ink = yarn[band.color];
    ctx.fillStyle = text ? letteringGround(yarn, ink) : (swatchYarn[2] || yarn[0]);
    ctx.fillRect(0, 0, width, height);
    if (text) {
      drawBandText(ctx, text, {x: width / 2, y: height / 2, length: 82, depth: 36, ink});
    } else {
      const motif = motifPainter(ctx, swatchYarn, scale);
      const count = band.motif === "diamond" ? 3 : 1;
      const step = 78 / count;
      for (let index = 0; index < count; index++) {
        motif(band, 9 + index * step, 6, step, 40);
      }
    }
    drawWeave(ctx, 0, 0, width, height, 1);
    return sample;
  }

  function artwork(product, recipe, colors, text, scale, leftTrim = false) {
    const [width,height] = products[product].size;
    const piece = canvas(width * scale, height * scale);
    const ctx = piece.getContext("2d");
    ctx.scale(scale, scale);
    const yarn = recipe.palette.map(key => colors[key][2]);
    const [base,accent,ground=base,light=accent] = yarn;
    function fill(x,y,w,h,color) {
      ctx.fillStyle=color;
      ctx.fillRect(x,y,w,h);
    }
    const motif = motifPainter(ctx, yarn, scale);
    const letteringBand = text ? recipe.inscription_band : undefined;
    fill(0,0,width,height,base);
    function lane(x,w,band,pitch,withText) {
      const ink = yarn[band.color];
      fill(x, 0, w, height, withText ? letteringGround(yarn, ink) : ground);
      fill(x,0,w*.045,height,accent);
      fill(x+w*.955,0,w*.045,height,accent);
      if (withText) {
        drawBandText(ctx, text, {x: x + w / 2, y: height / 2, length: height * .93, depth: w * .83,
          ink, vertical: true});
      } else {
        const count=Math.max(1,Math.round(height/pitch));
        for(let i=0;i<count;i++) motif(band,x+w*.10,i*height/count,w*.80,height/count);
      }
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
      if (bands[letteringBand]) {
        const position = dressBandPosition(bands, letteringBand);
        const start = position.start * height;
        const length = position.length * height;
        const ink = yarn[bands[letteringBand].color];
        fill(width * .17, start, width * .53, length, letteringGround(yarn, ink));
        drawBandText(ctx, text, {x: width * .435, y: start + length / 2, length: length * .94,
          depth: width * .47, ink, vertical: true, leftTrim});
      }
    } else if (product==="pillow") {
      // Horizontal registers span the square, with broad plain-weave intervals.
      const register=height/(bands.length+1);
      bands.forEach((band,i)=>{
        const h=register*(i===Math.floor(bands.length/2)?.78:.45);
        const y=(i+1)*register-h/2;
        fill(0,y-3,width,h+6,accent);
        fill(0,y-2,width,h+4,base);
        if (i === letteringBand) {
          const ink = yarn[band.color];
          fill(0, y, width, h, letteringGround(yarn, ink));
          drawBandText(ctx, text, {x: width / 2, y: y + h / 2, length: width * .90, depth: h * .91, ink});
        } else {
          fill(0,y,width,h,ground);
          const count=Math.max(3,Math.round(width/(h*.95))+band.repeat-1);
          for(let j=0;j<count;j++) motif(band,j*width/count,y+h*.07,width/count,h*.86);
        }
      });
    } else {
      const margin=width*.09;
      const spacing=(width-2*margin)/bands.length;
      bands.forEach((band,i)=>{
        const w=spacing*(product==="scarf"?.59:.82);
        const x=margin+i*spacing+(spacing-w)/2;
        lane(x,w,band,w*(1.72-.16*band.repeat),i === letteringBand);
        fill(x-w*.12,0,w*.036,height,accent);
        fill(x+w*1.09,0,w*.036,height,accent);
      });
      for(const side of [.038,.955]) fill(width*side,0,width*.009,height,light);
    }
    if (text && letteringBand === undefined) {
      ctx.save();
      ctx.textAlign="center";
      ctx.textBaseline="middle";
      ctx.direction=/[\u0600-\u06ff]/.test(recipe.inscription)?"rtl":"ltr";
      if(product==="dress") {
        ctx.translate(width*.50,height*.30);
        orientVerticalText(ctx, leftTrim);
      } else {
        ctx.translate(width*.50,height*(product==="pillow"?.93:.935));
      }
      // Keep short names legible on narrow pieces instead of relying on
      // CanvasRenderingContext2D.fillText(maxWidth), which can silently
      // squeeze long text into an unreadable strip.
      const size=product==="dress"?5:product==="pillow"?11:product==="bookmark"?5.6:8;
      const limit=product==="dress"?48:width*.81;
      ctx.font="600 "+size+"px sans-serif";
      const measured=ctx.measureText(text).width;
      const fit=Math.min(1,limit/measured);
      const span=Math.min(measured*fit,limit);
      // Leave a short field of the base yarn between motif picks for the lettering.
      fill(-span/2-2,-size*.62,span+4,size*1.24,base);
      ctx.fillStyle = contrastingYarn(yarn, base);
      ctx.scale(fit,1);
      ctx.fillText(text,0,0);
      ctx.restore();
    }
    drawWeave(ctx, 0, 0, width, height, yarnPitch[product]);
    return ctx.getImageData(0,0,piece.width,piece.height);
  }

  function noise(seed) {
    return () => {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    };
  }

  function makeWeaveTile() {
    const cells = 12;
    const samples = 24;
    const size = cells * samples;
    const tile = canvas(size, size);
    const ctx = tile.getContext("2d");
    const pixels = ctx.createImageData(size, size);
    const random = noise(2831);
    const warpThread = Array.from({length: cells}, random);
    const weftThread = Array.from({length: cells}, random);
    const tau = Math.PI * 2;

    // Rounded yarns pass over and under at alternating crossings. Fine,
    // diagonal filaments follow each yarn as it bends over the crossing.
    for (let row = 0; row < size; row++) {
      const y = (row + .5) / samples;
      const weft = Math.floor(y);
      const acrossY = y - weft;
      const profileY = Math.sin(Math.PI * acrossY);
      for (let col = 0; col < size; col++) {
        const x = (col + .5) / samples;
        const warp = Math.floor(x);
        const acrossX = x - warp;
        const profileX = Math.sin(Math.PI * acrossX);
        const vertical = profileX * (.77 + .23 * Math.cos(Math.PI * (y + warp)));
        const horizontal = profileY * (.75 - .24 * Math.cos(Math.PI * (x + weft)));
        const verticalWeight = vertical ** 3;
        const mix = verticalWeight / (verticalWeight + horizontal ** 3);
        const warpFiber = Math.sin(tau * (acrossX * 2.9 + y / 2 + warpThread[warp] + .12 * Math.sin(tau * y / 3)));
        const weftFiber = Math.sin(tau * (acrossY * 2.7 - x / 2 + weftThread[weft] + .14 * Math.sin(tau * x / 4)));
        const warpLight = (.5 - acrossX) * profileX * .19 + warpFiber * .052;
        const weftLight = (.5 - acrossY) * profileY * .16 + weftFiber * .048;
        const slub = .018 * Math.sin(tau * (x / 6 + y / 4));
        const lift = (Math.max(vertical, horizontal) - .64) * .24;
        const tone = lift + warpLight * mix + weftLight * (1 - mix) + slub + (random() - .5) * .034;
        const index = (row * size + col) * 4;
        const value = tone > 0 ? 255 : 30;
        pixels.data[index] = pixels.data[index + 1] = pixels.data[index + 2] = value;
        pixels.data[index + 3] = Math.min(85, Math.abs(tone) * 255);
      }
    }
    ctx.putImageData(pixels, 0, 0);
    return {tile, samples};
  }

  function drawWeave(ctx, x, y, width, height, pitch) {
    weaveTile ||= makeWeaveTile();
    const pattern = ctx.createPattern(weaveTile.tile, "repeat");
    pattern.setTransform(new DOMMatrix().scale(pitch / weaveTile.samples, pitch * .85 / weaveTile.samples));
    ctx.save();
    ctx.fillStyle = pattern;
    ctx.fillRect(x, y, width, height);
    ctx.restore();
  }

  function makeFringePaths(product) {
    const paths = fringeStrokes.map(() => new Path2D());
    const random = noise(product === "bookmark" ? 6307 : 2199);
    const lerp = (a, b, t) => a + (b - a) * t;
    for (const {root, tip, bundles} of fringeRegions[product]) {
      for (let bundle = 0; bundle < bundles; bundle++) {
        const center = bundle + .5 + (random() - .5) * .27;
        const sway = (random() - .5) * 7;
        for (let strand = 0; strand < 13; strand++) {
          const spread = (random() - .5) * .87;
          const finish = (center + spread) / bundles;
          const attached = (center + spread * .64) / bundles;
          const [startX, startY] = root[0].map((value, axis) => lerp(value, root[1][axis], attached));
          const [endX, endY] = tip[0].map((value, axis) => lerp(value, tip[1][axis], finish));
          const phase = random() * Math.PI * 2;
          const twist = 9 + random() * 17;
          const curl = .27 + random() * .99;
          const length = .52 + random() * .43;
          const start = .04 + random() * (.99 - length);
          const core = strand < 5 ? 0 : 1;
          const dark = paths[core];
          const light = paths[core + 2];
          const steps = 56;
          for (let point = 0; point <= steps; point++) {
            const t = start + length * point / steps;
            const x = lerp(startX, endX, t) + sway * Math.sin(t * Math.PI)
              + curl * Math.sin(phase + twist * t) + .23 * Math.sin(2 * phase + t * 52);
            const y = lerp(startY, endY, t);
            if (point === 0) {
              dark.moveTo(x + .25, y);
              light.moveTo(x - .18, y);
            } else {
              dark.lineTo(x + .25, y);
              light.lineTo(x - .18, y);
            }
          }
        }
      }
    }
    return paths;
  }

  function sharpenFringe(pixels, width, height, crop, regions) {
    const sx = width / crop.width;
    const sy = height / crop.height;
    const fineRadius = Math.max(1, Math.round(1.25 * sx));
    const broadRadius = Math.max(2, Math.round(3.3 * sx));
    const luminance = new Float32Array(width);
    const lerp = (a, b, t) => a + (b - a) * t;
    for (const {root, tip} of regions) {
      const top = (root[0][1] + root[1][1]) / 2;
      const bottom = (tip[0][1] + tip[1][1]) / 2;
      const firstRow = Math.max(0, Math.floor((top - crop.y) * sy));
      const lastRow = Math.min(height, Math.ceil((bottom - crop.y) * sy));
      for (let y = firstRow; y < lastRow; y++) {
        const t = (crop.y + (y + .5) / sy - top) / (bottom - top);
        const left = lerp(root[0][0], tip[0][0], t);
        const right = lerp(root[1][0], tip[1][0], t);
        const start = Math.max(0, Math.floor((left - crop.x) * sx));
        const end = Math.min(width - 1, Math.ceil((right - crop.x) * sx));
        const row = y * width * 4;
        const sampleStart = Math.max(0, start - broadRadius);
        const sampleEnd = Math.min(width - 1, end + broadRadius);
        for (let x = sampleStart; x <= sampleEnd; x++) {
          const index = row + x * 4;
          luminance[x] = pixels[index] * .25 + pixels[index + 1] * .55 + pixels[index + 2] * .20;
        }
        // Recover contrast across strands while leaving the soft tails and backdrop alone.
        for (let x = start; x <= end; x++) {
          const fine = luminance[x] - (luminance[Math.max(0, x - fineRadius)] + luminance[Math.min(width - 1, x + fineRadius)]) / 2;
          const body = luminance[x] - (luminance[Math.max(0, x - broadRadius)] + luminance[Math.min(width - 1, x + broadRadius)]) / 2;
          const fade = Math.max(0, Math.min(1, t * 14, (1 - t) * 12, (x - start) / (2 * sx), (end - x) / (2 * sx)));
          const detail = Math.max(-21, Math.min(19, fine * 1.45 + body * .44)) * fade;
          const index = row + x * 4;
          pixels[index] += detail;
          pixels[index + 1] += detail;
          pixels[index + 2] += detail;
        }
      }
    }
  }

  function finishTextile(ctx, width, height, crop, product) {
    if (!fringeRegions[product] && product !== "dress") return;
    const sx = width / crop.width;
    const sy = height / crop.height;
    ctx.save();
    ctx.setTransform(sx, 0, 0, sy, -crop.x * sx, -crop.y * sy);
    if (product === "dress") {
      // The garment is transparent outside its silhouette.
      ctx.globalCompositeOperation = "source-atop";
      ctx.globalAlpha = .25;
      drawWeave(ctx, crop.x, crop.y, crop.width, crop.height, 1.26);
    } else {
      if (!fringePaths.has(product)) fringePaths.set(product, makeFringePaths(product));
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      fringePaths.get(product).forEach((path, index) => {
        ctx.lineWidth = fringeStrokes[index].width;
        ctx.strokeStyle = fringeStrokes[index].color;
        ctx.stroke(path);
      });
    }
    ctx.restore();
  }

  function previewScale({width, height}, viewport, zoom) {
    if (!viewport) return 1;
    const fit = Math.min(viewport.width / width, viewport.height / height);
    const deviceScale = window.devicePixelRatio || 1;
    return Math.min(Math.max(1, fit * zoom * deviceScale), Math.sqrt(maxPreviewPixels / (width * height)));
  }

  function sampleAxis(start, span, count, sourceSize) {
    const base = new Uint16Array(count);
    const next = new Uint16Array(count);
    const fraction = new Float32Array(count);
    for (let pixel = 0; pixel < count; pixel++) {
      const point = Math.max(0, Math.min(sourceSize - 1, start + (pixel + .5) * span / count - .5));
      base[pixel] = Math.floor(point);
      next[pixel] = Math.min(base[pixel] + 1, sourceSize - 1);
      fraction[pixel] = point - base[pixel];
    }
    return {base, next, fraction};
  }

  function project(display, photo, map, crop, product, plain, named, leftTrim) {
    const {width, height} = display;
    const ctx = display.getContext("2d", {willReadFrequently: true});
    ctx.imageSmoothingQuality = "high";
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(photo, crop.x, crop.y, crop.width, crop.height, 0, 0, width, height);
    const result = ctx.getImageData(0, 0, width, height);
    const output = result.data;
    const x = sampleAxis(crop.x, crop.width, width, map.width);
    const y = sampleAxis(crop.y, crop.height, height, map.height);
    const corners = new Uint32Array(4);
    const weights = new Float32Array(4);
    const white = product === "pillow" ? 209 : 199;

    for (let row = 0; row < height; row++) {
      const top = y.base[row] * map.width;
      const bottom = y.next[row] * map.width;
      const fy = y.fraction[row];
      for (let col = 0; col < width; col++) {
        const fx = x.fraction[col];
        corners[0] = top + x.base[col];
        corners[1] = top + x.next[col];
        corners[2] = bottom + x.base[col];
        corners[3] = bottom + x.next[col];
        weights[0] = (1 - fx) * (1 - fy) * map.data[corners[0] * 4 + 3];
        weights[1] = fx * (1 - fy) * map.data[corners[1] * 4 + 3];
        weights[2] = (1 - fx) * fy * map.data[corners[2] * 4 + 3];
        weights[3] = fx * fy * map.data[corners[3] * 4 + 3];
        const coverage = weights[0] + weights[1] + weights[2] + weights[3];
        if (!coverage) continue;

        let reference = 0;
        for (let corner = 1; corner < 4; corner++) {
          if (weights[corner] > weights[reference]) reference = corner;
        }
        const surface = map.surface[corners[reference]];
        const referenceV = map.v[corners[reference]];
        let u = 0;
        let v = 0;
        let weight = 0;
        // Preserve the crease between overlapping surfaces and the seam where v wraps.
        for (let corner = 0; corner < 4; corner++) {
          const index = corners[corner];
          if (map.surface[index] !== surface || Math.abs(map.v[index] - referenceV) > 1024) continue;
          const contribution = weights[corner];
          u += map.data[index * 4] * contribution;
          v += map.v[index] * contribution;
          weight += contribution;
        }

        const front = leftTrim && x.base[col] < map.width / 2 ? leftTrim : named;
        const texture = surface === 100 ? front : plain;
        const tx = u * (texture.width - 1) / (weight * 255);
        const ty = Math.max(0, Math.min(texture.height - 1, v * texture.height / (weight * 2048) - .5));
        const leftCol = Math.floor(tx);
        const topRow = Math.floor(ty);
        const blendX = tx - leftCol;
        const blendY = ty - topRow;
        const start = (topRow * texture.width + leftCol) * 4;
        const right = leftCol < texture.width - 1 ? 4 : 0;
        const below = topRow < texture.height - 1 ? texture.width * 4 : 0;
        const index = (row * width + col) * 4;
        const lum = output[index] * .299 + output[index + 1] * .587 + output[index + 2] * .114;
        const shade = product === "dress" ? .64 + lum / 110 : Math.pow(lum / white, 1.37);
        const alpha = coverage / 255;
        for (let channel = 0; channel < 3; channel++) {
          const sample = start + channel;
          const upper = texture.data[sample] * (1 - blendX) + texture.data[sample + right] * blendX;
          const lower = texture.data[sample + below] * (1 - blendX) + texture.data[sample + below + right] * blendX;
          const yarn = upper * (1 - blendY) + lower * blendY;
          output[index + channel] = output[index + channel] * (1 - alpha) + (yarn * shade + lum * .028) * alpha;
        }
      }
    }
    if (fringeRegions[product]) sharpenFringe(output, width, height, crop, fringeRegions[product]);
    ctx.putImageData(result, 0, 0);
    finishTextile(ctx, width, height, crop, product);
  }

  function detailCrop(product, recipe, text) {
    const config = products[product];
    if (!text) return config.zoom;
    const index = recipe.inscription_band;
    if (!recipe.bands[index]) return config.nameZoom;
    if (product === "pillow") {
      const center = .13 + .72 * (index + 1) / (recipe.bands.length + 1);
      return [.10, Math.max(0, Math.min(.58, center - .21)), .80, .42];
    }
    if (product === "dress") {
      const band = dressBandPosition(recipe.bands, index);
      const center = band.start + band.length / 2;
      return [.46, Math.max(0, Math.min(.60, center - .20)), .31, .40];
    }
    return product === "scarf" ? [.34, .31, .58, .56] : [.31, .20, .40, .55];
  }

  async function paint(target, recipe, colors, options = {}) {
    const product = recipe.product || "bookmark";
    const config = products[product];
    const token = {};
    renders.set(target, token);
    target.classList.add("sample-preview");
    if (!maps.has(product)) {
      const assets = Promise.all([
        loadImage(config.photo + ".webp"),
        loadImage(product + "-warp.png").then(readMap),
      ]);
      maps.set(product, assets.catch(error => {
        maps.delete(product);
        throw error;
      }));
    }
    const [photo, map] = await maps.get(product);
    if (renders.get(target) !== token) return;
    const text = (recipe.inscription || "").trim();
    const [x, y, w, h] = options.detail ? detailCrop(product, recipe, text) : [0, 0, 1, 1];
    const crop = {x: x * photo.width, y: y * photo.height, width: w * photo.width, height: h * photo.height};
    const scale = previewScale(crop, options.viewport, options.zoom || 1);
    // Rasterize the yarn pattern densely enough to resolve edges after projection.
    const textureScale = Math.max(4, Math.min(10, Math.ceil(scale * 2)));
    const plain = artwork(product, recipe, colors, "", textureScale);
    const named = text ? artwork(product, recipe, colors, text, textureScale) : plain;
    const leftTrim = text && product === "dress"
      ? artwork(product, recipe, colors, text, textureScale, true)
      : null;
    const width = Math.ceil(crop.width * scale);
    const height = Math.ceil(crop.height * scale);
    const current = target.querySelector(":scope > canvas");
    const display = current || canvas(width, height);
    if (display.width !== width) display.width = width;
    if (display.height !== height) display.height = height;
    project(display, photo, map, crop, product, plain, named, leftTrim);
    display.setAttribute("role", "img");
    display.setAttribute("aria-label", options.label || "Woven " + product);
    if (!current) target.replaceChildren(display);
  }
  window.SaduWeave={paint, bandSwatch};
  document.querySelectorAll("[data-weave]").forEach(target => {
    const data = JSON.parse(document.getElementById(target.dataset.weave).textContent);
    const options = {label: target.dataset.label, detail: target.hasAttribute("data-weave-detail")};
    if (!target.hasAttribute("data-weave-fit")) {
      paint(target, data.recipe, data.colors, options);
      return;
    }
    const status = target.querySelector('[role="status"]');
    new ResizeObserver(([entry]) => {
      const viewport = entry.contentRect;
      if (!viewport.width || !viewport.height) return;
      paint(target, data.recipe, data.colors, {...options, viewport}).catch(() => {
        if (status?.isConnected) status.textContent = target.dataset.weaveError;
      });
    }).observe(target);
  });
})();
