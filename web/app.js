const $ = (id) => document.getElementById(id);
const labels = {
  number: "Document number",
  vendor: "Vendor",
  customer: "Customer",
  date: "Issue date",
  due: "Due date",
  currency: "Currency",
  subtotal: "Subtotal",
  tax: "Tax",
  total: "Total",
};
const keys = ["description", "quantity", "price", "amount"];
const docs = [];
let doc,
  page = 0,
  zoom = 1,
  tab = "fields",
  busy = false,
  ocrReady = false,
  types = ["Invoice", "Receipt", "Purchase order", "Other"];
function node(tag, text, cls) {
  const n = document.createElement(tag);
  n.textContent = text ?? "";
  if (cls) n.className = cls;
  return n;
}
function status(text, bad = false) {
  $("status").textContent = text;
  $("status").className = bad ? "error" : "";
}
async function api(url, options) {
  const res = await fetch("/api/" + url, options);
  if (!res.ok) {
    let error = await res.json().catch(() => ({}));
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : "Could not process document. Check file format or size.",
    );
  }
  return res;
}
function navigate(index) {
  if (!doc) return;
  page = index;
  const pg = doc.pages[page];
  $("scan").src = pg.preview;
  $("page").textContent = page + 1 + " / " + doc.pages.length;
  $("method").textContent = pg.method;
  $("prev").disabled = page === 0;
  $("next").disabled = page === doc.pages.length - 1;
  $("outline").hidden = true;
  $("text").textContent =
    pg.lines.map((l) => l.text).join("\n") || "No text detected on this page.";
  $("stage").scrollTop = 0;
}
function showSource(field) {
  if (field.page == null) {
    $("outline").hidden = true;
    return;
  }
  if (field.page !== page) navigate(field.page);
  const [x, y, w, h] = doc.pages[page].lines[field.line].box;
  Object.assign($("outline").style, {
    left: x * 100 + "%",
    top: y * 100 + "%",
    width: w * 100 + "%",
    height: h * 100 + "%",
  });
  $("outline").hidden = false;
  const stage = $("stage");
  stage.scrollTop = y * $("paper").offsetHeight - stage.clientHeight / 2;
  stage.scrollLeft = x * $("paper").offsetWidth - 15;
}
function magnify(z) {
  zoom = Math.max(0.5, Math.min(2.5, z));
  $("zoom").textContent = Math.round(zoom * 100) + "%";
  $("paper").style.width = zoom * 100 + "%";
}
function edited() {
  doc.reviewed = false;
  $("approve").checked = false;
  check();
}
function check() {
  const f = doc.fields;
  const warnings = [];
  const needed =
    doc.kind === "Other" ? [] : ["number", "date", "total", "currency"];
  const missing = needed.filter((k) => !f[k].value.trim());
  if (missing.length)
    warnings.push(
      "Missing " + missing.map((k) => labels[k].toLowerCase()).join(", "),
    );
  const num = (v) => (/^[-+]?\d+(\.\d+)?$/.test(v.trim()) ? Number(v) : NaN);
  const [sub, tax, total] = ["subtotal", "tax", "total"].map((k) =>
    num(f[k].value),
  );
  let checks = 0;
  for (const k of ["subtotal", "tax", "total"])
    if (f[k].value && !Number.isFinite(num(f[k].value)))
      warnings.push("Check " + k + " format");
  if ([sub, tax, total].every(Number.isFinite)) {
    checks++;
    if (Math.abs(sub + tax - total) > 0.005)
      warnings.push("Subtotal plus tax differs from total");
  }
  let sum = 0;
  doc.items.forEach((row, i) => {
    const [n, u, a] = [row.quantity, row.price, row.amount].map(num);
    sum += a;
    checks++;
    if (![n, u, a].every(Number.isFinite) || Math.abs(n * u - a) > 0.005)
      warnings.push("Check line " + (i + 1));
  });
  if (doc.items.length && Number.isFinite(sub)) {
    checks++;
    if (Math.abs(sum - sub) > 0.005)
      warnings.push("Line amounts differ from subtotal");
  }
  $("checks").textContent = warnings.length
    ? warnings.join(" · ")
    : checks
      ? "✓ " + checks + " arithmetic checks passed"
      : "No arithmetic checks available";
  $("checks").className = warnings.length || !checks ? "" : "good";
  $("state").textContent = doc.reviewed ? "Reviewed" : "Needs review";
  $("state").className = "pill" + (doc.reviewed ? " done" : "");
  doc.warnings = warnings;
}
function editor(label, value, change, source, id) {
  const wrap = node("label", label, "field"),
    input = node("input");
  if (id) input.id = id;
  if (source?.page != null) {
    const line = doc.pages[source.page].lines[source.line];
    const ref = node(
      "span",
      line.confidence == null
        ? "p. " + (source.page + 1)
        : Math.round(line.confidence) + "% OCR",
    );
    ref.title = "Source line · " + line.text;
    wrap.append(ref);
  }
  input.value = value;
  input.placeholder = "Add value";
  input.onfocus = () => showSource(source || {});
  input.oninput = () => {
    change(input.value);
    edited();
  };
  wrap.append(input);
  return wrap;
}
function renderItems() {
  $("rows").replaceChildren();
  doc.items.forEach((item, i) => {
    const div = node("div", "", "item"),
      bar = node("div", "", "bar"),
      remove = node("button", "Delete row");
    remove.onclick = () => {
      doc.items.splice(i, 1);
      renderItems();
      edited();
    };
    bar.append(node("b", "Line " + (i + 1)), remove);
    div.append(bar);
    keys.forEach((key, j) =>
      div.append(
        editor(
          ["Description", "Quantity", "Unit price", "Amount"][j],
          item[key],
          (v) => (item[key] = v),
          item,
        ),
      ),
    );
    $("rows").append(div);
  });
  $("itemsTab").textContent = "Line items (" + doc.items.length + ")";
}
function chooseTab(t) {
  tab = t;
  for (const k of ["fields", "items", "text"]) {
    $(k).hidden = k !== t;
    $(k + "Tab").classList.toggle("active", k === t);
  }
  document.querySelector(".content").scrollTop = 0;
  $("outline").hidden = true;
}
function select(index) {
  doc = docs[index];
  $("queue").replaceChildren(...docs.map((d, i) => new Option(d.filename, i)));
  $("queue").value = index;
  $("review").hidden = $("viewer").hidden = !doc;
  $("remove").disabled = $("queue").disabled = !doc;
  if (!doc) {
    status("Add a PDF or an image to begin.");
    return;
  }
  magnify(1);
  navigate(0);
  chooseTab("fields");
  const wrap = node("label", "Document type", "field"),
    kind = node("select");
  kind.id = "kind";
  types.forEach((t) => kind.add(new Option(t, t)));
  kind.value = doc.kind;
  kind.onchange = () => {
    doc.kind = kind.value;
    edited();
  };
  wrap.append(kind);
  $("fields").replaceChildren(wrap);
  for (const [k, l] of Object.entries(labels)) {
    const f = doc.fields[k];
    $("fields").append(editor(l, f.value, (v) => (f.value = v), f, k));
  }
  $("approve").checked = doc.reviewed;
  renderItems();
  check();
  status("Select a field to locate its source line. Changes stay in this tab.");
}
async function load(files) {
  if (busy) return;
  if (files && files.length + docs.filter((d) => !d.demo).length > 8)
    return status(
      "Keep up to eight files in this session. Remove one first.",
      true,
    );
  busy = true;
  for (const id of ["sample", "upload", "remove", "queue", "force"])
    $(id).disabled = true;
  let errors = [],
    first;
  try {
    for (const file of files || [null]) {
      try {
        let res;
        if (file) {
          if (file.size > 16777216) throw Error("The file exceeds 16 MB.");
          status("Reading " + file.name + "…");
          const form = new FormData();
          form.append("file", file);
          res = await api("extract?force_ocr=" + $("force").checked, {
            method: "POST",
            body: form,
          });
        } else {
          const existing = docs.findIndex((d) => d.demo);
          if (existing >= 0) {
            first = existing;
            break;
          }
          res = await api("sample");
        }
        const data = await res.json();
        data.demo = !file;
        data.reviewed = false;
        data.original = structuredClone({
          fields: data.fields,
          kind: data.kind,
          items: data.items,
        });
        docs.push(data);
        first ??= docs.length - 1;
      } catch (e) {
        errors.push((file?.name || "Sample") + " — " + e.message);
      }
    }
  } finally {
    busy = false;
    for (const id of ["sample", "upload", "remove", "queue", "force"])
      $(id).disabled = false;
    $("force").disabled = !ocrReady;
    select(first ?? Math.max(0, docs.indexOf(doc)));
    if (errors.length) status(errors.join(" · "), true);
  }
}
async function save() {
  const fields = Object.fromEntries(
    Object.entries(doc.fields).map(([k, f]) => [k, f.value]),
  );
  const out = {
    filename: doc.filename,
    kind: doc.kind,
    fields,
    items: doc.items,
    reviewed: doc.reviewed,
    warnings: doc.warnings,
  };
  const format = $("format").value;
  let blob;
  try {
    if (format === "xlsx")
      blob = await (
        await api("workbook", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(out),
        })
      ).blob();
    if (format === "json") {
      out.original = doc.original;
      out.model_score = doc.model_score;
      out.pages = doc.pages.map(({ method, lines }) => ({ method, lines }));
      blob = new Blob([JSON.stringify(out, null, 2)], {
        type: "application/json",
      });
    }
    if (format === "csv") {
      const cell = (t) =>
        '"' +
        String(t)
          .replace(/^[\s]*[=+@-]/, (v) => "'" + v)
          .replaceAll('"', '""') +
        '"';
      const rows = [
        ["filename", "kind", "reviewed", ...Object.keys(fields), ...keys],
      ];
      for (const row of doc.items.length ? doc.items : [{}])
        rows.push([
          doc.filename,
          doc.kind,
          doc.reviewed,
          ...Object.values(fields),
          ...keys.map((k) => row[k] ?? ""),
        ]);
      blob = new Blob(
        ["\uFEFF" + rows.map((r) => r.map(cell).join(",")).join("\r\n")],
        { type: "text/csv" },
      );
    }
    const a = node("a");
    a.href = URL.createObjectURL(blob);
    a.download = out.filename.replace(/\.[^.]+$/, "") + "-review." + format;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2500);
  } catch (e) {
    status(e.message, true);
  }
}
$("sample").onclick = () => load();
$("upload").onclick = () => $("files").click();
$("files").onchange = (e) => {
  const files = Array.from(e.target.files);
  e.target.value = "";
  if (files.length) load(files);
};
$("queue").onchange = (e) => select(+e.target.value);
$("remove").onclick = () => {
  if (doc && confirm("Remove this document and its edits from this tab?")) {
    docs.splice(docs.indexOf(doc), 1);
    select(0);
  }
};
$("approve").onchange = (e) => {
  doc.reviewed = e.target.checked;
  check();
};
$("save").onclick = save;
$("add").onclick = () => {
  doc.items.push({ description: "", quantity: "1", price: "", amount: "" });
  renderItems();
  edited();
  $("rows").lastChild.querySelector("input").focus();
};
for (const t of ["fields", "items", "text"])
  $(t + "Tab").onclick = () => chooseTab(t);
$("prev").onclick = () => navigate(page - 1);
$("next").onclick = () => navigate(page + 1);
$("plus").onclick = () => magnify(zoom + 0.25);
$("minus").onclick = () => magnify(zoom - 0.25);
$("zoom").onclick = () => magnify(1);
window.ondragover = (e) => {
  e.preventDefault();
  document.body.classList.add("drag");
};
window.ondragleave = () => document.body.classList.remove("drag");
window.ondrop = (e) => {
  e.preventDefault();
  document.body.classList.remove("drag");
  if (e.dataTransfer.files.length) load([...e.dataTransfer.files]);
};
async function init() {
  select(0);
  try {
    const s = await (await api("status")).json();
    ocrReady = s.ocr;
    types = s.types;
    $("health").textContent = s.ocr
      ? "●  Local OCR ready"
      : "PDF text only · Install Tesseract";
    $("force").disabled = !s.ocr;
    await load();
    if (!s.ocr) $("force").disabled = true;
  } catch (e) {
    status(e.message, true);
  }
}
init();
