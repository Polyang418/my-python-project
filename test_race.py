import unittest
from threading import Thread
from urllib.request import Request, urlopen
import json
from unittest.mock import patch

import race


class RoomTests(unittest.TestCase):
    def setUp(self):
        race.rooms.clear()

    @patch("race.monotonic", return_value=100)
    def test_independent_races(self, clock):
        def join(code, name):
            return race.game(dict(action="join", code=code, name=name))["token"]

        a = join("blue", "Sam")
        b = join("BLUE", "Jo")
        c = join("red", "Sam")
        for token in (a, b):
            state = race.game(dict(code="BLUE", token=token, action="ready"))
        self.assertEqual(state["remaining"], 3)
        clock.return_value = 104
        result = race.game(dict(code="BLUE", token=a, round=103, typed=race.rooms["BLUE"].target))
        self.assertEqual(result["winner"], "Sam")
        again = race.game(dict(code="BLUE", token=b, round=103, typed=race.rooms["BLUE"].target))
        self.assertEqual([(p["name"], p["wins"]) for p in again["players"]],
                         [("Sam", 1), ("Jo", 0)])
        other = race.game(dict(code="RED", token=c))
        self.assertIsNone(other["round"])
        self.assertFalse(other["winner"])
        self.assertEqual(len(other["players"]), 1)
        self.assertIn("error", race.game(dict(code="RED", token=a)))
        clock.return_value = 121
        join("", "Lee")
        self.assertEqual(list(race.rooms), ["MAIN"])

    def test_invalid_code(self):
        self.assertIn("error", race.game(dict(action="join", code="!", name="Lee")))

    def test_first_player_sets_level(self):
        first = race.game(dict(action="join", name="Sam", level="Easy"))
        second = race.game(dict(action="join", name="Jo", level="Hard"))
        self.assertEqual(second["level"], "Easy")
        for player in (first, second):
            race.game(dict(action="ready", token=player["token"]))
        self.assertIn(race.rooms["MAIN"].target, race.LEVELS["Easy"])

    def test_finish_time_stops(self):
        room = race.Room("Easy")
        a,b = [room.play(dict(action="join", name=n), 0)["token"] for n in "ab"]
        for token in (a,b):
            room.play(dict(action="ready",token=token), 0)
        room.play(dict(token=a, typed=room.target, round=3), 8)
        self.assertEqual(room.play(dict(token=b), 11)["remaining"], -5)

    def test_mistake_progress(self):
        room = race.Room("Easy")
        token = room.play(dict(action="join",name="Ana"),0)["token"]
        room.start, room.target = 1, "abcd"
        for typed, expected in [("abc",75),("ax",25),("x",0)]:
            state = room.play(dict(token=token,round=1,typed=typed),2)
            self.assertEqual(state["players"][0]["progress"],expected)

    def test_new_prompt(self):
        room = race.Room("Normal")
        room.target = race.TRACKS[0]
        for name in "ab":
            token = room.play(dict(action="join", name=name), 0)["token"]
            room.play(dict(action="ready",token=token), 0)
        self.assertNotEqual(room.target, race.TRACKS[0])

    def test_cancel_ready(self):
        room = race.Room("Normal")
        token = room.play(dict(action="join",name="Jo"),0)["token"]
        for action,expected in [("ready",True),("wait",False)]:
            self.assertEqual(room.play(dict(action=action,token=token),1)["players"][0]["ready"],expected)

    def test_leave(self):
        s = race.game(dict(action="join",name="A"))
        self.assertTrue(race.game(dict(action="leave",token=s["token"]))["left"])
        self.assertIn("token",race.game(dict(action="join",name="A")))

    def test_field_types(self):
        for value in (None, [], {"name":42}, {"typed":[]}, {"action":"join","level":{}}):
            self.assertIn("error",race.game(value))
        self.assertFalse(race.rooms)

    def test_invisible_name(self):
        for name in ("A\x00B", "A\u202eB", "A\nB"):
            self.assertIn("error",race.game(dict(action="join",name=name)))

    def test_empty_rooms(self):
        race.game(dict(action="join",name=""))
        self.assertFalse(race.rooms)
        s = race.game(dict(action="join",name="A"))
        race.game(dict(action="leave",token=s["token"]))
        self.assertFalse(race.rooms)

    def test_countdown_exit(self):
        room = race.Room("Easy")
        a,b = [room.play(dict(action="join",name=n),0)["token"] for n in "ab"]
        for t in (a,b):
            room.play(dict(action="ready",token=t),0)
        room.play(dict(action="leave",token=b),1)
        self.assertIsNone(room.play(dict(token=a),4)["round"])

    def test_post_race_entry(self):
        room = race.Room("Normal")
        room.play(dict(action="join",name="Jo"),0)
        room.start,room.winner,room.finish = 1,"Sam",3
        room.play(dict(action="join",name="Ana"),4)
        self.assertTrue(room.players)

    def test_winner_persists(self):
        room = race.Room("Easy")
        token = room.play(dict(action="join",name="Jo"),60)["token"]
        room.start, room.winner, room.finish = 1,"Jo",59
        self.assertEqual(room.play(dict(token=token),62)["winner"],"Jo")

    def test_ascii_codes(self):
        for code in ("ß", "ı", "ä"):
            self.assertIn("error", race.game(dict(action="join",name="Jo",code=code)))

    def test_capacity(self):
        with patch.object(race,"MAX_ROOMS",1):
            race.game(dict(action="join",name="A"))
            self.assertIn("error",race.game(dict(action="join",code="B",name="B")))
            self.assertIn("token",race.game(dict(action="join",name="B")))

    def test_health(self):
        body = race.app(dict(PATH_INFO="/health",REQUEST_METHOD="GET"),lambda *_:None)
        self.assertEqual(body,[b"ok"])
        self.assertFalse(race.rooms)

    def test_no_cache(self):
        headers = {}
        race.app(dict(PATH_INFO="/",REQUEST_METHOD="GET"),lambda _, h: headers.update(h))
        self.assertEqual(headers["Cache-Control"],"no-store")

    def test_page_headers(self):
        headers = {}
        race.app(dict(PATH_INFO="/",REQUEST_METHOD="GET"),lambda _,h: headers.update(h))
        self.assertIn("frame-ancestors 'none'",headers["Content-Security-Policy"])
        self.assertEqual(headers["Referrer-Policy"],"no-referrer")

    def test_race_method(self):
        status = []
        race.app(dict(PATH_INFO="/race", REQUEST_METHOD="GET"),lambda s,h: status.append(s))
        self.assertTrue(status[0].startswith("405"))

    def test_reject_text(self):
        status = []
        race.app(dict(PATH_INFO="/race",REQUEST_METHOD="POST",CONTENT_TYPE="text/plain"),lambda s,h:status.append(s))
        self.assertTrue(status[0].startswith("415"))

    def test_oversize(self):
        status = []
        env = dict(PATH_INFO="/race",REQUEST_METHOD="POST",CONTENT_TYPE="application/json",CONTENT_LENGTH="2049")
        race.app(env,lambda s,h:status.append(s))
        self.assertTrue(status[0].startswith("413"))

    def test_short_body(self):
        from io import BytesIO
        env = dict(PATH_INFO="/race",REQUEST_METHOD="POST",CONTENT_TYPE="application/json",CONTENT_LENGTH="5")
        env["wsgi.input"] = BytesIO(b"{}")
        status = []
        race.app(env,lambda s,h:status.append(s))
        self.assertTrue(status[0].startswith("400"))

    def test_drill_menu(self):
        for name, prompts in race.DRILLS.items():
            with self.subTest(name=name):
                self.assertIn(race.html.escape(name).encode(), race.PAGE)
                self.assertGreaterEqual(len(set(prompts)), 3)
                for text in prompts:
                    self.assertTrue(text.isascii() and text.isprintable())
                    self.assertTrue(5 <= len(text) <= 160)
                    self.assertEqual(text.strip(), text)


