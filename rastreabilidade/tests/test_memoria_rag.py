"""Testa a lógica de memoria_rag/service.py com adapters falsos — nenhuma
chamada de rede real acontece aqui. `projeto_id` e `passo_execucao_id` vêm de
fixtures que criam linhas reais no Postgres, porque documentos.projeto_id e
operacoes_vetoriais.passo_execucao_id têm FK de verdade (ver conftest.py)."""

from uuid import uuid4

import base64

from app.memoria_rag.schemas import (
    DocumentoBuscaRequest,
    DocumentoUploadRequest,
    MemoriaBuscaRequest,
    MemoriaEscritaRequest,
)


async def test_escrever_memoria_registra_bookkeeping(
    memoria_rag_service, db_session, passo_execucao_id
):
    dados = MemoriaEscritaRequest(
        passo_execucao_id=passo_execucao_id,
        projeto_agente_id=uuid4(),
        mensagens=[{"role": "user", "content": "prefiro respostas curtas"}],
        usuario_externo_id="user-123",
    )
    operacao = await memoria_rag_service.escrever_memoria(db_session, dados)

    assert operacao.colecao_qdrant == "memoria_agente"
    assert operacao.operacao == "escrita"
    assert operacao.resultados[0]["event"] == "ADD"


async def test_buscar_memoria_retorna_resultados(
    memoria_rag_service, db_session, passo_execucao_id
):
    dados = MemoriaBuscaRequest(
        passo_execucao_id=passo_execucao_id,
        projeto_agente_id=uuid4(),
        usuario_externo_id="user-123",
        query="qual minha preferência de resposta?",
    )
    resultados = await memoria_rag_service.buscar_memoria(db_session, dados)

    assert len(resultados) == 1
    assert "preferência" in resultados[0]["text"]


async def test_enviar_documento_e_idempotente_no_mesmo_hash(
    memoria_rag_service, db_session, projeto_id
):
    conteudo = base64.b64encode(b"conteudo do documento de teste").decode()
    dados = DocumentoUploadRequest(
        projeto_id=projeto_id,
        chave="doc-teste",
        nome="teste.txt",
        tipo="outro",
        formato="txt",
        conteudo_base64=conteudo,
    )

    primeiro = await memoria_rag_service.enviar_documento(db_session, dados)
    segundo = await memoria_rag_service.enviar_documento(db_session, dados)

    assert primeiro.id == segundo.id  # mesmo conteúdo -> não cria versão nova
    assert primeiro.versao == 1


async def test_enviar_documento_reprocessa_se_upload_anterior_nao_terminou(
    memoria_rag_service, db_session, projeto_id
):
    """Simula uma falha real (ex: chave da OpenAI expirada no meio do
    processo): o documento fica com status='processando' pra sempre. Reenviar
    o mesmo conteúdo tem que reprocessar — não devolver a linha quebrada
    achando que já está tudo pronto (é o bug real que motivou esse teste)."""
    conteudo = base64.b64encode(b"conteudo que trava no meio do processamento").decode()
    dados = DocumentoUploadRequest(
        projeto_id=projeto_id,
        chave="doc-trava",
        nome="trava.txt",
        tipo="outro",
        formato="txt",
        conteudo_base64=conteudo,
    )

    primeiro = await memoria_rag_service.enviar_documento(db_session, dados)
    assert primeiro.status == "indexado"

    # Simula a falha: volta pro estado em que uma exceção no meio do
    # processamento (contextualizador/embedding) teria deixado a linha.
    primeiro.status = "processando"
    primeiro.qtd_chunks = None
    db_session.add(primeiro)
    await db_session.commit()

    segundo = await memoria_rag_service.enviar_documento(db_session, dados)

    assert segundo.id == primeiro.id  # mesma linha/versão, não duplicou
    assert segundo.status == "indexado"  # reprocessou de verdade
    assert segundo.qtd_chunks is not None


