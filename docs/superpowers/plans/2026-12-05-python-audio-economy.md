# Áudio em blocos e transcrição econômica

Objetivo: aplicar em Python as duas melhorias autorizadas após a medição.

Decisão: calcular o RMS de janelas de 50 ms em blocos de dez minutos, mantendo
a seleção atual dos cortes. O vetor pequeno de RMS continua cobrindo todo o áudio.
Criar `PEAKCUT_ASR_ECONOMY=1`, que limita o padrão a uma cópia por idioma,
preservando as threads e a precedência de `PEAKCUT_ASR_COPIES` explícito.
Manter o padrão das instalações existentes; ativar o modo no `.env` local após validar.
Não adicionar painel ou alterar transcrição remota, narração ou renderização.

Alternativas: reescrever em Rust não se justifica pelas medições; reduzir também
as threads economiza CPU, mas foi mais lento e não é necessário para economizar RAM.

- [x] Rodar a suíte antes das mudanças.
- [x] Testar equivalência dos cortes, limites de memória e configurações do modo.
- [x] Confirmar falhas dos testes novos antes de implementar.
- [x] Implementar em `studio/transcribe.py`; documentar em `.env.example`.
- [x] Incluir o teste no executor e rodar a suíte após a mudança.
- [x] Repetir medições sem mudar as amostras, comparar com os registros anteriores.
- [x] Ativar localmente, revisar o diff e registrar os resultados.

Verificação: dados temporários, sem serviços pagos. CPU normalizada por oito
processadores lógicos, RSS amostrado incluindo subprocessos; registrar limitações.
Trabalhar no checkout atual, que não tem alterações rastreadas, para manter os
mesmos modelos, dependências e caminhos do benchmark anterior.
