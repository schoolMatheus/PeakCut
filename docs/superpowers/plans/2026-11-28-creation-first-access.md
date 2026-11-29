# Configurações de criação e primeiro acesso

**Goal:** preparar o perfil de criação de cada canal antes de permitir novos vídeos.

**Architecture:** perfil versionado na memória do canal, com rascunho retomável e conclusão explícita.
Uma interface de três passos reúne nicho confirmado, público, canais/vídeos de referência, direção de voz,
roteirização, edição e padrões de revisão. Configurações existentes de serviços e chaves continuam separadas.

**Tech Stack:** Python/FastAPI, HTML/CSS/JavaScript sem build, TTS e IA já conectados.

- [x] Validar e persistir rascunho/perfil completo com isolamento por usuário e canal; bloquear somente novos projetos sem perfil.
- [x] Herdar direção de voz e padrões do canal sem alterar projetos em andamento; JSON avançado continua opcional.
- [x] Sugerir nicho e voz usando os prompts da pasta; registrar exatamente o que foi consultado e ouvido.
- [x] Permitir amostra de voz sem criar vídeo e sem salvar chaves no perfil.
- [x] Implementar primeiro acesso automático e aba Configurações de criação, com retorno aos rascunhos.
- [x] Atualizar diretrizes e verificar APIs, defaults, aprovações, falhas de serviço e troca de canal durante chamadas.
- [x] Executar a suíte antes/depois e conferir a interface com dados isolados.

**Review focus:** dados incompletos não podem concluir o perfil; referências não substituem evidência factual;
análise textual não pode alegar ouvir voz; configuração de um canal não pode alterar outro;
atualizar perfil não pode invalidar projetos existentes; serviços indisponíveis não podem apagar rascunhos.

Validação concluída: suíte completa antes/depois aprovada; seis verificações de interface aprovadas; cadastro completo e retomada conferidos no navegador com dados isolados; análise real de 30 segundos de referência e amostra Gemini/Kore verificadas. Nenhum perfil de canal real foi preenchido automaticamente.
