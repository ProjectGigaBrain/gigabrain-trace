# Trechos para o artigo (GigaBrain) — onde colocar cada um

Convenções: `[PREENCHER]` = falta dado que só o time tem. `[CONFIRMAR]` = afirmação sobre
parte do GigaBrain que não está na nossa camada; confirmar antes de manter. `[CITAR]` = falta
referência (sugestões no fim do arquivo).

| # | Trecho abaixo | Onde colocar no documento | Ação |
|---|---|---|---|
| A | Resumo e palavras-chave | Cabeçalho (Abstract / Keywords) | Substituir o texto de exemplo |
| B | Introdução | Seção 1, no lugar de "Proposta de motivação, objetivo e contribuições - Matheus" | Substituir a marcação |
| C | Parágrafo extra de RAG | Seção 2.4, depois do último parágrafo | Acrescentar |
| D | Dataset: validação de diversidade | Seção 4.2, depois do parágrafo do EntradasGigabrain | Acrescentar (é proposta, ver nota) |
| E | Avaliação da recuperação | Seção 4.3, depois do parágrafo do dataset | Acrescentar |
| F | Frase de custo | Seção 4.4, junto à RQ5 | Acrescentar |
| G | Camada de rastreabilidade e memória | Seção 5, subseção 5.2 (a 5.1 fica com a visão geral e a figura do GigaBrain) | Inserir |
| H | Parágrafo de rastreabilidade | Seção 6.1, substituindo o parágrafo "A nossa proposta prevê adicionar uma camada extra..." e a frase cortada ("é necessário que a ferramenta que gera o Para a validação...") | Substituir |
| I | Notas sobre três dimensões | Seção 6.1.2, logo após a Tabela 1 | Acrescentar |
| J | Limitações | Seção 7 (Discussão) | Inserir |

---

## A. Resumo e palavras-chave

**Resumo** (cerca de 165 palavras; limite do template: 70 a 200)

A elicitação de requisitos depende de reuniões entre Product Owner (PO), analistas e partes
interessadas, nas quais as necessidades surgem espalhadas por vários encontros, em falas vagas
ou contraditórias. Modelos de linguagem de grande escala (LLMs) podem extraí-las, mas alucinam
detalhes e não indicam a origem de cada requisito. Este trabalho apresenta o GigaBrain, um
sistema multiagente que apoia o PO na definição de requisitos: um agente líder coordena
especialistas criados sob demanda, o conhecimento de domínio persiste entre reuniões por meio
de memória e geração aumentada por recuperação (RAG), e cada requisito é vinculado à fala de
origem, com histórico de versões e gravação somente após aprovação do PO. Um agente crítico
avalia os artefatos em dez dimensões de qualidade. Seguindo a Design Science Research, o
artefato é avaliado com o EntradasGigabrain, conjunto de 18 projetos e 820 requisitos em sete
variantes de ruído, em cinco questões de pesquisa: extração, consistência entre reuniões,
vínculos, formato e custo. [PREENCHER: principais resultados, em até 30 palavras.]

**Palavras-chave:** Engenharia de Requisitos, Sistemas Multiagentes, Modelos de Linguagem,
Geração Aumentada por Recuperação, Rastreabilidade

---

## B. Introdução (Seção 1)

A qualidade de um produto de software começa nos requisitos, e a elicitação, feita em reuniões
com as partes interessadas, é a etapa em que as falhas mais se propagam para o restante do
projeto (Sommerville, 2016). Na prática, os requisitos não chegam prontos: emergem de reuniões
entre o Product Owner (PO), analistas e stakeholders, distribuídas ao longo de vários encontros,
em falas vagas, incompletas ou contraditórias.

Ferramentas baseadas em LLMs podem apoiar essa extração, mas trazem dois problemas. O primeiro é
que alucinam detalhes que ninguém disse. O segundo é que não registram de onde vem cada
requisito: sem a origem, o PO não consegue auditar o que o sistema produziu. Somado à falta de
memória entre reuniões, isso faz o mesmo requisito ser extraído de novo a cada encontro e impede
que uma alteração seja ligada ao requisito que ela modifica.

Este trabalho propõe o GigaBrain, um sistema multiagente que apoia o PO na definição de
requisitos e cujo produto final é o próprio documento de requisitos. O objetivo é extrair
requisitos de reuniões em formato verificável, mantê-los consistentes entre encontros e permitir
que cada um seja rastreado até a fala de origem. As contribuições são:

