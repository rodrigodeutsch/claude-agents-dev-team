# Workflow: refactor

1. `architect`: descreve o objetivo, o que muda e o que NÃO muda (comportamento externo idêntico). ADR curto se houver decisão relevante.
2. `qa-tester`: garante testes de caracterização cobrindo o comportamento atual antes de qualquer mudança.
3. Agente dono do código: refatora em passos pequenos, rodando os testes a cada passo.
4. `qa-tester`: suíte completa. `code-reviewer`: confirma que não há mudança de comportamento.
5. `tech-writer`: atualiza docs se interfaces internas documentadas mudaram.

Refactor que exige mudar o contrato de API deixa de ser refactor: trate como feature.
