# tibia-vod-reader

*[Read in English](README.md)*

Lê um vídeo gravado de Tibia e escreve em forma de dados o que está na tela: criaturas e jogadores com a casa e a vida,
vida e mana do personagem, magias, recargas, quantidade de itens, itens vestidos, posição no mapa, chat e os painéis de hunt.

O programa encontra as partes da tela sozinho. Não é preciso marcar nada, e não importa onde o streamer colocou os painéis,
a webcam ou as faixas, nem se o vídeo é 720p ou 1080p.

A partir desses dados, `tibia-vod analyse` faz um relatório da hunt: magias, vida, paradas, voltas e XP por hora. `tibia-vod tables`
grava os dados em tabelas, para uma planilha, para as suas próprias perguntas ou para treinar um modelo.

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

**Analisar** faz do resultado uma página com tabelas e gráficos e abre no navegador. Quando não há resultado para o vídeo que
está nos campos, ele pede um arquivo; escolha mais de um para comparar. **Tabelas** grava o resultado em arquivos CSV em uma pasta
e abre a pasta.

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

Opções úteis: `--fps 2` (quadros lidos por segundo; 5 leva mais ou menos o dobro do tempo), `-j 4` (processos), `--me "Nome"` (o
seu personagem, quando não for encontrado), `--names "Nome Um,Nome Dois"` (jogadores que devem ser conhecidos), `--no-client`.
`tibia-vod run -h` mostra todas.

`--vocabulary ARQUIVO` usa exatamente os nomes desse arquivo e não aprende nenhum. O arquivo é um JSON com `me`, `players` e
`monsters`, ou outro arquivo de saída. `--official yes|no` grava no arquivo se era o jogo oficial; sem essa opção, o valor é null.

`--numbers` lê também os números flutuantes da janela do jogo: dano, cura, mana e experiência. Essa parte é **experimental** e
fica desligada sem a opção. A leitura fica cerca de 22 a 27 % mais lenta (4 vídeos, sem contar a decodificação). De 114 números de
11 canais, 109 estavam certos (96 %, conferidos a olho), e em uma segunda conferência com 3 outras imagens, 32 de 36. Números
em vermelho (dano físico e de morte) não são lidos, e muitos faltam quando um cobre o outro ou quando a janela do jogo está
reduzida. Use para golpes isolados, não para somas.

### Analisar uma leitura

```
tibia-vod analyse minha_hunt.jsonl
```

Isto tira números da hunt a partir de um arquivo de saída: quantas vezes cada magia foi usada e em que situação, curas e a vida
antes delas, cura e dano de cada membro da party, vida da party, vida e mana do personagem, suprimentos, XP por hora, voltas,
onde os jogadores estavam, monstros encostados em cada um, as paradas do líder e mortes de monstros. Uma parte da saída, feita
com a hunt inventada que os testes usam e não com um vídeo real:

```
Análise de uma hunt gravada
Leitura: minha_hunt.jsonl
n = quantas vezes foi medido.

Magias por jogador
==================
  Jogador      Vocação  Magias  Segundos entre ataques                          Turnos de ataque usados  Ataque / cura / suporte
  -----------  -------  ------  ----------------------------------------------  -----------------------  -----------------------
  Some Druid   druid    2.100   2,5 (8 de cada 10 entre 2,3 e 2,7; n = 719)     80 % (n = 720)           720 / 1.380 / 0
  Some Knight  knight   780     2 (8 de cada 10 entre 2 e 2,2; n = 719 de 779)  100 % (n = 719)          780 / 0 / 0

Qual magia em cada situação
===========================
  Some Druid: lista de prioridade          exevo ulus tera = exevo fur tera > exevo tera hur > exori frigo
  Some Druid: magias que a lista explica   99,9 % de 720 (sempre a magia mais comum: 33 %)

Vida e mana do personagem
=========================
  Vida                                    mediana 100 %, 5 % do tempo abaixo de 99 % (n = 3.600)
  Menor vida                              80,0 %, em 0:04
  Vida perdida por segundo                2 % da vida cheia (1.800 s)

Experiência
===========
  XP Analyser: XP Gain, pelo contador  36.000.000 por hora (17.950.000 em 29,9 min; n = 360)
  XP Analyser: Raw XP/h, como aparece  mediana 20.000.000 (primeiro 20.000.000, último 20.000.000; n = 360)

Movimento
=========
  Tiles por minuto                     80 (em 30,0 min)
  Volta                                120 s (metade das vezes entre 120 e 120; cerca de 14 voltas), 30 por hora

Paradas do líder (experimental)
===============================
  Paradas com 3 ou mais monstros                           240 por hora (n = 120)
  Duração                                                  9,7 s (metade das vezes entre 9,5 e 10,0; n = 120)
  Monstros no começo / máximo / no fim                     6 / 6 / 2 (n = 120)
  Vida somada dos monstros que sobram                      128 % (metade das vezes entre 128 e 128; n = 120), 100 % =
                                                           um monstro cheio
```

