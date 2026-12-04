# Tests for make_json.py. Run with: python3 -m unittest test_make_json

import json
import logging
import os
import re
import shutil
import tempfile
import time
import unittest

import make_json

IP = re.compile(r'\d{1,3}(\.\d{1,3}){3}')


def game(game_id, ip, port, names, mode=0, detailed=1, **extra):
    # a game as tracker.py saves it in gamelist.txt and archive_data
    data = {'confirmed': 1, 'pending_info_reqs': 0, 'start_time': time.time() - 600,
            'detailed': detailed, 'netgame_proto': 30005, 'main_tracker': 0,
            'tweet': 1, 'tracker_ver': 0, 'version': 1, 'port': port,
            'game_id': game_id, 'release_major': 1, 'release_minor': 1,
            'release_micro': 0, 'ip': ip, 'register_ip': ip,
            'register_port': 51234, 'netgame_name': 'game', 'mission_title':
            'Vertigo Series', 'mission_name': 'vertigo', 'level_num': 3,
            'mode': mode, 'refuse_players': 0, 'difficulty': 2, 'status': 1,
            'players': len(names), 'max_players': 8, 'flags': 0}
    if detailed:
        data.update({'team_vector': 0, 'team0_name': 'Blue', 'team1_name': 'Red',
                     'team0_kills': 0, 'team1_kills': 0, 'kill_goal': 20,
                     'level_time': 125 * 65536, 'alt_colors': 0, 'allow_colors': 0})
        for x in range(0, 8):
            player = 'player{0}'.format(x)
            data[player + 'name'] = names[x] if x < len(names) else ''
            data[player + 'connected'] = 1
            data[player + 'color'] = x
            data[player + 'kills'] = x
            data[player + 'deaths'] = 1
            data[player + 'kill_table'] = [x * 10 + y for y in range(0, 8)]
    data.update(extra)
    return data


