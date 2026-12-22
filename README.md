# Typer Race

Two to eight players race to type the same sentence in a browser.

Run `python race.py` with Python 3. Open http://localhost:8000 on the host.
Friends on the same trusted network can open http://HOST-IP:8000 using the
host computer's LAN address. For a quick test, use separate browser tabs.

Enter the same room code (up to eight letters or digits) to race together.
Codes ignore case. Leave it blank for MAIN. Any new code creates a room.

The first player sets the room difficulty. Easy uses short phrases, Normal
uses sentences, and Hard adds numbers and punctuation.

Pick different names and click Ready. Once everyone is ready, a three-second
countdown starts. Type the sentence exactly, including punctuation. The first
correct entry received by the server wins. Click Ready again for a rematch.

The room creator selects 30, 60 (default) or 120 seconds per round. Inactive players leave after 15 seconds.
The server keeps rooms in memory. Use it on a trusted LAN only. The built-in
development server has no TLS, accounts or cheat protection.

Your speed uses the correct prefix of the sentence, counting five characters
as one word. Accuracy counts each character you enter. Backspace lets you
fix a typo, but the original miss still counts. Stats reset each round.

After joining, share the room URL with friends using the same host address.
A localhost URL works only on your own computer.

To play on one machine only, use `python race.py --host 127.0.0.1 --port 8080`.
Open two tabs at http://127.0.0.1:8080.

## Practice and scoring

Pick a drill from the course menu before opening a room. Everyone gets the
same prompt. Use a fresh room code to switch drills. A ready player can
cancel before the countdown begins. Leaving releases the nickname immediately.

Room standings sort by wins, then progress. Equal scores share a place.
The personal record follows your nickname in the current tab and resets on
a name change or refresh. The browser remembers your latest nickname and car paint.

## Checks

Run `python -B -m unittest` for the room logic and loopback HTTP tests.
Run `node test_stats.cjs` for the browser scoring checks. Node is only needed
for testing. The host exposes `GET /health` for a simple availability check.

## Garage

Open Garage before joining. Click the car to cycle through paint or use the
buttons to change the stripe, spoiler and windshield. With focus inside the
open garage, C cycles forward, Shift+C goes back and Z picks a different
color. V toggles the stripe, H changes its color, B toggles the spoiler,
T tints the glass and 0 resets trim without changing paint.

Your choices appear on your own screen. Opponents use blue, violet or gold based on their nickname. The track markings, car
geometry, paint palette and trim controls are adapted from @robotbowie's
Pocket Racer (`python-project/racer.py`).

Your selected paint stays in this browser. Use Night track in a room to switch the road lighting.

## Race day

Try Pit radio, Lap splits, Starting grid, Rally notes or Car setup in the
course menu. Open Invite racers to copy a room link and see open seats.
Recent rounds lists the last five results. Peak WPM uses winning runs only.
The tab tracks time spent in completed rounds and your longest winning streak.
Changing your nickname or refreshing resets the tab statistics.
Course bests are separate. The browser stores your fastest winning WPM for
each nickname and course. Clear the site's local storage to remove them.

## Personal pace

Focus the personal pace menu and press 1, 2 or 3 for 30, 40 or 60 WPM.
Press 0 to turn the target off. The browser remembers your choice.
Only you see your pace comparison. It has no effect on who wins.

After a finish, press R with focus in the room to request a rematch. L opens standings and Escape closes them.

Press G after a finish to leave and select a new driver. This releases your room seat.

Switching names restores factory trim unless you customize the car again before joining.

Driver records advance one level every three wins, up to level six. These local goals do not affect matchmaking or room scores.

The browser stores driver records by nickname on this device. Clearing site data removes them. Stored results are for personal use and are not verified scores.