`--html minha_hunt.report.html` escreve uma página com gráficos no lugar do texto. Na janela, o botão **Analisar** faz essa
página e abre no navegador. Com dois ou mais arquivos sai uma comparação. `--anonymous` põe funções no lugar dos nomes dos
jogadores, para uma página que você queira mostrar. `--json` escreve os números para outros programas.

![A primeira parte da página, com a hunt inventada](docs/report.png)

Algumas coisas não dá para saber por um vídeo. Quem está fora da tela não é ouvido, e silêncio não é zero. Nem todos os
monstros são lidos, então as mortes são um limite inferior. A cura e o dano de cada jogador só são conhecidos enquanto o
painel Party Hunt está aberto. Qual item está em um espaço da barra de ação não aparece. Os números vêm com o tamanho da amostra
ou o tempo lido, e o que não estava visível é "não medido". Os métodos, os limites e uma conferência com uma hunt inventada
estão em [docs/ANALYSIS.md](docs/ANALYSIS.md) (em inglês).

### Ver uma leitura

```
tibia-vod board minha_hunt.jsonl
```

Isto escreve `minha_hunt.board.html`, uma página que toca a leitura como um tabuleiro: cada criatura e cada jogador no seu tile com a vida,
passos, magias, curas e uma lista das ações de cada turno. Escolha o arquivo do vídeo na página, e ele toca ao lado do tabuleiro ao
mesmo tempo, então dá para ver na hora onde o leitor errou. O vídeo fica no seu computador, e a página não carrega nem envia nada.
O `--anonymous` põe papéis no lugar dos nomes. O que cada marca quer dizer está em [docs/BOARD.md](docs/BOARD.md) (em inglês).

Ele também aceita a pasta de uma hunt que o `tibia-vod tables` fez ([docs/TABLES.md](docs/TABLES.md), em inglês): `tibia-vod board
minha_hunt.tables`. Duas telas de uma mesma hunt ficam em um só tabuleiro quando os lugares podem ser comparados, e as linhas do
log do jogo ficam entre as ações. O `--minutes 10-25` mostra só uma parte. Com muitas hunts, o `tibia-vod board HUNTS -o PAGINAS`
escreve uma página para cada uma e uma lista. A pasta tem pastas de hunts, leituras, ou uma pasta de leituras para cada hunt.