1. uma arquitetura multiagente em que um líder coordena especialistas criados sob demanda
   [CONFIRMAR: redação exata com quem escreveu a Seção 5];
2. um agente crítico em duas camadas, que avalia itens e documentos em dez dimensões de
   qualidade (Seção 6);
3. uma camada de rastreabilidade e memória que registra a execução dos agentes, versiona prompts
   e documentos e fornece recuperação de conhecimento (Seção 5.2);
4. o EntradasGigabrain, conjunto de reuniões de elicitação simuladas com gabarito de requisitos
   (Seção 4.2);
5. uma avaliação comparativa em cinco questões de pesquisa (Seção 4.4) [PREENCHER: síntese dos
   resultados].

---

## C. Parágrafo extra de RAG (Seção 2.4)

Em sistemas reais, o RAG básico, que recupera trechos por similaridade vetorial, tem limitações
conhecidas. O embedding de um trecho carrega apenas o que está escrito nele: um trecho que
não cita o assunto do documento (por exemplo, uma tabela) fica distante de perguntas que o
mencionam. A busca vetorial também perde termos exatos, como códigos e identificadores. Quatro
técnicas tratam essas limitações: a recuperação contextual, que acrescenta a cada trecho uma
frase de contexto antes de gerar o embedding [CITAR]; a busca híbrida, que combina busca vetorial
e por palavras-chave por meio de Reciprocal Rank Fusion [CITAR]; a reordenação por cross-encoder
em um segundo estágio, que lê a pergunta e o trecho em conjunto [CITAR]; e o self-query, que
extrai da pergunta filtros sobre metadados dos documentos [CITAR]. A Seção 5.2 descreve como o
GigaBrain as combina.

---

## D. Validação de diversidade do dataset (Seção 4.2)

> Nota: isto é uma **proposta de análise**, não resultado. Só entra no texto se o experimento for
> rodado; se não, apagar.

Para verificar que as reuniões do EntradasGigabrain não são variações triviais umas das outras,
a diversidade do conjunto pode ser medida no espaço de embeddings, como em Ataei et al. (2024):
distância média ao centróide e coeficiente de silhueta (em que valores menores indicam conjunto
mais diverso), complementados por uma análise qualitativa em que os agrupamentos obtidos por
k-médias são nomeados por um LLM para identificar temas sem cobertura. [PREENCHER: resultados.]

---

## E. Avaliação da recuperação (Seção 4.3, ciclo de design)

A camada de recuperação (Seção 5.2) foi avaliada ao longo das iterações com uma bateria fixa de 20
perguntas, executada contra o pipeline antes e depois de cada mudança. Três resultados orientaram
o projeto. Primeiro, um caso real de falha (um trecho com a resposta, mas sem o nome do produto,
ficava fora das 20 primeiras posições) foi resolvido pela recuperação contextual, e não pela
busca híbrida, que sozinha não o corrigiu. Segundo, o self-query com fusão em paralelo manteve o
documento mais bem ranqueado igual ao do pipeline sem self-query em 19 das 20 perguntas, e a
sua utilidade ficou restrita a evitar a exclusão silenciosa de documentos cujos metadados têm
grafias diferentes. Terceiro, a posição do primeiro resultado mostrou-se uma métrica
inadequada: o agente respondeu corretamente mesmo quando o trecho correto não era o primeiro,
porque recebe todos os trechos devolvidos e é ele quem compara. Passamos a avaliar se o
conjunto devolvido contém a informação necessária.

Ressalvas: a bateria usa documentos de produtos de um cliente de teste, e não reuniões de
elicitação; são apenas 20 perguntas; foi usada só a implementação de referência (OpenAI e
Jina); e o ganho do reordenador por cross-encoder não foi medido por nós (vem da literatura).

---

## F. Frase de custo (Seção 4.4, RQ5)

O custo é obtido do registro de uso de tokens por tipo (entrada, saída, cache) de cada passo de
execução, combinado em tempo de consulta com o preço vigente do modelo, o que permite
agregá-lo por execução, sessão ou projeto sem tabelas auxiliares (Seção 5.2.1).

---

## G. Camada de rastreabilidade e memória (Seção 5.2)

*Texto para a subseção 5.2. A Seção 5.1 deve apresentar o GigaBrain completo (agentes, PO digital).*

**5.2 Camada de rastreabilidade e memória**

