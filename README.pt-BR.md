# tibia-vod-reader

*[Read in English](README.md)*

Lê um vídeo gravado de Tibia e escreve em forma de dados o que está na tela: criaturas e jogadores com a casa e a vida,
vida e mana do personagem, magias, recargas, quantidade de itens, itens vestidos, posição no mapa, chat e os painéis de hunt.

O programa encontra as partes da tela sozinho. Não é preciso marcar nada, e não importa onde o streamer colocou os painéis,
a webcam ou as faixas, nem se o vídeo é 720p ou 1080p.

Ele só lê arquivos de vídeo. Não toca no jogo, na memória do jogo, no mouse nem no teclado.

## Instalação

### Windows, pronto para usar

Baixe o arquivo zip do [release mais recente](../../releases/latest), extraia e abra o
`tibia-vod-gui.exe`. O Python, o ffmpeg e o yt-dlp já estão dentro. O programa não é assinado, então o Windows pode mostrar um
aviso na primeira vez: **Mais informações** e depois **Executar assim mesmo**. A pasta também tem o `tibia-vod.exe`, o programa
de linha de comando.

### Com Python

É preciso ter [Python](https://www.python.org/) 3.10 ou mais novo e o [ffmpeg](https://ffmpeg.org/) no `PATH`.

Baixe este repositório e, na pasta dele, rode:

```
pip install .
pip install yt-dlp          # só para ler direto de um endereço da Twitch ou do YouTube
```

O cliente escreve os textos em Verdana Bold. Windows e macOS já têm essa fonte. No Linux, instale-a (pacote
`ttf-mscorefonts-installer`) ou indique o arquivo na variável `TIBIA_VOD_FONT`.

## Uso

### Janela

```
tibia-vod gui
```

![A janela](docs/window.png)

Escolha um arquivo de vídeo ou cole um endereço, informe o trecho e aperte **Conferir a tela** para ver o que foi achado ou
**Ler o vídeo** para gravar o resultado. A janela tem português e inglês e mostra um resumo curto no fim. O `tibia-vod-gui`
abre sem o console. Ela tem as opções mais usadas; a linha de comando tem todas. No Linux é preciso o pacote `python3-tk`.

Se uma parte ficou no lugar errado, escolha qual na lista e desenhe uma caixa em volta do lugar certo na imagem. O programa
acha a borda exata perto da sua caixa. Uma parte que não aparece no vídeo pode ser marcada como **Não está na tela**, e
**Desfazer** volta a última correção. Depois, **Ler o vídeo** usa as partes corrigidas.

### Linha de comando

Um comando faz tudo:

```
tibia-vod run minha_hunt.mp4
```

O resultado é `minha_hunt.jsonl`, com um objeto JSON por linha. Para ler um trecho de um vídeo online:

```
tibia-vod run https://www.twitch.tv/videos/123456789 --start 1:18:00 --end 1:30:00
```

Para conferir o layout antes, e corrigir à mão se algo estiver errado:

```
tibia-vod layout minha_hunt.mp4       # escreve minha_hunt.layout.json e uma imagem com as partes desenhadas
tibia-vod fix minha_hunt.mp4 --layout minha_hunt.layout.json --part minimap --box 1750,0,1865,120
tibia-vod read minha_hunt.mp4 --layout minha_hunt.layout.json
```

O `fix` só precisa de uma caixa perto da parte (esquerda, topo, direita, base, em pixels do vídeo) e acha a borda exata.
`--none` marca uma parte que não está no vídeo, e `--exact` usa a caixa como ela é.

Opções úteis: `--fps 2` (quadros lidos por segundo), `-j 4` (processos), `--me "Nome"` (o seu personagem, quando não for
encontrado), `--names "Nome Um,Nome Dois"` (jogadores que devem ser conhecidos), `--no-client`. `tibia-vod run -h` mostra
todas.

### Com o seu cliente de Tibia

Se o Tibia estiver instalado no computador, o programa lê duas coisas dele enquanto roda: a lista de nomes das criaturas e o
minimapa que você explorou. A posição no mapa depende do segundo. Nada é copiado, e nada do jogo está neste repositório. Sem
o cliente, os nomes são aprendidos no próprio vídeo e a posição não fica disponível.

## Saída

```json
{"type": "frame", "t": 12.5, "self": {"hp": 7152, "hp_pct": 100.0, "mana": 39263, "mana_pct": 96.7, "conf": 0.82},
 "position": {"x": 32200, "y": 31850, "z": 7, "conf": 0.86},
 "creatures": [{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99}]}
{"type": "cast", "t": 13.0, "who": "Some Druid", "spell": "exevo gran mas frigo", "x": 0, "y": 0, "conf": 0.97}
{"type": "amount", "t": 13.5, "bar": 2, "slot": 5, "from": 864, "to": 863}
```

`x` e `y` são casas a partir do próprio personagem. Todo valor tem uma confiança, uma parte que não está na tela não gera
registro, e um valor que não pôde ser lido é `null`. Todos os campos estão em [docs/FORMAT.md](docs/FORMAT.md) (em inglês).

```python
import json
linhas = [json.loads(l) for l in open('minha_hunt.jsonl', encoding='utf-8')]
magias = [r for r in linhas if r['type'] == 'cast' and r['conf'] > .6]
```

## Precisão

Todos os números vêm de comparações feitas por programa, menos a conferência do layout, que foi feita a olho em uma imagem por
vídeo.

### Achar as partes da tela

17 vídeos de 13 canais que não foram usados durante o desenvolvimento (6 deles em 720p). A maioria tem webcam, banners, barras de
doação e QR codes por cima. As quatro primeiras colunas são a **primeira execução**, antes de qualquer correção.

| Parte | Certa | Lugar errado | Não achada | "Não disponível" correto | Depois das correções: certa / errada / não achada |
|---|---|---|---|---|---|
| Janela do jogo e grade 15 x 11 | 15 | 1 | 1 | 0 | 16 / 1 / 0 |
| Vida e mana próprias | 16 | 0 | 1 | 0 | 17 / 0 / 0 |
| Minimapa | 10 | 2 | 0 | 5 | 10 / 0 / 0 |
| Equipamento | 13 | 1 | 3 | 0 | 13 / 2 / 2 |
| Lista da party | 10 | 0 | 1 | 6 | 10 / 0 / 1 |
| Battle list | 3 | 8 | 1 | 5 | 5 / 0 / 0 |
| Chat | 5 | 0 | 4 | 8 | 5 / 0 / 4 |
| Ícones de recarga | 3 | 3 | 1 | 10 | 3 / 0 / 3 |

Nos 7 vídeos sem minimapa certo, o cliente é modificado e tem um mapa largo, que o programa não atende.

Barras de ação: 22 de 27 achadas na primeira execução. Um vídeo de outro jogo não gerou layout, como deveria.

Os erros da primeira execução serviram para corrigir o programa, portanto a última coluna não é um teste independente. Um dos
17 vídeos parou o programa na primeira execução por um defeito na borda de cima da imagem; ele foi contado depois desse conserto.

### Ler os valores

Comparação com um registro das mesmas hunts, feito por outro programa: hunts de 5 jogadores, grupos grandes de monstros, muitos
efeitos. São vídeos difíceis. As duas primeiras colunas são **independentes**: um canal e um dia que não foram usados durante o
desenvolvimento, lidos uma única vez, com os nomes achados pelo programa. As outras três foram usadas durante o trabalho.

| Item | Canal novo, 1920 x 1080, 6 Mbit/s | Dia novo, 1920 x 1010, 8 Mbit/s | A, 1920 x 1010, 8 Mbit/s | B, 1920 x 1010, 8 Mbit/s | B, 1368 x 720, 3 Mbit/s |
|---|---|---|---|---|---|
| Posição própria, parado: casa exata | 98 % (47) | 95 % (64) | (1) | (1) | (1) |
| Posição própria, tudo: exata / até 1 casa de erro | 66 % / 97 % (179) | 65 % / 94 % (186) | (1) / 87 % (121) | (1) / 85 % (124) | (1) / 81 % (129) |
| Membros da party na imagem: achados | 94 % (608) | 95 % (626) | 97 % (408) | 93 % (401) | 50 % (420) |
| Membro da party, parado: casa exata | 87 % (104) | 93 % (122) | 93 % (60) | 85 % (46) | 71 % (28) |
| Membro da party, tudo: exata / até 1 casa de erro | 54 % / 92 % | 56 % / 90 % | 54 % / 86 % | 50 % / 84 % | 43 % / 71 % |
| Membro da party: vida, erro mediano | 1,0 (71) | 1,0 (96) | 2,0 (47) | 1,0 (38) | 4,5 (16) |
| Vida própria, erro mediano | 1,1 (47) | 0,2 (65) | 0,7 (36) | 0,6 (28) | 1,0 (28) |
| Monstros: achados / certos | 69 % / 84 % (1749) | 66 % / 88 % (1814) | 71 % / 83 % (1150) | 67 % / 76 % (1000) | 31 % / 80 % (1044) |
| Monstro: casa exata / vida, erro mediano | 60 % / 2 | 59 % / 1 | 62 % / 1 | 57 % / 2 | 62 % / 4 |
| Magias próprias: achadas / certas | (2) | (2) | 95 % / 99 % (198) | 93 % / 99 % (139) | 91 % / 99 % (139) |
| Magias próprias: atraso mediano | (2) | (2) | 0,2 s | 0,3 s | 0,3 s |

O número de amostras está entre parênteses. Cada vídeo tem 240 s, e o A tem 351 s. A vida está em pontos percentuais.

* *Parado*: a criatura e o personagem não se mexiam naquele momento. Nos outros momentos o registro e o vídeo não estão
  exatamente no mesmo instante, e uma parte do erro não é da leitura. A diferença constante de tempo entre um vídeo e o registro
  não é conhecida: foi usado o valor que encaixa melhor.
* *Achados*: parte dos itens reais que o programa entrega. *Certos*: parte dos itens entregues que é verdadeira. Um monstro está
  certo quando o registro tem o mesmo tipo de monstro a no máximo 1 casa.
* (1) O minimapa estava um nível afastado. Um pixel do mapa vale duas casas ali, então a casa exata não é possível.
* (2) O registro desses vídeos não tem magias. Nos outros, uma magia está certa quando o registro tem as mesmas palavras a no
  máximo 1,6 s. O registro deles perde muitas magias, por isso "certas" só é contado nos momentos sem buraco no registro (170,
  112 e 111 magias). No tempo todo, só 52 % a 56 % das magias lidas estão no registro.

Não medidos: itens vestidos, painéis de hunt, texto do chat e contagem de itens. As contagens pareceram certas em uma
conferência a olho em 1080p.

### Velocidade

Ler 2 quadros por segundo com 4 processos leva mais ou menos o tempo do vídeo: 240 s de vídeo em 1080p levaram
de 182 s a 225 s, e 240 s em 720p levaram 291 s. Isso inclui de 1 a 2 minutos no início para achar o layout e os nomes. Foi
medido em prioridade baixa, nos núcleos de eficiência de um processador de mesa, com outros programas rodando. Não usa placa de
vídeo.

## O que não funciona

* **720p.** Letras de 11 pixels viram 7 pixels. Posição, vida própria e magias próprias continuam funcionando. Metade das
  criaturas lidas em 1080p se perde, as contagens de itens não ficam disponíveis e um nome pode sair com uma letra trocada
  (informe os nomes com `--names`). Baixe em 1080p quando puder.
* **Aglomeração.** Nomes que se cobrem não são lidos. Uma criatura que não está na saída ainda pode estar na tela.
* **Magias de outros jogadores** só são lidas quando o jogo mostra o texto delas. Muita gente desliga essa opção.
* **Personagem parado.** A janela do jogo é achada porque a imagem se mexe. Se o personagem não anda no trecho inteiro, a
  janela do jogo pode não ser achada, ou outra janela que se mexe por cima do jogo pode ser tomada por ela. Leia um trecho
  maior, ou desenhe você a janela do jogo.
* **Equipamento em clientes modificados.** As casas podem não ser achadas, ou casas vazias da barra de ação podem ser tomadas por
  elas (2 de 17 vídeos). Olhe a imagem que `tibia-vod layout` grava e corrija com `tibia-vod fix` ou na janela.
* **Sem o seu cliente**, os nomes das criaturas são aprendidos só pelo vídeo. Alguns podem sair cortados ou errados.
* **Clientes modificados com mapa largo** ("Map View" ocupando toda a lateral): não há posição. O mapa não é achado, ou sai
  uma caixa pequena no lugar errado. Marque o minimapa como fora da tela.
* **Posição** exige minimapa visível e os arquivos de mapa do seu próprio cliente. Áreas que você não explorou ficam sem
  posição. Com o minimapa afastado, um pixel do mapa vale duas ou quatro casas.
* **Ícones de recarga** são a parte que mais falha, principalmente sob sobreposições e abaixo de 1080p.
* **Vida e mana só em arcos** em volta do personagem: não são lidas. É preciso ter uma barra normal visível.
* **Jogadores fora da party** em vídeo 720p ficam sem nome quando a lista do cliente é usada.
* **Itens vestidos e painéis de hunt** são lidos, mas o erro não foi medido: os dados de referência não têm esses eventos.
* Só letras latinas. Só foi testado o cliente com painéis cinza (versão 13 em diante).

## Como funciona

1. Quadros do vídeo inteiro são comparados para achar onde a cena muda, e o layout é procurado uma vez em cada cena. A janela
   do jogo é o retângulo que contém 15 x 11 casas quadradas. As outras partes são achadas pelas molduras, títulos e textos,
   na escala do cliente, que é medida pelas letras.
2. Os nomes de jogadores e criaturas são juntados das etiquetas, da lista da party e da battle list.
3. Os quadros são lidos duas vezes por segundo. O texto é lido com as letras da própria fonte, e não com um modelo treinado.
4. Os quadros são ligados entre si: cada criatura recebe um número que não muda, o movimento da câmera é descontado e cada
   texto de magia conta uma vez só.

## Testes

```
pip install .[test]
pytest
```

Os testes desenham pequenas imagens artificiais, por isso não há imagem do jogo neste repositório.

## Licença e créditos

[MIT](LICENSE).

O programa usa [OpenCV](https://opencv.org/) (Apache 2.0), [NumPy](https://numpy.org/) (BSD) e
[Pillow](https://python-pillow.org/) (MIT-CMU). O ffmpeg e o yt-dlp são chamados como programas separados e não vêm junto.
As palavras e recargas das magias são fatos da biblioteca pública de magias do jogo.

Tibia é marca registrada da CipSoft GmbH. Este projeto não é feito, mantido nem aprovado pela CipSoft. Os vídeos pertencem a
quem os fez: peça autorização antes de publicar dados ou imagens do vídeo de outra pessoa.