async def test_enviar_documento_cria_nova_versao_quando_conteudo_muda(
    memoria_rag_service, db_session, projeto_id
):
    chave = "doc-versionado"
    v1 = base64.b64encode(b"versao 1").decode()
    v2 = base64.b64encode(b"versao 2, conteudo diferente").decode()

    doc1 = await memoria_rag_service.enviar_documento(
        db_session,
        DocumentoUploadRequest(
            projeto_id=projeto_id, chave=chave, nome="d.txt", tipo="outro", formato="txt",
            conteudo_base64=v1,
        ),
    )
    doc2 = await memoria_rag_service.enviar_documento(
        db_session,
        DocumentoUploadRequest(
            projeto_id=projeto_id, chave=chave, nome="d.txt", tipo="outro", formato="txt",
            conteudo_base64=v2,
        ),
    )

    assert doc2.versao == doc1.versao + 1
    assert doc2.id != doc1.id


async def test_buscar_documentos_filtra_por_projeto(
    memoria_rag_service, db_session, projeto_id, passo_execucao_id
):
    conteudo = base64.b64encode(b"conteudo pesquisavel").decode()
    doc = await memoria_rag_service.enviar_documento(
        db_session,
        DocumentoUploadRequest(
            projeto_id=projeto_id, chave="doc-busca", nome="d.txt", tipo="outro", formato="txt",
            conteudo_base64=conteudo,
        ),
    )

    resultados = await memoria_rag_service.buscar_documentos(
        db_session,
        DocumentoBuscaRequest(
            passo_execucao_id=passo_execucao_id, projeto_id=doc.projeto_id, query="conteudo"
        ),
    )

    assert len(resultados) == 1
    assert resultados[0]["payload"]["documento_id"] == str(doc.id)


def _upload(projeto_id, chave, texto, **extra) -> DocumentoUploadRequest:
    return DocumentoUploadRequest(
        projeto_id=projeto_id,
        chave=chave,
        nome=f"{chave}.txt",
        tipo=extra.pop("tipo", "decisao"),
        formato="txt",
        conteudo_base64=base64.b64encode(texto.encode()).decode(),
        **extra,
    )


async def test_chave_de_documento_e_por_projeto(
    memoria_rag_service, db_session, projeto_id, outro_projeto_id
):
    """Dois projetos têm o seu 'R1' sem se enxergarem — antes, o segundo
    herdava a versão (e o conteúdo) do primeiro."""
    do_primeiro = await memoria_rag_service.enviar_documento(
        db_session, _upload(projeto_id, "R1", "requisito do projeto um")
    )
    do_segundo = await memoria_rag_service.enviar_documento(
        db_session, _upload(outro_projeto_id, "R1", "requisito do projeto dois")
    )
    mesmo_texto_no_segundo = await memoria_rag_service.enviar_documento(
        db_session, _upload(outro_projeto_id, "R1", "requisito do projeto um")
    )

    assert do_primeiro.versao == 1
    assert do_segundo.versao == 1  # não virou a versão 2 do projeto alheio
    assert do_segundo.projeto_id == outro_projeto_id
    assert mesmo_texto_no_segundo.versao == 2  # nova versão DENTRO do seu projeto
    assert mesmo_texto_no_segundo.projeto_id == outro_projeto_id


async def test_upload_com_metadados_explicitos_pula_o_contextualizador(
    memoria_rag_service, db_session, projeto_id
):
    contextualizador = memoria_rag_service._contextualizer
    documento = await memoria_rag_service.enviar_documento(
        db_session,
        _upload(
            projeto_id, "decisao-1", "R3 aprovado", metadados={"status": "aprovado", "topicos": ["payments"]},
            contextualizar=False,
        ),
    )

    assert contextualizador.chamadas == 0
    assert documento.metadados == {"status": "aprovado", "topicos": ["payments"]}
    ponto = memoria_rag_service._vectorstore.pontos["base_conhecimento"][0]
    assert ponto.payload["meta_status"] == "aprovado"
    assert ponto.payload["tipo_documento"] == "decisao"
    assert ponto.payload["criado_em"]


