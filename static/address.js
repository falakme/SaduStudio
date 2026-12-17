(() => {
  const $ = id => document.getElementById(id);
  const root = $("destination");
  if (!root) return;
  const {rules, codes, countries} = JSON.parse($("destination-options").textContent);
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
  const locale = document.documentElement.lang;
  const english = new Intl.DisplayNames(["en"], {type:"region"});
  const sorted = ids => [...ids].sort((a,b) => labels.of(a).localeCompare(labels.of(b),locale));
  const destinations = sorted(countries), phoneRegions = sorted(Object.keys(codes));
  // Accept national digits from an Arabic keyboard and search either local or English names.
  const fold = value => value.trim().toLowerCase().normalize("NFD")
    .replace(/\p{M}/gu,"").replace(/[٠-٩۰-۹]/g,d => String(d.charCodeAt(0) & 15));
  function resolve(input) {
    const value = fold(input.value);
    if (!value) return "";
    const ids = input === country ? destinations : phoneRegions;
    const iso = value.toUpperCase();
    if (ids.includes(iso)) return iso;
    const matches = ids.filter(id => fold(labels.of(id))===value || fold(english.of(id))===value ||
      (input!==country && String(codes[id])===value.replace(/^\+/,"")));
    return matches.length===1 ? matches[0] : "";
  }
  function countryCode(input) {
    const id=resolve(input);
    if (id) input.value=id;
    const caption=input.previousElementSibling;
    caption.dataset.label ||= caption.textContent;
    caption.textContent=caption.dataset.label + (id ? " · " +
      (input===country ? labels.of(id) : labels.of(id)+" \u2066+"+codes[id]+"\u2069") : "");
  }
  function selector(input) {
    const isPhone = input!==country;
    const list=$(input.id+"-choices");
    const choices=(isPhone ? phoneRegions : destinations).map(id=>({
      id, label: labels.of(id),
      search: fold([id, labels.of(id), english.of(id), isPhone ? "+"+codes[id] : ""].join(" "))
    }));
    let active=-1;
    function close() {
      list.hidden=true;
      input.setAttribute("aria-expanded","false");
      input.removeAttribute("aria-activedescendant");
      active=-1;
    }
    function select(id) {
      input.value=id;
      close();
      input.dispatchEvent(new Event("change",{bubbles:true}));
    }
    function open(filter) {
      active=-1;
      input.removeAttribute("aria-activedescendant");
      const q=fold(filter);
      const options=choices.filter(item => item.search.includes(q)).map(({id,label})=>{
        const row=document.createElement("span");
        row.id=list.id+"-"+id;
        row.dataset.iso=id;
        row.setAttribute("role","option");
        row.setAttribute("aria-selected",String(input.value===id));
        const suffix=document.createElement("bdi");
        suffix.dir="ltr";
        suffix.textContent=isPhone ? "+"+codes[id]+" · "+id : id;
        row.append(label,suffix);
        return row;
      });
      list.replaceChildren(...options);
      if (!options.length) {
        list.textContent=t("No matches","لا توجد نتائج");
      }
      list.hidden=false;
      list.scrollTop=0;
      input.setAttribute("aria-expanded","true");
    }
    input.addEventListener("focus",()=>{input.select(); open("");});
    input.addEventListener("click",()=>{if (list.hidden) open("");});
    input.addEventListener("input",()=>{
      open(input.value);
      if (!isPhone) refreshCountry(false);
    });
    input.addEventListener("blur",()=>{
      close();
      countryCode(input);
      if (!isPhone) refreshCountry();
      storeDraft();
    });
    list.addEventListener("mousedown",e=>e.preventDefault());
    list.addEventListener("click",e=>{
      e.preventDefault();
      const row=e.target.closest("[data-iso]");
      if (row) select(row.dataset.iso);
    });
    input.addEventListener("keydown",e=>{
      if (e.key==="Escape" && !list.hidden) {
        e.preventDefault();
        e.stopPropagation();
        close();
      }
      if (e.key==="Enter") {
        e.preventDefault();
        const id=list.children[active]?.dataset.iso || resolve(input) ||
          (list.children.length===1 && list.firstElementChild.dataset.iso);
        if (id) select(id);
      }
      if (!["ArrowDown","ArrowUp"].includes(e.key)) return;
      e.preventDefault();
      if (list.hidden) open("");
      if (!list.children.length) return;
      list.querySelector('[aria-selected=true]')?.setAttribute("aria-selected","false");
      active=Math.max(0,Math.min(list.children.length-1,active+(e.key==="ArrowDown"?1:-1)));
      const row=list.children[active];
      row.setAttribute("aria-selected","true");
      input.setAttribute("aria-activedescendant",row.id);
      row.scrollIntoView({block:"nearest"});
    });
  }
  const previousStates=new Map();
  function refreshCountry(commit=true) {
    if (!country) return;
    if (commit) countryCode(country);
    const code=resolve(country);
    const rule=rules[code];
    region.value=code==="SA" ? "gulf" : "world";
    const state=field("state","international"), postal=field("postal","international");
    if (state.dataset.country!==code) {
      if (state.dataset.country) previousStates.set(state.dataset.country,state.value);
      state.dataset.country=code;
      state.replaceChildren(new Option(t("Choose","اختر"),""));
      for (const [id,name] of Object.entries(rule?.states || {})) state.add(new Option(name,id));
      state.closest("label").hidden = state.options.length===1;
      state.value=previousStates.get(code)||"";
      mark(state,"");
      mark(postal,"");
    }
    const supported=Object.keys(rules).map(c=>labels.of(c)).join(t(", ","، "));
    const help=root.querySelector(".destination-countries");
    help.textContent=code && !rule
      ? (code==="AE" ? t("Choose UAE delivery above.","اختر التوصيل داخل الإمارات أعلاه.")
        : t("We can’t deliver to ","لا يتوفر التوصيل إلى ")+labels.of(code)+". ") : "";
    help.textContent+=" "+t("Available destinations: ","الوجهات المتاحة: ")+supported;
    help.classList.toggle("unsupported",!!code && !rule);
    mark(country,code && !rule ? "country" : "");
    state.previousElementSibling.textContent=code==="CA" ? t("Province or territory","المقاطعة أو الإقليم") : t("State","الولاية");
    field("city","international").previousElementSibling.textContent=code==="GB"
      ? t("Post town","المدينة البريدية") : t("City or locality","المدينة أو البلدة");
    postal.previousElementSibling.textContent=({US:t("ZIP code","الرمز البريدي"),GB:t("Postcode","الرمز البريدي")})[code]
      || t("Postal code","الرمز البريدي");
    postal.toggleAttribute("data-optional",!!rule && !rule.required.includes("Z"));
    if (postal.hasAttribute("data-optional")) postal.previousElementSibling.textContent+=t(" (optional)"," (اختياري)");
    postal.inputMode=["SA","US"].includes(code) ? "numeric" : "text";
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
      previousStates.clear();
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
    if (payload.route==="international" && !Object.hasOwn(rules,payload.address.country)) {
      showErrors({country:"country"});
      return null;
    }
    try {
      const data=await api("/validate",payload);
      if (Object.keys(data.errors || {}).length) { showErrors(data.errors); return null; }
      payload.address.phone=data.phone;
      storeDraft();
      return payload;
    } catch { feedback.textContent=messages.retry; return null; }
  }
  window.SaduAddress={read,values,clearDraft,supported:code=>Object.hasOwn(rules,code)};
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
    if (el.dataset.field) mark(el,"");
    if (el===country) refreshCountry();
    storeDraft();
  });
  root.addEventListener("input",e=>{
    const el=e.target;
    if (!el.dataset.field) return;
    if (el!==country) mark(el,"");
    storeDraft();
  });
  root.addEventListener("focusout",async e=>{
    const el=e.target;
    if (!el.dataset.field || el.closest("fieldset").disabled) return;
    if (el.dataset.field==="postal") {
      const rule=rules[resolve(country)];
      if (rule && (el.value || rule.required.includes("Z"))) {
        mark(el,!el.value.trim().startsWith("00000") && new RegExp("^(?:"+rule.postal+")$").test(el.value.trim().toUpperCase()) ? "" : "postal");
      }
    } else if (el.dataset.field==="country" && !Object.hasOwn(rules,el.value)) mark(el,"country");
    else if (el.dataset.field==="phone_country" && !Object.hasOwn(codes,el.value)) mark(el,"invalid");
    else if (!el.hasAttribute("data-optional") && !el.value.trim() && !el.closest("label").querySelector("span small")) mark(el,"required");
    if (el.dataset.field!=="phone" || !el.value) return;
    const value=el.value, code=field("phone_country")?.value;
    try {
      const data=await api("/phone",{phone:value,phone_country:code});
      if (value!==el.value || code!==field("phone_country")?.value) return;
      if (data.display) el.value=data.display;
      mark(el,data.errors?.phone);
    } catch { /* Full validation still runs before submission. */ }
  });
  root.querySelectorAll('[role=combobox]').forEach(selector);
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
