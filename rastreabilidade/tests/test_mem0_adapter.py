"""O adaptador do Mem0 fala o idioma da versão instalada (sem Mem0 rodando: com uma busca falsa)."""

from app.adapters.memory.mem0_adapter import Mem0Adapter, _palavra_do_limite


def _busca_2x(query, *, top_k=20, filters=None, threshold=0.1, **kwargs):
    ...


def _busca_antiga(query, *, limit=100, filters=None):
    ...


def test_a_palavra_do_limite_depende_da_versao_do_mem0():
    assert _palavra_do_limite(_busca_2x) == "top_k"
    assert _palavra_do_limite(_busca_antiga) == "limit"


def test_a_versao_instalada_do_mem0_usa_a_palavra_que_o_adaptador_escolhe():
    from mem0 import Memory

    assert _palavra_do_limite(Memory.search) == "top_k"  # a que está no container: a 2.x


async def test_a_busca_pede_poucos_resultados_pelo_nome_certo():
    pedidos = []

    class MemoriaFalsa:
        def search(self, query, *, top_k=20, filters=None, **kwargs):
            pedidos.append({"top_k": top_k, "filters": filters, "kwargs": kwargs})
            return {"results": [{"id": "m1", "memory": "prefere respostas curtas", "score": 0.7}]}

    adaptador = Mem0Adapter.__new__(Mem0Adapter)  # sem montar o Mem0 de verdade (precisa de chave)
    adaptador._memory = MemoriaFalsa()
    adaptador._limite = _palavra_do_limite(adaptador._memory.search)

    resultados = await adaptador.search("como o PO gosta?", user_id="po", agent_id="a1", limit=5)

    assert pedidos == [{"top_k": 5, "filters": {"user_id": "po", "agent_id": "a1"}, "kwargs": {}}]
    assert resultados[0]["memory"] == "prefere respostas curtas"
