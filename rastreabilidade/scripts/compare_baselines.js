const antes = require("./baseline_antes.json");
const depois = require("./baseline_depois.json");

for (let i = 0; i < antes.length; i++) {
  const a = antes[i];
  const d = depois[i];
  const top1Antes = a.top[0] ? `${a.top[0].documento}/${a.top[0].secao}` : "(nenhum)";
  const top1Depois = d.top[0] ? `${d.top[0].documento}/${d.top[0].secao}` : "(nenhum)";
  const mudouTop1 = top1Antes !== top1Depois;
  const mudouQtd = a.top.length !== d.top.length;
  const docsAntes = new Set(a.top.map((t) => t.documento));
  const docsDepois = new Set(d.top.map((t) => t.documento));

  console.log(`\n=== Q${i + 1}: "${a.query}" ===`);
  console.log(`  qtd resultados: ${a.top.length} -> ${d.top.length}${mudouQtd ? " <<<" : ""}`);
  console.log(`  top1 antes:  ${top1Antes} (score ${a.top[0]?.score.toFixed(3)})`);
  console.log(`  top1 depois: ${top1Depois} (score ${d.top[0]?.score.toFixed(3)})${mudouTop1 ? " <<< MUDOU" : ""}`);
  console.log(`  documentos antes:  ${[...docsAntes].join(", ")}`);
  console.log(`  documentos depois: ${[...docsDepois].join(", ")}`);
}
