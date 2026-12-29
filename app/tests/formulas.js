// Run by test_formulas.py: the page's own rich() on every question of the banks. A reaction or a point inside an Arabic
// sentence must be one piece read from the left; prints what is not.
const fs = require("fs"), path = require("path"), app = path.join(__dirname, "..");
const s = fs.readFileSync(path.join(app, "static", "app.js"), "utf8");
const rich = new Function("esc", s.slice(s.indexOf("const lang ="), s.indexOf("// how a question is drawn")) + ";return rich")(x => x.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"));
const show = t => rich(t).replace(/<sup>.*?<\/sup>/g, "").replace(/<bdi dir="ltr">/g, "⟦").replace(/<\/bdi>/g, "⟧");
const bad = [], want = {
  "التفاعل N₂ + 3H₂ → 2NH₃ هو": "التفاعل ⟦N₂ + 3H₂ → 2NH₃⟧ هو", "النقطة A(3, 5) تقع": "النقطة ⟦A(3, 5)⟧ تقع", "المتجه ⟨5، 3⟩ هو": "المتجه ⟦⟨5، 3⟩⟧ هو",
  "نهاية lim x→∞ (8x² + x)/(4x³) تساوي": "نهاية ⟦lim x→∞ (8x² + x)/(4x³)⟧ تساوي", "المصفوفة |2 −3; 0 1| هي": "المصفوفة ⟦|2 −3; 0 1|⟧ هي", "من 10–30 سنة": "من 10–30 سنة", "5(2م + 2) = 10 + 2م": "5(2م + 2) = 10 + 2م", "إذا كانت س³ = 343": "إذا كانت س³ = 343", "العنصر و₈Y → ₉X هو": "العنصر و⟦₈Y → ₉X⟧ هو",
  "ما شحنة أيون الأمونيوم NH₄⁺؟": "ما شحنة أيون الأمونيوم ⟦NH₄⁺⟧؟",
  "احسب 1¼ من العدد": "احسب ⟦1¼⟧ من العدد",
  "إذا كانت س⁻³ + 5 = 6": "إذا كانت س⟦⁻³⟧ + 5 = 6",
  "القيمة الثانية: ١٠⁻⁶": "القيمة الثانية: ١٠⟦⁻⁶⟧",
  "عند درجة 50°C تمامًا": "عند درجة ⟦50°C⟧ تمامًا",
  "إذا كان 2س + 6 = 12، أوجد س": "إذا كان 2س + 6 = 12، أوجد س",
  "القيمة 10 × 10 × س = 5": "القيمة 10 × 10 × س = 5",
  "س × −3 = 6": "س × ⟦−3⟧ = 6",
  "س = 12 − 5": "س = ⟦12 − 5⟧",
  "8(2√3 + ط)": "8(⟦2√3⟧ + ط)",
  "س²/س³ + سⁿ⁻¹/سⁿ": "س²/س³ + سⁿ⟦⁻¹⟧/سⁿ"};
for (const [t, w] of Object.entries(want)) if (show(t) !== w) bad.push(t + " -> " + show(t));
for (const track of ["qudurat", "tahsili"]) for (const q of JSON.parse(fs.readFileSync(path.join(app, "bank", track + ".json"), "utf8")).questions) for (const t of [q.text, ...q.options]) {
  if (!/[\u0600-\u06ff]/.test(t)) continue;
  if (/[A-Za-z0-9₀-₉⁺⁻)⟧]\s*[→⇌]\s*[A-Za-z0-9⟦]|∠\s*[A-Z\d]|[(⟨]\s*[-−]?\d+\s*[,،]\s*[-−]?\d+\s*[)⟩]/.test(show(t).replace(/⟦.*?⟧/g, "⟦⟧"))) bad.push(q.id + " " + show(t).slice(0, 120));
}
console.log(bad.join("\n"));
process.exit(bad.length ? 1 : 0);
