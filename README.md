# EGO

Segundo cérebro local: pesquisa nas suas fontes (PDFs e notas), escrita assistida por IA e busca
semântica em tudo que você guardou. Roda na sua máquina, com qualquer provedor de IA.

## Ideia central: tudo é Fonte

Uma **Fonte** é qualquer coisa que o EGO conhece. PDFs que você sobe e notas que você escreve
compartilham o mesmo modelo (`Source`) e passam pelo mesmo caminho:

```
conteúdo ──► recortador do tipo (pdf, note, ...) ──► trechos com localização ──► memória
                                                       {page: 4}
                                                       {section: "Ideias", paragraph: 2}
```

- O **banco (SQLite)** é a fonte da verdade. A **memória** é derivada e é reconstruída a partir
  dele no boot.
- Editar uma nota reindexa só aquela nota, substituindo os trechos antigos.
- Busca, citações, âncoras e ferramentas da IA funcionam igual para qualquer tipo de fonte.
  Um tipo novo (web, YouTube, docx) só precisa de um recortador.

## Estrutura

```
backend/                    FastAPI + SQLAlchemy (Python 3.12+, uv)
  ego/
    main.py                 cria a app; reindexa a memória no boot
    core/config.py          configurações via .env (prefixo EGO_)
    core/container.py       monta banco, IA e memória (injeção de dependências)
    db/                     modelos (Source) e sessão SQLite
    ingest/                 extratores por tipo de arquivo (pdf.py)
    llm/                    contrato LLMProvider + fake, gemini, anthropic, ollama
    chat/                   agente (loop de ferramentas), ferramentas, citações, prompt
    memory/                 contrato MemoryStore + inmemory; recortadores (chunking)
    services/               regras de negócio (SourceService, ConversationService)
    api/                    rotas HTTP, schemas e dependências
  scripts/export_openapi.py gera o contrato usado pelo frontend
  tests/

frontend/                   React + TypeScript + Vite + Tailwind + TanStack Query
  src/
    api/                    cliente tipado gerado do OpenAPI (não editar schema.d.ts)
    app/App.tsx             layout: fontes | editor | memória
    features/               uma pasta por funcionalidade:
                              sources (lista, upload), workspace (abre a fonte certa),
                              editor (notas), reader (PDF), chat, search, system
```

### Contratos que isolam as peças

| Contrato | Arquivo | Implementações |
|---|---|---|
| `LLMProvider.complete(messages, system, tools)` | `backend/ego/llm/base.py` | fake, gemini, anthropic, ollama |
| `MemoryStore.index / delete / search / fingerprints` | `backend/ego/memory/base.py` | solipsys (padrão), inmemory (testes) |

O loop de ferramentas da IA (pedir tool, executar, devolver resultado) fica nos serviços, não nos
provedores, então funciona igual com qualquer modelo.

## Como rodar

