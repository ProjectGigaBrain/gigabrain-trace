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
