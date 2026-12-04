# Time de desenvolvimento multi-agente

Regras comuns a todos os agentes. Cada agente tem ainda o próprio `agents/<nome>/CLAUDE.md`.

## Contexto do projeto (preencha)
- Stack back-end: <ex.: Python/Django, Node/NestJS>
- Stack front-end: <ex.: React + TypeScript>
- Banco de dados: <ex.: PostgreSQL>
- Cloud/infra: <ex.: GCP, Kubernetes>
- Gerenciador de testes/lint: <ex.: pytest, vitest, ruff, eslint>

## Convenções
- Código, nomes e mensagens de commit em inglês (Conventional Commits). Documentação em português.
- Nenhum segredo no repositório.
- Nenhum agente edita arquivos fora do seu escopo (tabela abaixo).
- Reporte somente resultados reais de comandos. Nunca diga que testes passaram sem tê-los rodado.

## Comunicação por artefatos
Agentes não compartilham contexto. A fonte da verdade são os arquivos:

| Artefato | Dono | Caminho |
|---|---|---|
| Especificação | product-manager | `docs/specs/<feature>.md` |
| Tarefas por agente | architect | `docs/specs/<feature>.tasks.md` |
| Contrato de API | architect | `docs/contracts/<feature>.openapi.yaml` |
| Decisões | architect | `docs/adr/` |
| Design | ui-designer | `docs/design/<feature>.md` |
| Estado da execução | orchestrator | `docs/runs/<slug>/` |

## Propriedade de arquivos (ajuste aos seus caminhos)

| Agente | Pode editar |
|---|---|
| frontend-dev | `apps/web/`, testes unitários do front |
| backend-dev | `apps/api/`, testes unitários e de integração do back |
| database-engineer | `db/` (migrations, schema), `docs/design/*-data.md` |
| ai-engineer | `prompts/`, `apps/api/ai/`, `evals/ai/` |
| qa-tester | `tests/e2e/`, `tests/integration/` |
| devops-engineer | `.github/`, `infra/`, `Dockerfile*`, configs de deploy |
| tech-writer | `docs/`, `README.md`, `CHANGELOG.md` |
| code-reviewer, security-reviewer | nada (somente leitura) |

## Formato de resposta dos subagentes
@shared/output-formats.md
