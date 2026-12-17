(() => {
  const products = {
    scarf: {photo:"scarf-sample", size:[120,397], zoom:[.35,.47,.53,.35], nameZoom:[.39,.705,.51,.16]},
    pillow: {photo:"pillow-rounded", warp:"pillow-rounded", size:[245,225], zoom:[.18,.26,.65,.49], nameZoom:[.095,.68,.81,.29]},
    bookmark: {photo:"bookmark-sample", size:[68,277], zoom:[.32,.35,.38,.27], nameZoom:[.31,.655,.40,.14]},
    dress: {photo:"hooded-dress", shopPhoto:"dress-shop", size:[10,451], zoom:[.30,0,.40,.30], nameZoom:[.415,.205,.17,.19]},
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
  const maxPreviewPixels = matchMedia("(pointer: coarse)").matches ? 1_800_000 : 4_000_000;
  const rendererURL = new URL(document.currentScript.src);
  const assetRevision = rendererURL.searchParams.get("v");
  const fringePaths = new Map();
  let weaveTile;
  const maps = new Map();
  const renders = new WeakMap();
  const zoomTextures = new WeakMap();

  function canvas(width, height) {
    const result = document.createElement("canvas");
    result.width = width;
    result.height = height;
    return result;
  }

  function loadImage(file) {
    const url = new URL(file, rendererURL);
    if (assetRevision) url.searchParams.set("v", assetRevision);
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.decoding = "async";
      const fail = () => reject(new Error("Could not load " + file));
      const timeout = setTimeout(fail, file.startsWith("thumb/") ? 4500 : 15000);
      image.onload = async () => {
        try { await image.decode(); } catch { /* Loaded images can still draw in WebKit. */ }
        clearTimeout(timeout);
        if (image.naturalWidth) resolve(image); else fail();
      };
      image.onerror = () => { clearTimeout(timeout); fail(); };
      image.src = url.href;
    });
  }

  // Release the backing store as soon as the pixels have been copied. On
  // phones a series of edits can exhaust the canvas budget before GC runs.
  function readPixels(source) {
    try {
      return source.getContext("2d").getImageData(0, 0, source.width, source.height);
    } finally {
      source.width = 0;
    }
  }

  function photoPixels(image) {
    const surface = canvas(image.naturalWidth, image.naturalHeight);
    surface.getContext("2d").drawImage(image, 0, 0);
    return readPixels(surface);
  }

  async function loadMappedPhoto(photoName, mapName) {
    // The map stores one coordinate per photo pixel. Retry a stale pair once
    // with fresh URLs before handing off to the existing preview fallback.
    for (const suffix of ["", "?reload=" + Date.now()]) {
      const [photo, warp] = await Promise.all([
        loadImage(photoName + ".webp" + suffix),
        loadImage(mapName + "-warp.png" + suffix),
      ]);
      if (photo.naturalWidth === warp.naturalWidth && photo.naturalHeight === warp.naturalHeight) {
        return [photo, readMap(warp)];
      }
    }
    throw new Error(`Mismatched preview dimensions for ${photoName} and ${mapName}-warp`);
  }

  function readMap(image) {
    const {width, height, data} = photoPixels(image);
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

  // Coordinates in the two 1122 × 1402 studio portraits. The turquoise
  // yarn isolates just the textile, including shadows and uneven selvages.
  function modelMap(photo, product) {
    const {width, height, data: image} = photoPixels(photo);
    const data = new Uint8ClampedArray(image.length);
    const surface = new Uint8Array(width * height);
    const v = new Uint16Array(width * height);
    const dress = product === "dress";
    const clamp = x => Math.max(0, Math.min(1, x));
    // The two arcs trace the visible creases of the scarf loop. Each fold
    // gets its own weave direction, distinct from the vertical ends below.
    const folds = [
      [325,340,396],[360,340,442],[388,366,465],[420,399,481],
      [465,426,495],[510,442,503],[560,454,505],[600,458,502],
      [640,451,498],[680,410,491],[710,365,483],[750,355,460],[791,360,422]
    ];
    for (let x = dress ? 318 : 283; x < (dress ? 781 : 810); x++) {
      let i = 1;
      while (i < folds.length - 1 && x > folds[i][0]) i++;
      const a = folds[i-1], b = folds[i];
      const t = clamp((x - a[0]) / (b[0] - a[0]));
      const inner = a[1] + t * (b[1] - a[1]);
      const outer = a[2] + t * (b[2] - a[2]);
      for (let y = 258; y < (dress ? 1360 : 1250); y++) {
        const pixel = y * width + x;
        const p = pixel * 4;
        const teal = Math.min(image[p+1], image[p+2]) - image[p];
        if (teal <= 6) continue;
        let across, down, section;
        if (dress) {
          if (x < 460 || x > 650) {
            // Wrap the braid horizontally around the curved cuffs.
            const wrist = x < 460 ? x - 348 : 750 - x;
            across = (y - 664 - .0019 * wrist * wrist) / 48;
            down = .12 + (wrist + 35) / 2165;
            section = 60;
          } else {
            const left = x < 555;
            const edge = left ? 513 + 5 * clamp((y-260)/420) : 564 + 2 * clamp((y-470)/480);
            across = (x - edge) / 33;
            if (left) across = 1 - across;
            down = (y-264)/1090;
            section = 100;
          }
        } else if (y <= outer) {
          const fold = y > inner;
          const depth = fold ? (y - inner) / (outer - inner) : 1 - (inner-y)/87;
          across = (fold ? .39 : .02) + depth * .42;
          down = .1 + (x-325) / 708;
          section = fold ? 60 : 80;
        } else {
          const left = x < 542;
          const drop = clamp((y-450) / (left ? 589 : 793));
          const edge = left ? 289 + 70 * (1-drop)**1.56 : 573 + 18 * (1-drop)**4;
          const end = left ? 510 + 5 * Math.sin(Math.PI*drop) : 804 - 58 * (1-drop)**2;
          across = (x - edge) / (end - edge);
          across += .014 * Math.sin(10*across + 2*drop) * Math.sin(Math.PI*across);
          down = left ? .20 + .8*drop : drop;
          section = left ? 80 : 100;
        }
        data[p] = 255 * clamp(across);
        data[p+3] = 255 * clamp((teal - 6)/23);
        surface[pixel] = section;
        v[pixel] = Math.round(2047 * clamp(down));
      }
    }
    return {width, height, data, surface, v, model:true};
  }

  const modelBackdrops = new Map();

  function modelBackdrop(product) {
    if (!modelBackdrops.has(product)) {
      const image = loadImage(product + "-model-wide.webp").catch(() => null);
      modelBackdrops.set(product, image);
    }
    return modelBackdrops.get(product);
  }

  // Keep the woven portrait in its original coordinates. Use the wider
  // photograph for the surrounding wall and blend only along the wall edges.
  function framePortrait(display, portrait, backdrop, photo, crop, viewport) {
    const {width, height} = portrait;
    const backdropScale = backdrop.naturalHeight / photo.naturalHeight;
    const backdropHeight = crop.height * backdropScale;
    const backdropWidth = Math.min(backdrop.naturalWidth, backdropHeight * viewport.width / viewport.height);
    const aspect = backdropWidth / backdropHeight;
    display.height = Math.min(height, Math.floor(Math.sqrt(maxPreviewPixels / aspect)));
    display.width = Math.round(display.height * aspect);
    const ctx = display.getContext("2d");
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(backdrop, (backdrop.naturalWidth - backdropWidth) / 2, crop.y * backdropScale,
      backdropWidth, backdropHeight, 0, 0, display.width, display.height);

    const layer = portrait.getContext("2d");
    const fade = layer.createLinearGradient(0, 0, width, 0);
    fade.addColorStop(0, "transparent");
    fade.addColorStop(.105, "black");
    fade.addColorStop(.895, "black");
    fade.addColorStop(1, "transparent");
    layer.globalCompositeOperation = "destination-in";
    layer.fillStyle = fade;
    layer.fillRect(0, 0, width, height);
    const portraitWidth = crop.width * backdropScale / backdropWidth * display.width;
    ctx.drawImage(portrait, (display.width - portraitWidth) / 2, 0, portraitWidth, display.height);
  }

  function motifPainter(ctx, yarn, scale, ground = yarn[2] || yarn[0]) {
    const [, accent, , light = accent] = yarn;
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

  function drawBandText(ctx, text, {x, y, length, depth, ink, vertical = false, leftTrim = false, aspect = 1}) {
    ctx.save();
    ctx.translate(x, y);
    if (vertical) orientVerticalText(ctx, leftTrim);
    ctx.scale(aspect, 1);
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.direction = /[؀-ۿ]/.test(text) ? "rtl" : "ltr";
    const initialSize = depth * .92;
    ctx.font = `600 ${initialSize}px sans-serif`;
    const metrics = ctx.measureText(text);
    const fit = Math.min(1, length / Math.max(1, metrics.width * aspect),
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
    // Keep the chosen ink even when the swatch needs a contrasting background.
    const ink = yarn[band.color];
    const ground = letteringGround(yarn, ink);
    ctx.fillStyle = ground;
    ctx.fillRect(0, 0, width, height);
    if (text) {
      drawBandText(ctx, text, {x: width / 2, y: height / 2, length: 82, depth: 36, ink});
    } else {
      const motif = motifPainter(ctx, yarn, scale, ground);
      const count = band.motif === "diamond" ? 3 : 1;
      const step = 78 / count;
      for (let index = 0; index < count; index++) {
        motif(band, 9 + index * step, 6, step, 40);
      }
    }
    drawWeave(ctx, 0, 0, width, height, 1);
    return sample;
  }

  function artwork(product, recipe, colors, text, scale, leftTrim = false, model = false) {
    const [width,height] = products[product].size;
    // Undo the difference between the flat artwork's aspect ratio and the
    // 33 × 1090 px trim in the portrait before projecting the letters.
    const aspect = model && product === "dress" ? (height / width) * (33 / 1090) : 1;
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
      const count=sequence.length ? Math.max(sequence.length,Math.round(height/7/sequence.length)*sequence.length) : 0;
      for(let i=0;i<count;i++) motif(sequence[i%sequence.length],width*.18,i*height/count,width*.52,height/count);
      if (bands[letteringBand]) {
        const position = dressBandPosition(bands, letteringBand);
        const start = position.start * height;
        const length = position.length * height;
        const ink = yarn[bands[letteringBand].color];
        fill(width * .115, start, width * .765, length, letteringGround(yarn, ink));
        drawBandText(ctx, text, {x: width * .50, y: start + length / 2, length: length * .94,
          depth: width * .68, ink, vertical: true, leftTrim, aspect});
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
      const size=product==="dress"?6:product==="pillow"?11:product==="bookmark"?5.6:8;
      const limit=product==="dress"?48:width*.81;
      ctx.font="600 "+size+"px sans-serif";
      const measured=ctx.measureText(text).width * aspect;
      const fit=Math.min(1,limit/measured);
      const span=Math.min(measured*fit,limit);
      // Leave a short field of the base yarn between motif picks for the lettering.
      fill(-span/2-2,-size*.62,span+4,size*1.24,base);
      ctx.fillStyle = contrastingYarn(yarn, base);
      ctx.scale(fit * aspect,fit);
      ctx.fillText(text,0,0);
      ctx.restore();
    }
    drawWeave(ctx, 0, 0, width, height, yarnPitch[product]);
    return piece;
  }

  // Show a close-up of the actual weave, independent of the product photo.
  function patternSwatch(recipe, colors) {
    const dress = recipe.product === "dress";
    const cloth = artwork(recipe.product, recipe, colors, "", dress ? 14 : 4);
    if (!dress) return cloth;
    // Lay the narrow dress trim across the tile so a full motif sequence fits.
    const swatch = canvas(cloth.width * 4, cloth.width);
    const ctx = swatch.getContext("2d");
    ctx.translate(0, swatch.height);
    ctx.rotate(-Math.PI / 2);
    ctx.drawImage(cloth, 0, 0);
    cloth.width = 0;
    return swatch;
  }

  function texture(recipe, colors, leftTrim = false) {
    const scale = recipe.product === "dress" ? 8 : 5;
    return artwork(recipe.product, recipe, colors, (recipe.inscription || "").trim(), scale, leftTrim);
  }

  function pixels(...args) {
    return readPixels(artwork(...args));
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
          // Tassels extend beyond the woven UV surface. Within their measured
          // bounds recover fine strands from contrast against the source paper.
          const thread = Math.min(1, Math.max(0, (243 - luminance[x]) / 27));
          pixels[index + 3] = Math.max(pixels[index + 3], thread * 255);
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

  function previewScale({width, height}, viewport, studio) {
    if (!viewport) return 1;
    const fit = Math.min(viewport.width / width, viewport.height / height);
    const deviceScale = window.devicePixelRatio || 1;
    // Supersample reduced studio views while avoiding a full-resolution
    // projection for every yarn edit. At zoom, render at device density.
    const floor = studio ? Math.min(1, fit * 1.75) : 1;
    return Math.min(Math.max(floor, fit * deviceScale), Math.sqrt(maxPreviewPixels / (width * height)));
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

  // The hood folds back on itself. A row-based UV map stretches motifs
  // around the turn and samples the bright lining. Measure along the braid
  // instead. Control points use pixels in the 653 × 1060 product portrait.
  function fitHood(map) {
    const scale = map.width / 653;
    const path = [[326,16,8]];
    function curve(ax, ay, bx, by, x, y, radius) {
      const [sx,sy,sr] = path.at(-1);
      for (let i=1; i<=24; i++) {
        const t=i/24, u=1-t;
        path.push([u**3*sx + 3*u*u*t*ax + 3*u*t*t*bx + t**3*x,
                   u**3*sy + 3*u*u*t*ay + 3*u*t*t*by + t**3*y,
                   sr + t*(radius-sr)]);
      }
    }
    curve(290,16,277,54,256,83,6);
    curve(239,107,229,124,252,134,5.6);
    curve(275,144,312,147,312,172,9);
    curve(312,178,312,182,312,190,9);
    const segments = [];
    let length = 0;
    for (let i=1; i<path.length; i++) {
      const [x,y,r] = path[i-1], [ex,ey,er] = path[i];
      const dx=ex-x, dy=ey-y, span=Math.hypot(dx,dy);
      segments.push({x,y,r,dx,dy,span,length,dr:er-r});
      length += span;
    }
    for (let row=0; row<190*scale; row++) {
      const py=(row+.5)/scale;
      const nearby=segments.filter(s => Math.abs(s.y-py)<16);
      for (let col=Math.floor(216*scale); col<437*scale; col++) {
        const px=326-Math.abs((col+.5)/scale-326.5);
        const i=row*map.width+col;
        map.data[4*i+3]=0;
        let best=144;
        for (const s of nearby) {
          const rx=px-s.x, ry=py-s.y;
          const t=Math.max(0,Math.min(1,(rx*s.dx+ry*s.dy)/(s.span*s.span)));
          const d2=(rx-t*s.dx)**2+(ry-t*s.dy)**2;
          if (d2>=best) continue;
          best=d2;
          const radius=s.r+t*s.dr;
          const side=(s.dx*ry-s.dy*rx)/s.span;
          map.data[4*i]=255*(.5+side/(2*radius));
          map.data[4*i+3]=255*(.5+(radius-Math.sqrt(d2))*scale);
          map.surface[i]=100;
          map.v[i]=Math.round(380*(s.length+t*s.span)/length);
        }
      }
    }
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
    // The dress already has an alpha silhouette; its map covers only trim.
    // Portrait maps describe the cloth, never the surrounding person.
    const cutout = !map.model && product !== "dress";
    const modelWhite = product === "dress" ? 141 : 129;

    for (let row = 0; row < height; row++) {
      const top = y.base[row] * map.width;
      const bottom = y.next[row] * map.width;
      const fy = y.fraction[row];
      for (let col = 0; col < width; col++) {
        // Skip portrait pixels outside the textile before interpolation.
        if (map.model && !map.surface[top + x.base[col]] && !map.surface[top + x.next[col]]
            && !map.surface[bottom + x.base[col]] && !map.surface[bottom + x.next[col]]) continue;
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
        const index = (row * width + col) * 4;
        if (cutout) output[index + 3] = coverage;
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
        const lum = output[index] * .299 + output[index + 1] * .587 + output[index + 2] * .114;
        const shade = map.model ? Math.pow(output[index + 1] / modelWhite, .88)
          : product === "dress" ? .64 + Math.min(lum, 46) / 110 : Math.pow(lum / white, 1.37);
        // Coverage is already in the alpha channel on the cutout. Mixing
        // the backdrop into these pixels a second time creates a pale rim.
        const alpha = cutout ? 1 : coverage / 255;
        for (let channel = 0; channel < 3; channel++) {
          const sample = start + channel;
          const upper = texture.data[sample] * (1 - blendX) + texture.data[sample + right] * blendX;
          const lower = texture.data[sample + below] * (1 - blendX) + texture.data[sample + below + right] * blendX;
          const yarn = upper * (1 - blendY) + lower * blendY;
          output[index + channel] = output[index + channel] * (1 - alpha) + (yarn * shade + lum * .028) * alpha;
        }
      }
    }
    if (map.original) {
      const [w,h] = map.original;
      crop = {x:0, y:0, width:w, height:h};
    }
    if (!map.model && fringeRegions[product]) sharpenFringe(output, width, height, crop, fringeRegions[product]);
    ctx.putImageData(result, 0, 0);
    if (!map.model) finishTextile(ctx, width, height, crop, product);
  }

  function detailCrop(product, recipe, focusName) {
    const config = products[product];
    if (!focusName) return config.zoom;
    const index = recipe.inscription_band;
    if (!recipe.bands[index]) return config.nameZoom;
    if (product === "pillow") {
      const center = .13 + .72 * (index + 1) / (recipe.bands.length + 1);
      return [.10, Math.max(0, Math.min(.58, center - .21)), .80, .42];
    }
    if (product === "dress") {
      const band = dressBandPosition(recipe.bands, index);
      const center = band.start + band.length / 2;
      return [.41, Math.max(0, Math.min(.76, center - .12)), .18, .24];
    }
    // Vertical bands share the 9% selvage used by artwork(). Convert their
    // midpoint to the photographed front panel using the warp coordinates.
    const offset = .82 * ((index + .5) / recipe.bands.length - .5);
    return product === "scarf"
      ? [.43 + .45 * offset, .29, .42, .31]
      : [.345 + .34 * offset, .30, .33, .29];
  }

  // Crop in source pixels, then project the pattern at screen resolution.
  // The zoomed name stays sharp even when the photo itself is magnified.
  function previewCrop(bounds, recipe, {viewport, zoom = 1, pan, model, letteringFocus}) {
    if (!viewport || zoom === 1) return bounds;
    const {width, height} = bounds;
    const fit = Math.min(viewport.width/width, viewport.height/height) * zoom;
    const w = Math.min(width, viewport.width/fit);
    const h = Math.min(height, viewport.height/fit);
    let cx = width/2, cy = height/2;
    if (model && (letteringFocus || recipe.inscription?.trim())) {
      const index = recipe.inscription_band;
      const band = recipe.bands[index];
      if (recipe.product === "dress") {
        const run = band && dressBandPosition(recipe.bands, index);
        cx = 557;
        cy = 264 + 1090 * (run ? run.start + run.length/2 : .30);
      } else {
        const u = band ? .09 + .82 * (index + .5) / recipe.bands.length : .5;
        cx = 574 + 222*u;
        cy = 450 + 793 * (band ? .5 : .935);
      }
    }
    const clamp = (value, max) => Math.max(0, Math.min(max, value));
    const x = clamp((pan?.x ?? cx/width) * width - w/2, width-w);
    const y = clamp((pan?.y ?? cy/height) * height - h/2, height-h);
    return {x: bounds.x + x, y: bounds.y + y, width:w, height:h};
  }

  // A flat view and a detail crop use exactly the same source and warp.
  // Share the promise so an explicit selection can reuse work already underway.
  function artworkFor(product, {model = false, shop = false, thumbnail = false} = {}) {
    const config = products[product];
    const shopPhoto = shop && config.shopPhoto;
    const prefix = thumbnail ? "thumb/" : "";
    const key = prefix + (model ? product + "-model" : shopPhoto || config.warp || product);
    if (!maps.has(key)) {
      const assets = model
        ? loadImage(key + ".webp").then(photo => [photo, modelMap(photo, product)])
        : loadMappedPhoto(prefix + (shopPhoto || config.photo), key).then(([photo, map]) => {
            if (product === "dress" && !shopPhoto) fitHood(map);
            // Fringe curves use full-size photograph coordinates.
            if (thumbnail && fringeRegions[product]) {
              map.original = product === "scarf" ? [450,1024] : [416,860];
            }
            return [photo, map];
          });
      maps.set(key, assets.then(([photo,map]) => ({photo,map,key})).catch(error => {
        maps.delete(key);
        throw error;
      }));
    }
    return maps.get(key);
  }

  // Decode one source at a time after first paint. A failed speculative
  // request must never mask the normal retry on a user-initiated selection.
  async function prepareStudio(first) {
    if (navigator.connection?.saveData) return;
    const order = [first, ...Object.keys(products).filter(key => key !== first)];
    for (const product of order) {
      for (const model of ["scarf","dress"].includes(product) ? [false,true] : [false]) {
        await new Promise(resolve => {
          if (window.requestIdleCallback) requestIdleCallback(resolve, {timeout: 450});
          else setTimeout(resolve, 40);
        });
        try { await artworkFor(product,{model}); } catch { /* Retry on demand. */ }
      }
    }
  }

  // Keep the chosen source for the page. All recipes for a product share
  // the same fallback; a broken compact map must not be fetched per row.
  const summaries = new Map();
  function thumbnailArtwork(product) {
    if (!summaries.has(product)) {
      const source = artworkFor(product, {thumbnail:true})
        .catch(() => artworkFor(product))
        .catch(error => {
          summaries.delete(product);
          throw error;
        });
      summaries.set(product, source);
    }
    return summaries.get(product);
  }

  // Match the same source point on the full textile and its detail crop.
  // Only the endpoints need a weave projection. The compositor moves the
  // two aligned frames together and hands off to the sharp close-up.
  const cameraFrames = new WeakMap();
  function moveCamera(target, display, before, after) {
    const dx = before.x - after.x;
    const dy = before.y - after.y;
    const ratio = after.scale / before.scale;
    const from = `translate(${-dx * before.scale}px,${-dy * before.scale}px) scale(${1/ratio})`;
    const to = `translate(${dx * after.scale}px,${dy * after.scale}px) scale(${ratio})`;
    const timing = {duration: 680, easing: "cubic-bezier(.32,0,.18,1)"};
    const old = before.snapshot;
    old.setAttribute("aria-hidden", "true");
    old.className = display.className + " camera-frame";
    target.append(old);
    const outgoing = old.animate([
      {transform:"none", opacity:1},
      {opacity:1, offset:ratio > 1 ? .65 : .1},
      {transform:to, opacity:0}
    ], timing);
    const incoming = display.animate([
      {transform:from, opacity:0},
      {opacity:0, offset:ratio > 1 ? .58 : .04},
      {opacity:1, offset:ratio > 1 ? .98 : .42},
      {transform:"none", opacity:1}
    ], timing);
    function clear() {
      old.remove();
      outgoing.cancel();
      incoming.cancel();
      before.snapshot = null;
      after.stop = null;
    }
    after.stop = clear;
    incoming.onfinish = clear;
  }

  async function paint(target, recipe, colors, options = {}) {
    const product = recipe.product || "bookmark";
    const token = {};
    renders.set(target, token);
    target.classList.add("sample-preview");
    const {photo,map,key} = options.thumbnail
      ? await thumbnailArtwork(product)
      : await artworkFor(product, options);
    if (renders.get(target) !== token) return;
    const text = (recipe.inscription || "").trim();
    const [x, y, w, h] = options.detail ? detailCrop(product, recipe, options.letteringFocus || (!options.stableDetail && text)) : [0, 0, 1, 1];
    const bounds = {x: x * photo.width, y: y * photo.height, width: w * photo.width, height: h * photo.height};
    const crop = previewCrop(bounds, recipe, options);
    const view = options.viewport;
    const backdrop = map.model && view && crop.width === photo.width &&
      view.width / view.height > crop.width / crop.height
      ? await modelBackdrop(product) : null;
    if (renders.get(target) !== token) return;
    const scale = previewScale(crop, options.viewport, target.id === "weave" || options.thumbnail);
    // Rasterize the yarn pattern densely enough to resolve edges after projection.
    const textureScale = map.model && product === "dress" ? 12 : Math.max(4, Math.min(8, Math.ceil(scale * 2)));
    // During a drag only the crop changes. Reuse the current yarn artwork
    // without retaining textures for older edits or for the small swatches.
    const signature = JSON.stringify([key, recipe, textureScale]);
    let textures = zoomTextures.get(target);
    if (textures?.signature !== signature || textures.colors !== colors) {
      const plain = pixels(product, recipe, colors, "", textureScale);
      const named = text ? pixels(product, recipe, colors, text, textureScale, false, map.model) : plain;
      const leftTrim = text && product === "dress"
        ? pixels(product, recipe, colors, text, textureScale, true, map.model)
        : null;
      textures = {signature, colors, plain, named, leftTrim};
    }
    if (options.zoom > 1 || target.id === "weave") zoomTextures.set(target, textures);
    else zoomTextures.delete(target);
    const {plain, named, leftTrim} = textures;
    const width = Math.ceil(crop.width * scale);
    const height = Math.ceil(crop.height * scale);
    const current = target.querySelector(":scope > canvas");
    const display = current || canvas(width, height);
    const before = cameraFrames.get(target);
    before?.stop?.();
    const after = target.id === "weave" && view ? {
      key, focus:options.letteringFocus, detail:options.detail,
      x:crop.x + crop.width/2, y:crop.y + crop.height/2,
      scale:Math.min(view.width/crop.width,view.height/crop.height)
    } : null;
    if (after && current && before?.key === key && before.focus !== after.focus &&
        !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      before.snapshot = canvas(current.width,current.height);
      before.snapshot.getContext("2d").drawImage(current,0,0);
    }
    const layer = backdrop ? canvas(width, height) : display;
    if (layer.width !== width) layer.width = width;
    if (layer.height !== height) layer.height = height;
    project(layer, photo, map, crop, product, plain, named, leftTrim);
    if (backdrop) {
      framePortrait(display, layer, backdrop, photo, crop, view);
      layer.width = 0;
    }
    display.classList.toggle("model-photo", !!map.model);
    display.setAttribute("role", "img");
    display.setAttribute("aria-label", options.label || "Woven " + product);
    if (!current) target.replaceChildren(display);
    if (after) {
      cameraFrames.set(target, after);
      if (before?.snapshot) moveCamera(target, display, before, after);
      else if (before && (before.key !== key || before.detail !== after.detail) &&
               !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        display.animate([{opacity:.55, transform:"scale(1.025)"}, {opacity:1, transform:"none"}],
          {duration:420, easing:"cubic-bezier(.2,.65,.25,1)"});
      }
    }
    return {
      x: (crop.x - bounds.x + crop.width/2) / bounds.width,
      y: (crop.y - bounds.y + crop.height/2) / bounds.height,
      width: crop.width / bounds.width, height: crop.height / bounds.height
    };
  }
  window.SaduWeave={paint, thumbnailArtwork, prepareStudio, bandSwatch, patternSwatch, texture, cancel: target => renders.delete(target)};

  // Only draw band samples when the sequence is expanded. Public recipes
  // are redacted on the server, before this script sees the data.
  for (const pattern of document.querySelectorAll("[data-pattern-source]")) {
    pattern.addEventListener("toggle", () => {
      if (!pattern.open) return;
      const {recipe, colors} = JSON.parse(document.getElementById(pattern.dataset.patternSource).textContent);
      for (const target of pattern.querySelectorAll("[data-band]:empty")) {
        const index = Number(target.dataset.band);
        const text = index === recipe.inscription_band ? recipe.inscription : "";
        target.append(bandSwatch(recipe.bands[index], recipe.palette, colors, text));
      }
    });
  }

  // Project the shop canvases during the still title hold. Skipping the
  // opening cancels its animations, so both outcomes must start rendering.
  const entrance = document.querySelector(".loom-place")?.getAnimations()[0];
  document.querySelectorAll("[data-weave]").forEach(target => {
    const data = JSON.parse(document.getElementById(target.dataset.weave).textContent);
    const options = {label: target.dataset.label, detail: target.hasAttribute("data-weave-detail"),
      shop: target.dataset.weave.startsWith("shop-")};
    if (!target.hasAttribute("data-weave-fit")) {
      paint(target, data.recipe, data.colors, options);
      return;
    }
    const status = target.querySelector('[role="status"]');
    const toggle = target.id && document.querySelector(`[data-detail-label][aria-controls="${target.id}"]`);
    let viewport;
    function update() {
      if (!viewport?.width || !viewport.height) return;
      const detail = toggle ? toggle.getAttribute("aria-pressed") === "true" : options.detail;
      const label = toggle && detail ? toggle.dataset.detailLabel : options.label;
      paint(target, data.recipe, data.colors, {...options, viewport, detail, label}).then(() => {
        if (toggle) toggle.hidden = false;
      }).catch(() => {
        if (status?.isConnected) status.textContent = target.dataset.weaveError;
      });
    }
    if (toggle) toggle.addEventListener("click", () => {
      toggle.setAttribute("aria-pressed", String(toggle.getAttribute("aria-pressed") !== "true"));
      update();
    });
    target.addEventListener("contextrestored", update, true);
    const observer = new ResizeObserver(([entry]) => {
      viewport = entry.contentRect;
      update();
    });
    const observe = () => observer.observe(target);
    if (entrance && options.shop) entrance.finished.then(observe, observe);
    else observe();
  });
})();
