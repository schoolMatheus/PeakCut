# Correções na revisão das legendas

Objetivo: corrigir o texto e a aparência das legendas antes do piloto, reutilizando
o editor de estilo personalizado existente, e exigir aprovação da nova prévia.

Contrato entre as partes:

- `project.caption_appearance`: opcional, `{ink, accent, outline, size, y}`;
  cores `#RRGGBB`, tamanho 50–200 e posição vertical normalizada 0.1–0.9.
- A timeline antiga carrega `caption_appearance`, a canônica usa
  `format.captionAppearance`; Python e Node validam o mesmo contrato.
- `project.caption_overrides`: mapa por ID da cena com `audio_sha256`,
  `source_words_sha256` e `words` (`w`, `s`, `e`). Só o texto pode mudar;
  o reconhecimento original e seus tempos devem continuar correspondendo.
- `caption_alignment.source_words_sha256` identifica as palavras originais.
- `caption_preview_target`: `{scene_id, word_index}` para a prévia mostrar
  o trecho corrigido, com o áudio correspondente do mestre original.
- `preview_captions` recebe `style` e `appearance` opcional (null restaura o padrão).
- `correct_captions` recebe `sha256`, `style` e `text`; entra na fila existente,
  usa a IA global e aceita substituições de texto e ajustes de camadas existentes,
  sem mudar voz. `visual_edits` identifica cena, índice da camada, texto original
  e operação `move` (x/y normalizados) ou `remove`, validando contra a prévia.

Trabalho:

- [ ] Aparência, aplicação persistente de correções e prévia do trecho corrigido.
- [ ] Reutilização do modal de estilo e pedido de correção no painel de legendas.
- [ ] Fila, validação de resposta da IA, preservação de estado e aprovação por hash.
- [ ] Testes específicos, suíte completa, revisão de código e verificação na tela.

Decisão de escopo atualizada: aparência é editada no componente já existente;
o pedido à IA também pode mover ou remover caixas/textos da cena que cobrem
a legenda. A narração aprovada e suas mídias são preservadas.