async def test_busca_com_filtro_exato_nao_chama_o_self_query(
    memoria_rag_service, db_session, projeto_id
):
    await memoria_rag_service.enviar_documento(
        db_session,
        _upload(projeto_id, "d1", "pagamento aprovado", metadados={"topicos": ["payments"]}, contextualizar=False),
    )
    await memoria_rag_service.enviar_documento(
        db_session,
        _upload(projeto_id, "d2", "relatório recusado", metadados={"topicos": ["reports"]}, contextualizar=False),
    )

    resultados = await memoria_rag_service.buscar_documentos(
        db_session,
        DocumentoBuscaRequest(
            projeto_id=projeto_id, query="o que foi decidido?", filtros_metadados={"topicos": "payments"},
            tipo="decisao",
        ),
    )

    assert [r["payload"]["chave_documento"] for r in resultados] == ["d1"]
    assert memoria_rag_service._query_analyzer.chamadas == 0  # nenhuma chamada de LLM


async def test_busca_sem_filtro_exato_continua_usando_o_self_query(
    memoria_rag_service, db_session, projeto_id
):
    await memoria_rag_service.buscar_documentos(
        db_session, DocumentoBuscaRequest(projeto_id=projeto_id, query="qualquer coisa")
    )
    assert memoria_rag_service._query_analyzer.chamadas == 1


async def test_busca_sem_passo_nao_grava_bookkeeping_e_respeita_score_minimo(
    memoria_rag_service, db_session, projeto_id
):
    from sqlmodel import select

    from app.db.models import OperacaoVetorial

    await memoria_rag_service.enviar_documento(db_session, _upload(projeto_id, "d1", "texto qualquer"))

    com_corte_alto = await memoria_rag_service.buscar_documentos(
        db_session, DocumentoBuscaRequest(projeto_id=projeto_id, query="texto", score_minimo=0.99)
    )
    sem_corte = await memoria_rag_service.buscar_documentos(
        db_session, DocumentoBuscaRequest(projeto_id=projeto_id, query="texto", score_minimo=0.5)
    )

    assert com_corte_alto == []
    assert len(sem_corte) == 1
    assert (await db_session.exec(select(OperacaoVetorial))).all() == []  # sem passo, sem bookkeeping


async def test_documentos_recentes_ordena_do_mais_novo_e_filtra_por_tipo(
    memoria_rag_service, db_session, projeto_id, outro_projeto_id
):
    from app.memoria_rag.schemas import DocumentoRecentesRequest

    for chave in ("antigo", "meio", "novo"):
        await memoria_rag_service.enviar_documento(
            db_session, _upload(projeto_id, chave, f"texto {chave}", metadados={"status": "aprovado"})
        )
    await memoria_rag_service.enviar_documento(
        db_session, _upload(projeto_id, "outro-tipo", "manual do produto", tipo="especificacao")
    )
    await memoria_rag_service.enviar_documento(db_session, _upload(outro_projeto_id, "de-outro", "x"))

    recentes = await memoria_rag_service.documentos_recentes(
        DocumentoRecentesRequest(projeto_id=projeto_id, tipo="decisao", limite=2)
    )

    assert [d["chave"] for d in recentes] == ["novo", "meio"]
    assert recentes[0]["metadados"] == {"status": "aprovado"}
    assert recentes[0]["texto"] == "texto novo"


async def test_corte_de_score_com_reranker_fora_do_ar_devolve_vazio(
    memoria_rag_service, db_session, projeto_id
):
    """Sem o reranker o score é o da fusão e não diz se o trecho é relevante: quem pediu um
    corte prefere nada a ruído. Sem pedir corte, o comportamento de sempre (devolve sem reordenar)."""
    from tests.fakes import FakeRerankerQueFalha

    await memoria_rag_service.enviar_documento(db_session, _upload(projeto_id, "d1", "texto qualquer"))
    memoria_rag_service._reranker = FakeRerankerQueFalha()

    com_corte = await memoria_rag_service.buscar_documentos(
        db_session, DocumentoBuscaRequest(projeto_id=projeto_id, query="texto", score_minimo=0.1)
    )
    sem_corte = await memoria_rag_service.buscar_documentos(
        db_session, DocumentoBuscaRequest(projeto_id=projeto_id, query="texto")
    )

    assert com_corte == []
    assert len(sem_corte) == 1