class BrowserSessionTests(unittest.TestCase):
    def setUp(self):
        race.rooms.clear()
        self.server = race.make_server("127.0.0.1", 0, race.app, handler_class=race.RequestHandler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, **data):
        req = Request(self.url + "/race", json.dumps(data).encode(), {"Content-Type":"application/json"})
        with urlopen(req, timeout=3) as response:
            return json.load(response)

    def test_page(self):
        with urlopen(self.url, timeout=3) as response:
            self.assertEqual(response.read(),race.PAGE)
            self.assertEqual(response.headers.get_content_type(),"text/html")


    def test_full_lobby(self):
        players = [self.request(action="join",name=str(i)) for i in range(8)]
        self.assertEqual(len(players[-1]["players"]),8)
        self.assertEqual(players[-1]["seats"],0)
        self.assertIn("error",self.request(action="join",name="extra"))
        self.assertIn("token",self.request(action="join",name="extra",code="next"))

    def test_session_privacy(self):
        a = self.request(action="join",name="A")
        b = self.request(action="join",name="B")
        self.assertNotIn(a["token"],json.dumps(b))
        self.assertNotIn(b["token"],json.dumps(self.request(token=a["token"])))

    def test_false_start(self):
        with patch.object(race,"monotonic",return_value=1):
            for name in "ab":
                token = self.request(action="join",name=name)["token"]
                data = self.request(action="ready",token=token)
            self.assertEqual(data["target"],"")
            early = self.request(token=token,typed=race.rooms["MAIN"].target,round=data["round"])
            self.assertFalse(early["winner"])

    def test_rematch(self):
        with patch.object(race,"monotonic",return_value=1) as clock:
            tokens = [self.request(action="join",name=n)["token"] for n in "ab"]
            for t in tokens:
                state = self.request(token=t,action="ready")
            clock.return_value = 6
            target = self.request(token=tokens[0])["target"]
            win = self.request(token=tokens[0],round=state["round"],typed=target)
            self.assertEqual(win["winner"],"a")
            self.assertEqual([p["streak"] for p in win["players"]],[1,0])
            for t in tokens:
                next_race = self.request(token=t,action="ready")
            self.assertEqual(next_race["remaining"],3)
            self.assertFalse(next_race["winner"])
            self.assertEqual(next_race["players"][0]["wins"],1)

    def test_disconnected_racer(self):
        with patch.object(race,"monotonic",return_value=1) as clock:
            old = self.request(action="join",name="Ana")
            clock.return_value = 17
            self.assertIn("error",self.request(token=old["token"]))
            new = self.request(action="join",name="Ana")
            self.assertNotEqual(old["token"],new["token"])

    def test_stale_submission(self):
        with patch.object(race,"monotonic",return_value=10) as clock:
            for name in "ab":
                t = self.request(action="join",name=name)["token"]
                self.request(token=t,action="ready")
            clock.return_value = 15
            target = self.request(token=t)["target"]
            stale = self.request(token=t,round=2,typed=target)
            self.assertFalse(stale["winner"])

    def test_duplicate_names(self):
        self.request(action="join",name="Ava")
        self.assertIn("taken",self.request(action="join",name="  AVA ")["error"])
        self.assertIn("token",self.request(action="join",name="ava",code="else"))

    def test_unicode_names(self):
        name = "Zoë 李"
        data = self.request(action="join",name=name)
        self.assertEqual(data["players"][0]["name"],name)

    def test_timeout(self):
        with patch.object(race,"monotonic",return_value=0) as clock:
            for name in "ab":
                t = self.request(action="join",name=name)["token"]
                self.request(token=t,action="ready")
            for second in range(10,71,10):
                clock.return_value = second
                state = self.request(token=t)
            self.assertIsNone(state["round"])
            self.assertEqual(state["players"][0]["progress"],0)

    def test_shared_clock(self):
        self.assertIn("error",self.request(action="join",name="Sam",duration=5))
        self.request(action="join",name="Sam",duration=30)
        self.assertEqual(self.request(action="join",name="Lee",duration=120)["duration"],30)

    def test_sprint_boundary(self):
        with patch.object(race,"monotonic",return_value=0) as clock:
            for name in "ab":
                t = self.request(action="join",name=name,duration=30)["token"]
                self.request(token=t,action="ready")
            for tick in [10,20,30,32.99]:
                clock.return_value = tick
                self.assertEqual(self.request(token=t)["round"],3)
            clock.return_value = 33
            self.assertIsNone(self.request(token=t)["round"])

    def test_trailing_input(self):
        room = race.Room("Easy")
        token = room.play(dict(action="join",name="Sam"),0)["token"]
        room.start,room.target = 1,"abc"
        s = room.play(dict(token=token,round=1,typed="abcd"),2)
        self.assertFalse(s["winner"])
        self.assertLess(s["players"][0]["progress"],100)

    def test_deck_rotation(self):
        room = race.Room("Easy")
        tokens = [room.play(dict(action="join",name=n),0)["token"] for n in "ab"]
        prompts = []
        for tick in (0,5,10,15):
            for token in tokens:
                room.play(dict(token=token,action="ready"),tick)
            prompts.append(room.target)
            room.play(dict(token=token,typed=room.target,round=tick+3),tick+4)
        self.assertEqual(set(prompts[:3]),set(race.LEVELS["Easy"]))
        self.assertNotEqual(prompts[2],prompts[3])

    def test_winner_rejoins(self):
        room = race.Room("Easy")
        a,b = [room.play(dict(action="join",name=n),0)["token"] for n in "ab"]
        room.start,room.target = 1,"abc"
        room.play(dict(token=a,round=1,typed="abc"),2)
        room.play(dict(token=a,action="leave"),3)
        self.assertFalse(room.play(dict(action="join",name="a"),4)["winner"])

    def test_accented_name(self):
        self.request(action="join",name="René")
        self.assertIn("error", self.request(action="join",name="Rene\u0301"))

    def test_unknown_action(self):
        t = self.request(action="join",name="A")["token"]
        self.assertIn("error",self.request(token=t,action="invalid"))
        self.assertIn("players",self.request(token=t))

    def test_typed_limit(self):
        t = self.request(action="join",name="A")["token"]
        self.assertIn("error", self.request(token=t,typed="x"*161))
        self.assertNotIn("error", self.request(token=t,typed="x"*160))

    def test_favicon(self):
        with urlopen(self.url + "/favicon.ico",timeout=3) as response:
            self.assertEqual(response.status,204)

    def test_head(self):
        with urlopen(Request(self.url,method="HEAD"),timeout=3) as response:
            self.assertEqual(response.read(),b"")
            self.assertEqual(int(response.headers["Content-Length"]),len(race.PAGE))

    def test_bad_encoding(self):
        from io import BytesIO
        env = dict(PATH_INFO="/race",REQUEST_METHOD="POST",CONTENT_TYPE="application/json",CONTENT_LENGTH="1")
        env["wsgi.input"] = BytesIO(bytes([255]))
        status = []
        race.app(env,lambda s,h:status.append(s))
        self.assertTrue(status[0].startswith("400"))

    def test_room_busy(self):
        room = race.Room("Normal",30)
        room.play(dict(action="join",name="Sam"),0)
        room.start = 1
        self.assertIn("27 seconds",room.play(dict(action="join",name="Lee"),5)["error"])
