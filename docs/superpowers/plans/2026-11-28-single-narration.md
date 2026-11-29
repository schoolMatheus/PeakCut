# Narração integral em uma requisição

Pedido aprovado: usar uma só voz em uma única requisição de síntese para o texto inteiro.

- Trocar as sínteses por fala por uma tomada integral com receita e recibo de uma requisição.
- Apresentar o arquivo original como prévia; refazer somente a tomada inteira quando solicitado.
- Preservar o áudio ao retomar e parar diante de resultado incerto, sem repetição automática.
- Alinhar cenas e legendas ao áudio reconhecido; manter uma única faixa contínua na timeline 9:16.
- Atualizar os prompts consultados pelo fluxo e testar geração, retomada, aprovação e renderização.
- Gerar uma nova prévia real para o teste científico e aguardar a avaliação humana.

Validação inicial: `python tests/run.py` passou antes das alterações.
Os testes novos reproduziram o problema: duas cenas geravam quatro requisições quando a revisão pedia correção.
