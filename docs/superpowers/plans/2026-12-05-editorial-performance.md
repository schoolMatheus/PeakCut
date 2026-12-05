# Aberturas e aprendizado por canal

**Goal:** Implementar a proposta aprovada no chat: ficha de abertura, revisão real do piloto, resultados manuais e experiências rastreáveis.

**Architecture:** Módulo dedicado para validação e persistência de observações, sem alterar aprovações de produção. Endpoints autenticados usam o mesmo armazenamento privado dos projetos. A interface do projeto mostra formulário e comparações; as instruções editoriais usam o histórico como hipótese, nunca evidência factual.

**Tech Stack:** Python, FastAPI e JavaScript sem dependências adicionais.

## Restrições
- Preservar trabalho local existente e narração aprovada.
- Dados ausentes ficam nulos; comparações exigem mesma janela, plataforma e grupo editorial informado.
- Não gerar notas de viralização nem mudar preferências sem confirmação.
- Texto visual continua restrito ao título curto e legenda principal.

## Tarefas
- [x] Testar e implementar módulo de resultados: números finitos, snapshots imutáveis, experiências por versão, comparações descritivas e confirmação explícita de aprendizados.
- [x] Integrar endpoints e formulário do projeto; preservar rascunhos durante polling e isolar contas.
- [x] Atualizar roteiro e revisão para abertura com alternativas, evidências, entrega e timecodes reais; disponibilizar histórico compacto.
- [x] Executar testes específicos, suíte do projeto e revisão final.

## Verificação
Antes/depois: `python tests/run.py`. Casos críticos: métricas ausentes e zero; percentuais acima de 100 para percentual médio visto; bool/NaN/negativos; janela desigual; alteração de experimento após resultados; acesso de outra conta; resultados não invalidam aprovações.

## Decisões
Entrada manual na primeira versão; comparação descritiva, sem inferência causal. Alterações aplicadas no workspace atual por haver trabalho local integrado ao fluxo. Sem commits ou publicação automática.

Revisão independente: corrigidos ficha opcional sem validação, cache sem atualização entre abas e uso incorreto da duração solicitada. A duração real exige preenchimento manual. Novos roteiros exigem ficha válida; projetos anteriores não precisam ser regenerados. O documento do roteiro leva a ficha às etapas posteriores. Resultados ficam em arquivo separado para não disputar gravações do worker nem invalidar aprovações.

## Uso
Abra um projeto e expanda **Abertura e resultados da publicação**. Registre uma experiência antes de publicar. Depois copie as métricas do Studio, informando a idade do vídeo em horas e a duração real. Use o mesmo grupo editorial para vídeos comparáveis. O histórico preserva observações anteriores; adicionar um registro na mesma janela corrige os dados usados na comparação sem apagar o registro anterior. A sugestão de aprendizado apenas preenche um rascunho: marque a confirmação para salvar na memória, que será usada em novos projetos.

## Validação realizada
- Suíte antes das alterações: passou.
- Suíte após alterações: todos os grupos passaram, exceto o teste do fluxo completo que simulava uma resposta sem ficha de abertura. Atualizada a resposta simulada para o novo contrato; reexecução de `tests/test_creation.py`: 33 testes passaram.
- `tests/test_creation_performance.py`: 7 testes passaram (validação numérica, versões, compatibilidade de comparação, isolamento, CSRF, confirmação e ficha).
- Todos os 10 arquivos `tests/test_creation*_ui.js` passaram; o novo teste cobre também atualização entre abas e preservação de rascunho.
- `tests/test_creation_text_policy.py`: 4 testes passaram. Sintaxe JavaScript, compilação Python e `git diff --check` sem erros.
- Sem gerar vídeos ou chamar serviços pagos para validação.
