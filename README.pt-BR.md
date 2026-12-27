# tibia-vod-reader

*[Read in English](README.md)*

Lê um vídeo gravado de Tibia e grava o que está na tela em JSON, uma linha por registro: criaturas e jogadores com casa e vida, vida e mana
do personagem, magias, cooldowns, quantidade de itens, itens vestidos, posição no mapa, chat e os painéis de hunt. Encontra sozinho as
partes da tela, em 720p ou 1080p, com painéis, webcam e banners em qualquer lugar.

Também gera um relatório da hunt, uma página que reproduz a leitura ao lado do vídeo e tabelas. Não interage com o jogo.

## Instalação

### Windows

Baixe o zip do [release mais recente](../../releases/latest), extraia e abra o `tibia-vod-gui.exe`. Python, ffmpeg e yt-dlp já estão
incluídos. O `tibia-vod.exe` é o programa de linha de comando.

O programa não é assinado. Se o Windows mostrar um aviso, clique em Mais informações e em Executar assim mesmo.

### Python

Requer [Python](https://www.python.org/) 3.10 ou mais novo e [ffmpeg](https://ffmpeg.org/) no `PATH`. Na pasta deste repositório:

```
pip install .
pip install yt-dlp          # só para ler direto de um endereço da Twitch ou do YouTube
```

O Linux também precisa do `python3-tk` para a janela e da fonte Verdana Bold (pacote `ttf-mscorefonts-installer`, ou o caminho do arquivo da
fonte em `TIBIA_VOD_FONT`).

## Uso

### Janela

```
tibia-vod gui
```

![A janela](docs/window.png)

Escolha um arquivo de vídeo ou cole um endereço, e informe o trecho.

| Botão | Função |
|---|---|
| Conferir a tela | mostra as partes encontradas |
| Ler o vídeo | grava o resultado e mostra um resumo |
| Analisar | abre o relatório no navegador. Se o vídeo não tem resultado, pede um ou mais arquivos |
| Tabelas | grava o resultado em arquivos CSV e abre a pasta |

Para corrigir uma parte, selecione-a na lista e desenhe uma caixa em volta dela na imagem, ou clique em Não está na tela. A borda exata é
encontrada perto da caixa. Desfazer reverte a última correção.

A janela tem português e inglês e as opções mais usadas. O `tibia-vod-gui` abre sem o console.

### Linha de comando

```
tibia-vod run minha_hunt.mp4
```

Grava `minha_hunt.jsonl`. Trecho de um vídeo online:

```
tibia-vod run https://www.twitch.tv/videos/123456789 --start 1:18:00 --end 1:30:00
```

Conferir e corrigir o layout antes da leitura:

```
tibia-vod layout minha_hunt.mp4       # escreve minha_hunt.layout.json e uma imagem com as partes desenhadas
tibia-vod fix minha_hunt.mp4 --layout minha_hunt.layout.json --part minimap --box 1750,0,1865,120
tibia-vod read minha_hunt.mp4 --layout minha_hunt.layout.json
```

`--box` é esquerda, topo, direita e base em pixels do vídeo, perto da parte. `--none` marca uma parte que não está no vídeo. `--exact` usa a
caixa como ela é.

Principais opções de `run` e `read` (`-h` mostra todas):

| Opção | Função |
|---|---|
| `--fps 2` | quadros lidos por segundo |
| `-j 4` | processos |
| `--me "Nome"` | personagem do vídeo, quando não for encontrado |
| `--names "Nome Um,Nome Dois"` | jogadores que devem ser conhecidos |
| `--vocabulary ARQUIVO` | só os nomes desse arquivo: JSON com `me`, `players` e `monsters`, ou outro arquivo de saída |
| `--official yes` ou `no` | registra se era o jogo oficial. Padrão: null |
| `--no-client` | ignora o cliente instalado |
| `--numbers` | experimental: lê também os números flutuantes (dano, cura, mana, experiência) |

`--numbers` deixa a leitura 22 a 27 % mais lenta. A olho, 109 de 114 números estavam certos. Os números vermelhos (dano físico e de morte) não
são lidos e muitos dos outros faltam, então as somas ficam erradas.

### Análise

```
tibia-vod analyse minha_hunt.jsonl
```

Mostra magias, curas, dano, vida e mana, suprimentos, XP por hora, voltas, posições, paradas do líder e mortes de monstros. Parte da saída, com
a hunt inventada dos testes:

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

`--html ARQUIVO` grava uma página com gráficos, `--json ARQUIVO` os números para outros programas. `--anonymous` usa funções no lugar dos nomes
dos jogadores. Dois ou mais arquivos geram uma comparação.

![A primeira parte da página, com a hunt inventada](docs/report.png)

As mortes de monstros são um limite inferior, porque nem todos os monstros são lidos. Cura e dano de cada jogador dependem do painel Party Hunt
aberto. Jogadores fora da tela não são medidos. Métodos e limites: [docs/ANALYSIS.md](docs/ANALYSIS.md) (em inglês).

### Tabuleiro

```
tibia-vod board minha_hunt.jsonl
```

Grava `minha_hunt.board.html`, uma página que reproduz a leitura casa por casa. Escolha o arquivo do vídeo na página para reproduzir os dois ao
mesmo tempo. A página não carrega nem envia nada.

- `tibia-vod board minha_hunt.tables` usa uma pasta gerada pelo `tibia-vod tables`, também com duas telas da mesma hunt.
- `tibia-vod board HUNTS -o PAGINAS` grava uma página para cada hunt de uma pasta, e uma lista.
- `--minutes 10-25` mostra só esse trecho. `--anonymous` usa funções no lugar dos nomes.

Marcas: [docs/BOARD.md](docs/BOARD.md) (em inglês). O [tibia-hunt-simulator](https://github.com/wmarcelod/tibia-hunt-simulator) mostra a mesma
pasta com paredes, todos os andares e anotações no mapa.

![O tabuleiro, com a hunt inventada](docs/board.png)

### Tabelas

```
tibia-vod tables minha_hunt.jsonl
```

Grava a pasta `minha_hunt.tables` com nove tabelas: pessoas, criaturas, posições, vida, eventos, números dos painéis e o que estava visível em
cada momento. Colunas: [docs/TABLES.md](docs/TABLES.md) (em inglês).

- Parquet quando o `pyarrow` está instalado (`pip install "tibia-vod-reader[tables]"`), senão CSV. O pacote do Windows e `--csv` gravam CSV.
- Dois arquivos da mesma hunt, de duas telas, podem ser unidos.
- `--anonymous` tira nomes, níveis, chat e relógio.

Exemplo com `pip install pandas`:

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

Saída para a hunt inventada (30 minutos, painel Party Hunt aberto):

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

"Encostado" é a no máximo uma casa. Um vídeo não mostra qual jogador um monstro ataca.

### Treino de modelo

`load.inputs` gera vetores com o que se sabia em um momento, `load.labels` com o que o jogador fez em seguida. O que não estava visível fica
mascarado. Exemplo: qual magia o druid da hunt inventada usa.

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

Saída: `certas: 100%. Sempre a resposta mais comum: 60% (n = 1,730)`. Esse druid segue uma regra fixa.

- Separe treino e teste por dias ou jogadores inteiros. Momentos da mesma hunt são quase iguais.
  [docs/TABLES.md](docs/TABLES.md) tem código para muitas pastas e uma conferência da divisão.
- `known` (arquivo de saída) e `known_ms` (tabelas) são o momento a partir do qual a linha poderia ser escrita
  ([docs/FORMAT.md](docs/FORMAT.md)). Eles não contam o layout e os nomes, que são aprendidos no vídeo inteiro. `--layout` e `--vocabulary`
  definem valores fixos.

### Cliente instalado

Se o Tibia estiver instalado, o programa lê a lista de nomes das criaturas e o minimapa que você explorou. A posição no mapa depende desse
minimapa. Sem o cliente, os nomes das criaturas são aprendidos no vídeo. Nada é copiado, e este repositório não tem arquivos do jogo.

## Saída

```json
{"type": "frame", "t": 12.5, "self": {"hp": 7152, "hp_pct": 100.0, "mana": 39263, "mana_pct": 96.7,
          "hp_conf": 0.93, "mana_conf": 0.82, "conf": 0.82},
 "position": {"x": 32200, "y": 31850, "z": 7, "conf": 0.86},
 "creatures": [{"id": 4, "name": "Stone Golem", "kind": "monster", "x": 1, "y": -3, "hp": 79, "conf": 0.99}]}
{"type": "cast", "t": 13.0, "who": "Some Druid", "spell": "exevo gran mas frigo", "x": 0, "y": 0, "conf": 0.97}
{"type": "amount", "t": 13.5, "bar": 2, "slot": 5, "from": 864, "to": 863}
```

`x` e `y` são casas a partir do próprio personagem. Todo valor tem uma confiança. Uma parte que não está na tela não gera registro, e um valor
que não pôde ser lido é `null`. Todos os campos: [docs/FORMAT.md](docs/FORMAT.md) (em inglês).

## Precisão

### Achar as partes da tela

17 vídeos de 13 canais não usados no desenvolvimento, 6 deles em 720p, conferidos a olho. Os erros da primeira execução serviram para corrigir o
programa, então a última coluna não é um teste independente.

| Parte | Primeira execução: certa / lugar errado / não achada / fora do vídeo | Corrigida: certa / errada / não achada |
|---|---|---|
| Janela do jogo e grade 15 x 11 | 15/1/1/0 | 16/1/0 |
| Vida e mana do personagem | 16/0/1/0 | 17/0/0 |
| Minimapa | 10/2/0/5 | 10/0/0 |
| Equipamento | 13/1/3/0 | 13/2/2 |
| Lista da party | 10/0/1/6 | 10/0/1 |
| Battle list | 3/8/1/5 | 5/0/0 |
| Chat | 5/0/4/8 | 5/0/4 |
| Ícones de cooldown | 3/3/1/10 | 3/0/3 |

Barras de ação, primeira execução: 22 de 27 achadas.

### Ler os valores

Comparação com dados de referência separados, em quatro vídeos 1080p e um 720p de hunts de 5 jogadores com grupos grandes de monstros. Achados é a
parte dos itens reais que está na saída, certos é a parte da saída que é verdadeira.

| Item | Campo | Precisão em 1080p |
|---|---|---|
| Monstros: nome, casa, vida | `creatures` em `frame` | 71 a 78 % achados, 81 a 92 % certos. 720p: 33 % e 80 % |
| Jogadores: o mesmo | `creatures` em `frame` | membros da party: 95 a 100 % achados, vida com erro mediano de 1 ponto. 720p: 63 % e 4 pontos |
| Passos de monstros | `moved` em `creatures` | 71 % e 67 % certos (2 vídeos) |
| Vida do personagem | `self` em `frame` | erro mediano de 0,2 a 1,1 ponto |
| Posição do personagem | `position` em `frame` | até 1 casa de erro em 85 a 97 %, exata parado em 95 a 98 %. 720p: 81 % até 1 casa de erro |
| Lista da party: vida e mana | `party_list` em `frame` | diferença mediana de cerca de 1 ponto para a barra em cima do jogador, acima de 10 pontos em 5 a 11 % |
| Magias próprias | `cast` | 93 a 95 % achadas, 99 % certas. 720p: 91 % e 99 % |
| Magias de ataque próprias: criaturas na área | `result` | número certo em 58 %, no máximo 1 de erro em 86 % (1 vídeo) |
| Curas: vida antes e depois | `result` | erro mediano de 3 e 4 pontos (1 vídeo) |
| Turnos de ataque próprios | `turns`, a partir das tabelas | 94 % de 402 magias certas. Cerca de 1 em 7 turnos com `none` tinha uma magia (1 vídeo) |
| Cura, dano e saldo por membro | `member` | a olho: 79 de 79 valores dados certos, 17 dos 96 visíveis ficaram de fora |

Passos do personagem, visibilidade das palavras de magia, números flutuantes e saltos do vídeo: [docs/FORMAT.md](docs/FORMAT.md).

Não medidos: mana do personagem, turnos de cura, passos, magias e turnos de outros jogadores, cooldowns (`groups`, `cooldown`), itens usados e
contagens (`use`, `amount`), itens vestidos (`equip`), chat e logs (`chat`, `log`, `message`), outros painéis (`panel`).

- Dois dos vídeos 1080p não foram usados no desenvolvimento. Neles só a posição e a vida próprias são independentes, porque as criaturas foram
  medidas de novo depois de uma mudança.
- Os valores dos monstros não contam palpites (`fill: past`, vistos há menos de 1,6 s). Com palpites: 78 a 84 % achados, 77 a 90 % certos.
- Uma versão posterior, em 120 s de cada vídeo 1080p: 72 a 81 % dos monstros achados, 84 a 95 % certos.
- Imagens lotadas de dois outros canais, contadas a olho: 108 de 136 (79 %) e 127 de 151 (84 %) monstros com o nome certo.

### Velocidade

240 s de vídeo, 2 quadros por segundo, 4 processos: 182 a 225 s em 1080p, 291 s em 720p. Isso inclui de 1 a 2 minutos para o layout e os nomes.
Medido nos núcleos de eficiência de um processador de desktop, em prioridade baixa. A placa de vídeo não é usada.

`--fps 5` leva 2,1 vezes o tempo. Em 70 s de um vídeo, deu 74 textos de magia em vez de 65, e a ordem entre andar e usar a magia ficou incerta em
37 % das magias em vez de 66 %.

## Limites

- 720p: metade das criaturas lidas em 1080p não é encontrada, a contagem de itens não fica disponível e os nomes podem ter uma letra errada.
  Posição, vida e magias próprias funcionam.
- Uma criatura não é encontrada quando a barra de vida e quase todo o nome estão cobertos. Abaixo de 8 % de vida, às vezes não dá para ler o
  nome.
- Magias de outros jogadores só são lidas quando o jogo mostra o texto delas.
- A janela do jogo pode não ser achada ou ser confundida com outra quando o personagem fica parado no trecho inteiro. Use um trecho maior ou
  desenhe à mão.
- Clientes modificados: os espaços do equipamento podem não ser achados ou ser confundidos com espaços vazios da barra de ação (2 de 17 vídeos).
  Com mapa largo ("Map View" ocupando toda a lateral, 7 de 17 vídeos) não há posição. Marque o minimapa como fora da tela.
- Nomes aprendidos no vídeo podem sair cortados ou com letras erradas, e membros da party podem entrar na lista de monstros. Use `--me` e
  `--names`.
- A posição exige minimapa visível e área explorada. Com o zoom do minimapa afastado, um pixel do mapa vale duas ou quatro casas.
- Ícones de cooldown muitas vezes não são encontrados sob sobreposições e abaixo de 1080p.
- Em 720p, jogadores fora da party ficam sem nome quando a lista do cliente é usada.
- Não são lidos: vida e mana mostradas só em arcos em volta do personagem, e qual item está em um espaço da barra de ação.
- Só letras latinas. Testado só com o cliente de painéis cinza (versão 13 em diante).

## Testes

```
pip install .[test]
pytest
```

Os testes usam imagens artificiais e uma hunt inventada. Com `pyarrow`, `pandas` e `scikit-learn`, também rodam os exemplos desta página.

## Licença

[MIT](LICENSE). Usa [OpenCV](https://opencv.org/) (Apache 2.0), [NumPy](https://numpy.org/) (BSD) e [Pillow](https://python-pillow.org/)
(MIT-CMU). ffmpeg e yt-dlp rodam como programas separados. As palavras e os cooldowns das magias vêm da biblioteca pública de magias do jogo.

Tibia é marca registrada da CipSoft GmbH. Este projeto não é feito, mantido nem aprovado pela CipSoft. Os vídeos pertencem a quem os fez: peça
autorização antes de publicar dados ou imagens deles.