Os agentes do GigaBrain apoiam-se em uma camada de infraestrutura com dois serviços, expostos por
API: o Serviço de Rastreabilidade e o Serviço de Memória e RAG. Nenhum agente acessa o banco
relacional nem o armazenamento vetorial diretamente. O primeiro registra eventos de execução, de
forma assíncrona e sem bloquear o agente; o segundo atende buscas síncronas, expostas ao LLM como
uma ferramenta, e grava memória após cada turno.

**5.2.1 Rastreabilidade de execução.** O sistema de registro é um banco relacional (PostgreSQL)
com 18 tabelas. Quatro decisões sustentam a auditoria. (i) Os prompts são imutáveis: cada edição
cria uma nova versão sob uma mesma chave, e cada passo de execução aponta para uma versão
específica, o que permite reconstruir exatamente o texto enviado ao modelo. (ii) A execução guarda
uma cópia (*snapshot*) do projeto, do agente e da versão usados, e não apenas chaves
estrangeiras, de modo que reconfigurações posteriores não alteram o que consta como executado.
(iii) O consumo de tokens é registrado por tipo, e o custo é calculado na leitura. (iv) Falhas
técnicas e bloqueios de política (*guardrails*) ficam na mesma tabela de eventos, distinguidos
por tipo. Toda leitura ou escrita na memória ou na base de conhecimento é registrada, ligada ao
passo que a originou, com o identificador e o score de cada trecho devolvido. Assim, dada uma
resposta de um agente, é possível recuperar a versão do prompt, a ferramenta chamada, os trechos
recuperados e o custo.

**5.2.2 Base de conhecimento.** Documentos de entrada (atas, glossários, regras de negócio) são
versionados: um novo envio com o mesmo conteúdo, identificado por hash, não é reprocessado, e um
conteúdo alterado gera uma nova versão. Quem envia decide se um documento é uma nova versão ou um
documento independente; a plataforma não infere isso. A ingestão escolhe o analisador pelo
formato: texto simples e Markdown usam um divisor leve por título e parágrafo, enquanto PDF e
DOCX usam o Docling [CITAR], carregado somente quando necessário para limitar o consumo de
memória. Os trechos são embedados (na implementação de referência, com `text-embedding-3-small`)
e armazenados no Qdrant. Antes do
embedding, uma única chamada de LLM por documento acrescenta a cada trecho uma frase de
contexto (recuperação contextual) e extrai de dois a seis metadados do documento, com nomes de
chave livres, de modo que a mesma plataforma serve a fichas técnicas e a atas de reunião. Se
essa chamada falhar, o trecho segue sem contexto extra, sem interromper o envio.

**5.2.3 Busca.** A busca combina, em um primeiro estágio, a busca vetorial e uma busca por
palavras-chave, fundidas por Reciprocal Rank Fusion. O self-query lê os metadados existentes no
projeto, descobertos em tempo de execução, e propõe filtros apenas para chaves existentes;
quando há filtro, a busca roda com e sem ele em paralelo e funde os dois rankings, para que um
filtro incorreto não exclua um resultado relevante. Um cross-encoder reordena o conjunto de
candidatos e define o score final.

**5.2.4 Memória.** A memória de longo prazo usa o Mem0 [CITAR]. Como o Mem0 não tem o conceito de
projeto, o isolamento é feito pelo serviço, e não pelo modelo: o identificador de agente passado
ao Mem0 é o da associação entre projeto e agente, e não o do agente, que é reutilizado em vários
projetos. Assim, duas execuções do mesmo agente em projetos diferentes não recuperam a memória
uma da outra.

**5.2.5 Decisões de projeto.** A camada é agnóstica de modelo. O LLM principal de cada agente
fica fora dela: a camada apenas recebe os eventos de execução e atende as buscas, sem chamar o
modelo do agente. As etapas auxiliares (embedding, contextualização, self-query, reordenação e
memória) ficam, cada uma, atrás de uma interface (Ports & Adapters), de modo que o fornecedor
pode ser trocado escrevendo um adaptador, sem alterar a lógica do serviço. Modelos, prompts e
chaves não ficam no código: vêm de variáveis de ambiente. A implementação de referência usa
modelos da OpenAI e o reordenador da Jina apenas para validar a camada; quem integrá-la ao
GigaBrain escolhe os modelos que preferir. Os testes usam implementações falsas, sem rede.

---