Pré-requisitos: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 20+, e o repositório
[project-solipsys](https://github.com/MattCarneiiro/project-solipsys) clonado **ao lado** deste
(`../project-solipsys`), na branch `v2`: o backend o usa como dependência local editável.

```powershell
# Backend (porta 8000)
cd backend
copy .env.example .env      # ajuste provedor e chave
uv sync                     # + --extra gemini e/ou --extra anthropic
uv run uvicorn ego.main:app --reload --port 8000
```

```powershell
# Frontend (porta 5173, repassa /api para o backend)
cd frontend
npm install
npm run dev
```

Documentação interativa da API: http://localhost:8000/docs

### Trocar de IA

No `backend/.env`:

```
EGO_LLM_PROVIDER=gemini          # fake | gemini | anthropic | ollama
EGO_LLM_MODEL=                   # vazio = padrão do provedor
EGO_GEMINI_API_KEY=...
```

Instale o SDK correspondente com `uv sync --extra gemini` ou `uv sync --extra anthropic`.
O Ollama não precisa de SDK.

**Gemini na prática** (testado com chave real):

- Padrão: `gemini-3.8-flash`, com reserva `gemini-3.5-flash-lite` (`EGO_LLM_FALLBACK_MODEL`).
  Os modelos disponíveis variam por conta; erros 404 dizem para conferir `EGO_LLM_MODEL`.
- Os modelos Flash principais ficam sobrecarregados com frequência (erros 503/504). Com reserva
  configurada, o principal tem uma tentativa de até 30 s; se falhar, o EGO usa o reserva e fica
  nele por 5 minutos. O reserva tem novas tentativas com espera crescente (2, 5, 10 s).
- Toda chamada tem timeout (90 s), e erros viram mensagens claras no chat (sobrecarga, cota,
  chave inválida, modelo inexistente).

### Como a busca funciona

A memória é o [Solipsys](https://github.com/MattCarneiiro/project-solipsys), com busca **híbrida**:

- **Sentido:** embeddings multilíngues locais (`paraphrase-multilingual-MiniLM-L12-v2`, ~220 MB,
  baixado uma vez para `~/.cache/ego/models`). Uma pergunta em português acha artigos em inglês e
  trechos que dizem a mesma coisa com outras palavras.
- **Termo exato:** índice de palavras (SQLite FTS5) para nomes de autores, siglas e termos
  técnicos. Ignora acentos e maiúsculas.
- Os dois rankings são fundidos; trechos achados pelos dois sobem. A Busca mostra por onde cada
  trecho foi achado (`sentido`, `termo`, `sentido + termo`) e limita 2 trechos por fonte para
  mostrar mais referências diferentes. O chat faz o mesmo.
- O título de cada fonte entra na busca: renomear um PDF para "Schoenfeld 2017 meta-análise" faz
  ele aparecer quando você busca pelo autor.
- O índice fica em `backend/data/memory`. No boot, só as fontes que mudaram são reindexadas
  (fingerprint por fonte); trocar o modelo reindexa tudo sozinho.

Num teste com 10 perguntas em português sobre um acervo PT/EN de artigos de treino, o artigo certo
ficou entre os 3 primeiros em 10/10 (antes, só palavra-chave: 6/10).

### Prioridade das fontes

Toda nota guarda a origem em `meta.origin`:

| Origem | O que é | Na busca e no chat |
|---|---|---|
| `user` | PDFs e notas que você escreve | fontes originais |
| `ego` | notas criadas pela IA (`criar_nota`) | sempre depois das originais |
| `annotations` | notas do "Virar nota" | sempre depois das originais |

- A busca ordena primeiro por origem e só depois por relevância: uma nota derivada nunca
  passa na frente de uma anotação sua, de um PDF ou de uma nota sua, mas aparece quando é a
  única que fala do assunto.
- No chat, cada trecho chega rotulado ("nota gerada pelo EGO, resumo secundário") e, num grupo
  de citações como `[1, 2, 5]`, a nota derivada é removida automaticamente se já houver uma
  fonte original no grupo.
- Na interface, notas do EGO aparecem como **EGO** na lista e com o selo "gerada pelo EGO" na
  busca e nas citações. No editor, o botão de origem troca entre "Minha nota" e "Gerada pelo
  EGO" (por exemplo, para adotar uma nota do EGO que você reescreveu).

### Anotações

Selecione um trecho no leitor de PDF: aparece uma barrinha com 4 cores e "Comentar". O destaque
é salvo com a página e o texto, e reaparece na página sempre que você voltar (é reencontrado pelo
texto, então funciona em qualquer zoom). O painel "Anotações" lista os destaques do PDF, com
comentário editável, troca de cor e atalho para a página.

As anotações de cada fonte ficam na memória como um item à parte (`<id>#ann`): anotar não
reprocessa o PDF. Na busca e no chat elas aparecem como **sua anotação** e sobem um pouco no
ranking. "Virar nota" cria uma nota markdown com todas as citações (página incluída) e seus
comentários, ponto de partida para escrever.

### Escrita assistida

O EGO **nunca edita uma nota sozinho**. Ele chama `propor_edicao` e a proposta aparece no topo
do editor com o diff por palavra; você aceita ou rejeita.

- **Proposta de trecho** (`trecho_original` + `texto_novo`): continua aplicável mesmo que você
  edite outras partes da nota; só fica inválida se o próprio trecho mudar.
- **Proposta de nota inteira**: só se aplica se a nota não mudou desde a proposta.
- Ao aceitar, o editor salva o que estiver pendente antes e depois mostra o texto novo, que já
  entra na memória.
- `criar_nota` cria rascunhos, resumos e listas de referências; o chat mostra um atalho para
  abrir a nota.

Ações rápidas na barra "EGO" do editor viram mensagens no chat (com a nota e o trecho exato):
com texto selecionado, **Melhorar**, **Encurtar**, **Expandir com fontes** e **Referências**;
sem seleção, **Revisar**, **Continuar** e **Sugerir referências**.

### Como o chat funciona

1. A mensagem é salva e o EGO busca os trechos mais relevantes em todas as fontes.
2. Os trechos vão numerados para o modelo, junto com o histórico recente e a fonte aberta.
3. Se precisar, o modelo chama ferramentas (buscar de novo, ler páginas inteiras, listar
   fontes). Cada trecho entregue ganha um número.
4. A resposta cita `[n]`; só as citações usadas são salvas e viram botões no chat.

O frontend acompanha tudo por SSE (`user_message`, `status`, `assistant_message`, `error`).
Para mudar a personalidade, aponte `EGO_PERSONA_FILE` para um arquivo markdown.

### Depois de mudar a API

```powershell
cd frontend
npm run gen:api     # regenera src/api/openapi.json e schema.d.ts
```

### Testes e lint

```powershell
cd backend; uv run pytest; uv run ruff check .
cd frontend; npm run build; npm run lint
```

## Roadmap

- [x] **Fase 1, Fundação:** config, banco, contratos de IA e memória, notas com autosave e
      reindexação, busca, frontend tipado.
- [x] **Fase 2, PDFs:** upload (botão ou arrastar), extração e indexação por página, leitor com
      zoom e navegação, resultado de busca abre na página certa com o trecho destacado,
      aviso de páginas escaneadas (sem texto).
- [ ] OCR para páginas escaneadas.
- [x] **Fase 3, Chat:** conversas salvas, RAG com citações [n] clicáveis (abrem a fonte na
      página com o trecho destacado), ferramentas `buscar_memoria`, `ler_fonte` e
      `listar_fontes`, status em tempo real via SSE, o EGO sabe qual fonte está aberta,
      personalidade configurável.
- [ ] Streaming token a token (hoje o texto chega inteiro quando o modelo termina).
- [x] **Escrita assistida:** `propor_edicao` (trecho ou nota inteira) e `criar_nota`; propostas
      aparecem no editor com diff por palavra e Aceitar/Rejeitar; ações rápidas no editor
      (melhorar, encurtar, expandir com fontes, referências, revisar, continuar); visualização
      do markdown.
- [ ] Inserir citação no texto a partir do chat; exportar nota para .docx/PDF.
- [x] **Anotações nos PDFs:** selecionar texto e destacar em 4 cores, comentar, painel por PDF,
      destaques entram na busca e no chat como "sua anotação" (com prioridade no ranking),
      ferramenta `listar_anotacoes`, "Virar nota" junta destaques e comentários numa nota.
- [ ] Anotações em notas; visão de todas as anotações; filtrar por cor.
- [x] **Busca por sentido (Solipsys 0.3):** embeddings multilíngues locais + palavra exata,
      variedade de fontes nos resultados, título como contexto, reindexação incremental.
- [ ] Publicar o Solipsys (tag/PyPI ou dependência git) para não depender da pasta vizinha.
- [ ] Migrações com Alembic quando o schema estabilizar. Até lá, mudanças no modelo exigem
      apagar `backend/data/` (a memória é reconstruída, mas as fontes se perdem).
