import argparse
import html
import json
import random
import secrets
import unicodedata
from pathlib import Path
from time import monotonic
from wsgiref.simple_server import WSGIRequestHandler, make_server


TRACKS = [
    "The last train leaves the city at midnight.",
    "A red kite drifts above the quiet beach.",
    "Take the inside lane and race for the line.",
]
LEVELS = {
    "Easy": ["blue sky", "fast cars", "red kite"],
    "Normal": TRACKS,
    "Hard": [
        "At 7:45, the final train left platform 3 with just two passengers aboard.",
        "On lap 12, Jo asked, 'Can we beat the record by 0.5 seconds?'",
    ],
}
DRILLS = {
    "Home row": ["a glass flask", "half a salad", "a sad lad", "add a dash"],
    "Top row": ["typewriter", "quiet poetry", "pretty quiet", "we try to type"],
    "Left hand": ["a red scarf", "a fast race", "water was scarce", "we raced west"],
    "Right hand": ["moon moon", "jolly monk", "only you", "join my union"],
    "Bottom row": ["zoom back", "mix seven boxes", "a zigzag van", "buzzing bees"],
    "Double letters": ["yellow balloon", "coffee and toffee", "little green apple", "the happy puppy"],
    "Alternating hands": ["ship and sail", "make the time", "find a path", "take the lead"],
    "Common endings": ["drifting turning racing", "light right night", "careful playful hopeful", "action motion station"],
    "Short vowels": ["cat bed pig log sun", "red fox big bus", "tap ten hot cups", "sit on a mat"],
    "Long vowels": ["green trees", "bright white light", "blue moon", "rain on the road"],
    "Rare letters": ["quick jazz quiz", "a fox in a maze", "six fuzzy jackets", "quiet zebra crossing"],
    "Capital letters": ["River Road", "New York City", "Elm Street Station", "Lake Como in May"],
    "Apostrophes": ["Don't slow down.", "It's Jo's turn.", "We're almost there.", "I'll race again."],
    "Questions": ["Who goes first?", "Are we there yet?", "Which way is north?", "Ready to race?"],
    "Commas": ["Red, blue, gold.", "On your marks, get set, go!", "Left, right, then straight.", "Yes, I can."],
    "Hyphens": ["one-way street", "high-speed train", "twenty-five laps", "a well-lit track"],
    "Number row": ["12345 67890", "13579 24680", "10203 40506", "98765 43210"],
    "Times": ["08:45 AM", "12:30 to 14:00", "6:05 PM sharp", "Lap 3: 01:12.50"],
    "Dates": ["2026-01-31", "09/14/2025", "May 8, 2024", "2027-03-15"],
    "Decimals": ["3.14 plus 1.25", "42.75 km", "0.05 seconds", "19.99 and 5.50"],
    "Percentages": ["Fuel: 85%", "25% off", "100% ready", "Grip: 97.5%"],
    "Parentheses": ["pit stop (lap 3)", "turn left (twice)", "speed (km/h)", "finish (first)"],
    "Math signs": ["4 + 6 = 10", "8 * 7 = 56", "9 - 3 = 6", "16 / 4 = 4"],
    "Python snippets": ["for car in cars:", "print(score)", "laps += 1", "if speed > 50:"],
    "File names": ["race_day.txt", "lap_01.csv", "track-map.svg", "race_stats.json"],
    "Slashes": ["north/south", "start/finish", "km/h or m/s", "red/green/blue"],
    "Mixed case": ["pitStopTime", "raceDay2026", "currentLap", "trackLengthKm"],
    "Pangrams": ["The quick brown fox jumps over the lazy dog.", "Pack my box with five dozen liquor jugs.", "Sphinx of black quartz, judge my vow."],
    "Pit radio": ["Box now, car 12.", "Yellow flag at turn 4.", "One lap left. Push!", "Clear on the right."],
    "Lap splits": ["S1 24.681 | S2 18.024", "Best lap: 1:03.765", "Gap +0.342s", "Lap 8: -0.125s"],
    "Starting grid": ["P1: AMI / P2: JO", "Row 3: #17 and #21", "Grid A-4, lane 2", "Car 08 starts P12."],
    "Rally notes": ["Left 3 into right 5", "Crest, 100, hairpin left", "Keep right over jump", "Slow! Gravel in 50."],
    "Car setup": ["Front: 26 psi, rear: 28 psi", "Fuel 32 L / 12 laps", "Wing +2, bias 54%", "Tires: soft (new)"],
}
LEVELS.update(DRILLS)
options = "".join(f"<option>{html.escape(name)}</option>" for name in DRILLS)
PAGE = Path(__file__).with_name("index.html").read_text(encoding="utf8").replace(
    "<!-- drills -->", options
).encode()
MAX_PLAYERS = 8
MAX_ROOMS = 128
rooms = {}


