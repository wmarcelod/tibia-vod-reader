"""Texts and look of the board, in both languages."""


def refuse(why: str, message: str) -> ValueError:
    """A hunt that cannot be shown.  The message can have the path in it, so it is only for the person at the program; a page gets the text ``why_...``."""
    e = ValueError(message)
    e.why = why
    return e


TEXT = {
    'en': {
        'title': 'Board of a recorded hunt', 'read': '{minutes} min, from {start} to {end}, {fps} pictures per second', 'me': 'own character', 'play': 'Play',
        'pause': 'Pause', 'back': '‹ Picture', 'next': 'Picture ›', 'speed': 'Speed', 'view': 'View', 'view_me': 'around the own character',
        'view_map': 'fixed on the map', 'view_all': 'far (61 x 45 tiles)', 'view_whole': 'the whole floor', 'zoom_in': 'nearer', 'zoom_out': 'further away',
        'zoom_reset': 'reset the view', 'trails': 'Trails',
        'lines': 'Lines of the log', 'yes': 'on', 'no': 'off', 'labels': 'Labels', 'names': 'names',
        'numbers': 'numbers', 'no_labels': 'none', 'time': 'Time', 'picture': 'picture {n} of {of}',
        'keys': 'Keys: space plays, the arrows go one picture on or back, with Shift 5 seconds. + and − or the wheel change the size of the tiles, dragging moves the '
                'view, and 0 resets it.',
        'link': 'link to this moment', 'choose': 'Play the video beside the board',
        'choose_why': 'Choose the video file of this reading. It stays on this computer: nothing is sent.',
        'offset': 'Second 0 of the file that was read is this second of the chosen file (0 for the same file)',
        'offset_hunt': 'Second of the chosen file at time 0 of the hunt. The number that is there now is right for the video of this screen',
        'film_no_picture': 'The browser can not show the picture of this file.',
        'film_other': 'This file ({a}) does not look like the video of the reading ({b}). If it is a longer copy, write in the field at which second of it '
                      'the other file begins.',
        'film_error': 'The browser can not play this file.', 'film_start': 'In the complete video this is {s}.', 'own': 'Own character', 'health': 'Health',
        'mana': 'Mana', 'place_map': 'Place (x, y, floor)', 'place_track': 'Place from the first picture (x, y, floor)', 'cooldowns': 'Cooldown groups',
        'group_attack': 'attack', 'group_healing': 'healing', 'group_support': 'support', 'acts': 'Actions',
        'acts_why': 'The last 10 s, the newest first. The current turn is strong: 2 s, for healing 1 s.', 'no_acts': 'No action was read in the last 10 s.',
        'all': 'Everybody in this picture', 'number': 'number', 'name': 'Name', 'kind': 'Kind', 'tile': 'Tile', 'how': 'How it was read', 'none': 'not read', 'points': '{v} points', 'by_list': 'from the party list',
        'no_window': 'The game window was not read', 'lost': 'not seen again, last read {s} s ago', 'since': 'last read {s} s ago',
        'other_screen': 'on the screen of {who}', 'monsters_now': 'Monsters in this picture: {n}', 'attacks': 'attacks {who}',
        'kinds': ['own character', 'player', 'monster', 'summon', 'not known'], 'seen': 'read', 'filled': 'hidden, filled in', 'unsure': 'unsure',
        'single': 'seen in one picture only', 'name_part': 'name from a part of its letters', 'name_track': 'name from another picture',
        'away': 'not in the picture', 'from_party': 'party list', 'struck': '{n} with a sign of a hit',
        'struck_of': '{of} in the area, {n} with a sign of a hit (bar or number)', 'struck_none': '{of} in the area, bars not read', 'damage': '{v} damage',
        'no_damage': 'damage not read', 'health_to': 'health {a} to {b} %', 'shared': 'together with another spell', 'from_chat': 'only in the chat',
        'towards': 'to the {dir}', 'dir_n': 'north', 'dir_e': 'east', 'dir_s': 'south', 'dir_w': 'west', 'uses': 'uses {item}', 'left': '{n} left',
        'changes': 'changes: {slot}', 'takes_off': 'takes off: {slot}', 'puts_on': 'puts on: {slot}', 'log_hit': 'hits {who}: {v}',
        'log_heal': 'heals {who}: {v}', 'log_mana': 'gets {v} mana', 'log_xp': 'gains {v} experience', 'log_loot': 'loot: {v}', 'log_death': 'dies',
        'log_effect': '{v}', 'times': '{n} lines', 'made_up': 'worked out from other lines', 'message': 'Message', 'from_log': 'only in the game log',
        'from_screen': 'only on another screen', 'slot_necklace': 'necklace', 'slot_left_hand': 'left hand', 'slot_ring': 'ring', 'slot_helmet': 'helmet',
        'slot_armor': 'armor', 'slot_legs': 'legs', 'slot_boots': 'boots', 'slot_backpack': 'backpack', 'slot_right_hand': 'right hand',
        'slot_ammo': 'ammunition', 'hole': 'The client was not visible', 'outside': 'Not in the reading', 'no_place': 'The own place was not read',
        'k_filled': 'hidden in this picture, filled in', 'k_lost': 'not seen again', 'k_other': 'only on another screen',
        'k_single': 'seen in one picture only', 'k_gone': 'in no later picture', 'k_step': 'step since the picture before', 'k_attack': 'area of an attack',
        'k_heal': 'heal', 'k_target': 'own target', 'k_attacker': 'attacks the own character', 'k_leader': 'leader', 'k_trail': 'way of the last 10 s',
        'k_monsters': 'monsters in view', 'k_hole': 'no picture', 'k_cut': 'the video jumps', 'k_blind': 'game window or monsters not read',
        'k_unread': 'something else not read', 'unread': 'Not read at this moment: {what}.', 'k_health': 'bar of the health: 60 % or more, 30 to 60 %, below 30 %',
        'k_group': 'group of monsters', 'k_low': 'low health', 'k_more': 'other monsters', 'party': 'Party',
        'party_why': 'Health and mana are the newest that were read in the last 2 s.', 'member': 'Member', 'mean': 'mean so far', 'dps': 'Damage/s',
        'hps': 'Healing/s', 'last': 'Last spell', 'ago': '{spell}, {s} s ago', 'state': 'Not known now', 'no_data': 'not in the data', 'leader': 'leader',
        'not_read_now': 'not read: {what}', 'not_seen_now': 'out of view: {what}', 'not_there': 'not in the data: {what}',
        'rate_why': 'Damage and healing per second are means over the last 10 s, from the party panel or the game log.', 'ch_hp': 'health', 'ch_mana': 'mana',
        'ch_attack': 'attack spells', 'ch_healing': 'healing spells', 'ch_support': 'support spells', 'ch_hit': 'damage', 'ch_heal': 'heals',
        'ch_xp': 'experience', 'ch_loot': 'loot', 'ch_death': 'deaths', 'ch_cooldown': 'cooldowns', 'ch_use': 'items', 'ch_effect': 'effects', 'ch_monsters': 'monsters', 'ch_position': 'place', 'moments': 'Moments',
        'moments_why': 'Made by this page from the places and the health: they are not on the screen. A group is {crowd} or more monsters within {near} '
                       'tiles of the leader (or of the own character) for {calm} s or longer. Low health is below {low} %.',
        'm_group': 'group: {n} monsters at most, {s} s', 'm_low': '{who}: health {v} %', 'm_cut': 'the video jumps', 'm_hole': 'no picture for {s} s',
        'm_none': 'There is no such moment.', 'm_before': '‹ Moment', 'm_next': 'Moment ›', 'screen_of': 'Pictures of the screen of {who} (n = {n}).',
        'screen_joined': 'The screen of {who} is joined in {n} of {of} pictures, where one of the two saw the other or both places are on the map.',
        'screen_agree': 'Its monsters in the common part of the view: {p} on the same tile, {q} one or two tiles beside, the others only there (n = {n}).',
        'screen_clocks': 'The screen of {who} is left out: when the two players see each other, their places agree in {p} of {n} pictures only. The clocks '
                         'of the two sources do not fit.',
        'screen_monsters': 'The screen of {who} is left out: both places are on the map, but only {p} of its monsters in the common part of the view stand on the '
                           'tile of one here (n = {n}). The clocks of the two sources do not fit.',
        'screen_unchecked': 'If the clocks of the two sources fit could not be checked: too few pictures show the same.',
        'no_areas': 'The areas of the spells, how many creatures they struck and the damage of each spell are not in the data of this hunt.',
        'screen_better': 'With its times {s} s later they would agree in {p} (n = {n}).',
        'screen_apart': 'The places on the screen of {who} cannot be compared: the two see each other in {n} pictures only. Its spells and its health are '
                        'here, its creatures are not.',
        'log_used': 'Lines of the game log are among the actions. They have whole seconds, so they can stand up to a second beside the picture.',
        'index': 'Boards of recorded hunts', 'i_hunt': 'Hunt', 'i_long': 'Length', 'i_who': 'Who is seen', 'i_screens': 'Screens', 'i_groups': 'Groups',
        'i_monsters': 'Monsters', 'i_failed': 'no page: {why}', 'i_min': '{n} min',
        'why_no_video': 'no screen has pictures', 'why_no_pictures': 'no pictures in this part', 'why_no_screen': 'no screen of this person',
        'why_not_complete': 'a table is missing', 'why_no_pyarrow': 'pyarrow is not installed', 'why_not_written': 'the page could not be written',
        'why_damaged': 'a file cannot be read, or it is damaged or not of this kind',
        'i_note': 'Length without the holes. Behind each player: the share of the pictures in which he was read. Monsters: the names that were read most, '
                  'with their share of all rows of monsters.',
        'back_to': 'All hunts', 'help': 'How to read the board',
        'notes': [
            'Each picture of the reading is one state. Nothing is made up between two pictures, so a creature jumps from tile to tile.',
            'A creature that is not on the board can still have been there: the reader does not find all of them. An empty health bar was not read.',
            'Pale creatures were read with a low confidence (below 0.5). The numbers in the analysis leave them out.',
            'Dark tiles are those where somebody stood: at any time when the place on the map was read, else within one minute, because a place that is '
            'only counted from steps gets wrong with time. They are not a map: a wall and a tile where nobody stood look the same.',
            'The area of a spell and its numbers are only there when the reading has them. "%" is a change of the health bar, a number without it are points.',
            '"In the area" counts the creatures on the tiles of a spell: this is the better count of hits. "With a sign of a hit" are those of them whose '
            'bar fell or that got a number. A small hit does not move the bar, so a creature without a sign can have been hit too.',
            'Not in a video: walls and the floor of the map, fields on the floor, who was hit by a monster, the damage of others when no panel shows it, '
            'and everything outside of the picture.',
            'The view around the own character shows the 15 x 11 tiles of the game. The other two views show more tiles; the frame in them is what the game '
            'shows, and a broken frame is what another screen shows.',
        ],
        'made': 'Made with tibia-vod-reader {version} from the pictures of a video.', 'no_script': 'This page needs JavaScript.',
    },
    'pt': {
        'title': 'Tabuleiro de uma hunt gravada', 'read': '{minutes} min, de {start} a {end}, {fps} imagens por segundo', 'me': 'personagem do vídeo',
        'play': 'Tocar', 'pause': 'Pausar', 'back': '‹ Imagem', 'next': 'Imagem ›', 'speed': 'Velocidade', 'view': 'Vista',
        'view_me': 'em volta do personagem', 'view_map': 'fixa no mapa', 'view_all': 'longe (61 x 45 tiles)', 'view_whole': 'o andar inteiro',
        'zoom_in': 'mais perto', 'zoom_out': 'mais longe', 'zoom_reset': 'voltar à vista',
        'trails': 'Rastros', 'lines': 'Linhas do log', 'yes': 'sim', 'no': 'não',
        'labels': 'Rótulos', 'names': 'nomes', 'numbers': 'números', 'no_labels': 'nenhum', 'time': 'Tempo', 'picture': 'imagem {n} de {of}',
        'keys': 'Teclas: espaço toca, as setas vão uma imagem para a frente ou para trás, com Shift 5 segundos. + e − ou a roda mudam o tamanho dos tiles, arrastar '
                'move a vista, e 0 volta a ela.',
        'link': 'link para este momento',
        'choose': 'Tocar o vídeo ao lado do tabuleiro', 'choose_why': 'Escolha o arquivo do vídeo desta leitura. Ele fica neste computador: nada é enviado.',
        'offset': 'O segundo 0 do arquivo lido é este segundo do arquivo escolhido (0 para o mesmo arquivo)',
        'offset_hunt': 'Segundo do arquivo escolhido no tempo 0 da hunt. O número que já está aí é o certo para o vídeo desta tela',
        'film_no_picture': 'O navegador não consegue mostrar a imagem deste arquivo.',
        'film_other': 'Este arquivo ({a}) não parece ser o vídeo da leitura ({b}). Se for uma cópia mais longa, escreva no campo em que segundo dela o '
                      'outro arquivo começa.',
        'film_error': 'O navegador não consegue tocar este arquivo.', 'film_start': 'No vídeo completo, é {s}.', 'own': 'Personagem do vídeo',
        'health': 'Vida', 'mana': 'Mana', 'place_map': 'Lugar (x, y, andar)', 'place_track': 'Lugar a partir da primeira imagem (x, y, andar)',
        'cooldowns': 'Grupos de cooldown', 'group_attack': 'ataque', 'group_healing': 'cura', 'group_support': 'suporte', 'acts': 'Ações',
        'acts_why': 'Os últimos 10 s, a mais nova primeiro. O turno atual fica forte: 2 s, para cura 1 s.',
        'no_acts': 'Nenhuma ação foi lida nos últimos 10 s.', 'all': 'Todos nesta imagem', 'number': 'número', 'name': 'Nome', 'kind': 'Tipo', 'tile': 'Tile',
        'how': 'Como foi lido', 'none': 'não lido', 'points': '{v} pontos', 'by_list': 'da lista da party', 'no_window': 'A janela do jogo não foi lida', 'lost': 'não visto de novo, última leitura há {s} s',
        'since': 'última leitura há {s} s', 'other_screen': 'na tela de {who}', 'monsters_now': 'Monstros nesta imagem: {n}', 'attacks': 'ataca {who}',
        'kinds': ['personagem do vídeo', 'jogador', 'monstro', 'summon', 'não se sabe'], 'seen': 'lido', 'filled': 'escondido, preenchido',
        'unsure': 'incerto', 'single': 'visto em uma só imagem', 'name_part': 'nome por uma parte das letras', 'name_track': 'nome vindo de outra imagem',
        'away': 'fora da imagem', 'from_party': 'lista da party', 'struck': '{n} com sinal de acerto',
        'struck_of': '{of} na área, {n} com sinal de acerto (barra ou número)', 'struck_none': '{of} na área, barras não lidas', 'damage': '{v} de dano',
        'no_damage': 'dano não lido', 'health_to': 'vida de {a} a {b} %', 'shared': 'junto com outra magia', 'from_chat': 'só no chat',
        'towards': 'para o {dir}', 'dir_n': 'norte', 'dir_e': 'leste', 'dir_s': 'sul', 'dir_w': 'oeste', 'uses': 'usa {item}', 'left': 'restam {n}',
        'changes': 'troca: {slot}', 'takes_off': 'tira: {slot}', 'puts_on': 'põe: {slot}', 'log_hit': 'acerta {who}: {v}', 'log_heal': 'cura {who}: {v}',
        'log_mana': 'recebe {v} de mana', 'log_xp': 'ganha {v} de experiência', 'log_loot': 'loot: {v}', 'log_death': 'morre', 'log_effect': '{v}',
        'times': '{n} linhas', 'made_up': 'deduzido de outras linhas', 'message': 'Mensagem', 'from_log': 'só no log do jogo',
        'from_screen': 'só em outra tela', 'slot_necklace': 'colar', 'slot_left_hand': 'mão esquerda', 'slot_ring': 'anel', 'slot_helmet': 'capacete',
        'slot_armor': 'armadura', 'slot_legs': 'calça', 'slot_boots': 'botas', 'slot_backpack': 'mochila', 'slot_right_hand': 'mão direita',
        'slot_ammo': 'munição', 'hole': 'O cliente não estava visível', 'outside': 'Fora da leitura', 'no_place': 'O lugar do personagem não foi lido',
        'k_filled': 'escondido nesta imagem, preenchido', 'k_lost': 'não visto de novo', 'k_other': 'só em outra tela', 'k_single': 'visto em uma só imagem',
        'k_gone': 'em nenhuma imagem depois', 'k_step': 'passo desde a imagem anterior', 'k_attack': 'área de um ataque', 'k_heal': 'cura',
        'k_target': 'alvo do personagem', 'k_attacker': 'ataca o personagem', 'k_leader': 'líder', 'k_trail': 'caminho dos últimos 10 s',
        'k_monsters': 'monstros à vista', 'k_hole': 'sem imagem', 'k_cut': 'o vídeo pula', 'k_blind': 'janela do jogo ou monstros não lidos',
        'k_unread': 'outra coisa não lida', 'unread': 'Não lido neste momento: {what}.', 'k_health': 'barra de vida: 60 % ou mais, 30 a 60 %, menos de 30 %',
        'k_group': 'grupo de monstros', 'k_low': 'vida baixa', 'k_more': 'outros monstros', 'party': 'Party',
        'party_why': 'Vida e mana são as mais novas que foram lidas nos últimos 2 s.', 'member': 'Membro', 'mean': 'média até aqui', 'dps': 'Dano/s',
        'hps': 'Cura/s', 'last': 'Última magia', 'ago': '{spell}, há {s} s', 'state': 'Não se sabe agora', 'no_data': 'não está nos dados', 'leader': 'líder',
        'not_read_now': 'não lido: {what}', 'not_seen_now': 'fora da vista: {what}', 'not_there': 'não está nos dados: {what}',
        'rate_why': 'Dano e cura por segundo são médias dos últimos 10 s, do painel da party ou do log do jogo.', 'ch_hp': 'vida', 'ch_mana': 'mana',
        'ch_attack': 'magias de ataque', 'ch_healing': 'magias de cura', 'ch_support': 'magias de suporte', 'ch_hit': 'dano', 'ch_heal': 'curas',
        'ch_xp': 'experiência', 'ch_loot': 'loot', 'ch_death': 'mortes', 'ch_cooldown': 'cooldowns', 'ch_use': 'itens', 'ch_effect': 'efeitos', 'ch_monsters': 'monstros', 'ch_position': 'lugar', 'moments': 'Momentos',
        'moments_why': 'Feitos por esta página a partir dos lugares e da vida: não estão na tela. Um grupo são {crowd} ou mais monstros a até {near} tiles '
                       'do líder (ou do personagem do vídeo) por {calm} s ou mais. Vida baixa é menos de {low} %.',
        'm_group': 'grupo: no máximo {n} monstros, {s} s', 'm_low': '{who}: vida em {v} %', 'm_cut': 'o vídeo pula', 'm_hole': 'sem imagem por {s} s',
        'm_none': 'Não há nenhum momento destes.', 'm_before': '‹ Momento', 'm_next': 'Momento ›', 'screen_of': 'Imagens da tela de {who} (n = {n}).',
        'screen_joined': 'A tela de {who} está junto em {n} de {of} imagens, onde um dos dois via o outro ou os dois lugares são do mapa.',
        'screen_agree': 'Os monstros dela na parte comum da vista: {p} no mesmo tile, {q} um ou dois tiles ao lado, os outros só nela (n = {n}).',
        'screen_clocks': 'A tela de {who} ficou de fora: quando os dois jogadores se veem, os lugares concordam em só {p} de {n} imagens. Os relógios das '
                         'duas fontes não combinam.',
        'screen_monsters': 'A tela de {who} ficou de fora: os dois lugares são do mapa, mas só {p} dos monstros dela na parte comum da vista estão no tile de um '
                           'daqui (n = {n}). Os relógios das duas fontes não combinam.',
        'screen_unchecked': 'Se os relógios das duas fontes combinam não pôde ser conferido: poucas imagens mostram a mesma coisa.',
        'no_areas': 'As áreas das magias, quantas criaturas elas acertaram e o dano de cada magia não estão nos dados desta hunt.',
        'screen_better': 'Com os tempos dela {s} s mais tarde, concordariam em {p} (n = {n}).',
        'screen_apart': 'Os lugares na tela de {who} não podem ser comparados: os dois se veem em só {n} imagens. As magias e a vida dela estão aqui, as '
                        'criaturas não.',
        'log_used': 'Linhas do log do jogo estão entre as ações. Elas têm segundos inteiros, então podem ficar até um segundo ao lado da imagem.',
        'index': 'Tabuleiros de hunts gravadas', 'i_hunt': 'Hunt', 'i_long': 'Duração', 'i_who': 'Quem é visto', 'i_screens': 'Telas', 'i_groups': 'Grupos',
        'i_monsters': 'Monstros', 'i_failed': 'sem página: {why}', 'i_min': '{n} min',
        'why_no_video': 'nenhuma tela tem imagens', 'why_no_pictures': 'sem imagens nesta parte', 'why_no_screen': 'sem tela desta pessoa',
        'why_not_complete': 'falta uma tabela', 'why_no_pyarrow': 'o pyarrow não está instalado', 'why_not_written': 'a página não pôde ser escrita',
        'why_damaged': 'um arquivo não pode ser lido, está danificado ou não é deste tipo',
        'i_note': 'Duração sem os buracos. Atrás de cada jogador: a parte das imagens em que ele foi lido. Monstros: os nomes mais lidos, com a parte deles '
                  'em todas as linhas de monstros.',
        'back_to': 'Todas as hunts', 'help': 'Como ler o tabuleiro',
        'notes': [
            'Cada imagem da leitura é um estado. Nada é inventado entre duas imagens, então uma criatura pula de tile em tile.',
            'Uma criatura que não está no tabuleiro pode ter estado lá: o leitor não acha todas. Uma barra de vida vazia não foi lida.',
            'Criaturas claras foram lidas com confiança baixa (menos de 0,5). Os números da análise deixam essas de fora.',
            'Tiles escuros são os em que alguém esteve: em qualquer momento quando o lugar no mapa foi lido, senão dentro de um minuto, porque um lugar que '
            'só é contado pelos passos fica errado com o tempo. Eles não são um mapa: uma parede e um tile em que ninguém esteve parecem iguais.',
            'A área de uma magia e os números dela só aparecem quando a leitura os tem. "%" é mudança da barra de vida, e um número sem ele são pontos.',
            '"Na área" conta as criaturas nos tiles de uma magia: é a melhor contagem de acertos. "Com sinal de acerto" são as que perderam barra ou '
            'receberam um número. Um acerto pequeno não mexe na barra, então uma criatura sem sinal também pode ter sido atingida.',
            'Não está em um vídeo: paredes e chão do mapa, campos no chão, quem um monstro acertou, o dano dos outros quando nenhum painel mostra, e tudo '
            'que está fora da imagem.',
            'A vista em volta do personagem mostra os 15 x 11 tiles do jogo. As outras duas vistas mostram mais tiles; a moldura nelas é o que o jogo '
            'mostra, e uma moldura tracejada é o que outra tela mostra.',
        ],
        'made': 'Feito com o tibia-vod-reader {version} a partir das imagens de um vídeo.', 'no_script': 'Esta página precisa de JavaScript.',
    },
}

