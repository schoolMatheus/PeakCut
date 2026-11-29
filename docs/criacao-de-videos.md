# Criar vídeo

A aba transforma um tema em vídeo vertical 9:16 usando pesquisa pública, documentos
versionados, narração por API e montagem local com FFmpeg e Remotion. Ela não publica no canal.

Abra um canal existente e selecione **Criar vídeo** nas abas do canal. Projetos,
memória e rascunhos ficam vinculados ao canal aberto; não há seletor de canal nessa aba.

O submenu separa Novo vídeo, Projetos, Memória do canal e Pesquisa, voz e revisão.
A barra linear mostra o avanço do projeto selecionado por etapas, com a porcentagem
baseada nas fontes consultadas, falas revisadas e eventos do render. Cada etapa ocupa
20% do fluxo; a barra não estima tempo restante. A revisão humana do piloto fica em
80%, e 100% exige a exportação final verificada. Refazer uma etapa pode reduzir o avanço.

## Revisões antes do piloto

Novos projetos oferecem revisão de narração e de legendas, ambas habilitadas por padrão.
A etapa 3 apresenta o áudio integral real, com suas pausas. O usuário pode aprovar,
pedir uma nova tomada com a mesma receita ou editar o JSON e escolher outra voz favorita.
Salvar a voz aprovada guarda serviço, modelo, voz, velocidade, direção, controles JSON
suportados, diretrizes usadas por fala e uma referência à amostra. Chaves ficam separadas.
Receitas de modelos generativos podem produzir variações mesmo com os mesmos ajustes.

Após a aprovação da narração, a etapa 4 apresenta um trecho curto em 9:16 e uma imagem
com o estilo de legenda escolhido. Bounce, Hype e Clean usam os mesmos templates ASS
de Estilo de legenda, tanto na prévia quanto na exportação. As palavras têm tempos
obtidos por reconhecimento da fala real, com cache por áudio; divergências são informadas.
O primeiro uso do idioma pode baixar o modelo de transcrição já utilizado pelo PeakCut.
Somente a aprovação da prévia correspondente permite montar o piloto completo quando
a revisão está habilitada. Mudar áudio, receita, estilo ou mídias invalida a aprovação relevante.
Projetos antigos mantêm seu fluxo até o usuário solicitar uma nova revisão.

O JSON aceita somente controles suportados pelo serviço escolhido. Campos não aplicáveis,
credenciais, cabeçalhos, URLs ou substituições do texto narrado são recusados.

As diretrizes de edição foram atualizadas para **FFmpeg + Remotion**, com timeline
JSON validada com Pydantic no Python e composição visual `PeakCutVertical` no
projeto `my-video/`. FFmpeg prepara as mídias, mixa o áudio e finaliza o MP4.
O contrato, a divisão de tarefas e os critérios de integração estão em
[Diretrizes de edição FFmpeg/Remotion](edicao-ffmpeg-remotion.md).

## Configuração

Em Pesquisa, voz e revisão, selecione SerpAPI, Tavily ou Scrape.do em Serviço de busca
e salve a chave correspondente. Cada serviço mantém sua própria chave; trocar de
serviço não transfere a credencial anterior. Campo vazio preserva a chave daquele
serviço. A chave antiga do SerpAPI é migrada automaticamente. Os resultados em cache
ficam separados por serviço. No Scrape.do, imagens vêm dos resultados inline quando
disponíveis; a pesquisa continua consultando páginas e outros acervos para obter mídias.
No modo local, as variáveis `PEAKCUT_SERPAPI_KEY`, `PEAKCUT_TAVILY_KEY` e
`PEAKCUT_SCRAPEDO_KEY` também aceitam o sufixo `_FILE`. `PEAKCUT_SEARCH_KEY` continua
valendo para SerpAPI. Essas variáveis não são copiadas para as configurações salvas.

Na instalação, execute `npm ci` e `npm exec remotion browser ensure` dentro de
`my-video/`, usando uma versão de Node compatível com seu `package.json`. O navegador
de renderização é instalado nessa preparação; um render não tenta baixá-lo.
O backend Python precisa das dependências de `requirements.txt` e de FFmpeg/FFprobe.
Não é necessário manter o Remotion Studio aberto.

1. Configure a IA de texto nas configurações gerais do PeakCut.
2. Em **Configurações → IA → Narração do vídeo**, configure a chave específica de
   ElevenLabs, OpenAI ou Gemini / Google AI Studio, o modelo e a voz. Isso não altera a assinatura ou API
   selecionada para a IA de texto.