async def test_busca_grava_so_id_score_e_ref_nunca_o_texto(
    memoria_rag_service, db_session, projeto_id, passo_execucao_id
):
    """O bookkeeping de uma busca diz O QUE foi buscado (ponto, score, documento@versão), não copia o texto."""
    from sqlmodel import select

    from app.db.models import OperacaoVetorial

    await memoria_rag_service.enviar_documento(
        db_session, _upload(projeto_id, "doc-segredo", "conteudo que nao deve ser copiado pro bookkeeping")
    )
    await memoria_rag_service.buscar_documentos(
        db_session,
        DocumentoBuscaRequest(passo_execucao_id=passo_execucao_id, projeto_id=projeto_id, query="conteudo"),
    )
    await memoria_rag_service.buscar_memoria(
        db_session,
        MemoriaBuscaRequest(
            passo_execucao_id=passo_execucao_id, projeto_agente_id=uuid4(), usuario_externo_id="po", query="x"
        ),
    )

    operacoes = (await db_session.exec(select(OperacaoVetorial).where(OperacaoVetorial.operacao == "leitura"))).all()
    assert len(operacoes) == 2
    for op in operacoes:
        for item in op.resultados:
            assert set(item) <= {"point_id", "score", "ref"}
        assert "nao deve ser copiado" not in str(op.resultados)
        assert "memória falsa" not in str(op.resultados)
    por_colecao = {op.colecao_qdrant: op.resultados for op in operacoes}
    assert por_colecao["base_conhecimento"][0]["ref"] == "doc-segredo@v1"


async def test_escrita_de_memoria_guarda_o_que_o_mem0_decidiu(
    memoria_rag_service, db_session, passo_execucao_id
):
    operacao = await memoria_rag_service.escrever_memoria(
        db_session,
        MemoriaEscritaRequest(
            passo_execucao_id=passo_execucao_id, projeto_agente_id=uuid4(),
            mensagens=[{"role": "user", "content": "prefiro respostas curtas"}], usuario_externo_id="po",
        ),
    )
    assert operacao.resultados == [{"id": "mem-1", "event": "ADD"}]  # a trilha da extração feita pelo LLM


async def test_memoria_sem_passo_funciona_mas_nao_grava_bookkeeping(memoria_rag_service, db_session):
    from sqlmodel import select

    from app.db.models import OperacaoVetorial

    agente = uuid4()
    escrita = await memoria_rag_service.escrever_memoria(
        db_session,
        MemoriaEscritaRequest(
            projeto_agente_id=agente, mensagens=[{"role": "user", "content": "oi"}], usuario_externo_id="po"
        ),
    )
    busca = await memoria_rag_service.buscar_memoria(
        db_session, MemoriaBuscaRequest(projeto_agente_id=agente, usuario_externo_id="po", query="oi")
    )

    assert escrita.resultados[0]["event"] == "ADD"
    assert len(busca) == 1
    assert (await db_session.exec(select(OperacaoVetorial))).all() == []


def test_rotas_de_memoria_sem_passo_respondem_200(memoria_rag_service):
    """Pela rota (não só pelo service): um modelo de tabela do SQLModel não pode ser montado sem a sessão,
    então a resposta de uma escrita sem passo não pode depender de um objeto dele."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.db.session import get_session
    from app.memoria_rag.router import documentos_router, router

    app = FastAPI()
    app.state.memoria_rag_service = memoria_rag_service
    app.include_router(router)
    app.include_router(documentos_router)

    async def sem_banco():
        yield None  # sem passo, nada é gravado no banco

    app.dependency_overrides[get_session] = sem_banco
    cliente = TestClient(app)
    agente = str(uuid4())

    escrita = cliente.post(
        "/memoria/conversas",
        json={"projeto_agente_id": agente, "usuario_externo_id": "po", "mensagens": [{"role": "user", "content": "oi"}]},
    )
    busca = cliente.post("/memoria/buscar", json={"projeto_agente_id": agente, "usuario_externo_id": "po", "query": "oi"})

    assert escrita.status_code == 200
    assert escrita.json()["id"] is None and escrita.json()["resultados"][0]["event"] == "ADD"
    assert busca.status_code == 200 and len(busca.json()) == 1