Para ver a hunt em si, com paredes, todos os andares e suas anotações no mapa, use o
[tibia-hunt-simulator](https://github.com/wmarcelod/tibia-hunt-simulator) com a mesma pasta.

![O tabuleiro, com a hunt inventada](docs/board.png)

### Tabelas para planilha ou para treino

```
tibia-vod tables minha_hunt.jsonl
```

Isto grava uma pasta com nove tabelas: pessoas, criaturas, posições, vida, eventos, números dos painéis e o que dava para ver em
cada momento. Os arquivos são Parquet quando o `pyarrow` está instalado (`pip install "tibia-vod-reader[tables]"`), senão CSV, como no
pacote do Windows. `--csv` sempre dá CSV. Cada linha diz a partir de quando um programa que não conhece o futuro poderia ter
aquela linha, então um modelo pode aprender com ela sem olhar adiante. Dois arquivos da mesma hunt, de duas telas, podem ser
juntados. `--anonymous` tira nomes, níveis, chat e relógio. Todas as colunas estão em [docs/TABLES.md](docs/TABLES.md) (em inglês).

O relatório responde só algumas perguntas. Com as tabelas você faz as suas. Três exemplos, com `pip install pandas`:

```python
import pandas as pd

T = {n: pd.read_csv(f'minha_hunt.tables/{n}.csv') for n in ('people', 'entities', 'positions', 'counters')}      # ou read_parquet
who = T['people'].set_index('entity').person                         # 1: druid-1, 2: knight-1
seen = T['positions'][lambda p: p.obs == 'seen']
players = seen[seen.entity < 100].assign(player=lambda p: p.entity.map(who))
monsters = seen.merge(T['entities'][lambda e: e.kind == 'monster'][['entity', 'species']])

# Quais monstros ficaram encostados em cada jogador, e por quanto tempo?
near = monsters.merge(players, on='frame', suffixes=('', '_player'))
near = near[((near.dx - near.dx_player).abs() <= 1) & ((near.dy - near.dy_player).abs() <= 1)]
beside = near.groupby(['player', 'species']).agg(seconds=('frame', 'nunique'), different=('entity', 'nunique'))
beside['seconds'] /= 2                                               # duas imagens por segundo
print(beside.reset_index().to_string(index=False), '\n')

# Quanto cada membro curou por minuto?
C = T['counters'][lambda c: (c.panel == 'Party Hunt') & (c.name == 'healing')]
step = C.groupby('entity').value.diff()
gain = step.where(step >= 0, C.value)[step.notna()]                  # um número menor: o painel foi zerado
print((gain.groupby(C.entity.map(who)).sum() / (C.t_ms.max() - C.t_ms.min()) * 60_000).round().to_string(), '\n')

# Onde estava cada um em 10:00?
print(players[players.t_ms == 600_000][['player', 'x', 'y', 'z', 'hp_pct']].to_string(index=False))
```

Para a hunt inventada (30 minutos, com o painel Party Hunt aberto), isso mostra:

```
  player     species  seconds  different
 druid-1    Cave Rat    585.0        120
 druid-1 Stone Golem    975.0        210
knight-1    Cave Rat   1095.0        270
knight-1 Stone Golem   1230.0        360

entity
druid-1     119867.0
knight-1     29967.0

  player     x     y  z  hp_pct
 druid-1 32016 31000  7     100
knight-1 32020 31000  7      90
```

Um vídeo não mostra qual jogador um monstro ataca. "Encostado" é o que dá para ver: um monstro a no máximo uma casa.

### Com o seu cliente de Tibia

Se o Tibia estiver instalado no computador, o programa lê duas coisas dele enquanto roda: a lista de nomes das criaturas e o
minimapa que você explorou. A posição no mapa depende do segundo. Nada é copiado, e nada do jogo está neste repositório. Sem
o cliente, os nomes são aprendidos no próprio vídeo e a posição não fica disponível.

## O que você recebe em cada momento

Sem outra opção, o vídeo é lido duas vezes por segundo. Todos os campos estão em [docs/FORMAT.md](docs/FORMAT.md) (em inglês). "Não medido"
quer dizer que ninguém comparou esse item com a verdade ainda.

| Item | Campo | Qualidade |
|---|---|---|
| Criaturas na imagem: nome, casa, vida, um número que não muda | `creatures` em `frame` | 71 a 78 % dos monstros achados em 1080p, 81 a 92 % dos entregues certos, sem os palpites de `fill: past` (n = 1.000 a 1.814 em cada um de 4 vídeos) |
| Jogadores na imagem: o mesmo | `creatures` em `frame` | 95 a 100 % dos membros da party achados em 1080p (n = 401 a 626 em cada um de 4 vídeos); vida: erro mediano de 1 ponto |
| Passos de criaturas e jogadores: de qual casa para qual | `moved` em uma linha de `creatures` | monstros: o passo entre duas imagens foi igual ao da gravação em 71 % (n = 177) e 67 % (n = 196) dos pares, e em cerca de metade daqueles em que o monstro andou (59 de 113), 2 vídeos. A gravação e o vídeo não estão exatamente no mesmo instante, então uma parte desse erro não é da leitura. Jogadores: não medido |
| Vida e mana do personagem | `self` em `frame` | vida: erro mediano de 0,2 a 1,1 ponto; mana: não medida |
| Lugar do personagem no mapa | `position` em `frame` | casa exata em 95 a 98 % parado (n = 111), com o minimapa no zoom máximo |
| Passos do personagem | `step` em `frame` | no máximo a 1,6 casa do mapa em 95 % (n = 694, 2 vídeos), com `conf` de 0,5 ou mais |
| Vida e mana na lista da party | `party_list` em `frame` | contra a barra em cima do jogador: diferença mediana de cerca de 1 ponto, mais de 10 pontos em 5 a 11 % (4 vídeos, n = 552 a 755) |
| Magias: quem, palavras, lugar | `cast` | magias próprias: 91 a 95 % achadas, 99 % certas; dos outros jogadores: não medido |
| O que uma magia fez: casas, lado, criaturas na área, quem perdeu vida | `result` | magias de ataque próprias: número de criaturas na área certo em 58 %, no máximo 1 de erro em 86 % (n = 355, 1 vídeo); o número com sinal de acerto (`struck`) é baixo demais: 3,8 de 5,0. Em 6 minutos desse vídeo, `--fps 5` deu 71 % e 95 % (n = 80), e 2 por segundo deram 60 % e 88 % (n = 77) |
| Quem curou quem, vida antes e depois | `result` | vida antes da cura: erro mediano de 3 pontos, 91 % até 10 (n = 153); depois dela: 4 pontos, 86 % até 10 (n = 166), 1 vídeo |
| Turnos: a magia, nenhuma, ou não se sabe | `turns` com as tabelas | turnos de ataque do próprio personagem: 94 % de 402 magias de um log são um turno com as mesmas palavras, mas cerca de 1 em 7 turnos com `none` tem uma magia na verdade (1 vídeo). Turnos de cura e outros jogadores: não medido |
| Dava para ver as palavras de um jogador? | `cast_visible` em `frame` | palavras que tinham de estar ali foram lidas em 233 de 236 casos sem nada por cima |
| Grupos e ícones de recarga | `groups` em `frame`, `cooldown` | não medido |
| Itens usados, contagens da barra de ação | `use`, `amount` | não medido; as contagens pareceram certas em uma conferência a olho em 1080p |
| Itens vestidos | `equip` | não medido |
| Cura, dano e saldo de cada membro | `member` | todos os 79 valores dados estavam certos, 17 dos 96 visíveis ficaram de fora (8 canais, a olho) |
| Outros painéis: XP, suprimentos, tipos de dano | `panel` | comparados só entre cópias em 720p e 1080p do mesmo vídeo |
| Chat, Server Log, linha de status | `chat`, `log`, `message` | não medido |
| Números flutuantes, com `--numbers` | `number` | experimental: 109 de 114 certos, nenhum vermelho, muitos faltam |
| Saltos do vídeo, cliente fora da tela | `cut`, `gap` | saltos feitos de propósito: 100 de 101 achados com o mapa, 62 % de 99 sem ele e sem o relógio |

As tabelas também têm tudo isso ([docs/TABLES.md](docs/TABLES.md), em inglês). O `tibia-vod board` mostra isso ao lado do vídeo,
então você vê o quanto é bom no seu próprio vídeo.

## Saída

```json
{"type": "frame", "t": 12.5, "self": {"hp": 7152, "hp_pct": 100.0, "mana": 39263, "mana_pct": 96.7,
          "hp_conf": 0.93, "mana_conf": 0.82, "conf": 0.82},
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

## Treinar um modelo com isso

As tabelas viram vetores com `load.inputs` (o que se sabia em um momento) e `load.labels` (o que o jogador fez em seguida). O
que ninguém podia ver é uma máscara, não um zero. Este exemplo aprende quando o druid da hunt inventada usa cada magia:

```python
import numpy as np
from sklearn.ensemble import RandomForestClassifier                  # pip install scikit-learn

from tibia_vod_reader.tables import load

SPELLS = ['exevo ulus tera', 'exevo fur tera', 'exevo tera hur', 'exori frigo']
h = load.Hunt('minha_hunt.tables')
me, at = h.who('druid'), np.arange(60_000, 1_790_000, 500)           # a cada meio segundo, em ms
X = load.inputs(h, at, me, SPELLS)                                   # só o que já se sabia em cada momento
Y = load.labels(h, at, me, 1000, SPELLS)                             # a magia de ataque do segundo seguinte (0: nenhuma)
good = Y['attack_ok']                                                # False onde ninguém podia ver
x = np.column_stack([X['since'], X['monsters'].reshape(len(at), -1)])[good]
y, n = Y['attack'][good], good.sum() // 2
model = RandomForestClassifier(random_state=0).fit(x[:n], y[:n])     # aprende com a primeira metade, testa com a segunda
print(f'certas: {model.score(x[n:], y[n:]):.0%}. Sempre a resposta mais comum: {(y[n:] == np.bincount(y[:n]).argmax()).mean():.0%} (n = {len(y) - n:,})')
```

Ele mostra `certas: 100%. Sempre a resposta mais comum: 60% (n = 1,730)`. O druid inventado segue uma regra fixa, por isso é
fácil. Um jogador de verdade não é.

* Use muitas hunts, e guarde dias inteiros ou jogadores inteiros para o teste. Dois momentos da mesma hunt são quase iguais.
  [docs/TABLES.md](docs/TABLES.md) tem o código para muitas pastas, todos os vetores e uma conferência da divisão.
* `known` no arquivo de saída e `known_ms` nas tabelas são o momento a partir do qual a linha já poderia ser escrita. Leia
  "What uses later pictures" em [docs/FORMAT.md](docs/FORMAT.md).
* O layout e os nomes são aprendidos no vídeo inteiro antes da leitura, e `known` não conta isso. Use valores fixos com
  `--layout` e `--vocabulary` quando isso importar.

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

Comparação com uma gravação independente das mesmas hunts: hunts de 5 jogadores, grupos grandes de monstros, muitos efeitos.
São vídeos difíceis. As duas primeiras colunas são **independentes**: um canal e um dia que não foram usados durante o
desenvolvimento, lidos uma única vez, com os nomes achados pelo programa. As outras três foram usadas durante o trabalho. As
linhas com (3) foram medidas de novo depois de uma mudança e não são independentes.

| Item | Canal novo, 1920 x 1080, 6 Mbit/s | Dia novo, 1920 x 1010, 8 Mbit/s | A, 1920 x 1010, 8 Mbit/s | B, 1920 x 1010, 8 Mbit/s | B, 1368 x 720, 3 Mbit/s |
|---|---|---|---|---|---|
| Posição própria, parado: casa exata | 98 % (47) | 95 % (64) | (1) | (1) | (1) |
| Posição própria, tudo: exata / até 1 casa de erro | 66 % / 97 % (179) | 65 % / 94 % (186) | (1) / 87 % (121) | (1) / 85 % (124) | (1) / 81 % (129) |
| Membros da party na imagem: achados (3) | 96 % (604) | 97 % (626) | 100 % (408) | 95 % (401) | 63 % (396) |
| Membro da party, parado: casa exata (3) | 88 % (103) | 93 % (124) | 95 % (60) | 87 % (45) | 90 % (31) |
| Membro da party, tudo: exata / até 1 casa de erro (3) | 55 % / 91 % | 55 % / 91 % | 53 % / 86 % | 50 % / 84 % | 40 % / 67 % |
| Membro da party: vida, erro mediano (3) | 1,0 (70) | 1,0 (96) | 1,0 (45) | 1,0 (39) | 4,0 (7) |
| Vida própria, erro mediano | 1,1 (47) | 0,2 (65) | 0,7 (36) | 0,6 (28) | 1,0 (28) |
| Monstros: achados / certos (3) (4) | 71 % / 92 % (1733) | 72 % / 91 % (1814) | 78 % / 88 % (1150) | 74 % / 81 % (1000) | 33 % / 80 % (1004) |
| Monstros com a parte de antes da reescrita: achados / certos (3) | 69 % / 84 % | 66 % / 88 % | 71 % / 83 % | 67 % / 76 % | 31 % / 80 % |
| Monstro: casa exata / vida, erro mediano (3) | 60 % / 1 | 57 % / 1 | 61 % / 1 | 56 % / 1 | 55 % / 2 |
| Magias próprias: achadas / certas | (2) | (2) | 95 % / 99 % (198) | 93 % / 99 % (139) | 91 % / 99 % (139) |
| Magias próprias: atraso mediano | (2) | (2) | 0,2 s | 0,3 s | 0,3 s |

O número de amostras está entre parênteses. Cada vídeo tem 240 s, e o A tem 351 s. A vida está em pontos percentuais.

* *Parado*: a criatura e o personagem não se mexiam naquele momento. Nos outros momentos a gravação e o vídeo não estão
  exatamente no mesmo instante, e uma parte do erro não é da leitura. A diferença constante de tempo entre um vídeo e a gravação
  não é conhecida: foi usado o valor que encaixa melhor.
* *Achados*: parte dos itens reais que o programa entrega. *Certos*: parte dos itens entregues que é verdadeira. Um monstro está
  certo quando a gravação tem o mesmo tipo de monstro a no máximo 1 casa.
* (1) O minimapa estava um nível afastado. Um pixel do mapa vale duas casas ali, então a casa exata não é possível.
* (2) A gravação desses vídeos não tem magias. Nos outros, uma magia está certa quando a gravação tem as mesmas palavras a no
  máximo 1,6 s. A gravação deles perde muitas magias, por isso "certas" só é contado nos momentos sem buraco nela (170, 112 e
  111 magias). No tempo todo, só 52 % a 56 % das magias lidas estão na gravação.
* (3) A parte que acha as criaturas foi reescrita depois da primeira leitura do canal novo e do dia novo, e os dois vídeos foram
  olhados nesse trabalho. Um teste em 120 s de cada um que não tinham sido olhados, lidos uma única vez com o programa final: monstros
  achados / certos foram 66 % / 86 % (916) com a parte antiga e 72 % / 94 % com a nova no canal, e 62 % / 88 % (669) e
  70 % / 92 % no dia. A parte mudou de novo depois da medida desta tabela. Com a última versão, 120 s de cada um dos quatro primeiros
  vídeos deram 72 % / 95 % (806), 72 % / 89 % (946), 80 % / 84 % (301) e 81 % / 87 % (404).
* (4) Sem as linhas com `fill: past`. Uma linha dessas é um palpite: a criatura estava ali há menos de 1,6 s e não foi vista de novo.
  A parte antiga quase não escrevia linhas assim (8 de 2.351 linhas em um vídeo), portanto elas não entram na
  comparação. Com elas, achados / certos são 80 % / 90 %, 81 % / 90 %, 84 % / 83 %, 78 % / 77 % e 45 % / 77 %. Use essas linhas
  quando um monstro que falta for pior do que um errado.
* A gravação mantém um monstro na lista por algum tempo depois da morte, e esse monstro conta como perdido na tabela. Dos monstros
  que com certeza estavam vivos na gravação, 82 % (1634), 80 % (1718), 92 % (976) e 88 % (886) foram achados nos quatro primeiros
  vídeos, sem palpites. A meta dessa parte é 85 %: dois dos quatro vídeos chegam lá. Com os palpites os quatro chegam (90 % a
  95 %), mas aí mais dos entregues estão errados (veja (4)). Em 41 imagens lotadas desses quatro vídeos, uma contagem a olho deu
  455 monstros com barra ou nome visível: 427 deles (94 %) foram lidos na mesma imagem, e nenhum estava errado. Falhas vistas
  nessas imagens foram corrigidas antes da última contagem, portanto ela não é um teste independente, e não vale para outros
  canais (próxima tabela).

**Outros canais.** Não há gravação deles, portanto são contagens a olho. Os trechos são em 1080p e têm de 30 a 40 s. Os nomes foram
informados em C1, C2 e C4 e aprendidos pelo programa em C3. Os trechos serviram para corrigir o programa, portanto isto não é um
teste independente. Outro cliente põe as letras em outro lugar sobre a barra, e o programa agora mede esse lugar e as cores das
barras e das letras em cada vídeo.

| Canal | Na mesma imagem | Antes | Agora |
|---|---|---|---|
| C1 | 136 monstros em 10 imagens lotadas: nome certo / linhas erradas | 110 (81 %) / 4 | 108 (79 %) / 2 |
| C2, letras 2 colunas à esquerda e 1 linha abaixo | 151 monstros em 10 imagens lotadas: nome certo / linhas erradas | 72 (48 %) / 31 | 127 (84 %) / 5 |
| C1, C2, C3 | nomes de membros da party lidos, 80 imagens cada | 148, 8, 87 | 153, 152, 95 |
| C4, letras 1 coluna à esquerda | nomes de membros da party lidos, 60 imagens | 140, pelo menos 32 errados | 109 |
| C3 | textos de magia em 40 s | 107 | 124, com todos os 107 |

Com as linhas que têm `fill: both`, C1 tem 117 certos e 4 errados, e C2 tem 133 certos e 9 errados. Em C1, C3 e C4, 51 nomes de
membros da party só eram lidos antes, e 7 deles eram verdadeiros: esses se perderam. 37 só são lidos agora, e 36 deles são verdadeiros.

Não medidos: itens vestidos, texto do chat e contagem de itens. As contagens pareceram certas em uma conferência a olho em
1080p. A parte "O que você recebe em cada momento" diz isso para cada item.

### Velocidade

Ler 2 quadros por segundo com 4 processos leva mais ou menos o tempo do vídeo: 240 s de vídeo em 1080p levaram
de 182 s a 225 s, e 240 s em 720p levaram 291 s. Isso inclui de 1 a 2 minutos no início para achar o layout e os nomes. Foi
medido em prioridade baixa, nos núcleos de eficiência de um processador de mesa, com outros programas rodando. Não usa placa de
vídeo.

Com `--fps 5` a leitura leva 2,1 vezes o tempo de `--fps 2` (30 s do vídeo B). Em 70 s do mesmo vídeo ela deu 74 textos de magia em
vez de 65, e os passos de criatura com mais de uma casa entre dois quadros caíram de 138 para 43. Quando um jogador andou e soltou
uma magia no mesmo segundo, a ordem ficou incerta em 37 % de 68 magias, em vez de 66 % de 59. Use 5 quando a ordem das ações importa.

## O que não funciona

* **720p.** Letras de 11 pixels viram 7 pixels. Posição, vida própria e magias próprias continuam funcionando. Metade das
  criaturas lidas em 1080p se perde, as contagens de itens não ficam disponíveis e um nome pode sair com uma letra trocada
  (informe os nomes com `--names`). Baixe em 1080p quando puder.
* **Aglomeração.** Uma criatura é achada pela barra de vida, mesmo quando outros nomes cobrem o dela. Ela se perde quando a
  barra e quase todo o nome estão cobertos: por um texto de magia, por números ou pelos arcos em volta do personagem. O nome de
  uma criatura com menos de 8 % de vida é vermelho escuro e às vezes não dá para ler. Uma criatura que não está na saída ainda
  pode estar na tela.
* **Imagem borrada.** Em vídeos 720p, e em vídeos 1080p em que o cliente está redimensionado ou a imagem é borrada, as criaturas
  são achadas pelo nome, e não pela barra. O programa mede o borrão das letras e decide: primeiro pelas barras até um `blur` de
  0,45. O campo `labels` do registro `layout` diz qual caminho foi usado.
* **Magias de outros jogadores** só são lidas quando o jogo mostra o texto delas. Muita gente desliga essa opção.
* **Personagem parado.** A janela do jogo é achada porque a imagem se mexe. Se o personagem não anda no trecho inteiro, a
  janela do jogo pode não ser achada, ou outra janela que se mexe por cima do jogo pode ser tomada por ela. Leia um trecho
  maior, ou desenhe você a janela do jogo.
* **Equipamento em clientes modificados.** As casas podem não ser achadas, ou casas vazias da barra de ação podem ser tomadas por
  elas (2 de 17 vídeos). Olhe a imagem que `tibia-vod layout` grava e corrija com `tibia-vod fix` ou na janela.
* **Nomes aprendidos pelo vídeo** podem ter letras erradas também em 1080p. Em 60 s do canal C2, lidos uma vez com esta versão, os três
  nomes de jogadores aprendidos tinham uma letra errada, e membros da party também entraram na lista de monstros. Dê os nomes com
  `--me` e `--names`; a tabela acima foi feita com nomes dados nesse canal.
* **Sem o seu cliente**, os nomes das criaturas são aprendidos só pelo vídeo. Alguns podem sair cortados ou errados.
* **Clientes modificados com mapa largo** ("Map View" ocupando toda a lateral): não há posição. O mapa não é achado, ou sai
  uma caixa pequena no lugar errado. Marque o minimapa como fora da tela.
* **Posição** exige minimapa visível e os arquivos de mapa do seu próprio cliente. Áreas que você não explorou ficam sem
  posição. Com o minimapa afastado, um pixel do mapa vale duas ou quatro casas.
* **Ícones de recarga** são a parte que mais falha, principalmente sob sobreposições e abaixo de 1080p.
* **Vida e mana só em arcos** em volta do personagem: não são lidas. É preciso ter uma barra normal visível.
* **Jogadores fora da party** em vídeo 720p ficam sem nome quando a lista do cliente é usada.
* **Itens vestidos** são lidos, mas o erro não foi medido. **Painel Party Hunt**: todos os 79 valores dados em uma conferência a olho
  estavam certos (8 canais, um momento de cada), e 17 dos 96 valores visíveis ficaram de fora, a maioria em vídeos pouco
  nítidos. Os outros painéis só foram comparados entre cópias em 720p e 1080p do mesmo vídeo.
* **Números flutuantes vermelhos** (dano físico e de morte) não são lidos, e os outros não são completos: não some esses números.
* **Quem um monstro ataca** não está nos dados. As tabelas dizem quem estava encostado em quem.
* Só letras latinas. Só foi testado o cliente com painéis cinza (versão 13 em diante).

## Como funciona

1. Quadros do vídeo inteiro são comparados para achar onde a cena muda, e o layout é procurado uma vez em cada cena. A janela
   do jogo é o retângulo que contém 15 x 11 casas quadradas. As outras partes são achadas pelas molduras, títulos e textos,
   na escala do cliente, que é medida pelas letras.
2. Os nomes de jogadores e criaturas são juntados das etiquetas, da lista da party e da battle list. Em vídeo nítido, o lugar e as
   cores dos nomes sobre as barras de vida também são medidos.
3. Os quadros são lidos duas vezes por segundo. O texto é lido com as letras da própria fonte, e não com um modelo treinado.
4. Os quadros são ligados entre si: cada criatura recebe um número que não muda, mesmo quando duas se cruzam, o movimento da
   câmera é descontado e cada texto de magia conta uma vez só.

## Testes

```
pip install .[test]
pytest
```

Os testes desenham pequenas imagens artificiais e inventam uma hunt, por isso não há imagem do jogo nem hunt real neste
repositório. Com `pyarrow`, `pandas` e `scikit-learn` instalados, eles também rodam os exemplos desta página.

## Licença e créditos

[MIT](LICENSE).

O programa usa [OpenCV](https://opencv.org/) (Apache 2.0), [NumPy](https://numpy.org/) (BSD) e
[Pillow](https://python-pillow.org/) (MIT-CMU). O ffmpeg e o yt-dlp são chamados como programas separados e não vêm junto.
As palavras e recargas das magias são fatos da biblioteca pública de magias do jogo.

Tibia é marca registrada da CipSoft GmbH. Este projeto não é feito, mantido nem aprovado pela CipSoft. Os vídeos pertencem a
quem os fez: peça autorização antes de publicar dados ou imagens do vídeo de outra pessoa.
