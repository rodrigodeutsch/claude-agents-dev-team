Todo subagente termina com um relatório neste formato (JSON, sem texto fora dele):

```json
{
  "status": "done | blocked | needs_input",
  "summary": "até 5 linhas, em português",
  "artifacts": ["caminhos dos arquivos criados ou alterados"],
  "findings": [
    {"severity": "blocker | major | minor | info", "where": "arquivo:linha", "note": "o que e por que", "suggestion": "correção proposta"}
  ],
  "open_questions": ["perguntas que bloqueiam ou afetam o resultado"],
  "next": "sugestão de próximo passo para o orquestrador"
}
```

- Agentes que implementam preenchem `artifacts`; revisores preenchem `findings`.
- `needs_input`: use quando faltar informação. Não preencha lacunas com suposições.
- Resumos curtos: o orquestrador lê os artefatos, não o seu raciocínio.