3. Abra **Criar vídeo → Pesquisa, voz e revisão** para configurar SerpAPI, consultar
   vozes, ouvir amostras e ajustar a interpretação.
4. Nessa seção da criação, configure uma chave e um modelo Gemini com capacidade
   de analisar áudio e vídeo.
5. Escolha o canal. O sistema propõe um nicho quando há evidências; você confirma
   ou informa o correto. Um canal inacessível não é tratado como vazio.

As chaves de cada usuário ficam em sua área de dados, fora do repositório, e não
entram nos prompts ou documentos. Em modo local, as variáveis documentadas em
`.env.example` também podem fornecer chaves. Ao trocar a empresa que fornece a
voz, configure a chave correspondente; a chave anterior não é reaproveitada.
Deixar o campo de chave vazio mantém a chave salva para o mesmo serviço.
Para narração Gemini em modo local, use `PEAKCUT_CREATION_GEMINI_KEY` ou
`PEAKCUT_CREATION_GEMINI_KEY_FILE`. Essa configuração é separada da chave de
revisão audiovisual. Ao selecionar Gemini pela primeira vez na sessão, os campos
sugerem `gemini-2.5-flash-preview-tts` e `Kore`. Cada serviço mantém seu próprio
rascunho de modelo e voz durante a sessão: ao voltar para ele, os valores
personalizados reaparecem, sem guardar a chave nesse rascunho. Confira um modelo
TTS disponível na sua conta antes de gerar a amostra.

