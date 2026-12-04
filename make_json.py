# Writes a public JSON feed of the tracker's games, for sites and apps that
# show them, from the files tracker.py already writes:
#
#   gamelist.txt                     -> tracker/games.json
#   tracker/archive_data/game-*      -> tracker/archive.json
#   tracker/archive_data/old/game-*     tracker/archive_json/game-*.json
#
# tracker/ is served to the public, so nothing written there may hold an IP
# address: every game is rebuilt from an allowlist of fields.

import argparse
import json
import logging
import os
import re
import time

# how many archived games archive.json lists, newest first
ARCHIVE_COUNT = 100

# player colors by color number, as on the HTML pages (with alt_colors on,
# colors 5 and 6 are purple and white)
PLAYER_COLORS = ('#7878B8', '#D80000', '#00B800', '#F058F8',
                 '#F88000', '#C08830', '#70A860', '#E8E800')
ALT_PLAYER_COLORS = {5: '#7828C8', 6: '#F8F8F8'}

logger = logging.getLogger('make_json')


def load_json(filename):
    # returns False for a file that is missing, half written or not JSON,
    # so the caller can skip it and try again next time
    try:
        with open(filename, 'r') as data_file:
            return json.loads(data_file.read())
    except (OSError, ValueError):
        logger.warning('Skipping unreadable file {0}'.format(filename))
        return False


def write_json(data, filename):
    # write to a temporary file first and then swap it in, so the web server
    # never hands out a half-written file
    try:
        with open(filename + '.tmp', 'w') as data_file:
            data_file.write(json.dumps(data))
        os.replace(filename + '.tmp', filename)
        return True
    except OSError:
        logger.exception('Error writing {0}'.format(filename))
        return False


def feed_text(text):
    # game and team names are typed by the host, so drop anything shaped
    # like an IPv4 address
    return re.sub(r'\d{1,3}(\.\d{1,3}){3}', '', str(text))


def feed_game(game):
    # Build the public view of a game from an allowlist of fields. Never copy
    # the game dict itself: it holds the host's ip, port, register_ip and
    # register_port, and whatever gets added to it later.
    team_game = game.get('mode') in (1, 4, 6)
    start_time = game.get('start_time')

    # as the tracker page says it (my_determine_joinable): Open while starting,
    # otherwise open unless the host closed it or refuses players
    if game.get('status') == 4:
        joinable = True
    elif 'flags' in game and 'refuse_players' in game:
        joinable = (game['flags'] & 1) == 0 and game['refuse_players'] == 0
    else:
        joinable = None

    feed = {'game_id': int(game['game_id']),
            'game': 'D{0}'.format(int(game['version'])),
            'game_name': feed_text(game.get('netgame_name', '')),
            'mission_title': feed_text(game.get('mission_title', '')),
            'mission_name': feed_text(game.get('mission_name', '')),
            'level_num': game.get('level_num'),
            'level_time': None,
            'mode': game.get('mode'),
            'status': game.get('status'),
            'num_players': game.get('players'),
            'max_players': game.get('max_players'),
            'joinable': joinable,
            'kill_goal': game.get('kill_goal'),
            'team_game': team_game,
            'teams': None,
            'start_time': int(start_time) if start_time else None,
            'players': []}

    # the rest only comes with a full game info response
    if not game.get('detailed'):
        return feed

    # level_time is a fixed point number (16.16) of seconds
    feed['level_time'] = int(game.get('level_time', 0) / 65536)

    if team_game:
        feed['teams'] = []
        for x in range(0, 2):
            feed['teams'].append({
                'name': feed_text(game.get('team{0}_name'.format(x), '')),
                'kills': int(game.get('team{0}_kills'.format(x), 0))})

    # player slots in use, so each kill_table lines up with the players list
    slots = [x for x in range(0, 8) if game.get('player{0}name'.format(x))]

    for x in slots:
        player = 'player{0}'.format(x)

        if team_game:
            team = (int(game.get('team_vector', 0)) >> x) & 1
            color = team
        else:
            team = None
            color = x
            if game.get('allow_colors') and 0 <= game.get(player + 'color', x) <= 7:
                color = game[player + 'color']

        if game.get('alt_colors') and color in ALT_PLAYER_COLORS:
            color = ALT_PLAYER_COLORS[color]
        else:
            color = PLAYER_COLORS[color]

        kill_table = game.get(player + 'kill_table', [])

        feed['players'].append({
            'name': feed_text(game[player + 'name']),
            'color': color,
            'team': team,
            'kills': int(game.get(player + 'kills', 0)),
            'deaths': int(game.get(player + 'deaths', 0)),
            'kill_table': [int(kill_table[s]) if s < len(kill_table) else 0
                           for s in slots],
            'connected': game.get(player + 'connected', 0) != 0})

    return feed


