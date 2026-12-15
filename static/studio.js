(() => {
  if (!window.SaduWeave) return; // Leave the server-rendered reference and reload link available.
  const data = JSON.parse(document.getElementById("studio-data").textContent);
  const {rules, colors, motifs, products} = data;
  const $ = id => document.getElementById(id);
  const t = (en, ar) => data.locale === "ar" ? ar : en;
  const clone = value => typeof structuredClone === "function"
    ? structuredClone(value) : JSON.parse(JSON.stringify(value));
  const legacyDraftKey = () => `sadu-draft:${design || "starter"}:${data.order || ""}`;
  const databaseDrafts = data.drafts;
  const pendingDrafts = new Map();
  let draftTimer;
  let lastEditTime = 0;
  let draftWrites = Promise.resolve(true);
  let recipe = clone(data.recipe);
  let savedRecipeFingerprint = JSON.stringify(data.recipe);
  let version = data.version;
  let design = data.design;
  let selected = 0;
  let back = [];
  let forward = [];
  let detail = false;
  let modelView = true;
  const hasModel = () => ["scarf", "dress"].includes(recipe.product);
  let zoom = 1;
  let pan, lastFrame, lastFocus;
  const zoomSteps = [1, 1.5, 2, 3, 4, 6, 8, 10, 12];
  const zoomLimit = () => modelView && hasModel() ? 12 : 4;
  let busy = false;
  let fallbackSubmissionKey = null;
  let status = data.loaded ? t("Saved revision", "إصدار محفوظ") : t("Starter design", "تصميم أولي");

  function readDraft() {
    if (data.exact) return;
    const product = data.loaded || data.explicitProduct ? recipe.product : data.draftProduct || recipe.product;
    if (databaseDrafts[product]) {
      recipe = {...clone(databaseDrafts[product]), locale: data.locale};
      status = t("Draft autosaved", "حُفظت المسودة تلقائياً");
      return;
    }
    if (data.authenticated && !data.claimBrowserDrafts) return;
    try {
      const key = legacyDraftKey();
      const previous = JSON.parse(localStorage.getItem(key));
      if (previous && previous.version === (version || null)) {
        const draft = {product: "bookmark", ...previous.recipe, locale: data.locale};
        if (!data.explicitProduct || draft.product === product) {
          recipe = draft;
          storeDraft(key);
        }
      }
    } catch {
      // Some browsers disable access to drafts created before account storage.
    }
  }

  function draftPayload() {
    return {recipe: {...recipe, locale: data.locale}, design, version, order: data.order};
  }

  function draftScope(payload) {
    return payload.order || payload.design || payload.recipe.product;
  }

  function updateDraftStatus(message) {
    status = message;
    $("save-status").lastElementChild.textContent = status;
  }

  function storeDraft(legacyKey = null) {
    lastEditTime = Math.max(Date.now(), lastEditTime + 1);
    const payload = {...draftPayload(), edited_at: lastEditTime};
    const scope = draftScope(payload);
    pendingDrafts.set(scope, {payload, snapshot: recipe, legacyKey: legacyKey || pendingDrafts.get(scope)?.legacyKey});
    updateDraftStatus(t("Saving draft…", "جارٍ حفظ المسودة…"));
    clearTimeout(draftTimer);
    draftTimer = setTimeout(() => {
      if (!busy) flushDrafts();
    }, 300);
  }

  async function writeDrafts(batch) {
    const results = await Promise.all(batch.map(async ([scope, entry]) => {
      const {payload, snapshot, legacyKey} = entry;
      const current = () => snapshot === recipe && payload.design === design && payload.version === version;
      try {
        const response = await fetch(data.draftUrl, {
          method: "POST", keepalive: true, headers: {
            "Content-Type": "application/json", "X-CSRF-Token": data.csrf,
          },
          body: JSON.stringify(payload),
        });
        if (!response.ok) throw new Error(response.status);
        if (pendingDrafts.get(scope) === entry) pendingDrafts.delete(scope);
        if (current()) updateDraftStatus(t("Draft autosaved", "حُفظت المسودة تلقائياً"));
        if (legacyKey) {
          try { localStorage.removeItem(legacyKey); } catch { /* Legacy storage can be unavailable. */ }
        }
        return true;
      } catch {
        if (current()) updateDraftStatus(t("Draft could not be saved", "تعذّر حفظ المسودة"));
        return false;
      }
    }));
    return results.every(Boolean);
  }

  function flushDrafts() {
    clearTimeout(draftTimer);
    draftWrites = draftWrites.then(() => writeDrafts([...pendingDrafts]));
    return draftWrites;
  }

  async function signInForDesign(review = false) {
    storeDraft();
    if (!await flushDrafts()) {
      throw new Error(t("Could not save your draft. Try again.", "تعذّر حفظ المسودة. حاول مجدداً."));
    }
    const destination = new URL(data.studioUrl, location.origin);
    destination.searchParams.set("product", recipe.product);
    if (editorStep) destination.searchParams.set("step", editorStep);
    if (review) {
      destination.searchParams.set("review", "1");
    }
    const url = new URL(data.accountRequired, location.origin);
    url.searchParams.set("next", destination.pathname + destination.search);
    location.assign(url);
  }

  const colorways = [
    ["Liwa", "ليوا", ["madder","sand","ink","ivory"]],
    ["Indigo", "نيلي", ["indigo","ivory","ink","sand"]],
    ["Olive", "زيتوني", ["olive","sand","ink","ivory"]],
  ];
  const yarnLabels = [
    ["Base", "الأساس"], ["Accent", "لمسة لونية"], ["Ground", "الخلفية"], ["Detail", "إبراز"],
  ];
  function el(tag, props = {}, children = []) {
    const element = document.createElement(tag);
    for (const [key, value] of Object.entries(props)) {
      if (key === "class") element.className = value;
      else if (key === "text") element.textContent = value;
      else element.setAttribute(key, value);
    }
    element.append(...children);
    return element;
  }

  function button(text, handler, classes = "button outlined small", props = {}) {
    const result = el("button", {type:"button", class:classes, text, ...props});
    result.addEventListener("click", handler);
    return result;
  }

  // Ignore locale, schema metadata and property order when comparing choices.
  const bandKey = bands => JSON.stringify(bands.map(({motif, repeat, color, mirror}) => [motif, repeat, color, mirror]));
  const choices = value => JSON.stringify([value.product, value.palette, bandKey(value.bands),
    value.inscription, value.inscription_band]);

  function change(next, redraw = true) {
    if (Number.isInteger(next.inscription_band)) {
      next.inscription_band = Math.max(0, Math.min(next.inscription_band, next.bands.length - 1));
    }
    if (JSON.stringify(recipe) === JSON.stringify(next)) return;
    back.push(clone(recipe));
    if (back.length > 80) back.shift();
    forward = [];
    recipe = next;
    recipeChanged(back.at(-1));
    storeDraft();
    if (redraw) draw();
    else updatePreview();
  }

  function patch(update) {
    const next = clone(recipe);
    update(next);
    change(next);
  }

  function swapHistory(source, destination) {
    if (source.length === 0) return;
    destination.push(recipe);
    recipe = source.pop();
    recipeChanged(destination.at(-1));
    storeDraft();
    draw();
  }

  function yarnChoice(id, color, active, choose) {
    const name = t(colors[color][0], colors[color][1]);
    const control = button("", choose, "yarn-choice", {
      id, "aria-label": name, "aria-pressed": String(active), title: name,
    });
    control.append(el("span", {class: `yarn-chip yarn-${color}`, "aria-hidden": "true"}));
    return control;
  }

  let selectedYarn = 0;
  function palette() {
    selectedYarn = Math.min(selectedYarn, recipe.palette.length - 1);
    const yarn = recipe.palette[selectedYarn];
    $("palette-options").replaceChildren(...recipe.palette.map((color, index) => {
      const label = t(...yarnLabels[index]);
      const name = t(colors[color][0], colors[color][1]);
      const control = button("", () => {
        selectedYarn = index;
        palette();
        $(`edit-yarn-${index}`).focus();
      }, "yarn-role", {
        id: `edit-yarn-${index}`,
        "aria-label": `${label} · ${name}`,
        "aria-pressed": String(index === selectedYarn),
      });
      control.append(el("span", {class: `yarn-chip yarn-${color}`, "aria-hidden": "true"}),
        el("span", {text: label}));
      return control;
    }));
    $("active-yarn").replaceChildren(
      el("strong", {text: t(...yarnLabels[selectedYarn])}),
      el("span", {text: t(colors[yarn][0], colors[yarn][1])})
    );
    $("yarn-choices").replaceChildren(...Object.keys(colors).map(color =>
      yarnChoice(`yarn-choice-${color}`, color, color === yarn, () => patch(next => {
        const previous = next.palette.indexOf(color);
        if (previous !== -1) next.palette[previous] = yarn;
        next.palette[selectedYarn] = color;
      }))
    ));
    $("colorways").replaceChildren(...colorways.map(([en, ar, yarns], index) => {
      const values = yarns.slice(0, rules.max_colors);
      const option = button("", () => patch(next => {
        next.palette = values;
        next.bands.forEach(band => { band.color = Math.min(band.color, values.length - 1); });
      }), "colorway", {id: `colorway-${index}`, "aria-pressed": String(values.join() === recipe.palette.join())});
      option.append(el("span", {class: "colorway-sample", "aria-hidden": "true"},
        values.map(color => el("span", {class: `yarn-chip yarn-${color}`}))),
        el("span", {class: "colorway-name", text: t(en, ar)}));
      return option;
    }));
  }

  function patternOptions() {
    return [
      ["diamond", t("Open diamonds", "معيّنات مفتوحة"), [
        {motif:"diamond",repeat:2,color:1,mirror:false},
        {motif:"stripe",repeat:1,color:1,mirror:false},
        {motif:"diamond",repeat:2,color:1,mirror:false},
      ]],
      ["step", t("Stepped rhythm", "إيقاع متدرّج"), [
        {motif:"step",repeat:2,color:1,mirror:false},
        {motif:"diamond",repeat:1,color:1,mirror:false},
        {motif:"step",repeat:2,color:1,mirror:true},
      ]],
      ["stripe", t("Quiet stripes", "خطوط هادئة"), [
        {motif:"stripe",repeat:1,color:1,mirror:false},
        {motif:"chevron",repeat:2,color:1,mirror:false},
        {motif:"stripe",repeat:1,color:1,mirror:false},
      ]],
    ].filter(([, , bands]) => bands.length <= rules.max_bands && bands.every(band => rules.motifs.includes(band.motif)))
      .map(([key, label, bands]) => [key, label, bands.map(band => ({...band, repeat: Math.min(band.repeat, rules.max_repeat)}))]);

  }

  function bands() {
    const presets = patternOptions();
    const presetRoot = $("pattern-presets");
    const renderKey = `${recipe.product}:${recipe.palette.join(",")}`;
    presetRoot.hidden = presets.length === 0;
    if (presetRoot.dataset.renderKey !== renderKey) {
      presetRoot.replaceChildren(...presets.map(([key, label, bands]) => {
        const control = button("", () => patch(next => {
          next.bands = clone(bands);
        }), "pattern-preset", {id: `pattern-${key}`, "aria-label": label, "data-preset": key});
        const thumbnail = el("span", {class: "pattern-thumb", "aria-hidden": "true"});
        control.append(thumbnail, el("span", {class: "pattern-name", text: label}));
        thumbnail.append(window.SaduWeave.patternSwatch({...recipe, bands}, colors));
        return control;
      }));
      presetRoot.dataset.renderKey = renderKey;
    }
    const active = bandKey(recipe.bands);
    presets.forEach(([key, , bands]) => {
      $(`pattern-${key}`).setAttribute("aria-pressed", String(active === bandKey(bands)));
    });

    renderBandEditor();
  }

  const shapeLabels = {chevron: "Zigzag", step: "Steps"};
  function shapeName(key) {
    const {name, ar} = motifs[key];
    return t(shapeLabels[key] || name, ar);
  }

  function focusSelectedBand() {
    ($(`select-band-${selected}`) || $("band-add")).focus();
  }

  function insertBand(copy) {
    const index = recipe.bands.length ? selected + 1 : 0;
    const band = copy ? clone(recipe.bands[selected]) : {motif: rules.motifs[0], repeat: 1, color: 1, mirror: false};
    selected = index;
    patch(next => {
      if (next.bands.length && next.inscription_band >= index) next.inscription_band++;
      next.bands.splice(index, 0, band);
    });
    focusSelectedBand();
  }

  function renderBandEditor() {
    const count = recipe.bands.length;
    selected = Math.max(0, Math.min(selected, count - 1));
    $("band-add").disabled = count >= rules.max_bands;
    $("band-restore").hidden = count > 0 || !back.at(-1)?.bands.length;
    $("band-selectors").replaceChildren(...recipe.bands.map((band, index) => {
      const text = textOnBand(index);
      const description = text ? t("Woven text", "كتابة منسوجة") : shapeName(band.motif);
      const label = t(`Band ${index + 1}, ${description}`, `الشريط ${index + 1}، ${description}`);
      const tile = button(String(index + 1), () => {
        selected = index;
        renderBandEditor();
        focusSelectedBand();
      }, "band-tab", {
        id: `select-band-${index}`,
        "aria-label": label,
        "aria-pressed": String(index === selected),
        title: label,
      });
      tile.append(window.SaduWeave.bandSwatch(band, recipe.palette, colors, text));
      return tile;
    }));

    const band = recipe.bands[selected];
    $("band-controls").hidden = !band;
    if (!band) return;

    const lettering = Boolean(textOnBand(selected));
    $("band-shapes").hidden = lettering;
    $("edit-band-lettering").hidden = !lettering || !rules.allow_text;
    for (const tile of $("band-shapes").children) {
      const key = tile.dataset.motif;
      const current = key === band.motif;
      tile.hidden = !current && !rules.motifs.includes(key);
      tile.setAttribute("aria-pressed", String(current));
      tile.classList.toggle("mirrored", current && band.mirror);
      tile.querySelector("span").textContent = shapeName(key);
      tile.onclick = () => {
        if (!current) patch(next => { next.bands[selected] = {...band, motif: key, mirror: false}; });
      };
    }

    const currentColor = colors[recipe.palette[band.color]];
    $("band-color-name").textContent = t(currentColor[0], currentColor[1]);
    $("band-colors").replaceChildren(...recipe.palette.slice(1).map((color, index) =>
      yarnChoice(`band-color-${color}`, color, band.color === index + 1, () => patch(next => {
        next.bands[selected].color = index + 1;
      }))
    ));
    renderBandOptions(band, lettering);
  }

  function renderBandOptions(band, lettering) {
    $("band-options").hidden = lettering && recipe.product !== "dress";
    $("repeat").textContent = band.repeat;
    $("repeat-less").disabled = band.repeat <= 1;
    $("repeat-more").disabled = band.repeat >= rules.max_repeat;
    $("band-flip").hidden = lettering;
    $("mirror").disabled = !motifs[band.motif].mirror;
    $("mirror").checked = band.mirror;
    $("band-earlier").disabled = selected === 0;
    $("band-later").disabled = selected === recipe.bands.length - 1;
    $("band-copy").disabled = recipe.bands.length >= rules.max_bands;
    $("band-remove").disabled = recipe.bands.length === 1;
  }

  function adjustRepeat(offset) {
    patch(next => { next.bands[selected].repeat += offset; });
    const control = $(offset < 0 ? "repeat-less" : "repeat-more");
    if (control.disabled) $(offset < 0 ? "repeat-more" : "repeat-less").focus();
  }

  function moveBand(offset, id) {
    const from = selected;
    const previous = recipe;
    selected += offset;
    patch(next => {
      [next.bands[from], next.bands[selected]] = [next.bands[selected], next.bands[from]];
      if (next.inscription_band === from) next.inscription_band = selected;
      else if (next.inscription_band === selected) next.inscription_band = from;
    });
    // Identical neighbors still move the selection even though the design stays the same.
    if (recipe === previous) renderBandEditor();
    const target = $(id).disabled ? $(offset < 0 ? "band-later" : "band-earlier") : $(id);
    target.focus();
  }

  function textOnBand(index) {
    return index === recipe.inscription_band ? recipe.inscription.trim() : "";
  }

  function renderLettering() {
    if (!rules.allow_text) return;
    const fullBand = Number.isInteger(recipe.inscription_band);
    $("lettering-tag").setAttribute("aria-pressed", String(!fullBand));
    $("lettering-full-band").setAttribute("aria-pressed", String(fullBand));
    $("lettering-band-field").hidden = !fullBand;
    $("inscription").maxLength = fullBand ? 64 : 40;
    if (!fullBand) return;
    $("lettering-no-bands").hidden = Boolean(recipe.bands.length);
    $("lettering-bands").replaceChildren(...recipe.bands.map((band, index) => {
      const label = t(`Band ${index + 1}`, `الشريط ${index + 1}`);
      const tile = button("", () => patch(next => { next.inscription_band = index; }),
        "band-select lettering-band-choice", {
          id: `lettering-band-${index}`, "aria-pressed": String(index === recipe.inscription_band),
        });
      tile.append(window.SaduWeave.bandSwatch(band, recipe.palette, colors), el("span", {text: label}));
      return tile;
    }));
  }

  function updatePreview() {
    const product = products[recipe.product];
    const name = t(product.name,product.ar);
    const dayRange = product.days.join("–");
    const days = t(dayRange, `\u2066${dayRange}\u2069`);
    updateZoom();
    paintCurrentPreview();
    $("product-name").textContent = name;
    if ($("request-product")) $("request-product").textContent = name;
    if ($("request-design-note")) {
      const bandCount = recipe.bands.length;
      const yarnCount = recipe.palette.length;
      const personalized = Boolean(recipe.inscription);
      $("request-design-note").textContent = data.locale === "ar"
        ? `${bandCount} أشرطة · ${yarnCount} ألوان${personalized ? " · اسم مضاف" : ""}`
        : `${bandCount} bands · ${yarnCount} yarns${personalized ? " · name added" : ""}`;
    }
    $("product-size").textContent = `${product.width} × ${product.length} mm`;
    $("product-price").textContent = t(`AED ${product.item/100}`,`${product.item/100} د.إ`);
    $("launch-price").textContent = $("product-price").textContent;
    document.title = t(`Design a ${name.toLowerCase()} · Sadu Studio`, `صمّم ${name} · استوديو السدو`);
    $("product-days").textContent = `${days} ${t("days to make","يوماً للنسج")}`;
    if ($("request-size")) $("request-size").textContent = `${product.width} × ${product.length} mm`;
    if ($("request-estimate")) $("request-estimate").textContent = t(`AED ${product.item/100}`,`${product.item/100} د.إ`);
    if ($("request-window")) $("request-window").textContent = `${days} ${t("days","يوماً")}`;
    if ($("request-personalization")) {
      const text = recipe.inscription.trim();
      $("request-personalization").textContent = text || t("None", "لا يوجد");
      const placement = $("request-lettering-placement");
      placement.hidden = !text;
      placement.textContent = Number.isInteger(recipe.inscription_band)
        ? t(`Full band · Band ${recipe.inscription_band + 1}`, `شريط كامل · الشريط ${recipe.inscription_band + 1}`)
        : t("Small tag", "بطاقة صغيرة");
    }
    if ($("request-status")) {
      const saved = Boolean(version) && JSON.stringify(recipe) === savedRecipeFingerprint;
      $("request-status").textContent = saved
        ? t(`Saved revision ${version}`,`إصدار محفوظ ${version}`)
        : version ? t("Unsaved changes · will save a new revision","تعديلات غير محفوظة · سيُحفظ إصدار جديد")
          : t("New design","تصميم جديد");
    }
    $("preview-state").textContent = t(...colors[recipe.palette[0]]) + " · " +
      t(`${recipe.bands.length} bands`, `${recipe.bands.length} أشرطة`);
    document.querySelectorAll("[data-product]").forEach(button => {
      button.setAttribute("aria-pressed",String(button.dataset.product === recipe.product));
    });
    $("save-status").lastElementChild.textContent = status;
    $("undo").disabled = back.length === 0;
    $("redo").disabled = forward.length === 0;
    $("reset").disabled = choices(recipe) === choices(data.starters[recipe.product]);
    $("model-mode").hidden = !hasModel();
    const onModel = modelView && hasModel();
    $("model-mode").setAttribute("aria-pressed", String(onModel));
    $("flat-mode").setAttribute("aria-pressed", String(!detail && !onModel));
    $("mock-mode").setAttribute("aria-pressed", String(detail));

  }

  const previewTarget = $("weave");
  let previewViewport;
  let previewRender = 0;
  let lastPreviewView;
  function measurePreview() {
    const styles = getComputedStyle(previewTarget);
    const width = previewTarget.clientWidth - parseFloat(styles.paddingLeft) - parseFloat(styles.paddingRight);
    const height = previewTarget.clientHeight - parseFloat(styles.paddingTop) - parseFloat(styles.paddingBottom);
    if (width <= 0 || height <= 0) return false;
    if (previewViewport?.width === width && previewViewport.height === height) return false;
    previewViewport = {width, height};
    return true;
  }
  function paintCurrentPreview() {
    const target = previewTarget;
    const displayedRecipe = recipe;
    const product = products[recipe.product];
    const productName = t(product.name, product.ar);
    const model = modelView && hasModel();
    // Set final padding before measuring, so the first paint does not require
    // a second resize notification when the portrait is inserted.
    const wasModel = target.classList.contains("on-model");
    target.classList.toggle("on-model", model);
    if (!previewViewport || wasModel !== model) measurePreview();
    if (!previewViewport) return;
    const personalized = model && !!displayedRecipe.inscription?.trim();
    $("inspect-text").hidden = !personalized || zoom !== 1;
    const view = [displayedRecipe.product, model, detail].join("/");
    const focus = [view, personalized, displayedRecipe.inscription_band].join("/");
    if (lastFocus !== focus || zoom === 1) pan = null;
    lastFocus = focus;
    const designLabel = t(`Live ${productName.toLowerCase()} design`,`معاينة تصميم ${productName}`);
    const label = model ? designLabel + t(" on a model", " على العارضة") : designLabel;
    const ticket = ++previewRender;
    target.setAttribute("aria-busy","true");
    target.setAttribute("aria-label",label);
    target.setAttribute("role","status");
    target.classList.remove("preview-error");
    target.querySelector(".preview-message,.preview-failure")?.remove();
    if (!target.querySelector("canvas")) {
      target.append(el("span",{class:"preview-message",text:t("Loading textile preview…","جارٍ تحميل معاينة النسيج…")}));
    } else {
      target.append(el("span",{class:"preview-message preview-message-overlay",text:t("Updating textile preview…","جارٍ تحديث معاينة النسيج…")}));
    }
    const options = {detail, model, label, zoom, pan, viewport: previewViewport};
    window.SaduWeave.paint(target, displayedRecipe, colors, options).then(frame => {
      if (ticket !== previewRender) return;
      lastFrame = frame;
      if (lastPreviewView && lastPreviewView !== view && matchMedia("(prefers-reduced-motion: no-preference)").matches) {
        target.querySelector("canvas")?.animate([{opacity: .55}, {opacity: 1}], {duration: 230, easing: "ease-out"});
      }
      lastPreviewView = view;
      target.querySelector(".preview-message")?.remove();
      target.setAttribute("aria-busy","false");
      target.classList.remove("preview-error");
    }).catch(() => {
      if (ticket !== previewRender) return;
      if (model) {
        // Keep the design editable if the larger portrait cannot be loaded.
        modelView = false;
        zoom = 1;
        updatePreview();
        $("preview-state").textContent = t("Showing product view. Try On model again.", "نعرض القطعة. يمكنك تجربة العرض على العارضة مجدداً.");
        return;
      }
      target.setAttribute("aria-busy","false");
      target.setAttribute("role","group");
      target.removeAttribute("aria-label");
      target.classList.add("preview-error");
      target.querySelector("canvas")?.remove();
      target.querySelector(".preview-message")?.remove();
      const failure = el("div",{class:"preview-failure"},[
        el("p",{role:"alert",text:t("The textile preview could not load.","تعذّر تحميل معاينة النسيج.")}),
        button(t("Try preview again","أعد المحاولة"),paintCurrentPreview,"button outlined small"),
      ]);
      target.append(failure);
    });
  }

  function updateZoom() {
    zoom = Math.min(zoom, zoomLimit());
    previewTarget.classList.toggle("zoomed", zoom > 1);
    $("zoom-level").textContent = `${Math.round(zoom*100)}%`;
    $("pan-note").hidden = zoom <= 1;
    $("zoom-out").disabled = zoom <= 1;
    $("zoom-in").disabled = zoom >= zoomLimit();
  }

  function setZoom(level) {
    level = Math.max(1, Math.min(zoomLimit(), level));
    if (level === zoom) return;
    zoom = level;
    updateZoom();
    paintCurrentPreview();
  }

  // Keep the center in image coordinates when dragging a magnified preview.
  const pointers = new Map();
  let pendingFrame;
  previewTarget.onpointerdown = event => {
    if (event.target.tagName !== "CANVAS" || event.button !== 0) return;
    if (zoom === 1 && event.pointerType !== "touch") return;
    previewTarget.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, event);
  };
  previewTarget.onlostpointercapture = event => pointers.delete(event.pointerId);
  previewTarget.onpointermove = event => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    pointers.set(event.pointerId, event);
    const other = [...pointers.values()].find(point => point.pointerId !== event.pointerId);
    if (other) {
      const distance = point => Math.hypot(point.clientX-other.clientX, point.clientY-other.clientY);
      if (distance(previous) > 0) setZoom(zoom * distance(event) / distance(previous));
      return;
    }
    if (zoom === 1) return;
    const dx = event.clientX - previous.clientX, dy = event.clientY - previous.clientY;
    panBy(dx, dy);
  };
  function panBy(dx, dy) {
    const {width, height} = previewViewport;
    if (lastFrame) {
      const move = (value, delta, span) => Math.max(span/2, Math.min(1-span/2, value - delta*span));
      const start = pan || lastFrame;
      pan = {x: move(start.x, dx/width, lastFrame.width), y: move(start.y, dy/height, lastFrame.height)};
      if (!pendingFrame) pendingFrame = requestAnimationFrame(() => {
        pendingFrame = null;
        paintCurrentPreview();
      });
    }
  };

  function draw() {
    const focus = document.activeElement?.id;
    palette();
    if (editorStep === 1) bands();
    if (editorStep === 2) renderLettering();
    $("inscription").value = recipe.inscription;
    syncLettering();
    updatePreview();
    if (focus && document.activeElement === document.body) $(focus)?.focus();
    if (recipe.rules_version !== rules.version) showStale();
    else if ($("studio-alert").dataset.stale) clearAlert();
  }

  function showStale() {
    const alert = $("studio-alert");
    alert.dataset.stale = "true";
    alert.hidden = false;
    alert.replaceChildren(t("The studio rules have changed. Review your design using the current rules.",
      "تغيّرت قواعد الاستوديو. راجع التصميم وفق القواعد الحالية."),
    button(t("Apply current rules", "طبّق القواعد الحالية"), () => patch(next => {
      next.rules_version = rules.version;
      next.palette = next.palette.slice(0,rules.max_colors);
      next.bands = next.bands.slice(0,rules.max_bands).map(band => ({
        ...band,
        motif: rules.motifs.includes(band.motif) ? band.motif : rules.motifs[0],
        repeat: Math.min(band.repeat,rules.max_repeat),
        color: Math.min(band.color,next.palette.length-1),
        mirror: rules.motifs.includes(band.motif) && band.mirror,
      }));
      if (!rules.allow_text) {
        next.inscription = "";
        delete next.inscription_band;
      }
    })));
  }

  function clearAlert() {
    const alert = $("studio-alert");
    alert.hidden = true;
    delete alert.dataset.stale;
  }

  async function send(url, extra = {}, designData = draftPayload()) {
    const result = await fetch(url, {method:"POST", headers:{
      "Content-Type":"application/json","X-CSRF-Token":data.csrf,
    }, body:JSON.stringify({...designData, ...extra})});
    const payload = await result.json().catch(() => null);
    if (!result.ok || !payload) throw new Error(payload?.error || t("Unable to reach the studio. Please retry.", "تعذّر الاتصال بالاستوديو. حاول مجدداً."));
    return payload;
  }

  const submissionStorageKey = `sadu-submission:${data.reviewKey}:${data.order || "new"}`;
  function createSubmissionKey() {
    if (globalThis.crypto?.randomUUID) return crypto.randomUUID();
    const bytes = new Uint8Array(16);
    if (globalThis.crypto?.getRandomValues) crypto.getRandomValues(bytes);
    else for (let i=0;i<bytes.length;i++) bytes[i]=Math.floor(Math.random()*256);
    return Array.from(bytes, byte => byte.toString(16).padStart(2,"0")).join("");
  }
  function submissionKey() {
    try {
      let key = sessionStorage.getItem(submissionStorageKey);
      if (!key) {
        key = createSubmissionKey();
        sessionStorage.setItem(submissionStorageKey,key);
      }
      return key;
    } catch {
      return fallbackSubmissionKey ||= createSubmissionKey();
    }
  }
  function clearSubmissionKey() {
    fallbackSubmissionKey = null;
    try { sessionStorage.removeItem(submissionStorageKey); } catch { /* storage can be unavailable */ }
  }

  async function save(openLink) {
    await flushDrafts();
    const payload = draftPayload();
    const oldScope = draftScope(payload);
    const savedRecipe = recipe;
    const result = await send("/api/designs", {}, payload);
    design = result.design;
    version = result.version;
    savedRecipeFingerprint = JSON.stringify(savedRecipe);
    status = t(`Saved revision ${version}`,`تم حفظ الإصدار ${version}`);
    pendingDrafts.delete(oldScope);
    if (!payload.design) productDrafts.delete(savedRecipe.product);
    if (recipe !== savedRecipe) storeDraft();
    const url = new URL(window.location.href);
    if (!data.order) {
      url.pathname = data.studioUrl;
      url.search = new URLSearchParams({design}).toString();
      window.history.replaceState(null,"",url);
    }
    syncLocation();
    updatePreview();
    if (openLink) {
      $("resume-link").value = new URL(result.resume, window.location.origin).href;
      $("copy-link").textContent = t("Copy link","نسخ الرابط");
      $("save-dialog").showModal();
    }
  }

  function report(error, id) {
    const target = $(id);
    target.textContent = error.message || t("Try again.","حاول مرة أخرى.");
    target.hidden = false;
  }

  $("undo").onclick = () => swapHistory(back,forward);
  $("redo").onclick = () => swapHistory(forward,back);
  for (const mode of ["model","flat","mock"]) {
    $(mode+"-mode").onclick = () => {
      modelView = mode === "model";
      detail = mode === "mock";
      zoom = 1;
      updatePreview();
    };
  }
  $("zoom-in").onclick = () => setZoom(zoomSteps.find(step => step > zoom) ?? zoomLimit());
  $("zoom-out").onclick = () => setZoom(zoomSteps.findLast(step => step < zoom) ?? 1);
  previewTarget.addEventListener("keydown", event => {
    if (event.target !== previewTarget || event.ctrlKey || event.metaKey || event.altKey) return;
    const delta = {ArrowLeft:[48,0], ArrowRight:[-48,0], ArrowUp:[0,48], ArrowDown:[0,-48]};
    if (event.key === "+" || event.key === "=") $("zoom-in").click();
    else if (event.key === "-") $("zoom-out").click();
    else if (event.key === "0") setZoom(1);
    else if (zoom > 1 && delta[event.key]) panBy(...delta[event.key]);
    else return;
    event.preventDefault();
  });
  $("zoom-reset").onclick = () => setZoom(1);
  $("inspect-text").onclick = () => setZoom(recipe.product === "dress" ? 6 : 4);
  const editorTabs = [...$("editor-steps").querySelectorAll('[role="tab"]')];
  const editorPanels = editorTabs.map(tab => $(tab.getAttribute("aria-controls")));
  const nextSteps = [
    t("Continue to pattern", "تابع إلى الزخارف"),
    t("Continue to lettering", "تابع إلى الكتابة"),
    t("Review your design", "راجع تصميمك"),
  ];
  let editorStep = 0;
  let completed = 0;
  let proof = null;
  let advancing = false;
  let restoring = false;
  let restoreTicket = 0;
  const review = $("request-dialog");
  const noLettering = $("lettering-none");

  function syncLocation(push = false) {
    const url = new URL(location.href);
    // A shared revision remains immutable. Once edited, its independent draft
    // belongs to the studio, never to the incoming public URL.
    if (data.exact && JSON.stringify(recipe) !== savedRecipeFingerprint) {
      url.pathname = data.studioUrl;
      url.searchParams.delete("r");
    }
    if (url.pathname === data.studioUrl && !design && !data.order) {
      url.searchParams.set("product",recipe.product);
    } else url.searchParams.delete("product");
    if (design && !data.order && url.pathname === data.studioUrl) url.searchParams.set("design",design);
    if (editorStep) url.searchParams.set("step",editorStep);
    else url.searchParams.delete("step");
    if (review.open) url.searchParams.set("review","1");
    else url.searchParams.delete("review");
    const state = {product:recipe.product, design, step:editorStep, review:review.open};
    history[push && url.href !== location.href ? "pushState" : "replaceState"](state,"",url);
  }

  function syncSteps() {
    editorTabs.forEach((tab, index) => {
      tab.disabled = index > completed;
      tab.classList.toggle("is-complete", index < completed);
      if (index < completed) tab.setAttribute("aria-description",t("Completed","مكتمل"));
      else tab.removeAttribute("aria-description");
      tab.setAttribute("aria-selected", String(index === editorStep));
      tab.tabIndex = index === editorStep ? 0 : -1;
      editorPanels[index].hidden = index !== editorStep;
    });
    $("editor-tab-review").disabled = completed !== 3;
    $("editor-tab-review").setAttribute("aria-expanded",String(review.open));
    $("editor-next").disabled = advancing || restoring;
    $("editor-next").setAttribute("aria-busy",String(advancing));
    $("editor-back").hidden = editorStep === 0;
    $("editor-back").setAttribute("aria-label", editorStep === 2
      ? t("Back to pattern","العودة إلى الزخارف") : t("Back to materials","العودة إلى الخيوط"));
    $("editor-next").firstElementChild.textContent = advancing ? t("Checking…","جارٍ التحقق…") : nextSteps[editorStep];
    $("edit-band-lettering").disabled = completed < 2;
  }

  function openEditorStep(index, focusHeading = false, push = false) {
    if (index > completed || index < 0) return;
    const changed = index !== editorStep;
    editorStep = index;
    if (changed) {
      $("editor-error").hidden = true;
      $("editor-content").scrollTop = 0;
    }
    syncSteps();
    if (index === 1) bands();
    if (index === 2) renderLettering();
    syncLocation(push);
    if (focusHeading) editorPanels[index].querySelector("h3").focus({preventScroll:true});
  }

  function syncLettering() {
    $("inscription").disabled = !rules.allow_text || noLettering.checked;
    if (rules.allow_text) {
      $("lettering-tag").disabled = $("lettering-full-band").disabled = noLettering.checked;
    }
  }

  // Ignore stale responses if the user switches product or edits mid-request.
  async function restoreProgress(step = 0, showReview = false) {
    const ticket = ++restoreTicket;
    restoring = true;
    syncSteps();
    try {
      const progress = await send("/api/studio/progress");
      if (ticket !== restoreTicket) return;
      ({proof,completed} = progress);
      noLettering.checked = completed === 3 && !recipe.inscription.trim();
      syncLettering();
      openEditorStep(Math.min(completed,showReview ? 2 : step));
      if (showReview && completed === 3) reviewDesign(false);
    } catch (error) {
      if (ticket === restoreTicket) {
        report(error,"editor-error");
        syncLocation();
      }
    } finally {
      if (ticket === restoreTicket) {
        restoring = false;
        syncSteps();
      }
    }
  }

  function recipeChanged(previous) {
    restoreTicket++;
    restoring = false;
    $("editor-error").hidden = true;
    const switched = previous.product !== recipe.product;
    if (switched || JSON.stringify(previous.palette) !== JSON.stringify(recipe.palette) ||
        previous.rules_version !== recipe.rules_version) {
      completed = 0;
      proof = null;
    } else if (bandKey(previous.bands) !== bandKey(recipe.bands)) {
      completed = Math.min(1,completed);
    } else completed = Math.min(2,completed);
    $("product-change-note").textContent = "";
    if (switched) {
      productDrafts.set(previous.product, clone(previous));
      selected = selectedYarn = 0;
      detail = false;
      modelView = true;
      zoom = 1;
      $("product-change-note").textContent = t("Each textile keeps its own choices.", "تُحفظ اختيارات كل قطعة على حدة.");
    }
    if (switched || recipe.inscription.trim()) noLettering.checked = false;
    syncLettering();
    if (editorStep > completed) openEditorStep(completed, false, switched);
    else {
      syncSteps();
      syncLocation(switched);
    }
    if (switched) restoreProgress();
  }

  noLettering.onchange = () => {
    if (noLettering.checked) patch(next => {
      next.inscription = "";
      delete next.inscription_band;
    });
    else {
      completed = Math.min(2,completed);
      $("inscription").disabled = false;
      $("inscription").focus();
    }
    $("editor-error").hidden = true;
    syncLettering();
    syncSteps();
  };
  editorTabs.forEach((tab, index) => {
    const activate = () => {
      if (editorStep !== index) openEditorStep(index,false,true);
    };
    tab.addEventListener("focus",activate);
    tab.addEventListener("click",activate);
  });
  $("editor-back").onclick = () => openEditorStep(editorStep - 1,true);
  $("editor-tab-review").onclick = () => reviewDesign();
  $("editor-next").onclick = async () => {
    if (busy || advancing || restoring) return;
    const stage = editorStep + 1;
    if (stage === 3 && recipe.inscription.trim()) {
      // Match server normalization so the approval is still valid on refresh.
      const text = recipe.inscription.normalize("NFC").trim();
      if (text !== recipe.inscription) change({...recipe, inscription:text});
    }
    const snapshot = recipe;
    advancing = true;
    syncSteps();
    $("editor-error").hidden = true;
    try {
      if (stage === 3 && !recipe.inscription.trim() && !noLettering.checked) {
        noLettering.focus();
        throw new Error(t("Add lettering or choose to continue without it.", "أضف كتابة أو اختر المتابعة من دونها."));
      }
      if (!await flushDrafts()) throw new Error(t("Draft not saved. Retry to continue.", "تعذّر حفظ المسودة. أعد المحاولة للمتابعة."));
      if (recipe !== snapshot || editorStep + 1 !== stage) return;
      if (completed < stage) {
        const progress = await send("/api/studio/advance", {stage,proof,no_lettering:noLettering.checked});
        if (recipe !== snapshot) return;
        ({proof,completed} = progress);
      }
      if (editorStep + 1 !== stage) return;
      if (stage === 3) reviewDesign();
      else openEditorStep(stage,true,true);
    } catch (error) {
      if (recipe === snapshot) report(error,"editor-error");
    } finally {
      advancing = false;
      syncSteps();
    }
  };

  review.addEventListener("close", () => {
    syncSteps();
    syncLocation();
  });
  review.querySelectorAll("[data-edit-step]").forEach(control => {
    control.onclick = () => {
      review.close();
      if (mobileEditorLayout.matches) $("mobile-editor-open").click();
      openEditorStep(Number(control.dataset.editStep),true);
    };
  });
  window.addEventListener("popstate", ({state}) => {
    if (!state || state.design !== design || state.product !== recipe.product) {
      flushDrafts().then(() => location.reload());
      return;
    }
    if (review.open && !state.review) review.close();
    openEditorStep(Math.min(state.step,completed));
    if (state.review && !review.open) reviewDesign(false);
  });

  const mobileEditorLayout = matchMedia("(max-width: 600px)");
  const isMobileEditorOpen = () => document.body.classList.contains("mobile-editor-open");
  function sizeEditor() {
    if (!isMobileEditorOpen() || !window.visualViewport) return;
    const {height,offsetTop} = window.visualViewport;
    const style = document.body.style;
    style.setProperty("--visible-height", height+"px");
    style.setProperty("--visible-top", offsetTop+"px");
    style.setProperty("--stage-height", Math.max(0,Math.min(height*.38,height-330))+"px");
  }
  window.visualViewport?.addEventListener("resize",sizeEditor);
  window.visualViewport?.addEventListener("scroll",sizeEditor);
  function closeMobileEditor() {
    document.body.classList.remove("mobile-editor-open");
    $("mobile-editor-backdrop").hidden = true;
    $("mobile-editor-open").setAttribute("aria-expanded","false");
    $("atelier-editor").removeAttribute("aria-modal");
    $("atelier-editor").removeAttribute("role");
    const target = mobileEditorLayout.matches ? $("mobile-editor-open") : editorTabs[editorStep];
    target.focus({preventScroll: true});
  }
  $("mobile-editor-open").onclick = () => {
    document.body.classList.add("mobile-editor-open");
    sizeEditor();
    $("mobile-editor-backdrop").hidden = false;
    $("mobile-editor-open").setAttribute("aria-expanded","true");
    $("atelier-editor").setAttribute("role","dialog");
    $("atelier-editor").setAttribute("aria-modal","true");
    $("mobile-editor-close").focus({preventScroll: true});
  };
  $("mobile-editor-close").onclick = closeMobileEditor;
  $("mobile-editor-backdrop").onclick = closeMobileEditor;
  mobileEditorLayout.addEventListener("change", ({matches}) => {
    if (!matches && isMobileEditorOpen()) closeMobileEditor();
  });
  document.addEventListener("focusin", event => {
    if (isMobileEditorOpen() && !$("atelier-editor").contains(event.target)) {
      $("mobile-editor-close").focus({preventScroll: true});
    }
  });
  document.addEventListener("keydown", event => {
    if (!isMobileEditorOpen()) return;
    if (event.key === "Escape") { closeMobileEditor(); return; }
    if (event.key !== "Tab") return;
    const dialog = $("atelier-editor");
    const tabbable = [...dialog.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),summary,[tabindex]:not([tabindex="-1"])')]
      .filter(node => node.tabIndex >= 0 && node.getClientRects().length && getComputedStyle(node).visibility !== "hidden"
        && (!node.closest("details:not([open])") || node.matches("summary")));
    const first = tabbable[0];
    const last = tabbable[tabbable.length - 1];
    if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
      event.preventDefault(); last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
      event.preventDefault(); first.focus();
    }
  });
  const productDrafts = new Map(Object.entries(databaseDrafts));
  $("reset").onclick = () => {
    noLettering.checked = false;
    change({...clone(data.starters[recipe.product]), locale:data.locale});
    syncLettering();
    $("product-change-note").textContent = t("Starter design restored. Undo to return to your changes.", "استُعيد التصميم الأولي. تراجع للعودة إلى تعديلاتك.");
  };
  $("product-picker").addEventListener("click", event => {
    const button = event.target.closest("[data-product]");
    if (!button) return;
    detail = false;
    modelView = true;
    zoom = 1;
    const product = button.dataset.product;
    if (product === recipe.product) {
      updatePreview();
      return;
    }
    change({...clone(productDrafts.get(product) || data.starters[product]), locale:data.locale});
  });
  $("lettering-tag")?.addEventListener("click", () => patch(next => { delete next.inscription_band; }));
  $("lettering-full-band")?.addEventListener("click", () => {
    if (Number.isInteger(recipe.inscription_band)) return;
    patch(next => { next.inscription_band = Math.floor(next.bands.length / 2); });
  });
  $("repeat-less").onclick = () => adjustRepeat(-1);
  $("repeat-more").onclick = () => adjustRepeat(1);
  $("mirror").onchange = () => patch(next => { next.bands[selected].mirror = $("mirror").checked; });
  $("band-earlier").onclick = () => moveBand(-1, "band-earlier");
  $("band-later").onclick = () => moveBand(1, "band-later");
  $("band-add").onclick = () => insertBand(false);
  $("band-restore").onclick = () => {
    swapHistory(back, forward);
    focusSelectedBand();
  };
  $("band-copy").onclick = () => insertBand(true);
  $("band-remove").onclick = () => {
    patch(next => {
      next.bands.splice(selected, 1);
      if (next.inscription_band > selected) next.inscription_band--;
    });
    focusSelectedBand();
  };
  $("band-clear").onclick = () => {
    patch(next => { next.bands = []; });
    focusSelectedBand();
  };
  $("edit-band-lettering").onclick = () => openEditorStep(2, true);
  $("inscription").addEventListener("input",event => {
    change({...recipe,inscription:event.target.value},false);
  });

  $("save-design").onclick = async () => {
    if (busy || advancing) return;
    busy = true;
    $("save-design").disabled = true;
    try {
      if (!data.authenticated) {
        await signInForDesign();
        return;
      }
      await save(true);
      clearAlert();
    } catch (error) {
      if (recipe.rules_version !== rules.version) showStale();
      else report(error,"studio-alert");
    } finally {
      busy = false;
      $("save-design").disabled = false;
    }
  };
  $("copy-link").onclick = async () => {
    $("resume-link").select();
    try {
      await navigator.clipboard.writeText($("resume-link").value);
      $("copy-link").textContent = t("Copied","تم النسخ");
    } catch {
      $("copy-link").textContent = t("Link selected","تم تحديد الرابط");
    }
  };
  function reviewDesign(push = true) {
    if (!proof || completed !== 3 || review.open) return;
    const paletteName = colorways.find(([, , yarns]) => yarns.slice(0,rules.max_colors).join() === recipe.palette.join());
    $("request-colorway").textContent = paletteName ? t(...paletteName) : t("Custom yarns","خيوط مخصصة");
    const pattern = patternOptions().find(([, , bands]) => bandKey(bands) === bandKey(recipe.bands));
    $("request-pattern").textContent = pattern ? pattern[1] : t("Custom bands","أشرطة مخصصة");
    if (isMobileEditorOpen()) closeMobileEditor();
    updateRequestDelivery();
    $("request-error").hidden = true;
    const preview = $("review-preview");
    preview.textContent = t("Loading preview…", "جارٍ تحميل المعاينة…");
    review.showModal();
    syncLocation(push);
    syncSteps();
    $("request-dialog").scrollTop = 0;
    const label = $("request-product").textContent;
    window.SaduWeave.paint(preview, recipe, colors, {label, viewport: {
      width: preview.clientWidth, height: preview.clientHeight
    }}).catch(() => {
      preview.textContent = t("Preview unavailable. Reopen to retry.", "المعاينة غير متاحة. أعد الفتح للمحاولة مجدداً.");
    });
    const yarnName = index => t(...colors[recipe.palette[index]]);
    $("review-yarns").replaceChildren(...recipe.palette.map((color, i) => el("li", {}, [
      el("span", {class: `yarn-chip yarn-${color}`}), t(...yarnLabels[i]), " · ", yarnName(i)
    ])));
    $("review-bands").replaceChildren(...recipe.bands.map((band, i) => {
      const description = textOnBand(i) ? t("Woven text", "كتابة منسوجة")
        : shapeName(band.motif) + " × " + band.repeat + (band.mirror ? t(" · Flipped", " · معكوس") : "");
      return el("li", {}, [window.SaduWeave.bandSwatch(band, recipe.palette, colors, textOnBand(i)),
        description, " · ", yarnName(band.color)]);
    }));
  }
  const requestRoute = $("request-route"), requestAddress = $("request-address"), requestRegion = $("request-region");
  const deliveryDraftKey = `sadu-delivery:${data.reviewKey}:${data.order || "new"}`;
  if (data.deliveryAddress) requestAddress.value = data.deliveryAddress;
  if (["gulf", "world"].includes(data.shippingRegion)) {
    requestRegion.value = data.shippingRegion;
    requestRegion.dispatchEvent(new Event("change", {bubbles:true}));
  }
  try {
    const savedDelivery = JSON.parse(sessionStorage.getItem(deliveryDraftKey) || "null");
    if (savedDelivery && ["pickup", "uae", "international"].includes(savedDelivery.route)) {
      requestRoute.value = savedDelivery.route;
      requestAddress.value = savedDelivery.address || "";
      requestRegion.value = ["gulf", "world"].includes(savedDelivery.region) ? savedDelivery.region : "world";
      requestRoute.dispatchEvent(new Event("change", {bubbles:true}));
      requestRegion.dispatchEvent(new Event("change", {bubbles:true}));
    }
  } catch { /* Storage may be unavailable. */ }
  function updateRequestDelivery() {
    const international = requestRoute.value === "international";
    const delivery = requestRoute.value !== "pickup";
    document.querySelector(".request-address").hidden = !delivery;
    document.querySelector("#request-form .shipping-region").hidden = !international;
    document.querySelector("#request-form .shipping-disclosure").hidden = !international;
    requestAddress.required = delivery;
    const amount = window.shippingEstimate(requestRoute.value, requestRegion.value, data.products[recipe.product].item, $("request-shipping").dataset);
    const total = (amount + products[recipe.product].item) / 100;
    $("request-total").textContent = t(`AED ${total}`, `${total} د.إ`);
    $("request-shipping").textContent = t(`AED ${amount / 100}`, `${amount / 100} د.إ`);
    try { sessionStorage.setItem(deliveryDraftKey, JSON.stringify({route:requestRoute.value,address:requestAddress.value,region:requestRegion.value})); } catch { /* Optional draft storage. */ }
  }
  requestRoute.addEventListener("change", updateRequestDelivery);
  requestRegion.addEventListener("change", updateRequestDelivery);
  requestAddress.addEventListener("input", updateRequestDelivery);
  updateRequestDelivery();
  $("request-form").onsubmit = async event => {
    event.preventDefault();
    if (busy || completed !== 3 || !proof || !review.open) return;
    busy = true;
    const submit = event.currentTarget.querySelector('button[type="submit"]');
    submit.disabled = true;
    $("sending").hidden = false;
    $("sending").textContent = data.authenticated ? t("Sending your design…","جارٍ إرسال تصميمك…")
      : t("Saving before sign-in…","جارٍ الحفظ قبل تسجيل الدخول…");
    $("request-error").hidden = true;
    try {
      if (!data.authenticated) {
        await signInForDesign(true);
        return;
      }
      const submission_key = submissionKey();
      await save(false);
      const response = await send("/api/quote-requests", {proof,order:data.order,submission_key,route:requestRoute.value,address:requestAddress.value,shipping_region:requestRegion.value});
      clearSubmissionKey();
      try { sessionStorage.removeItem(deliveryDraftKey); } catch { /* Optional draft storage. */ }
      window.location.assign(response.url);
    } catch (error) {
      report(error,"request-error");
    } finally {
      busy = false;
      submit.disabled = false;
      $("sending").hidden = true;
    }
  };

  // Safari can restore a page with a cleared canvas but unchanged dimensions.
  function resizePreview() {
    if (measurePreview()) paintCurrentPreview();
  }
  if (window.ResizeObserver) new ResizeObserver(resizePreview).observe(previewTarget);
  else window.addEventListener("resize", resizePreview);
  window.addEventListener("pageshow", event => {
    if (event.persisted) {
      paintCurrentPreview();
      // A commission in another history entry may have consumed the proof.
      if (review.open) review.close();
      restoreProgress(editorStep);
    }
    else resizePreview();
  });
  previewTarget.addEventListener("contextrestored", paintCurrentPreview, true);

  window.addEventListener("pagehide", () => {
    clearTimeout(draftTimer);
    // Start the final requests even if an earlier autosave is waiting for its response.
    writeDrafts([...pendingDrafts]);
  });
  // Wait for server drafts before changing language. Use the current product
  // and design URL even when the session began with an exact resume link.
  const languageForm = document.querySelector("form[action='/language']");
  languageForm?.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy || advancing) return;
    busy = true;
    const destination = new URL(data.studioUrl, location.origin);
    if (data.order) destination.searchParams.set("order", data.order);
    else if (design) destination.searchParams.set("design", design);
    else destination.searchParams.set("product", recipe.product);
    destination.searchParams.set("step", editorStep);
    destination.searchParams.set("mode", detail ? "detail" : modelView ? "model" : "flat");
    destination.searchParams.set("zoom", zoom);
    destination.searchParams.set("band", selected);
    destination.searchParams.set("yarn", selectedYarn);
    if (data.exact && location.pathname.startsWith("/resume/") && JSON.stringify(recipe) === savedRecipeFingerprint) {
      destination.pathname = location.pathname;
      const revision = new URL(location.href).searchParams.get("r");
      if (revision) destination.searchParams.set("r", revision);
      destination.searchParams.delete("product");
      destination.searchParams.delete("design");
    }
    const saved = await flushDrafts();
    busy = false;
    if (saved) {
      languageForm.elements.back.value = destination.pathname + destination.search;
      languageForm.submit();
    } else {
      report(new Error(t("Save failed. Try switching language again.", "تعذّر حفظ التصميم. حاول تغيير اللغة مجدداً.")), "studio-alert");
    }
  });
  readDraft();
  const view = new URLSearchParams(location.search);
  const position = (name, count) => Math.max(0, Math.min(count - 1, Number(view.get(name)) | 0));
  selected = position("band", recipe.bands.length);
  selectedYarn = position("yarn", recipe.palette.length);
  detail = view.get("mode") === "detail";
  modelView = !detail && view.get("mode") !== "flat";
  zoom = Math.max(1, Math.min(zoomLimit(), Number(view.get("zoom")) || 1));
  draw();
  restoreProgress(position("step", editorTabs.length), view.get("review") === "1");
})();
