Uma entrega só está pronta quando:

- [ ] Todos os critérios de aceite da spec têm teste, e a suíte completa passou (resultado real informado).
- [ ] Implementação aderente ao contrato congelado.
- [ ] Design implementado com todos os estados (loading, vazio, erro, sucesso), se houver UI.
- [ ] `code-reviewer` e `security-reviewer` sem findings `blocker` ou `major` abertos.
- [ ] Migrations reversíveis e testadas localmente, se houver mudança de dados.
- [ ] Evals da parte de IA executados, se houver componente de IA.
- [ ] Pipeline de CI configurado e plano de rollout/rollback documentado.
- [ ] README, documentação de API e CHANGELOG atualizados.
- [ ] `docs/runs/<slug>/status.md` fechado com riscos restantes.
