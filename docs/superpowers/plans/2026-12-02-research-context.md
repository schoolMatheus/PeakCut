# Pesquisa com cobertura e contexto por etapa

> Execução nesta sessão com testes antes das alterações. Abordagem aprovada pelo usuário na conversa.

**Objetivo:** preservar o acervo completo e reduzir os dados enviados à IA, substituindo contagem de fontes por revisão automática das afirmações.

**Arquitetura:** projeções de contexto sem alterar os documentos salvos; revisão estruturada com IDs de fontes, grupos de origem e grau de sustentação; até duas rodadas extras de busca. Prompts e aplicação passam a usar o mesmo critério. A aprovação de narração, legendas e piloto permanece independente.

**Decisões:** oito fontes novas na coleta inicial, seis por rodada extra; até três buscas por rodada extra; até oito afirmações centrais. Uma fonte primária direta ou duas origens independentes sustentam confirmação; o julgamento semântico é da IA. O código rejeita IDs inexistentes e confirmações sem suporte. Lacunas persistentes são marcadas como incerteza ou omitidas; indisponibilidade de serviço continua sendo pendência técnica. Contadores e revisão são salvos para não reiniciar o orçamento em uma retomada.

## Etapas

- [x] Criar testes de projeções: acervo grande, seleção por etapa e operação, IDs, campos necessários e preservação do arquivo original.
- [x] Criar testes de revisão: poucas fontes suficientes, confirmação inválida, origem repetida, pesquisas limitadas inclusive após retomada e incerteza após esgotar buscas.
- [x] Implementar studio/creation_context.py e studio/creation_research.py; integrar snapshot, pesquisa, roteiro e retomada de projetos antigos.
- [x] Atualizar prompts, rotas e interface para remover decisões sobre quantidade de fontes; adaptar os testes existentes ao novo contrato.
- [x] Rodar testes específicos, suíte completa e revisar o diff; medir redução com o documento real sem modificar o projeto do usuário.

## Verificação e riscos

Testes usam serviços simulados, nunca chaves reais. Verificar revisão vinculada às fontes e ao documento atual, falhas sem aprovação implícita, catálogo sem perda e contexto sem créditos enormes. Não deletar arquivos nem reiniciar a produção real. Trabalhar na branch develop existente para entregar a alteração no checkout solicitado; preservar arquivos não rastreados de outras tarefas.

## Registro de execução

Suíte anterior: todos os testes passaram. Testes novos foram executados antes e depois das mudanças. Revisão independente identificou e corrigiu invalidação de roteiro antigo, tentativas de busca indisponíveis, orçamento agregado de contexto e retomada de revisões interrompidas. O roteiro guarda a revisão das evidências de que depende. Seleção de fontes limitada a 100 mil caracteres e 32 registros, com trechos priorizados pelo assunto e lacunas; mídia limitada a 24 opções mais itens já selecionados. Acervo original preservado. Comparação somente de leitura no exemplo real: 810.027 para 96.800 caracteres (88,0%). Verificação final: python tests/run.py e testes da interface.

Resultado final: suíte completa passou antes e após a mudança; 15 testes específicos novos, 30 testes de fluxo, 6 de trechos de vídeo e verificações de interface passaram. git diff --check sem erros. Nenhuma geração paga ou alteração no acervo real foi executada.
