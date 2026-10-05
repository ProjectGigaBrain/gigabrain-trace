"""Painel de leitura só-pra-demo: mostra execucoes/passos_execucao/uso_tokens
direto do Postgres do container, atualizando sozinho a cada poucos segundos.
Não faz parte da plataforma — é só um visualizador pra apresentação, embutido
via iframe em docs/apresentacao.html. Roda no host, chama `docker exec psql`
(sem precisar de driver de banco instalado). Nenhuma credencial fica aqui:
lê o que já está no container via docker exec, nunca guarda senha.
"""

import json
import subprocess
import http.server
import socketserver

PGCONTAINER = "quarta-postgres-1"
PGUSER = "agentes"
PGDB = "agentes_db"
PORT = 8090

QUERIES = {
    "execucoes": """
        SELECT COALESCE(json_agg(t), '[]') FROM (
          SELECT id, status, entrada->>'mensagem' AS pergunta,
                 saida->>'texto' AS resposta, iniciado_em
          FROM execucoes ORDER BY iniciado_em DESC LIMIT 5
        ) t;
    """,
    "passos_execucao": """
        SELECT COALESCE(json_agg(t), '[]') FROM (
          SELECT id, execucao_id, tipo, status, iniciado_em
          FROM passos_execucao ORDER BY iniciado_em DESC LIMIT 8
        ) t;
    """,
    "uso_tokens": """
        SELECT COALESCE(json_agg(t), '[]') FROM (
          SELECT passo_execucao_id, tipo_token, quantidade
          FROM uso_tokens ORDER BY passo_execucao_id DESC LIMIT 8
        ) t;
    """,
}


def run_query(sql: str):
    out = subprocess.run(
        ["docker", "exec", PGCONTAINER, "psql", "-U", PGUSER, "-d", PGDB, "-t", "-A", "-c", sql],
        capture_output=True, text=True, timeout=10,
    )
    texto = out.stdout.strip()
    return json.loads(texto) if texto else []


HTML = """<!doctype html><html><head><meta charset="utf-8">
<style>
  * { box-sizing: border-box; }
  body { background:#0F1420; color:#DCE6F7; font-family:'JetBrains Mono', monospace; margin:0; padding:20px 24px; }
  h2 { color:#6E93F0; font-size:16px; margin:20px 0 6px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  td, th { padding:5px 8px; border-bottom:1px solid #2B3A5C; text-align:left; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:220px; }
  th { color:#8A94AC; font-weight:600; }
  #status { color:#4A5568; font-size:11px; float:right; }
</style></head><body>
<span id="status">atualizando a cada 3s…</span>
<div id="app">carregando…</div>
<script>
function esc(s){ return (s===null||s===undefined) ? '' : String(s).replace(/</g,'&lt;'); }
function renderTable(title, rows, cols){
  var h = '<h2>' + title + ' (' + rows.length + ')</h2><table><tr>' + cols.map(function(c){return '<th>'+c+'</th>';}).join('') + '</tr>';
  rows.forEach(function(r){ h += '<tr>' + cols.map(function(c){return '<td>'+esc(r[c])+'</td>';}).join('') + '</tr>'; });
  return h + '</table>';
}
async function tick(){
  try {
    var r = await fetch('/dados');
    var d = await r.json();
    document.getElementById('app').innerHTML =
      renderTable('execucoes', d.execucoes, ['id','status','pergunta','resposta','iniciado_em']) +
      renderTable('passos_execucao', d.passos_execucao, ['id','execucao_id','tipo','status','iniciado_em']) +
      renderTable('uso_tokens', d.uso_tokens, ['passo_execucao_id','tipo_token','quantidade']);
    document.getElementById('status').textContent = 'atualizado ' + new Date().toLocaleTimeString('pt-BR');
  } catch (e) {
    document.getElementById('status').textContent = 'erro ao atualizar — plataforma/Postgres no ar?';
  }
}
tick();
setInterval(tick, 3000);
</script></body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/dados":
            dados = {chave: run_query(sql) for chave, sql in QUERIES.items()}
            corpo = json.dumps(dados).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corpo)
        else:
            corpo = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(corpo)


if __name__ == "__main__":
    with socketserver.TCPServer(("0.0.0.0", PORT), Handler) as httpd:
        print(f"visualizador de rastreamento em http://localhost:{PORT}")
        httpd.serve_forever()
