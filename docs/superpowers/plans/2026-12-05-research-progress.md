# Acompanhamento da pesquisa

**Objetivo:** mostrar na tela do projeto a atividade atual e os contadores reais da pesquisa, conforme aprovado.

**Arquitetura:** `studio/creation_store.py` expõe apenas um resumo dos registros existentes. `web/creation.js` mostra esse resumo durante a etapa de pesquisa; `web/index.html` mantém a paleta e respeita movimento reduzido. Sem estimativa de tempo ou porcentagem inventada.

**Abordagem aprovada:** painel abaixo das cinco etapas com atividade, consultas concluídas, fontes analisadas e preservadas. Uma barra percentual isolada esconderia os detalhes; um registro completo de eventos acrescentaria complexidade desnecessária.

- [x] Verificar a suíte antes da alteração em `studio/`.
- [x] Testar o resumo público sem expor URLs ou conteúdo das fontes e a apresentação em execução, pausa e projetos antigos.
- [x] Implementar o resumo e o painel sem recriar os campos do projeto a cada atualização.
- [x] Executar testes da pesquisa, da interface e `python tests/run.py` depois da alteração.