As integrações seguem as documentações de [SerpAPI](https://serpapi.com/search-api),
[ElevenLabs](https://elevenlabs.io/docs/api-reference/text-to-speech/convert),
[OpenAI Speech](https://developers.openai.com/api/reference/python/resources/audio/subresources/speech/methods/create),
[Gemini para narração](https://ai.google.dev/gemini-api/docs/speech-generation)
e [Gemini para vídeo](https://ai.google.dev/gemini-api/docs/video-understanding).
Serviços externos podem cobrar pelo uso. A OpenAI anunciou encerramento dos modelos
legados de Speech em 6 de janeiro de 2027; o adaptador usa `/v1/audio/speech` e exige
um modelo compatível com esse endpoint, não um modelo Realtime.

Direção textual e parâmetros de interpretação dependem do provedor. O adaptador
ElevenLabs não converte automaticamente instruções livres em SSML ou tags faladas.
O adaptador Gemini envia a interpretação em texto livre e a velocidade como
orientação ao modelo; isso não garante um tempo exato nem suporte a SSML.
O documento de narração registra as capacidades aplicadas.

## Instruções e documentos

Antes de cada operação, o backend relê `00 - regras gerais.txt` e o prompt da etapa
na pasta `criacao_de_videos/`, resolvida a partir da instalação. Também lê as revisões
válidas dos Markdown necessários. Os nomes dos arquivos estão no README dessa pasta.

Se um arquivo obrigatório estiver ausente, vazio ou alterado fora do versionamento,
o fluxo para com uma explicação. Não há substituição por um prompt genérico nem
corte silencioso do contexto. Os arquivos em `runs/` registram instruções, hashes e
revisões usados. Alterar um prompt afeta a próxima operação sem reiniciar o servidor.

Os documentos do projeto são dados de entrada, separados das instruções. O roteiro
usa apenas a pesquisa documentada como base factual. Referências do usuário não
limitam a pesquisa; fontes inacessíveis ou sem conteúdo suficiente não são contadas.
Páginas extensas são identificadas como consulta parcial, com cobertura registrada.

## Produção e revisão

### Primeiro acesso e configurações do canal

Ao abrir Criar vídeo em um canal sem perfil concluído, a interface apresenta Configurações de criação.
O cadastro tem três partes: canal/público, referências/voz e edição/padrões. Rascunhos são salvos e podem ser retomados.
O usuário confirma o nicho e informa público, canais ou vídeos de referência, o que gosta neles,
direção de voz e preferências de roteiro/edição. Duração, estilo de legenda e revisões são padrões editáveis por vídeo.
O endpoint de novos projetos também exige o perfil completo; projetos existentes continuam com suas configurações.

A sugestão de voz usa uma amostra real da primeira referência quando o serviço de revisão está configurado e o áudio é acessível.
Se a análise de áudio não puder ser concluída, a sugestão usa a descrição do usuário e texto público, com essa limitação explícita.
O usuário decide adotar a sugestão, pode ouvir uma amostra sintética e salvar uma voz favorita ou a voz do serviço no perfil.
As receitas são salvas sem chaves. O JSON avançado é opcional e permite uma configuração específica por vídeo.
As sugestões consultam `perfil do canal - primeiro acesso.txt` e as regras gerais em cada chamada.
Os padrões do perfil entram na memória copiada para o novo projeto e seguem para a pesquisa e os documentos das etapas.

A pesquisa inclui buscas visuais no YouTube para obter trechos de outros criadores, sem limitar-se ao canal do usuário.
Os candidatos visuais são independentes das fontes factuais: um vídeo sem transcrição pode entrar no catálogo,
mas não conta como referência consultada. As consultas são reaproveitadas nas retomadas e renovadas ao aprofundar a pesquisa.
Roteiro e montagem preferem vídeos relevantes, com imagens e gráficos como complemento.
O documento `04_trechos_utilizados.md` registra os intervalos reais usados na fonte e na timeline, a URL e a autoria disponível.
Ausência de autoria, acesso ou verificação de conteúdo é registrada; nenhuma licença é presumida.

O fluxo pesquisa, cria roteiro, produz a narração inteira em uma única requisição com uma só voz, mede os tempos e monta o piloto
completo em 540×960. A exportação final usa 1080×1920 a 30 fps. O catálogo de edição
inclui recorte/composição, Ken Burns, cortes, fades, crossfade, slide, títulos,
lower thirds, chamadas para ação, comparações, legendas, trilha e efeitos. Legendas
por palavra exigem timestamps reais; o fluxo de voz usa legendas por segmento
quando o provedor não fornece alinhamento. Operações são dados validados, não
comandos livres nem código React gerado por projeto.

Cada tomada de voz usa `single_request_v1`: texto integral, receita única e um arquivo contínuo.
A prévia toca esse próprio arquivo; a montagem usa uma única faixa de narração.
As marcações por fala orientam a interpretação e a sincronização das imagens, sem gerar sínteses separadas.
Uma falha ou resultado incerto não dispara outra síntese automaticamente. Uma nova prévia solicitada pelo usuário
gera outra tomada integral; nenhuma fala é remendada. O limite conservador desta integração é de 4.096 caracteres
para o texto completo: acima disso, a etapa para e pede ajuste, sem dividir em requisições.

A timeline canônica v2 fica no projeto junto aos manifestos do render: mídias,
hashes, templates, versões dos motores, áudio medido e verificações. O backend
converte timelines antigas ao refazer a montagem, preservando os arquivos anteriores.
Um piloto antigo precisa ser refeito com o novo motor antes de aprovar a exportação.
Mudar mídias ou código dos templates/mixagem depois da aprovação exige novo piloto.

As fases de preparação, composição, áudio e verificação atualizam o progresso.
Interromper cancela também os processos de renderização. Erros de timeline/render
podem gerar uma correção automática; falhas persistentes e dependências ausentes
ficam pendentes, sem trocar o motor silenciosamente.

O usuário decide se a pesquisa pode avançar com menos de 20 referências. Na revisão,
envie comentários com trechos e resultados desejados. Comentários ambíguos geram
perguntas. A aprovação se aplica à versão apresentada; refazer invalida a aprovação.

É possível adicionar imagens, vídeos, trilhas e efeitos ao projeto antes de retomar
a montagem. Quando uma mídia pública não puder ser obtida, o sistema tenta alternativas
ou informa a pendência. Ele registra a procedência e as condições de uso encontradas.
Finalidade educativa não é tratada como autorização automática de reutilização.

A revisão automática envia partes reais de áudio/vídeo ao modelo configurado e
registra os intervalos cobertos. Isso se soma à verificação técnica do arquivo e à
revisão humana do piloto, sem prometer que o modelo detecta todos os problemas.
Sem capacidade ou configuração de revisão, a etapa fica pendente.

Interromper preserva o trabalho. Após reiniciar o servidor, retome explicitamente;
arquivos válidos de narração são reutilizados pelo conteúdo e pelas configurações.
Documentos e renders anteriores permanecem no projeto.

## Desempenho e testes

O projeto registra tempos e consumo de CPU por operação. Funções dedicadas em Rust
podem substituir gargalos locais comprovados, mantendo os contratos. A codificação
já é executada pelo FFmpeg; atrasos de rede ou de API não justificam migrar Python.

`python tests/run.py` inclui os testes do fluxo. Eles usam serviços simulados e
mídias locais, sem chaves pagas. Isso não comprova disponibilidade ou qualidade de
uma conta externa específica; uma produção real requer os serviços configurados.
