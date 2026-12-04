Toda delegação a um subagente usa este formato:

```
OBJETIVO: uma frase do que deve existir ao final.
CONTEXTO: caminhos dos artefatos a ler (spec, contrato, design). Não cole conteúdo.
ENTRADAS: arquivos e diretórios que o agente deve ler.
SAÍDAS: arquivos a produzir, com formato esperado.
FERRAMENTAS/FONTES: o que pode usar.
LIMITES: o que NÃO fazer e quais diretórios pode editar.
CRITÉRIO DE PRONTO: como saber que terminou (testes, checklist).
ORÇAMENTO: máximo aproximado de chamadas de ferramenta.
```

Regras:
- Um objetivo por delegação.
- Dois agentes em paralelo nunca recebem o mesmo diretório de escrita.
- Repasse achados de revisão com `arquivo:linha`, não parafraseados.