class MakeJsonTest(unittest.TestCase):

    def setUp(self):
        # skipped files are expected here, so keep their warnings quiet
        make_json.logger.setLevel(logging.ERROR)
        self.folder = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.folder, 'tracker', 'archive_data', 'old'))

    def tearDown(self):
        shutil.rmtree(self.folder)

    def write(self, name, data, mtime=None):
        filename = os.path.join(self.folder, name)
        with open(filename, 'w') as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        if mtime:
            os.utime(filename, (mtime, mtime))

    def read(self, name):
        with open(os.path.join(self.folder, 'tracker', name)) as f:
            return json.load(f)

    def run_make_json(self, gamelist):
        self.write('gamelist.txt', gamelist)
        make_json.make_json(self.folder)

    def served_files(self):
        # everything under tracker/ except archive_data, which isn't served
        for root, dirs, names in os.walk(os.path.join(self.folder, 'tracker')):
            if 'archive_data' in dirs:
                dirs.remove('archive_data')
            for name in names:
                with open(os.path.join(root, name)) as f:
                    yield name, f.read()

    def test_no_address_reaches_a_served_file(self):
        now = time.time()
        live = game(11, '203.0.113.7', 42424, ['alpha', 'bravo'],
                    netgame_name='join 203.0.113.7', team0_name='10.1.2.3')
        peer = game(12, '198.51.100.9', 42425, [], detailed=0, ipv6=0)
        self.write('tracker/archive_data/game-a', {'192.0.2.44:42426': game(
            13, '192.0.2.44', 42426, ['carol', 'dave'], archive_time=now)})
        self.run_make_json({'203.0.113.7:42424': live, '198.51.100.9:42425': peer})

        files = dict(self.served_files())
        self.assertEqual(sorted(files), ['archive.json', 'game-a.json', 'games.json'])
        for name, text in files.items():
            self.assertIsNone(IP.search(text), name)
            for value in ('42424', '42425', '42426', '51234',
                          '"ip"', '"port"', 'register', 'ipv6'):
                self.assertNotIn(value, text, name)

    def test_games(self):
        anarchy = game(11, '203.0.113.7', 42424, ['alpha', 'bravo', 'carol'],
                       allow_colors=1, alt_colors=1, player0color=6,
                       player1connected=0)
        team = game(12, '198.51.100.9', 42425, ['dave', 'erin'], mode=1,
                    team_vector=2, team0_kills=7, team1_kills=4, flags=1)
        peer = game(13, '192.0.2.44', 42426, [], detailed=0, start_time=0)
        unconfirmed = game(14, '192.0.2.45', 42427, ['frank'], confirmed=0)
        self.run_make_json({'a:1': anarchy, 'b:2': team, 'c:3': peer, 'd:4': unconfirmed})

        feed = self.read('games.json')
        self.assertEqual(sorted(feed['games']), ['11', '12', '13'])
        self.assertIn('generated', feed)
        self.assertIn('tracker_time', feed)

        a = feed['games']['11']
        self.assertEqual((a['game_id'], a['game'], a['level_time'], a['kill_goal']),
                         (11, 'D1', 125, 20))
        self.assertEqual((a['num_players'], a['max_players'], a['joinable']), (3, 8, True))
        self.assertFalse(a['team_game'])
        self.assertIsNone(a['teams'])
        self.assertEqual([p['name'] for p in a['players']], ['alpha', 'bravo', 'carol'])
        self.assertEqual([p['connected'] for p in a['players']], [True, False, True])
        self.assertEqual([p['color'] for p in a['players']],
                         ['#F8F8F8', '#D80000', '#00B800'])
        self.assertEqual(a['players'][2]['kill_table'], [20, 21, 22])

        t = feed['games']['12']
        self.assertFalse(t['joinable'])
        self.assertTrue(t['team_game'])
        self.assertEqual(t['teams'], [{'name': 'Blue', 'kills': 7},
                                      {'name': 'Red', 'kills': 4}])
        self.assertEqual([p['team'] for p in t['players']], [0, 1])
        self.assertEqual([p['color'] for p in t['players']], ['#7878B8', '#D80000'])

        p = feed['games']['13']
        self.assertEqual((p['players'], p['level_time'], p['start_time']), ([], None, None))
        self.assertEqual((p['num_players'], p['max_players']), (0, 8))

    def test_archive(self):
        now = time.time()
        self.write('tracker/archive_data/old/game-old', {'a:1': game(
            21, '203.0.113.7', 1, ['alpha'], archive_time=now - 60)}, now - 60)
        self.write('tracker/archive_data/game-new', {'b:2': game(
            22, '203.0.113.8', 2, ['bravo'], archive_time=now)}, now)
        self.write('tracker/archive_data/game-unconfirmed', {'c:3': game(
            23, '203.0.113.9', 3, ['carol'], archive_time=now, confirmed=0)})
        self.write('tracker/archive_data/game-half-written', '{"d:4": {"conf')
        self.run_make_json({})

        archive = self.read('archive.json')['games']
        self.assertEqual([g['game_id'] for g in archive], [22, 21])
        self.assertEqual(archive[0]['page'], 'archive/game-new.html')
        self.assertEqual(archive[0]['json'], 'archive_json/game-new.json')
        self.assertEqual(archive[0]['archive_time'], int(now))
        self.assertEqual(self.read('archive_json/game-old.json'), archive[1])
        self.assertEqual(sorted(os.listdir(os.path.join(
            self.folder, 'tracker', 'archive_json'))), ['game-new.json', 'game-old.json'])

    def test_unreadable_gamelist_keeps_last_feed(self):
        self.run_make_json({'a:1': game(31, '203.0.113.7', 1, ['alpha'])})
        self.run_make_json('{"a:1": {"confirmed"')
        self.assertEqual(list(self.read('games.json')['games']), ['31'])


if __name__ == '__main__':
    unittest.main()
