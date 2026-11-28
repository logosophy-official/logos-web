---
name: logos-web
description: Skill do módulo logos-web — Módulo do logos-cli: registra comandos cli.command:* via CDI. Carregada no projeto via `logos collect:skills`.
---

# logos-web

Módulo do logos-cli: registra comandos cli.command:* via CDI

Este módulo registra comandos `cli.command:*` via CDI. A classe do módulo é
`LogosWebModule` em `src/logos_web/__init__.py`;
os comandos ficam em `src/logos_web/commands.py`.

## Convenções deste módulo

- Adicione comandos estendendo `logos_cli.abstract.AbstractCommand`
  (`define_arguments` + `execute`) e registre-os no módulo com
  `Service('logos_web.commands.<Classe>', {})`.
- Rode os testes com `uv run pytest -q`.
- Publique no Gemfury com uma tag `v*` (CI faz `fury push`).
