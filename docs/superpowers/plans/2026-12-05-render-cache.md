# Renderização com reaproveitamento por etapa

Aplicar o pedido de otimização mantendo Python, qualidade, narração e tempos.
O cache atual só cobre proxies e o bundle por projeto; a composição e a mistura
de áudio ainda se repetem. Armazenar vídeo visual e PCM misturado por projeto,
com chaves por conteúdo, etapa, versão dos motores, código e resolução relevante.
Alterações em legendas ASS não invalidam os quadros sem legenda nem o áudio.
Legendas segmentadas desenhadas pelo navegador fazem parte da chave visual.

O bundle contém apenas código público da aplicação: pode ser compartilhado entre
projetos com o mesmo hash de templates. Mídias e propriedades continuam privadas.
Arquivos reutilizados terão recibo de SHA-256 e publicação atômica. Cache corrompido
é tratado como ausente; cancelamento nunca publica arquivo parcial. Manter a
verificação final completa e os testes de ordem dos quadros e precisão de áudio.

Alternativas: navegador persistente aumenta o risco de mistura de projetos e não
é necessário para este ganho; reduzir qualidade ou desligar verificações não faz
parte do pedido. Não mudar os encoders nem a concorrência sem medição própria.

- [x] Suíte antes das mudanças e testes novos inicialmente falhando.
- [x] Implementar chaves, recibos e publicação de cache em Python.
- [x] Reaproveitar visual, áudio e bundle; registrar acertos no manifesto.
- [x] Verificar invalidação por mídia, cortes, áudio, legendas, resolução e código.
- [x] Medir cold/warm e troca de legenda com e sem cache, incluindo subprocessos.
- [x] Comparar quadros/áudio e rodar a suíte completa após as mudanças.
- [x] Revisão independente e relatório com tempo, CPU e RAM.

Executar no checkout atual, sem alterações rastreadas preexistentes. Usar dados
temporários e amostras sintéticas de vídeo em movimento, sem serviços pagos.