STYLE = """
:root { --monster: #8c5a12; --summon: #c43f94; --knight: #566779; --paladin: #a87b00; --druid: #2b8a3e; --sorcerer: #7448c8; --monk: #00808c; --gold: #d9a400;
  --well: #008a17; --hurt: #d28e05; --sa: #0a7e3a; --sb: #a09600; --sc: #3245b7; --sd: #b3647e; --se: #3c88b8; --sf: #881d83 }
@media (prefers-color-scheme: dark) { :root { --monster: #b5803a; --summon: #dc5fae; --knight: #93a5b8; --paladin: #d3a62a; --druid: #54b368;
  --sorcerer: #a184ea;
  --monk: #33aab5; --gold: #ffcf3d; --well: #0aac23; --hurt: #fbb315; --sa: #2f7442; --sb: #a99f1a; --sc: #4b67fa; --sd: #d17f99; --se: #59a4d6; --sf: #bd35b6 } }
[hidden] { display: none !important }
main { max-width: 1500px; padding: 16px } header { margin-bottom: 12px }
.card { margin: 0 } h2 { font-size: 16px; margin: 0 0 6px } .sub { font-size: 12.5px } button, select, input { font: inherit; color: inherit }
.desk { display: grid; gap: 12px; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); grid-template-rows: auto auto minmax(0, 1fr);
  grid-template-areas: "board film" "board own" "board acts" "play play" "party party" "marks all" "help help" }
.film .desk { grid-template-columns: repeat(2, minmax(0, 1fr)); grid-template-rows: none;
  grid-template-areas: "board film" "play play" "own acts" "party party" "marks all" "help help" }
.a-board { grid-area: board } .a-film { grid-area: film } .a-own { grid-area: own } .a-acts { grid-area: acts } .a-play { grid-area: play }
.a-all { grid-area: all }
.a-help { grid-area: help } .a-party { grid-area: party } .a-marks { grid-area: marks }
.stage { position: relative } #board { display: block; width: 100%; aspect-ratio: 15/11; cursor: crosshair; touch-action: none }
#tip { position: absolute; width: 220px; padding: 8px 10px; background: var(--card); border: 1px solid var(--axis); border-radius: 8px; font-size: 12px;
  line-height: 1.4;
  pointer-events: none; z-index: 2 } #tip p + p { margin-top: 6px } #tip span { display: block; color: var(--soft) }
.keys { margin: 10px 0 0 } .keys i { background: none; vertical-align: -2px; height: 12px } .keys .fill { background: var(--k) } .keys .pale { opacity: .4 }
.keys .edge { border: 1.5px solid var(--k) } .keys .faint { opacity: .35 } .keys .two { outline: 1.5px solid var(--k); outline-offset: 1px; margin-left: 3px }
.keys .small { width: 9px; height: 9px; vertical-align: -1px }
.keys .corner { border-top-right-radius: 0; background: linear-gradient(45deg, transparent 65%, var(--k) 65%) }
.keys .round, .k.k0, .k.k1 { border-radius: 50% } .keys .dash { border-style: dashed } .keys .dots { border-style: dotted }
.keys .six, .k.k3 { clip-path: polygon(0 50%, 20% 0, 80% 0, 100% 50%, 80% 100%, 20% 100%); border-radius: 0 }
.keys .rule { height: 0; border-top: 2.5px solid var(--k); width: 16px; vertical-align: 3px }
.keys .rise { height: 12px; width: 0; border-left: 2px solid var(--k) }
.keys .cross { font: 700 13px/12px system-ui, sans-serif; width: auto; color: var(--soft) }
video { display: block; width: 100%; max-height: 62vh; background: #000; border-radius: 6px; margin-bottom: 10px }
.a-film label { display: block; font-size: 12.5px; margin-top: 8px } .a-film input[type=number] { width: 7em }
.a-film input[type=file] { max-width: 100%; margin-top: 8px }
.warn { font-size: 12.5px; margin-top: 8px } .warn:not(:empty) { border-left: 3px solid var(--warn); padding-left: 8px }
.meter { display: grid; grid-template-columns: 4em minmax(0, 1fr) minmax(12em, auto); gap: 10px; align-items: center; margin-bottom: 4px;
  font-variant-numeric: tabular-nums }
.meter b { height: 10px; background: var(--grid); border-radius: 4px; overflow: hidden } .meter i { display: block; height: 100% }
.meter .v { font-size: 12.5px }
.chip { display: inline-block; border: 1px solid var(--grid); border-radius: 99px; padding: 0 9px; margin-left: 6px }
.chip.attack, .chip.healing, .chip.support { color: var(--ink) }
.chip.attack { border-color: var(--attack) } .chip.healing { border-color: var(--healing) } .chip.support { border-color: var(--support) }
#marks a { display: inline-block; min-width: 4.6em; padding-right: 8px; color: var(--soft); font-variant-numeric: tabular-nums }
#link { color: var(--soft); font-size: 12.5px }
#acts, #marks { margin: 8px 0 0; padding: 0; list-style: none; height: 17em; overflow-y: auto } #marks { height: auto; max-height: 24em }
#acts li, #marks li { padding: 2px 0; color: var(--soft); overflow-wrap: anywhere }
#acts b { font-weight: 400 } #acts .now, #marks .now { color: var(--ink) } #acts .now b { font-weight: 600 } #acts small { color: inherit }
#acts button { border: 0; background: none; padding: 0 8px 0 0; min-width: 4.6em; text-align: left; color: var(--soft); cursor: pointer;
  font-variant-numeric: tabular-nums }
.k { display: inline-block; width: 9px; height: 9px; border-radius: 2px; margin-right: 7px; background: var(--other) } .k.attack { background: var(--attack) }
.k.healing { background: var(--healing) } .k.support { background: var(--support) } .k.health { background: var(--health) } .k.mana { background: var(--mana) }
.k0, .k1 { background: var(--one) }
.k-knight { background: var(--knight) } .k-paladin { background: var(--paladin) } .k-druid { background: var(--druid) }
.k-sorcerer { background: var(--sorcerer) }
.k-monk { background: var(--monk) } .k.lead { outline: 1.5px solid var(--gold); outline-offset: 1.5px }
.mini { display: inline-block; width: 90px; height: 8px; border-radius: 4px; background: var(--grid);
  overflow: hidden; margin-right: 8px } .mini i { display: block; height: 100% } .k2 { background: var(--monster) }
.k3 { background: var(--summon) }
.line { position: relative; margin: 0 8px } #strip { display: block; width: 100%; height: 44px; cursor: pointer }
#now { position: absolute; top: 0; bottom: 0; width: 2px; margin-left: -1px;
  background: var(--ink); pointer-events: none }
#slider { width: 100%; margin: 4px 0 8px; accent-color: var(--one) } .bar-of { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px }
.bar-of button, select, .a-film input { background: var(--card); border: 1px solid var(--axis); border-radius: 6px; padding: 5px 10px }
.bar-of button { cursor: pointer }
#play { min-width: 6.5em; font-weight: 600 } #time { font-size: 18px; font-weight: 600; font-variant-numeric: tabular-nums; min-width: 9.5em }
.bar-of label { font-size: 12.5px; color: var(--soft) }
.bar-of select { color: var(--ink); margin-left: 6px } #all tr, #party tr { cursor: pointer }
#all .chosen, #party .chosen { background: rgba(var(--heat), .14) } #all th, #party th { background: none; position: static }
td, tbody th { padding-block: 3px }
:focus-visible { outline: 2px solid var(--one); outline-offset: 2px }
@media (max-width: 900px) { .desk, .film .desk { grid-template-columns: minmax(0, 1fr); grid-template-rows: none;
  grid-template-areas: "board" "film" "play" "own" "party" "acts" "marks" "all" "help" } .meter { grid-template-columns: 4em minmax(0, 1fr) }
.meter .v { grid-column: 2 } }
"""
