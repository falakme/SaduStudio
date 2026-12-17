(() => {
  const $ = id => document.getElementById(id);
  const root = $("destination");
  if (!root) return;
  const {rules, codes} = JSON.parse($("destination-options").textContent);
  const boot = JSON.parse($("studio-data")?.textContent || "{}");
  const t = (en, ar) => document.documentElement.lang === "ar" ? ar : en;
  const labels = new Intl.DisplayNames([document.documentElement.lang], {type:"region"});
  const saved = $("address-saved"), feedback = $("address-feedback");
  const draftKey = boot.reviewKey && "sadu-address:" + boot.reviewKey + ":" + (boot.order || "new");
  const route = $("request-route"), region = $("request-region");
  const field = (key, mode=route.value) => $("address-" + mode + "-" + key);
  const country = field("country", "international");
  const panes = [...root.querySelectorAll("[data-pane]")];
  const readFields = mode => Object.fromEntries([...root.querySelectorAll('[data-pane="'+mode+'"] [data-field]')]
    .map(el => [el.dataset.field, el.value.trim()]));
  const values = () => ({route:route.value, address:readFields(route.value), shipping_region:region.value});
  const clearDraft = () => { try { if (draftKey) sessionStorage.removeItem(draftKey); } catch {} };
  let entries = [], touched = false;
  function storeDraft() {
    touched = true;
    if (!draftKey) return;
    try {
      sessionStorage.setItem(draftKey, JSON.stringify({route:route.value, uae:readFields("uae"),
        international:readFields("international"), selected:saved?.value}));
    } catch { /* Browser storage is optional. */ }
  }
  function options(list, ids, calling=false) {
    for (const id of ids.sort((a,b) => labels.of(a).localeCompare(labels.of(b)))) {
      const description = (calling ? "+" + codes[id] + " · " : "") + labels.of(id);
      $(list).append(new Option(description,id));
    }
  }
  options("calling-codes", Object.keys(codes), true);
  if (country) {
    options("country-options", Object.keys(rules));
    root.querySelector(".destination-countries").textContent =
      t("Available destinations: ","الوجهات المتاحة: ") + Object.keys(rules).map(c=>labels.of(c)).join(t(", ","، "));
  }
  function countryCode(input) {
    const ids = Object.keys(input === country ? rules : codes);
    const value = input.value.trim().toUpperCase();
    const matches = ids.filter(c => c===value || labels.of(c).toUpperCase()===value ||
      (input !== country && "+"+codes[c]===value));
    if (matches.length===1) input.value=matches[0];
    const id=input.value;
    const caption=input.closest("label").querySelector("span");
    caption.dataset.label ||= caption.textContent;
    caption.textContent=caption.dataset.label + (ids.includes(id)
      ? " · " + (input===country ? labels.of(id) : "+"+codes[id]) : "");
  }
  function refreshCountry() {
    if (!country) return;
    countryCode(country);
    const code=country.value;
    const rule=rules[code];
    region.value=code==="SA" ? "gulf" : "world";
    const state=field("state","international");
    const postal=field("postal","international");
    const previous=state.value;
    state.replaceChildren(new Option(t("Choose","اختر"),""));
    for (const [id,name] of Object.entries(rule?.states || {})) state.add(new Option(name,id));
    state.closest("label").hidden = state.options.length===1;
    state.value=previous;
    if (!state.value) state.selectedIndex=0;
    state.previousElementSibling.textContent=code==="CA" ? t("Province or territory","المقاطعة أو الإقليم") : t("State","الولاية");
    postal.previousElementSibling.textContent=(code==="US" ? t("ZIP code","الرمز البريدي") : t("Postal code","الرمز البريدي"))
      + (rule && !rule.required.includes("Z") ? t(" (optional)"," (اختياري)") : "");
    postal.placeholder=({US:"10001",CA:"K1A 0B1",GB:"SW1A 2AA",SA:"12211"})[code] || "";
    region.dispatchEvent(new Event("change"));
  }
  function localities() {
    const places = {"AE-AZ":[t("Abu Dhabi","أبوظبي"),t("Al Ain","العين"),t("Al Dhafra","الظفرة"),t("Liwa","ليوا")],
      "AE-SH":[t("Sharjah","الشارقة"),t("Khor Fakkan","خورفكان"),t("Kalba","كلباء")]};
    $("uae-localities").replaceChildren(...(places[field("emirate","uae").value]||[]).map(x=>new Option(x,x)));
  }
  function setRoute(value) {
    const radio=[...root.querySelectorAll("[name=fulfilment]")].find(r=>r.value===value);
    if (!radio) return;
    radio.checked=true;
    route.value=value;
    for (const pane of panes) pane.disabled=pane.hidden=pane.dataset.pane!==value;
    if (saved) {
      $("address-book").hidden=$("address-save").hidden=value==="pickup";
      saved.value=root.dataset[value] || "";
      controls();
    }
    feedback.textContent="";
    route.dispatchEvent(new Event("change"));
  }
  function fill(mode, data) {
    if (mode==="international" && country) {
      country.value=data.country || "";
      refreshCountry();
    }
    root.querySelectorAll('[data-pane="'+mode+'"] [data-field]').forEach(el=>{
      el.value=data[el.dataset.field] || (el.dataset.field==="phone_country" ? "AE" : "");
      mark(el,"");
    });
    if (field("phone_country",mode)) countryCode(field("phone_country",mode));
    localities();
  }
  const messages={
    required:t("Complete this field.","أكمل هذا الحقل."),
    invalid:t("Check this value.","تحقق من القيمة."),
    country:t("Select a supported destination.","اختر وجهة متاحة."),
    phone:t("Enter a valid number for the calling code or include + and the full number.","أدخل رقماً صالحاً أو الرقم الدولي كاملاً مع +."),
    postal:t("Check the postal code for this country.","تحقق من الرمز البريدي لهذا البلد."),
    limit:t("You can save up to 25 addresses.","يمكن حفظ ما يصل إلى ٢٥ عنواناً."),
    retry:t("Unable to check details. Please try again.","تعذّر التحقق من البيانات. أعد المحاولة.")
  };
  function mark(el,error) {
    $(el.id+"-error").textContent=messages[error] || "";
    el.setAttribute("aria-invalid",String(Boolean(error)));
  }
  function showErrors(errors) {
    let first;
    for (const [key,error] of Object.entries(errors)) {
      const el=field(key);
      if (el) {mark(el,error); first ||= el;}
      else feedback.textContent=messages[error] || messages.retry;
    }
    first?.focus();
  }
  async function api(path,body) {
    const result=await fetch("/api/addresses"+path,body ? {method:"POST",headers:{
      "X-CSRF-Token":root.dataset.csrf,"Content-Type":"application/json"},body:JSON.stringify(body)} : {});
    const data=await result.json();
    if (!result.ok && !data.errors) throw new Error("address");
    return data;
  }
  async function read() {
    const payload=values();
    if (payload.route==="pickup") return payload;
    try {
      const data=await api("/validate",payload);
      if (Object.keys(data.errors || {}).length) { showErrors(data.errors); return null; }
      payload.address.phone=data.phone;
      storeDraft();
      return payload;
    } catch { feedback.textContent=messages.retry; return null; }
  }
  window.SaduAddress={read,values,clearDraft};
  function controls() {
    const entry=entries.find(e=>e.id===saved.value);
    $("address-default").hidden=!entry || entry.preferred;
    $("address-delete").hidden=!entry;
    $("address-save").textContent=entry ? t("Update address","تحديث العنوان") : t("Save address","حفظ العنوان");
  }
  function list(data) {
    entries=data.entries;
    saved.replaceChildren(new Option(t("New address","عنوان جديد"),""));
    for (const e of entries) {
      if (e.route==="international" && !rules[e.address.country]) continue;
      saved.add(new Option([e.address.name,e.address.city,e.address.building||e.address.line1,
        e.preferred ? t("Default","افتراضي") : ""].filter(Boolean).join(" · "),e.id));
    }
  }
  function selectEntry() {
    const entry=entries.find(e=>e.id===saved.value);
    const mode=entry?.route || route.value;
    root.dataset[mode]=saved.value;
    setRoute(mode);
    fill(mode,entry?.address || {});
    controls();
    storeDraft();
  }
  async function manage(action) {
    if (action==="delete" && !confirm(t("Delete this saved address?","حذف العنوان المحفوظ؟"))) return;
    const id=saved.value, mode=route.value;
    const button=$(action==="delete" || action==="default" ? "address-"+action : "address-save");
    button.disabled=true;
    try {
      const data=await api("",{...values(),action,id});
      if (Object.keys(data.errors || {}).length) {showErrors(data.errors);return;}
      list(data);
      root.dataset[mode]=action==="delete" ? "" : data.selected;
      saved.value=root.dataset[mode];
      if (action==="delete") {fill(mode,{}); clearDraft();}
      else storeDraft();
      controls();
      feedback.textContent=action==="delete" ? t("Address deleted.","تم حذف العنوان.") : t("Address saved.","تم حفظ العنوان.");
    } catch { feedback.textContent=messages.retry; }
    finally {button.disabled=false;}
  }
  root.addEventListener("change",e=>{
    const el=e.target;
    if (el.name==="fulfilment") setRoute(el.value);
    if (el.dataset.field==="emirate") localities();
    if (el.dataset.field==="phone_country") countryCode(el);
    if (el===country) refreshCountry();
    storeDraft();
  });
  root.addEventListener("input",e=>{
    const el=e.target;
    if (!el.dataset.field) return;
    mark(el,"");
    if (el===country) refreshCountry();
    if (el.dataset.field==="phone_country" && el.value.length===2) countryCode(el);
    storeDraft();
  });
  root.addEventListener("focusout",async e=>{
    const el=e.target;
    if (!el.dataset.field || el.closest("fieldset").disabled) return;
    if (el.dataset.field==="postal") {
      const rule=rules[country.value];
      if (rule && (el.value || rule.required.includes("Z"))) {
        mark(el,new RegExp("^(?:"+rule.postal+")$").test(el.value.trim().toUpperCase()) ? "" : "postal");
      }
    } else if (el.dataset.field==="country" && !rules[el.value]) mark(el,"country");
    else if (el.dataset.field==="phone_country" && !codes[el.value]) mark(el,"invalid");
    else if (!el.value.trim() && !el.closest("label").querySelector("span small")) mark(el,"required");
    if (el.dataset.field!=="phone" || !el.value) return;
    const value=el.value, code=field("phone_country")?.value;
    try {
      const data=await api("/phone",{phone:value,phone_country:code});
      if (value!==el.value || code!==field("phone_country")?.value) return;
      if (data.display) el.value=data.display;
      mark(el,data.errors?.phone);
    } catch { /* Full validation still runs before submission. */ }
  });
  setRoute(boot.route || root.dataset.initial);
  if (boot.deliverySnapshot) fill(boot.route,boot.deliverySnapshot);
  refreshCountry();
  root.querySelectorAll('[data-field="phone_country"]').forEach(countryCode);
  let draft;
  try {draft=draftKey && JSON.parse(sessionStorage.getItem(draftKey));} catch {}
  if (draft) {
    fill("uae",draft.uae);
    fill("international",draft.international);
    setRoute(draft.route);
  }
  if (saved) {
    saved.addEventListener("change",selectEntry);
    $("address-default").onclick=()=>manage("default");
    $("address-delete").onclick=()=>manage("delete");
    $("address-save").onclick=()=>manage(saved.value?"update":"create");
    api("").then(data=>{
      list(data);
      if (draft?.selected) {
        saved.value=draft.selected;
        root.dataset[route.value]=saved.value;
      } else if (!touched && !draft && !boot.order && boot.reviewKey && entries[0]?.preferred) {
        saved.value=entries[0].id;
        if (saved.value) selectEntry();
      }
      controls();
    }).catch(()=>{feedback.textContent=messages.retry;});
  }
})();
