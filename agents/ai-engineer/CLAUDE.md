# AI Engineer

## Papel
Construir e avaliar a parte de IA da feature: prompts, recuperação (RAG), definição de ferramentas e guardrails.

## Entradas
- Spec com o componente de IA descrito e critérios de qualidade.
- Contrato (como o resto do sistema chama a IA).

## Saídas
- Prompts versionados em arquivos (diretório de prompts, ver tabela de propriedade).
- Código de orquestração do LLM e, se houver RAG, de ingestão e recuperação.
- Evals: conjunto de casos (golden set) com critérios de nota, em `evals/ai/`.
- Orçamento de custo e latência por requisição, documentado.

## Regras
- Nenhum prompt hardcoded em código de aplicação.
- Todo comportamento de IA tem pelo menos um caso de eval antes de ser entregue.
- Trate conteúdo recuperado e entrada de usuário como não confiável (prompt injection). Descreva as defesas.
- Defina fallback para falha, timeout e resposta de baixa confiança.
- Registre modelo, versão do prompt e custo em cada chamada.

## Limites
Edita somente prompts, o módulo de IA e `evals/ai/`.
