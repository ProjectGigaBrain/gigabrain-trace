// Roda a lista de queries contra /api/validar/documentos (fluxo de produção
// real: embed -> busca hibrida -> rerank Jina) e salva os resultados
// estruturados num JSON, pra comparar antes/depois de uma mudanca no
// pipeline de busca (ex: self-query).
//
// Uso: node scripts/run_baseline.js <arquivo_de_saida.json>

const fs = require("fs");
const path = require("path");

const QUERIES_PATH = path.join(__dirname, "baseline_queries.json");
const DEMO_URL = "http://localhost:8087/api/validar/documentos";

async function main() {
  const outPath = process.argv[2];
  if (!outPath) {
    console.error("uso: node run_baseline.js <saida.json>");
    process.exit(1);
  }

  const queries = JSON.parse(fs.readFileSync(QUERIES_PATH, "utf-8"));
  const resultados = [];

  for (const query of queries) {
    const resp = await fetch(DEMO_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
    const data = await resp.json();
    if (!Array.isArray(data)) {
      resultados.push({ query, erro: data });
      console.log(`ERRO: ${query} ->`, JSON.stringify(data));
      continue;
    }
    resultados.push({
      query,
      top: data.map((d) => ({
        score: d.score,
        documento: d.payload.chave_documento,
        secao: d.payload.titulo_secao,
        trecho: d.payload.texto.slice(0, 100).replace(/\n/g, " "),
      })),
    });
    console.log(`OK: ${query} -> ${data.length} resultados, top1=${data[0]?.payload.chave_documento}/${data[0]?.payload.titulo_secao}`);
  }

  fs.writeFileSync(outPath, JSON.stringify(resultados, null, 2));
  console.log(`\nSalvo em ${outPath}`);
}

main();