def feed_games(gamelist):
    # games.json: every confirmed game, keyed by game ID
    data = load_json(gamelist)
    if data is False:
        return False

    feed = {'generated': int(time.time()),
            'tracker_time': int(os.path.getmtime(gamelist)),
            'games': {}}
    for i in data:
        try:
            if data[i]['confirmed']:
                game = feed_game(data[i])
                feed['games'][str(game['game_id'])] = game
        except (KeyError, TypeError, ValueError):
            logger.warning('Skipping unreadable game in {0}'.format(gamelist))
    return feed


def feed_archived_game(filename):
    # an archived game, as stale_game() in tracker.py writes it: one game,
    # keyed by its host's ip:port
    data = load_json(filename)
    if not data:
        return False

    try:
        game = list(data.values())[0]
        if not game['confirmed']:
            return False
        feed = feed_game(game)
        feed['archive_time'] = int(game['archive_time'])
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        logger.warning('Skipping unreadable game in {0}'.format(filename))
        return False

    name = os.path.basename(filename)
    feed['page'] = 'archive/{0}.html'.format(name)
    feed['json'] = 'archive_json/{0}.json'.format(name)
    return feed


def make_json(folder):
    tracker_dir = os.path.join(folder, 'tracker')
    archive_data = os.path.join(tracker_dir, 'archive_data')
    json_dir = os.path.join(tracker_dir, 'archive_json')
    if not os.path.isdir(json_dir):
        os.mkdir(json_dir)

    feed = feed_games(os.path.join(folder, 'gamelist.txt'))
    if feed:
        write_json(feed, os.path.join(tracker_dir, 'games.json'))

    # archived games: new ones in archive_data, and the ones web_interface.py
    # has already turned into pages in archive_data/old, newest first
    archived = []
    for d in (archive_data, os.path.join(archive_data, 'old')):
        if os.path.isdir(d):
            for f in os.listdir(d):
                if re.match(r'^game-', f):
                    filename = os.path.join(d, f)
                    try:
                        archived.append((os.path.getmtime(filename), filename))
                    except OSError:
                        pass
    archived.sort(reverse=True)

    archive = []
    for mtime, filename in archived:
        name = os.path.basename(filename)
        json_file = os.path.join(json_dir, name + '.json')

        # each archived game gets its own JSON file, written once
        if len(archive) >= ARCHIVE_COUNT and os.path.exists(json_file):
            continue

        game = feed_archived_game(filename)
        if not game:
            continue
        if not os.path.exists(json_file):
            write_json(game, json_file)
        if len(archive) < ARCHIVE_COUNT:
            archive.append(game)

    archive.sort(key=lambda game: game['archive_time'], reverse=True)
    write_json({'generated': int(time.time()), 'games': archive},
               os.path.join(tracker_dir, 'archive.json'))


### Main Body ###
if __name__ == '__main__':
    logging.basicConfig(format='%(asctime)s: %(levelname)s: %(message)s',
                        level=logging.INFO)

    parser = argparse.ArgumentParser(
        description='Write the public JSON feed of games (tracker/games.json '
                    'and tracker/archive.json)', prog='make_json')
    parser.add_argument('folder', nargs='?', default='.',
                        help='the folder tracker.py runs in, which holds '
                             'gamelist.txt and tracker/ (default: .)')
    parser.add_argument('--every', dest='every', type=float, metavar='SECONDS',
                        help='keep running, writing the feed every SECONDS')
    args = parser.parse_args()

    if not os.path.isdir(os.path.join(args.folder, 'tracker')):
        parser.error('no tracker folder in {0}'.format(args.folder))

    while True:
        make_json(args.folder)
        if not args.every:
            break
        time.sleep(args.every)
