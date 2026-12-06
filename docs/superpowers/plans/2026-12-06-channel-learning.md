# Aprendizado por etapa — plano de implementação

**Objetivo:** implementar o desenho aprovado em `docs/superpowers/research-learning-design.md`.

**Arquitetura:** módulo `studio/creation_learning.py` registra ocorrências no projeto e consolida o índice privado do canal. O fluxo registra problemas, ajustes e validações vinculados à versão. A preparação de contexto consulta o índice atual por etapa, sem alterar a memória vinculada à pesquisa. A interface apresenta lições e evidências separadamente das preferências.

**Execução:** nesta sessão, conforme autorização para implementar.

- [x] Testar persistência, consolidação, situações de validação, consulta atual, recuperação histórica e isolamento entre canais/contas.
- [x] Implementar registros, validação por versão, consulta limitada e recuperação idempotente.
- [x] Integrar revisões documentais, pesquisa, roteiro, narração, montagem e exportação; não considerar tentativas como soluções comprovadas.
- [x] Apresentar registros por etapa, situação e origem na memória do canal; testar a interface.
- [x] Executar testes específicos, a suíte completa antes/depois e conferir diferenças e apresentação.

**Restrições:** não refazer pesquisa ou narração por atualização de memória; não misturar fatos de vídeos anteriores com evidências atuais; não inferir eficácia de público a partir de revisão técnica; preservar arquivos, preferências, aprovações e isolamento existentes.

**Revisão:** verificar repetição após retomadas, atualização concorrente de preferências, aprovação de versões antigas, dados não confiáveis nos prompts e crescimento do contexto. Ocorrências originais ficam no projeto; o índice do canal é consolidado e a seleção enviada ao modelo é limitada.

## Validação e ativação

Suíte completa passou; 13 testes de aprendizado e testes de interface passaram. Conferência visual realizada em servidor temporário isolado. Após autorização explícita do usuário, o servidor principal foi reiniciado. Saúde confirmada e 25 aprendizados do GotyGames recuperados e conferidos na interface. Projeto preservado como pending na etapa 4.
