# Como o agente funciona, módulo a módulo

## O loop (`agent.py`)

O coração do projeto é um loop bem simples, inspirado no padrão ReAct,
que é basicamente alternar entre raciocinar e agir:

1. **Observar** — o navegador devolve um `Snapshot` da página atual: URL,
   título, texto visível (truncado) e links encontrados.
2. **Pensar** — monto um prompt com o objetivo, o histórico de ações já
   feitas e a observação, e peço ao LLM a próxima ação em JSON.
3. **Agir** — executo a ação no navegador (`goto`, `click`, `type`,
   `scroll`) e volto para o passo 1 com a nova página.
4. O loop termina quando o LLM responde `finish` com a resposta final,
   quando bate no limite de passos, quando estoura o timeout ou quando
   aparece uma barreira, tipo CAPTCHA ou bloqueio.

Dois detalhes fazem bastante diferença na prática:

- **Erro de navegação vira observação, não exceção fatal.** Se um clique
  falha ou a página não abre, a mensagem de erro entra na próxima
  observação ("a ação anterior falhou: ... tente outro caminho") e o
  próprio modelo se corrige.
- **JSON quebrado tem retry com feedback.** Modelo local erra o formato de
  vez em quando. Em vez de desistir, devolvo o erro de validação para o
  modelo e peço de novo (até 3 tentativas por passo).

## Ações (`actions.py`)

O vocabulário do agente é pequeno de propósito mesmo: `goto`, `click`, `type`,
`scroll` e `finish`. Cada resposta do LLM é validada antes de executar —
`goto` precisa de URL http(s) completa, `click`/`type` precisam de seletor,
`finish` precisa da resposta. Ação inválida nunca chega ao navegador.

## Navegador (`browser.py`)

Duas implementações da mesma interface:

- **`PlaywrightBrowser`** — Chromium real via Playwright, headless ou
  visível (`--headed`). É quem roda na web de verdade.
- **`FixtureBrowser`** — serve páginas HTML locais de `examples/fixtures/`.
  É o que permite testar o loop inteiro e rodar a demo sem internet,
  sem navegador instalado e sem LLM de verdade.

Como o loop só conhece a interface, trocar um pelo outro não muda uma
linha sequer do agente.

## Extração (`extractor.py`)

Transforma o HTML da página na observação que o LLM lê: título, texto
visível sem script/estilo e links absolutos sem duplicar. Uso só a
biblioteca padrão (`html.parser`) — a única dependência externa do projeto
é o Playwright. O texto é truncado (padrão: 6.000 caracteres) para caber
no contexto do modelo sem estourar o custo nem a latência.

## LLM (`llm.py`)

Três clientes com a mesma interface `chat(messages) -> str`, todos via
`urllib` da biblioteca padrão, sem SDK:

- **`OllamaClient`** — padrão. Modelo local, com `format: "json"` para
  forçar saída estruturada e temperatura baixa (0.2), porque aqui eu quero
  decisão consistente, não criatividade.
- **`OpenAICompatibleClient`** — qualquer API no formato da OpenAI, para
  quando a tarefa pede um modelo mais forte.
- **`MockLLMClient`** — respostas roteirizadas para testes e demo.

## Configuração (`config.py`)

Tudo por variável de ambiente ou `.env`: provedor e modelo do LLM,
headless ou não, limite de passos, timeout total e tamanho máximo da
observação. Os limites já vêm com um padrão seguro, então o agente nunca roda sem
teto de passos e de tempo.
