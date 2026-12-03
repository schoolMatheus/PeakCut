# Revisão com a IA global

Objetivo: usar por padrão a IA das configurações gerais, por assinatura ou API,
e permitir um serviço separado de revisão sem exigir Gemini.

Decisões: manter a integração global existente. Gemini recebe mídia diretamente;
outros serviços recebem transcrição real e medições do áudio, e imagens amostradas
quando há vídeo. Os relatórios devem identificar o alcance da análise, sem alegar
que um modelo de texto ouviu timbre ou verificou todos os quadros.

- [x] Testar a escolha global sem chave de revisão, credenciais isoladas,
  serviço alternativo, falhas de reconhecimento e identidade do cache.
- [x] Acrescentar preparação de evidências reais e encaminhamento em studio/ai.py;
  usar essa escolha no fluxo de criação e guardar o método no relatório.
- [x] Exibir IA global como padrão, campos opcionais por serviço e instruções
  de pausa compatíveis com a escolha. Preservar o projeto ao configurar.
- [x] Rodar os testes afetados, a suíte do projeto e conferir a tela.

Cuidados: não enviar chave de um serviço a outro, não reutilizar revisão de outro
modelo ou endpoint, não inventar transcrição, não ressintetizar voz ao retomar,
e não alterar a seleção global quando um serviço separado for salvo.
