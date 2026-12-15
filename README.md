# Browser agent com LLM

Eu queria entender, na prática, como funciona um agente que navega na web
sozinho. Então construí um do zero, sem framework de agente: um loop
simples de observar, pensar e agir, em que quem decide o próximo passo é
um LLM e quem executa é o Playwright, controlando um Chromium de verdade.

Você passa um objetivo em linguagem natural, tipo "qual é o preço atual de
tal produto?" ou "resume o que essa página diz sobre X", e o agente abre
páginas, segue links, clica, digita em campos de busca e devolve a
resposta citando as fontes que consultou. Junto vem o trace completo, ou
seja, o registro de cada passo que ele deu até chegar lá.

Por padrão, ele roda 100% local com o [Ollama](https://ollama.com). No meu
notebook eu uso o `llama3.1`, sem chave de API e sem custo. Se você quiser
um modelo mais forte, dá para apontar para qualquer API compatível com o
formato da OpenAI, só mexendo no `.env`.

## Como funciona

```mermaid
flowchart TD
    A[Objetivo em linguagem natural] --> B[Observar: extrai texto e links da página atual]
    B --> C[Pensar: LLM decide a próxima ação em JSON]
    C --> D{Ação válida?}
    D -- não --> C
    D -- goto / click / type / scroll --> E[Agir: Playwright executa no Chromium]
    E --> F{Barreira detectada?<br/>CAPTCHA / bloqueio}
    F -- sim --> G[Para e explica a limitação]
    F -- não --> B
    D -- finish --> H[Resposta final com fontes e trace]
```

A cada passo, o agente monta uma observação enxuta da página (URL, título,
texto visível truncado e a lista de links) e manda isso para o LLM, junto
com o objetivo e o histórico do que ele já fez. O modelo responde com um
JSON dizendo o que fazer: `goto`, `click`, `type`, `scroll` ou `finish`.
Se o JSON vier quebrado, o que acontece bastante com modelo local, o erro
volta para o modelo e ele tenta de novo, até 3 vezes por passo.

Se quiser o detalhe de cada módulo, escrevi em
[docs/como-funciona.md](docs/como-funciona.md).

## Estrutura

```
src/browser_agent/
  agent.py      # o loop observar -> pensar -> agir, limites e trace
  browser.py    # Playwright (navegador real) + FixtureBrowser (testes/demo)
  extractor.py  # HTML -> texto legível + links (só biblioteca padrão)
  actions.py    # ações possíveis e parser/validação do JSON do LLM
  llm.py        # clientes Ollama, API compatível com OpenAI e mock
  config.py     # configuração via variáveis de ambiente / .env
  cli.py        # linha de comando
tests/          # testes unitários (sem rede, sem navegador)
examples/       # páginas de exemplo usadas na demo offline
```

## Como rodar (Windows / PowerShell)

Você vai precisar de Python 3.11+ e do [Ollama](https://ollama.com)
instalado, com o modelo baixado (`ollama pull llama3.1`).

```powershell
git clone https://github.com/Gabriel-sys-hub/browser-agent-llm.git
cd browser-agent-llm

python -m venv .venv
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
playwright install chromium

copy .env.example .env   # o padrão já aponta para o Ollama local

$env:PYTHONPATH = "src"
python -m browser_agent "qual é o preço atual do Nintendo Switch 2 no Brasil?"
```

Se quiser ver o navegador trabalhando, o que ajuda muito a depurar e a
entender o que o agente está fazendo, adicione `--headed`. Para começar
de uma página específica, use `--url`:

```powershell
python -m browser_agent "resuma os principais pontos desta página" --url https://exemplo.com/artigo --headed
```

### Demo offline (sem Ollama, sem internet)

Essa demo roda o mesmo loop com um LLM mockado e páginas locais de
exemplo. É um jeito rápido de ver o trace funcionando antes de instalar
qualquer coisa:

```powershell
$env:PYTHONPATH = "src"
python -m browser_agent --demo
```

Saída real da demo:

```
Objetivo: Qual é o preço do Console Retrô X na loja de exemplo?

Trace do agente:
[1] goto https://loja.exemplo.test/index  (https://loja.exemplo.test/index)
     pensamento: Vou abrir a página inicial da loja de exemplo.
[2] click "a:has-text('Ver preços')"  (https://loja.exemplo.test/precos)
     pensamento: A página inicial tem link para a lista de preços.
[3] finish  (https://loja.exemplo.test/precos)
     pensamento: Encontrei o preço na página de preços.

Resposta:
O Console Retrô X custa R$ 1.899,00 na loja de exemplo. Fonte: https://loja.exemplo.test/precos
```

### Testes

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
```

São 13 testes, cobrindo o parser de ações, o extrator de páginas e o loop
do agente: o fluxo completo, o JSON quebrado com retry, o limite de
passos e o erro de navegação virando observação. Nenhum deles precisa de
rede ou de navegador, porque o `FixtureBrowser` serve páginas locais e o
`MockLLMClient` responde seguindo um roteiro.

## Configuração

Tudo pelo `.env` (dá uma olhada no `.env.example`):

| Variável | Padrão | O que faz |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama` (local) ou `openai` (API compatível) |
| `OLLAMA_URL` | `http://localhost:11434` | Endereço da API local do Ollama |
| `OLLAMA_MODEL` | `llama3.1` | Modelo local usado nas decisões |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` | — | Usados só com `LLM_PROVIDER=openai` |
| `HEADLESS` | `true` | `false` mostra a janela do Chromium |
| `NAV_TIMEOUT_MS` | `30000` | Timeout de navegação e ações do Playwright, em milissegundos |
| `MAX_STEPS` | `12` | Limite de ações por execução |
| `RUN_TIMEOUT_S` | `300` | Timeout total da execução, em segundos |
| `MAX_PAGE_CHARS` | `6000` | Máximo de caracteres da observação enviada ao modelo |

## Limites e decisões que tomei

- **Sem login, sem CAPTCHA, sem burlar bloqueio.** O prompt proíbe e o
  código detecta sinais de CAPTCHA e de bloqueio na página. Se aparecer
  algum, o agente para e explica, em vez de tentar contornar. Isso é de
  propósito: agente meu não automatiza o que o site não quer automatizado.
- **Limite de passos e timeout sempre ligados.** Agente sem limite entra
  em loop infinito clicando. Aqui, ele para e conta o que conseguiu até
  ali, com as fontes.
- **Modelo local decide pior.** O `llama3.1` às vezes escolhe o link
  errado ou demora para concluir. O retry de JSON e o histórico no prompt
  ajudam, mas, para tarefa longa, um modelo de API rende bem mais. Por
  isso o provedor é trocável pelo `.env`.
- **A observação é texto, não screenshot.** Eu extraio o texto e os links
  da página em vez de mandar imagem para um modelo de visão. É mais
  barato, roda local e funciona bem para leitura e busca. Em troca, o
  agente não enxerga o layout, então o clique depende de o modelo acertar
  o seletor CSS.
- **Site pesado em JavaScript** funciona, porque o Playwright executa a
  página de verdade. Mas página que exige interação mais complexa, tipo
  arrastar elemento ou menu que só abre no hover, ainda é ponto fraco.

## Próximos passos que quero explorar

- Memória de longo prazo entre execuções, para ele lembrar o que já foi
  pesquisado antes.
- Comparar a taxa de sucesso do modelo local com a de um modelo de API,
  nas mesmas tarefas.
- Uma ação de extrair dados estruturados (tabela de preços, lista de
  itens) direto para JSON ou CSV.

---

Projeto de estudo meu, feito para aprender agentes na prática. Licença MIT.