class Room:
    def __init__(self, level, duration=60):
        self.duration = duration
        self.level = level
        self.players = {}
        self.start = None
        self.finish = None
        self.winner = ""
        self.target = ""
        self.round_number = 0
        self.deck = []

    def play(self, data, now):
        for key in list(self.players):
            if now - self.players[key]["seen"] > 15:
                del self.players[key]
        expired = self.start is not None and now - self.start >= self.duration and not self.winner
        if self.start is not None and (not self.players or expired):
            self.start, self.winner = None, ""
            for p in self.players.values():
                p.update(ready=False, progress=0)

        if self.start is not None and now < self.start and len(self.players) < 2:
            self.start = None
        token = data.get("token", "")
        action = data.get("action")
        if action == "join" and token not in self.players:
            name = unicodedata.normalize("NFC", data.get("name", "").strip())
            if self.start is not None and not self.winner:
                wait = int(self.start + self.duration - now) + 1
                return {"error": f"Race underway. Try again in up to {wait} seconds."}
            if len(self.players) >= MAX_PLAYERS:
                return {"error": "Lobby full."}
            names = {p["name"].casefold() for p in self.players.values()}
            if name.casefold() in names:
                return {"error": "That nickname is taken. Try another."}
            if self.winner and name.casefold() == self.winner.casefold():
                self.winner = ""
                self.start = None
                for racer in self.players.values():
                    racer.update(progress=0, ready=False)
            if not name.isprintable() or not 1 <= len(name) <= 16:
                return {"error": "Choose a unique name (1-16 characters)."}
            token = secrets.token_urlsafe(24)
            self.players[token] = dict(name=name, wins=0, streak=0, ready=False, progress=0)

        if token not in self.players:
            return {"error": "Session expired. Join again."}
        if action == "leave":
            del self.players[token]
            if self.start is not None and now < self.start and len(self.players) < 2:
                self.start = None
            return {"left": True}
        player = self.players[token]
        player["seen"] = now
        if action in ("ready", "wait") and (self.start is None or self.winner):
            player["ready"] = action == "ready"
        if (self.start is None or self.winner) and len(self.players) >= 2 and all(
            p["ready"] for p in self.players.values()
        ):
            self.finish = None
            self.round_number += 1
            if not self.deck:
                self.deck = LEVELS[self.level].copy()
                random.shuffle(self.deck)
                if len(self.deck) > 1 and self.deck[-1] == self.target:
                    self.deck[0], self.deck[-1] = self.deck[-1], self.deck[0]
            self.start, self.winner, self.target = now + 3, "", self.deck.pop()
            for p in self.players.values():
                p.update(progress=0, ready=False)

        remaining = 0 if self.start is None else self.start - now
        if self.start is not None and remaining <= 0 and not self.winner and data.get("round") == self.start:
            typed = data.get("typed", "")
            prefix = 0
            for actual, expected in zip(typed, self.target):
                if actual != expected:
                    break
                prefix += 1
            player["progress"] = min(99, prefix * 100 // len(self.target))
            if typed == self.target:
                player["progress"] = 100
                self.finish = now
                self.winner = player["name"]
                player["wins"] += 1
                for racer in self.players.values():
                    racer["streak"] = racer["streak"] + 1 if racer is player else 0

        if self.winner:
            remaining = self.start - self.finish
        standings = sorted(self.players.values(), key=lambda p: (-p["wins"], -p["progress"]))
        return dict(seats=MAX_PLAYERS - len(self.players), number=self.round_number, token=token, round=self.start, remaining=remaining, winner=self.winner,
                    target=self.target if self.start is not None and remaining <= 0 else "",
                    players=[{k: p[k] for k in ("name", "progress", "ready", "wins", "streak")}
                             for p in standings])


def game(data):
    if not isinstance(data, dict) or any(
        not isinstance(data.get(key, ""), str)
        for key in ("action", "code", "name", "token", "level", "typed")
    ):
        return {"error": "Invalid race data."}
    if len(data.get("typed", "")) > 160:
        return {"error": "Entry exceeds 160 characters."}
    if data.get("action", "") not in ("", "join", "ready", "leave", "wait"):
        return {"error": "Unknown race action."}
    code = data.get("code", "").strip() or "MAIN"
    if not (code.isascii() and code.isalnum() and len(code) <= 8):
        return {"error": "Use up to 8 letters or digits for your room."}
    code = code.upper()
    now = monotonic()
    if data.get("action") == "join":
        for key, room in list(rooms.items()):
            if all(now - p["seen"] > 15 for p in room.players.values()):
                del rooms[key]
        if code not in rooms:
            if len(rooms) >= MAX_ROOMS:
                return {"error": "Server full. Join an existing room."}
            level = data.get("level", "Normal")
            if level not in LEVELS:
                return {"error": "Unknown difficulty."}
            duration = data.get("duration", 60)
            if type(duration) is not int or duration not in (30, 60, 120):
                return {"error": "Choose a round of 30, 60 or 120 seconds."}
            rooms[code] = Room(level, duration)
    if code not in rooms:
        return {"error": "Room expired. Join again."}
    room = rooms[code]
    result = room.play(data, now)
    if not room.players:
        del rooms[code]
    return dict(result, code=code, level=room.level, duration=room.duration)


def app(env, respond):
    def send(status, headers):
        respond(status, headers + [
            ("Cache-Control", "no-store"),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "no-referrer"),
            ("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'none'; object-src 'none'"),
        ])

    if env["PATH_INFO"] == "/favicon.ico":
        send("204 No Content", [])
        return []
    if env["PATH_INFO"] == "/health" and env["REQUEST_METHOD"] == "GET":
        send("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]
    if env["PATH_INFO"] == "/" and env["REQUEST_METHOD"] == "HEAD":
        send("200 OK", [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(PAGE)))])
        return []
    if env["PATH_INFO"] == "/" and env["REQUEST_METHOD"] == "GET":
        send("200 OK", [("Content-Type", "text/html; charset=utf-8")])
        return [PAGE]
    if env["PATH_INFO"] == "/race" and env["REQUEST_METHOD"] != "POST":
        send("405 Method Not Allowed", [("Allow", "POST")])
        return []
    if env["PATH_INFO"] == "/race" and env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
        send("415 Unsupported Media Type", [])
        return []
    if env["PATH_INFO"] != "/race":
        send("404 Not Found", [])
        return []
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
        if size > 2048:
            send("413 Content Too Large", [])
            return []
        if size <= 0:
            raise ValueError
        body = env["wsgi.input"].read(size)
        if len(body) != size:
            raise ValueError
        result = game(json.loads(body.decode("utf-8")))
    except (ValueError, TypeError, AttributeError, RecursionError):
        send("400 Bad Request", [])
        return []
    send("200 OK", [("Content-Type", "application/json")])
    return [json.dumps(result).encode()]


class RequestHandler(WSGIRequestHandler):
    timeout = 5

    def log_request(self, code="-", size="-"):
        if str(code) != "200":
            super().log_request(code, size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Host a Typer Race lobby")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with make_server(args.host, args.port, app, handler_class=RequestHandler) as server:
        print(f"Typer Race: http://{args.host if args.host != '0.0.0.0' else 'localhost'}:{server.server_port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Race server stopped.")
