(() => {
  const data = JSON.parse(document.getElementById("studio-data").textContent);
  const {rules, colors, motifs, products} = data;
  const $ = id => document.getElementById(id);
  const t = (en, ar) => data.locale === "ar" ? ar : en;
  const clone = value => structuredClone(value);
  const draftKey = () => `sadu-draft:${design || "starter"}:${data.order || ""}`;
  let recipe = clone(data.recipe);
  let savedRecipeFingerprint = JSON.stringify(data.recipe);
  let version = data.version;
  let design = data.design;
  let selected = 0;
  let back = [];
  let forward = [];
  let detail = false;
  let zoom = 1;
  let compareStarter = false;
  let busy = false;
  let fallbackSubmissionKey = null;
  let status = data.loaded ? t("Saved revision", "إصدار محفوظ") : t("Starter design", "تصميم أولي");

  function readDraft() {
    try {
      if (data.loaded && !data.design || data.exact) return;
      const local = JSON.parse(localStorage.getItem(draftKey()));
      if (local && local.version === (data.version || null)) {
        recipe = {product:"bookmark", ...local.recipe};
        status = t("Draft on this device", "مسودة على هذا الجهاز");
      }
    } catch {
      // The saved server revision remains available when local storage is blocked.
    }
  }

  function storeDraft() {
    try {
      localStorage.setItem(draftKey(), JSON.stringify({recipe, version: version || null}));
      status = t("Draft on this device", "مسودة على هذا الجهاز");
    } catch {
      status = t("Unsaved changes", "تعديلات غير محفوظة");
    }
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

  function change(next, redraw = true) {
    if (JSON.stringify(recipe) === JSON.stringify(next)) return;
    compareStarter = false;
    back.push(clone(recipe));
    if (back.length > 80) back.shift();
    forward = [];
    recipe = next;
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
    compareStarter = false;
    destination.push(recipe);
    recipe = source.pop();
    storeDraft();
    draw();
  }

  function selector(id, values, value, handler) {
    const input = el("select", {id});
    for (const [val, label] of values) input.append(el("option",{value:val,text:label}));
    input.value = value;
    input.addEventListener("change", () => handler(input.value));
    return input;
  }

  function palette() {
    const options = $("palette-options");
    options.replaceChildren();
    for (const [index, yarn] of recipe.palette.entries()) {
      const [label, arabic] = yarnLabels[index];
      const control = selector(`yarn-${index}`,Object.entries(colors).map(([key, names]) =>
        [key,t(names[0], names[1])]), yarn, value => patch(next => {
        const previous = next.palette.indexOf(value);
        if (previous !== -1) next.palette[previous] = yarn;
        next.palette[index] = value;
      }));
      control.setAttribute("aria-label", t(label, arabic));
      options.append(el("label",{class:"yarn",for:control.id},[
        el("span",{class:`swatch yarn-${yarn}`,"aria-hidden":"true"}),
        el("span",{class:"yarn-name",text:t(label,arabic)}),
        control,
      ]));
    }
    $("palette-count").textContent = t(`${recipe.palette.length} yarns`,`${recipe.palette.length} ألوان`);
    $("colorways").replaceChildren(...colorways.map(([en, ar, yarns], index) => {
      const values = yarns.slice(0, rules.max_colors);
      const option = button("", () => patch(next => {
        next.palette = values;
        next.bands.forEach(band => { band.color = Math.min(band.color, values.length - 1); });
      }), "colorway", {id:`colorway-${index}`,"aria-pressed": String(values.join() === recipe.palette.join())});
      option.append(el("span",{class:"colorway-dots","aria-hidden":"true"},
        values.map(yarn => el("span",{class:`yarn-${yarn}`}))),el("span",{text:t(en,ar)}));
      return option;
    }));
  }

  function bands() {
    selected = Math.max(0, Math.min(selected, recipe.bands.length - 1));
    $("band-count").textContent = t(`${recipe.bands.length} bands`,`${recipe.bands.length} أشرطة`);
    const row = $("band-selectors");
    row.replaceChildren(...recipe.bands.map((band, index) => button(
      String(index+1), () => { selected = index; bands(); $(`select-band-${index}`).focus(); }, "band-select",
      {id:`select-band-${index}`,"aria-label":t(`Edit band ${index+1}`,`تعديل الشريط ${index+1}`),
       "aria-pressed":String(index === selected)})));
    const presetRoot = $("pattern-presets");
    if (presetRoot) {
      const presets = [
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
      ].filter(([, , bands]) => bands.length <= rules.max_bands);
      const signature = list => JSON.stringify(list.map(({motif,repeat,color,mirror}) => ({motif,repeat,color,mirror})));
      const renderKey = `${recipe.product}:${recipe.palette.join(",")}`;
      if (presetRoot.dataset.renderKey !== renderKey) {
        presetRoot.replaceChildren(...presets.map(([key, label, bands]) => {
        const available = bands.every(band => rules.motifs.includes(band.motif));
        const control = button("", () => patch(next => {
          next.bands = bands.map(band => ({...band, motif:rules.motifs.includes(band.motif) ? band.motif : rules.motifs[0]}));
        }), "pattern-preset", {"aria-label":label, "data-preset":key});
        const thumb = el("span",{class:"pattern-thumb","aria-hidden":"true"});
        control.append(thumb,el("span",{class:"pattern-name",text:label}));
        window.SaduWeave.paint(thumb,{...clone(recipe),bands,inscription:""},colors,{detail:true,label}).catch(() => {
          control.classList.add("pattern-preset-unavailable");
          thumb.replaceChildren(el("span",{class:"pattern-thumb-unavailable",text:t("Preview unavailable","المعاينة غير متاحة")}));
        });
        control.disabled = !available;
        return control;
        }));
        presetRoot.dataset.renderKey = renderKey;
      }
      presetRoot.querySelectorAll("[data-preset]").forEach(control => {
        const option = presets.find(([key]) => key === control.dataset.preset);
        control.setAttribute("aria-pressed",String(option && signature(recipe.bands) === signature(option[2])));
      });
    }
    const band = recipe.bands[selected];
    const controls = $("band-controls");
    controls.replaceChildren();
    if (!band) {
      controls.append(button(t("Add band","أضف شريطاً"), () => patch(next => {
        next.bands.push({motif:rules.motifs[0],repeat:1,color:1,mirror:false});
      })));
      return;
    }
    const motifValues = [...new Set([...rules.motifs,band.motif])];
    const motifInput = selector("motif",motifValues.map(key => [key,t(motifs[key].name,motifs[key].ar)]),
      band.motif, value => patch(next => {
        next.bands[selected] = {...band,motif:value,mirror:false};
      }));
    const repeats = Array.from({length:Math.max(rules.max_repeat,band.repeat)},(_,i) => [i+1,i+1]);
    const repeatInput = selector("repeat",repeats,band.repeat,value => patch(next => {
      next.bands[selected].repeat = Number(value);
    }));
    const colorInput = selector("band-yarn",recipe.palette.slice(1).map((key, i) =>
      [i+1,t(colors[key][0],colors[key][1])]),band.color,value => patch(next => {
        next.bands[selected].color = Number(value);
      }));
    controls.append(el("div",{class:"band-fields"},[
      el("label",{class:"field-label",for:"motif",text:t("Motif","الزخرفة")},[motifInput]),
      el("label",{class:"field-label",for:"repeat",text:t("Repeats","التكرار")},[repeatInput]),
      el("label",{class:"field-label",for:"band-yarn",text:t("Band yarn","خيط الشريط")},[colorInput]),
    ]));
    if (motifs[band.motif].mirror) {
      const flip = el("input",{type:"checkbox",id:"mirror"});
      flip.checked = band.mirror;
      flip.addEventListener("change",() => patch(next => { next.bands[selected].mirror = flip.checked; }));
      controls.append(el("label",{class:"checkbox",for:"mirror"},[flip,t("Mirror motif","اعكس الزخرفة")]));
    }
    function move(offset) {
      const from = selected;
      selected += offset;
      patch(next => {
        [next.bands[from], next.bands[selected]] = [next.bands[selected], next.bands[from]];
      });
    }
    function insert(duplicate) {
      const newBand = duplicate ? clone(band) : {motif:rules.motifs[0],repeat:1,color:1,mirror:false};
      selected++;
      patch(next => next.bands.splice(selected,0,newBand));
    }
    const controlsList = [
      ["band-earlier","←", "←", () => move(-1), selected === 0, t("Move band earlier","انقل الشريط للأمام")],
      ["band-later","→", "→", () => move(1), selected === recipe.bands.length - 1, t("Move band later","انقل الشريط للخلف")],
      ["band-add","Add","أضف",() => insert(false),recipe.bands.length >= rules.max_bands],
      ["band-copy","Duplicate","كرّر",() => insert(true),recipe.bands.length >= rules.max_bands],
      ["band-remove","Remove","احذف",() => patch(next => next.bands.splice(selected,1)),recipe.bands.length === 1],
    ];
    controls.append(el("div",{class:"band-actions"},controlsList.map(([id,en,ar,fn,disabled,label]) => {
      const control = button(t(en,ar),fn,"button outlined small",{id,"aria-label":label || t(en,ar)});
      control.disabled = disabled;
      return control;
    })));
    controls.append(button(t("Clear bands","امسح الأشرطة"),
      () => patch(next => { next.bands = []; }),"plain-btn"));
  }

  function updatePreview() {
    const product = products[recipe.product];
    const name = t(product.name,product.ar);
    const dayRange = product.days.join("–");
    const days = t(dayRange, `\u2066${dayRange}\u2069`);
    const displayedRecipe = compareStarter ? data.starters[recipe.product] : recipe;
    paintCurrentPreview(displayedRecipe, name);
    updateZoom();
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
    $("product-days").textContent = `${days} ${t("days to make","يوماً للنسج")}`;
    if ($("request-size")) $("request-size").textContent = `${product.width} × ${product.length} mm`;
    if ($("request-estimate")) $("request-estimate").textContent = t(`AED ${product.item/100}`,`${product.item/100} د.إ`);
    if ($("request-window")) $("request-window").textContent = `${days} ${t("days","يوماً")}`;
    if ($("request-personalization")) $("request-personalization").textContent = recipe.inscription || t("None","لا يوجد");
    if ($("request-status")) {
      const saved = Boolean(version) && JSON.stringify(recipe) === savedRecipeFingerprint;
      $("request-status").textContent = saved
        ? t(`Saved revision ${version}`,`إصدار محفوظ ${version}`)
        : version ? t("Unsaved changes · will save a new revision","تعديلات غير محفوظة · سيُحفظ إصدار جديد")
          : t("New design","تصميم جديد");
    }
    $("preview-state").textContent = compareStarter
      ? t("Starter design","التصميم الأولي")
      : t("Your current design","تصميمك الحالي");
    document.querySelectorAll("[data-product]").forEach(button => {
      button.setAttribute("aria-pressed",String(button.dataset.product === recipe.product));
    });
    $("save-status").lastElementChild.textContent = status;
    $("undo").disabled = back.length === 0;
    $("redo").disabled = forward.length === 0;
    $("flat-mode").setAttribute("aria-pressed", String(!detail));
    $("mock-mode").setAttribute("aria-pressed", String(detail));
    $("compare-mode").setAttribute("aria-pressed",String(compareStarter));
    $("compare-mode").textContent = compareStarter ? t("My design","تصميمي") : t("Compare","قارن");
    $("compare-mode").setAttribute("aria-label",compareStarter
      ? t("Return to your design","عد إلى تصميمك")
      : t("Compare with starter","قارن بالتصميم الأولي"));
  }

  let previewRender = 0;
  function paintCurrentPreview(displayedRecipe, productName) {
    const target = $("weave");
    const label = compareStarter
      ? t(`Starter ${productName.toLowerCase()} design`,`معاينة التصميم الأولي: ${productName}`)
      : t(`Live ${productName.toLowerCase()} design`,`معاينة تصميم ${productName}`);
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
    window.SaduWeave.paint(target, displayedRecipe, colors, {detail,label}).then(() => {
      if (ticket !== previewRender) return;
      target.setAttribute("aria-busy","false");
      target.classList.remove("preview-error");
    }).catch(() => {
      if (ticket !== previewRender) return;
      target.setAttribute("aria-busy","false");
      target.setAttribute("role","group");
      target.removeAttribute("aria-label");
      target.classList.add("preview-error");
      target.querySelector(".preview-message")?.remove();
      const failure = el("div",{class:"preview-failure"},[
        el("p",{role:"alert",text:t("The textile preview could not load.","تعذّر تحميل معاينة النسيج.")}),
        button(t("Try preview again","أعد المحاولة"),() => paintCurrentPreview(displayedRecipe,productName),"button outlined small"),
      ]);
      target.append(failure);
    });
  }

  function updateZoom() {
    $("weave").style.setProperty("--weave-zoom",zoom);
    $("zoom-level").textContent = `${Math.round(zoom*100)}%`;
    $("zoom-out").disabled = zoom <= 1;
    $("zoom-in").disabled = zoom >= 1.6;
  }

  function draw() {
    const focus = document.activeElement?.id;
    palette();
    bands();
    $("inscription").value = recipe.inscription;
    $("inscription").disabled = !rules.allow_text;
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
      if (!rules.allow_text) next.inscription = "";
    })));
  }

  function clearAlert() {
    const alert = $("studio-alert");
    alert.hidden = true;
    delete alert.dataset.stale;
  }

  async function send(url, extra = {}) {
    const result = await fetch(url, {method:"POST", headers:{
      "Content-Type":"application/json","X-CSRF-Token":data.csrf,
    }, body:JSON.stringify({recipe:{...recipe,locale:data.locale},design,version,...extra})});
    const payload = await result.json();
    if (!result.ok) throw new Error(payload.error);
    return payload;
  }

  const submissionStorageKey = `sadu-submission:${data.order || "new"}`;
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
    if (compareStarter) {
      compareStarter = false;
      updatePreview();
    }
    const key = draftKey();
    const savedRecipe = recipe;
    const result = await send("/api/designs");
    design = result.design;
    version = result.version;
    savedRecipeFingerprint = JSON.stringify(savedRecipe);
    status = t(`Saved revision ${version}`,`تم حفظ الإصدار ${version}`);
    try { localStorage.removeItem(key); } catch { /* storage can be unavailable */ }
    if (recipe !== savedRecipe) storeDraft();
    const url = new URL(window.location.href);
    if (!data.order) {
      url.pathname = data.studioUrl;
      url.search = new URLSearchParams({design}).toString();
      window.history.replaceState(null,"",url);
    }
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
  $("flat-mode").onclick = () => { detail = false; updatePreview(); };
  $("mock-mode").onclick = () => { detail = true; updatePreview(); };
  $("compare-mode").onclick = () => { compareStarter = !compareStarter; updatePreview(); };
  $("zoom-in").onclick = () => { zoom = Math.min(1.6, +(zoom + .2).toFixed(1)); updateZoom(); };
  $("zoom-out").onclick = () => { zoom = Math.max(1, +(zoom - .2).toFixed(1)); updateZoom(); };
  $("zoom-reset").onclick = () => { zoom = 1; updateZoom(); };
  function closeMobileEditor() {
    document.body.classList.remove("mobile-editor-open");
    $("mobile-editor-backdrop").hidden = true;
    $("mobile-editor-open").setAttribute("aria-expanded","false");
    $("atelier-editor").removeAttribute("aria-modal");
    $("atelier-editor").removeAttribute("role");
    $("mobile-editor-open").focus();
  }
  $("mobile-editor-open").onclick = () => {
    document.body.classList.add("mobile-editor-open");
    $("mobile-editor-backdrop").hidden = false;
    $("mobile-editor-open").setAttribute("aria-expanded","true");
    $("atelier-editor").setAttribute("role","dialog");
    $("atelier-editor").setAttribute("aria-modal","true");
    setTimeout(() => $("mobile-editor-close").focus(), 240);
  };
  $("mobile-editor-close").onclick = closeMobileEditor;
  $("mobile-editor-backdrop").onclick = closeMobileEditor;
  document.addEventListener("focusin",event => {
    if (!document.body.classList.contains("mobile-editor-open")) return;
    const dialog = $("atelier-editor");
    if (dialog.contains(event.target)) return;
    $("mobile-editor-close").focus();
  });
  document.addEventListener("keydown",event => {
    if (!document.body.classList.contains("mobile-editor-open")) return;
    if (event.key === "Escape") { closeMobileEditor(); return; }
    if (event.key !== "Tab") return;
    const dialog = $("atelier-editor");
    const tabbable = [...dialog.querySelectorAll('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])')]
      .filter(node => node.getClientRects().length && getComputedStyle(node).visibility !== "hidden"
        && (!node.closest("details:not([open])") || node.matches("summary")));
    if (!tabbable.length) { event.preventDefault(); dialog.focus(); return; }
    const first = tabbable[0], last = tabbable[tabbable.length - 1];
    if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
      event.preventDefault(); last.focus();
    } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
      event.preventDefault(); first.focus();
    }
  });
  const productDrafts = new Map();
  $("reset").onclick = () => change(clone(data.starters[recipe.product]));
  $("product-picker").addEventListener("click", event => {
    const button = event.target.closest("[data-product]");
    if (!button) return;
    detail = false;
    zoom = 1;
    const product = button.dataset.product;
    if (product === recipe.product) {
      updatePreview();
      return;
    }
    productDrafts.set(recipe.product,clone(recipe));
    change(clone(productDrafts.get(product) || data.starters[product]));
  });
  $("inscription").addEventListener("input",event => {
    change({...recipe,inscription:event.target.value},false);
  });

  $("save-design").onclick = async () => {
    if (busy) return;
    busy = true;
    $("save-design").disabled = true;
    try {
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
  $("show-request").onclick = () => {
    $("request-error").hidden = true;
    $("request-dialog").showModal();
  };
  $("request-form").onsubmit = async event => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    const submit = event.currentTarget.querySelector("button");
    submit.disabled = true;
    $("request-error").hidden = true;
    try {
      const submission_key = submissionKey();
      await save(false);
      const response = await send("/api/quote-requests", {route:$("route").value,order:data.order,submission_key});
      clearSubmissionKey();
      window.location.assign(response.url);
    } catch (error) {
      report(error,"request-error");
    } finally {
      busy = false;
      submit.disabled = false;
    }
  };

  readDraft();
  draw();
})();