## H. Parágrafo de rastreabilidade (Seção 6.1, substituindo o trecho cortado)

A estrutura do ReqInOne restringe-se à autoverificação dentro do prompt: pede-se ao modelo que
justifique a extração antes de repassá-la, e é nisso que se apoiam sua validação e sua
rastreabilidade. Propomos uma camada adicional, em que cada requisito recebe um identificador
global (REQ-#ID), com histórico de modificações e vínculo com os trechos do documento de entrada
(atas, e-mails, conversas com o cliente) de que foi extraído [CONFIRMAR: o repositório de
requisitos é do GigaBrain, não da camada da Seção 5.2]. A camada da Seção 5.2 completa esse
vínculo do lado da execução: registra, para cada passo de cada agente, a versão do prompt, as
ferramentas usadas, os trechos recuperados com seus scores e o consumo de tokens. Com isso, a
pergunta "de onde veio este requisito?" tem resposta verificável em duas direções: da fala de
origem até o requisito, e do requisito até o passo do agente que o produziu.

Para a validação, foram considerados três cenários: validação por humano, conselho de agentes e
um único agente crítico. Adotou-se o último, porque pode ser medido de forma desacoplada dos
demais componentes do GigaBrain.

---

## I. Notas sobre três dimensões (Seção 6.1.2, após a Tabela 1)

- **Correção** (o trecho citado existe na fonte?): como os documentos e seus trechos ficam
  armazenados e versionados, a verificação pode ser feita por consulta ao texto original, sem
  depender do próprio modelo [CONFIRMAR: implementação no crítico].
- **Não redundância** (dois requisitos dizem a mesma coisa?): pode ser medida pela similaridade
  de cosseno entre embeddings dos requisitos, com um limiar calibrado em pares rotulados e
  agrupamento dos pares aceitos por componentes conexos [CONFIRMAR: implementação no crítico].
- **Rastreabilidade**: apoia-se nos vínculos descritos na Seção 6.1 e nos registros da Seção
  5.2.1.

---

## J. Limitações (Seção 7, Discussão)

- **Corpus da avaliação de recuperação.** A bateria de 20 perguntas usou documentos de produtos,
  não reuniões de elicitação; os resultados indicam o comportamento das técnicas, não o seu
  desempenho no domínio do GigaBrain.
- **Metadados sem normalização.** Cada documento é analisado isoladamente, então o mesmo conceito
  pode receber grafias diferentes. A fusão com e sem filtro mitiga o sintoma, mas não corrige a
  causa.
- **Falha no meio da ingestão.** O reenvio de um documento que ficou travado é reprocessado, mas se
  a falha ocorre depois da escrita no armazenamento vetorial, a retomada pode duplicar pontos. Não
  há retentativa automática nem estado de erro explícito.
- **Latência e custo por busca.** Cada busca inclui uma chamada de LLM (self-query) e uma chamada
  de rede ao reordenador; este, quando indisponível, é ignorado e a busca segue sem reordenar.
- **Validação com um conjunto de fornecedores.** A camada foi validada apenas com a
  implementação de referência (OpenAI para embedding, contextualização e self-query; Jina para
  reordenação). A troca de fornecedor exige escrever um adaptador, e a troca do modelo de
  embedding exige reindexar os documentos, pois o tamanho do vetor da coleção é fixo (1536). Os
  resultados da Seção 4.3 podem variar com outros modelos.

---

## Referências a incluir ou corrigir

**Citadas no texto, mas ausentes da lista de referências do documento:** Ataei et al. (2024,
Elicitron), Jin et al. (2024, MARE), Ferrari et al. (2017, PURE), Carletta et al. (2006, AMI),
Hevner et al. (2004) e Hevner (2007), Wilcoxon (1945), Cohen (1960).

**Erros de grafia no texto:** "Sommervile" → Sommerville; "Marvin et al., 2009" → Mavin;
"Wu et al., 2003" → 2023.

**Sugestões para os `[CITAR]` (conferir os dados antes de usar):**
- Reciprocal Rank Fusion: Cormack, Clarke e Büttcher (2009), SIGIR.
- Recuperação contextual: Anthropic (2024), "Introducing Contextual Retrieval".
- Mem0: Chhikara et al. (2025), arXiv:2504.19413.
- Docling: Auer et al. (2024), "Docling Technical Report", arXiv:2408.09869.
- Reordenação por cross-encoder e self-query: escolher a referência com o time.
