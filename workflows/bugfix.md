# Workflow: bug

1. `qa-tester`: escreve o teste que reproduz o bug e confirma que falha.
2. Agente dono do código (`backend-dev` ou `frontend-dev`; `database-engineer` se for dado): corrige até o teste passar, sem refatorar o que não é do bug.
3. `qa-tester`: roda a suíte completa para checar regressão.
4. `code-reviewer`. Acrescente `security-reviewer` se o código mexe em autenticação, autorização ou entrada de usuário.
5. `tech-writer`: entrada no CHANGELOG, só se o bug afetava usuários.

Bug sem reprodução: pare e peça os passos ao humano.
