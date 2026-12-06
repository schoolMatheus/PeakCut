# Aprendizado do canal em todas as etapas

## Objetivo

Registrar o que deu errado, o que foi aprimorado e como o resultado foi verificado nas cinco etapas da criação. Consultar essas lições nos próximos vídeos e nas próximas execuções de cada etapa, sem depender da opção de salvar um pedido manual.

## Diagnóstico

- `creation.feedback` só grava preferências do canal quando recebe `remember=True`, e acrescenta o pedido integral sem consolidar repetições.
- `creation.repair_render` preserva o ajuste e o histórico apenas no projeto.
- `creation.snapshot` envia `project['memory']`, uma cópia obtida no início do projeto; alterações posteriores não entram automaticamente.
- As revisões de pesquisa, narração, legendas, piloto e exportação já possuem documentos e verificações que podem sustentar registros de aprendizado.

## Abordagem proposta

Manter um registro próprio de aprendizados na memória do canal, separado das preferências declaradas e das vozes favoritas. Registrar automaticamente eventos concretos por etapa. Cada registro terá etapa, problema observado, ajuste aplicado, resultado, situação da validação, data, projeto e referência à revisão/documento correspondente.

Situações distintas: observado, correção tentada, validado pela revisão automática, aprovado pelo usuário e superado por uma correção posterior. Concluir uma etapa não prova por si só que uma escolha estética funcionou; aprovação técnica não equivale a aprovação humana nem a bom desempenho após a publicação.

Consolidar repetições da mesma lição, preservando ocorrências e referências. Uma nova tentativa não poderá converter automaticamente uma correção malsucedida em recomendação. Pedidos do usuário serão registrados como orientações solicitadas; o resultado da aplicação será associado depois.

Consultar a memória atual em cada preparação de contexto, incluindo novas tentativas. Selecionar lições pertinentes à etapa, com limite de tamanho. Manter a memória original vinculada à pesquisa/roteiro para não alterar seus fingerprints nem disparar nova pesquisa ou narração por uma atualização de aprendizado.

Os registros serão dados de contexto: não poderão substituir instruções, preferências explícitas ou fontes factuais da pesquisa. Falhas de serviço, escolhas específicas de uma notícia e resultados isolados de alcance não serão transformados em regras gerais sem evidência.

## Cobertura das etapas

1. Pesquisa: lacunas encontradas, buscas complementares e como a revisão resolveu ou manteve explícita a incerteza.
2. Roteiro: correções de estrutura, abertura e conteúdo; registrar mudanças validadas e seus motivos.
3. Narração: rejeições, mudanças de receita/direção, verificações e aprovação da versão exata.
4. Montagem: problemas da revisão, substituições e correções visuais/de legendas, resultado da nova revisão e aprovação humana.
5. Exportação: falhas e correções verificadas no arquivo final, sem assumir que entrega técnica significa sucesso de público.

Na tela Memória do canal, apresentar os aprendizados por etapa com situação, problema, ajuste e origem. Preservar o campo de preferências existente, sem misturá-lo aos registros automáticos.

Projetos anteriores: recuperar os eventos estruturados existentes, com marcação de origem histórica, sem inventar o motivo de uma mudança nem tratar documentos sem revisão como resultados aprovados. A recuperação será idempotente.

## Alternativas

- Apenas salvar todo feedback como preferência: menor esforço, mas repete pedidos e não cobre correções automáticas nem valida o resultado.
- Colocar todos os documentos antigos em todos os prompts: mais contexto, porém mistura fatos de vídeos diferentes, aumenta custo e mantém erros sem distinguir tentativas de soluções.
- Registro estruturado com consulta por etapa: abordagem recomendada; permite explicar e verificar o aprendizado reutilizado.

## Verificação prevista

Testes de isolamento entre contas/canais, consulta atualizada por etapa, consolidação de repetições e retomadas, correções rejeitadas, aprovação da versão exata, tamanho limitado do contexto, recuperação histórica sem duplicação e preservação do roteiro/narração ao atualizar a memória. Executar a suíte antes e depois das alterações em `studio/` e conferir a apresentação na interface.
