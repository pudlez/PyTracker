PyTracker
=========
PyTracker is a reverse-engineered version of the DXX Rebirth Tracker, written in python. 
Arch wrote this using the PyCharm python IDE on top of Python 3.4 and tested it down to Python 3.2

PuDLeZ took over hosting it on March 1, 2020. The tracker is currently using Python 3.8 but will soon be targeting Python 3.12

Contributers
============
* [Arch](https://github.com/adam2104)
* [Roncli](https://github.com/roncli)
* [PuDLeZ](https://github.com/pudlez)
* [Arne](https://github.com/arbruijn)


Files
-----
This package consists of four main files:

*    dxxtoolkit.py - general toolkit for communicating with DXX Rebirth and Retro clients
*    tracker.py - the actual tracker implementation
*    web_interface.py - generates static .html pages for game stats and game archives
*    my_functions.py - a few shared functions used by tracker.py and web_interface.py

Command Line Options
--------------------

```
--int_ip
        Specify one or more internal IP addresses. These IP addresses will be 
        replaced with the external IP address of the tracker when an external 
        host queries the tracker for a game hosted by an internal host. This 
        is useful if you host the tracker on the same network used for playing 
        the game.

--ext_ip
        Required if "--int_ip" is configured. This is the IP address that will 
        be sent when the internal IP address is replaced when replying to game 
        list requests. This will accept an IP address or a hostname.

--peer_hostname
        Specifies the IP address of a peer tracker to query for its game list. 
        That game list will then be merged with the game list maintained by 
        PyTracker. This will accept an IP address or a hostname.

--peer_port
        Specifies the port number of the peer tracker. This defaults to 42420.
```

Usage
-----
```
python3 tracker.py
```

JSON Feed
---------
make_json.py writes a public JSON feed of games for sites and apps that show them. It reads the
files tracker.py writes (gamelist.txt and tracker/archive_data) and writes:

*    tracker/games.json - every confirmed game, keyed by game ID
*    tracker/archive.json - the 100 most recently archived games, newest first
*    tracker/archive_json/game-*.json - one file per archived game, named like its page in
     tracker/archive

Run it from the folder tracker.py runs in, or give that folder as an argument. It runs once, or
keeps running with --every. It only needs Python 3.8 or later.

```
python3 make_json.py /path/to/tracker/folder --every 5
```

To run its tests: `python3 -m unittest test_make_json`

The feed never includes an IP address or port. Each game is rebuilt from a list of allowed fields,
and anything in a game or team name shaped like an IPv4 address is dropped.

Each game has:

```
game_id        game ID chosen by the host
game           "D1" or "D2"
game_name      game name
mission_title  mission title
mission_name   mission file name
level_num      level number
level_time     host's level time in seconds (the game only updates it when someone joins)
mode           0 Anarchy, 1 Team Anarchy, 2 Robot Anarchy, 3 Cooperative,
               4 Capture the Flag, 5 Hoard, 6 Team Hoard, 7 Bounty
status         0 Menu, 1 Playing, 2 Browsing, 3 Waiting, 4 Starting, 5 End Level
num_players    players in the game
max_players    most players the game takes
joinable       true when open to join, false when closed or refusing players
kill_goal      kill goal, 0 for none
team_game      true for team games
teams          team games: [{"name", "kills"}, ...] for teams 0 and 1, otherwise null
start_time     approximate start time (Unix seconds), null until the game starts
players        [{"name", "color", "team", "kills", "deaths", "kill_table", "connected"}, ...]
archive_time   archived games: when the game ended (Unix seconds)
page, json     archived games: its page and JSON file, relative to tracker/
```

level_time, teams and players need a full game info response, so they stay null or empty until the
tracker gets one. color is the player's ship color as #RRGGBB (the team's color in team games).
team is 0 or 1 in team games, otherwise null. kill_table[n] is how many times the player killed
players[n]. connected is false for a player who left. Both files have a "generated" time (Unix
seconds), and games.json also has "tracker_time", the last time tracker.py wrote gamelist.txt.
