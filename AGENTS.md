# AGENTS.md — logos-web

Módulo do logos-cli: registra comandos cli.command:* via CDI

Gerado a partir de `logosophy/logos-module-template` (cookiecutter). Leia este
arquivo antes de alterar o projeto.

## Como o logos funciona

- O pacote `logos-cli` é o **motor**: o entry point `logos`
  (`logos_cli.management:main`) carrega a aplicação apontada por
  `LOGOS_APP_URL` (formato `modulo:variavel`, padrão `main:app`) e executa
  `app.get('cli.command').execute()`.
- Comandos são recursos CDI no formato `cli.command:<nome>`, descobertos por
  um `Group(r'^cli\\.command\\:(?P<name>.*)')` no `DelegatorCommand`.
- Cada comando estende `logos_cli.abstract.AbstractCommand`:
  `define_arguments(parser)` + `execute()` abstrato.
- Este pacote é um **módulo**: a classe `LogosWebModule`
  (em `src/logos_web/__init__.py`) registra os comandos
  no container CDI via `Service('<pacote>.commands.<Classe>', {})`.
- `main.py` na raiz expõe `app = Application(modules=[CLIModule(), LogosWebModule()])`
  para testes locais com `LOGOS_APP_URL=main:app`.

## Convenções

- `name` no `pyproject.toml` em **kebab-case** (`logos-web`);
  pacote importável em `src/` em **snake_case** (`logos_web`).
- Python >= 3.14, gerenciado com `uv` (build backend `uv_build`).
- Dependências `logos-cdi` e `logos-cli` vêm do index privado Gemfury
  `https://pypi.fury.io/logosophy/` — autenticar com
  `UV_INDEX_FURY_USERNAME=<token>` e senha vazia (ou `~/.netrc` com
  `machine pypi.fury.io`).

## Comandos úteis

```bash
uv lock && uv sync --dev     # instala deps (precisa do token do Fury)
uv run pytest -q             # testes
uv run logos hello --name X  # roda o comando de exemplo (usa main.py)
uv run logos collect:skills  # coleta skills dos módulos da app + logos-cdi para .agents/skills/ deste projeto (IAs leem dali)
```

## Padrão de skills

- **Skills do módulo** ficam em `src/logos_web/skills/<slug>/SKILL.md`
  (commitidas; entram no wheel como package data).
- **Skills coletadas no projeto** vão para `.agents/skills/<slug>/` via
  `logos collect:skills` e **não são commitadas** (`.agents/skills/` está no
  `.gitignore`). `.agents/skills/` é o padrão aberto agentskills.io: descoberto
  automaticamente, sem `skill_paths` no config — o collect já traz as skills
  do módulo pra cá, então não aponte config pro `src/` (duplicaria).
```

## Como adicionar um comando

1. Crie a classe em `src/logos_web/commands.py`
   estendendo `logos_cli.abstract.AbstractCommand`
   (`define_arguments` + `execute`).
2. Registre no módulo em `src/logos_web/__init__.py`:
   `'cli.command:<nome>': Service('logos_web.commands.<Classe>', {})`.
3. Adicione teste em `tests/test_module.py` montando
   `Application(modules=[CLIModule(), LogosWebModule()])`.

## Publicação

CI em `.github/workflows/ci.yml`: `test` em push/PR (usa secret
`FURY_READ_TOKEN`); `publish` em tags `v*` (usa secret `FURY_TOKEN`,
`fury push` para `push.fury.io/logosophy/`). Para publicar:
`git tag v0.1.0 && git push origin v0.1.0`.

## Filosofias do projeto (logos)

- **Motor genérico, lógica no módulo**: o `logos-cli` não sabe nada do seu
  domínio. Toda lógica vive neste pacote, registrado via CDI — o motor só
  descobre recursos `cli.command:*` por convenção (regex `Group`) e delega.
- **Descoberta por convenção, não por configuração**: adicionar um comando é
  registrar um recurso `cli.command:<nome>`; não se altera o motor.
- **CDI como cola**: `Application(modules=[...])` compõe contextos; cada módulo
  faz `context.nested(Container({...}))`. Injeção vai pelo construtor via
  parâmetros do `Service(...)`.
- **CLI como application**: a app é apontada por `LOGOS_APP_URL`/`--app-url`
  no formato `modulo:variavel`; a raiz do projeto é achada subindo até o
  `pyproject.toml`.
- **Uma responsabilidade por recurso**: ex. o repositório de crons tem um
  único `create_or_update` (upsert) — trocar só o status é chamar o mesmo
  método com `status=` e os demais campos `None`.
- **Falha explícita e cedo**: erros de domínio são exceções próprias com
  mensagem clara (ex.: `ValueError("cron não encontrado: ...")`).

## Padrões de codificação (seguidos no logos-cli/logos-cdi)

- Contratos são `ABC` com `@abstractmethod` (corpo `...`); comandos suivent
  `AbstractCommand` (`define_arguments` + `execute`).
- `define_arguments` sempre termina com `super().define_arguments(parser)`;
  os argumentos são lidos pela property `arguments` (usa `parse_known_args`,
  tolerando flags globais do CLI).
- Type hints em todas as assinaturas; atributos internos com `_` prefixo;
  `__init__` explícito com `super().__init__()`.
- Exceções de domínio próprias por pacote, herdando de `Exception`/`ValueError`,
  com docstring curta dizando o contrato (ex.: `class CronError(ValueError)`).
- Recursos CDI nomeados por prefixo (`cli.command:hello`), registrados com
  `Service('pacote.modulo.Classe', {...})`; referências com `Reference`,
  classes por string com `Class`, grupos por `Group(r'^prefixo\:(?P<name>.*)')`.
- Imports: stdlib, linha em branco, third-party, linha em branco, local;
  duas linhas em branco entre definições de top level (PEP 8).
- Docstring em classes com decisões não óbvias (ex.: por que SQLite usa WAL +
  `BEGIN IMMEDIATE`);Evite comentários óbvios.
- Concorrência: `ThreadPoolExecutor(max_workers=...)` com limites via argumento
  de CLI; persistência SQLite com `Lock` + transações `BEGIN IMMEDIATE`.
- Testes em camadas: unitário com stubs locais (classes `Stub*`), integração
  montando `Application(modules=[CLIModule(), <Module>()])` com
  `monkeypatch`/`capsys`, e e2e via `subprocess` chamando o entry point com
  `LOGOS_APP_URL`/`PYTHONPATH` no env. Fixture `autouse` no `conftest.py`
  reseta `sys.argv`.

