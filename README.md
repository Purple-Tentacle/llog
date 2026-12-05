# llog

A contest logger for the Linux terminal: keyboard-driven, fast to start, and
built around the way a single operator works a contest with one radio.

llog began as a very small logger for two local VHF activity evenings. It has
grown into a complete contest tool, but the idea is unchanged: one Python
file, nothing to install or compile besides Hamlib, plain text files for all
settings, and a log you can read with any SQLite tool.

**Logging**

- Two entry rows, each with its own frequency and mode, to switch between two
  frequencies with one key
- Dupe checking as you type, with rules set per contest
- Check partial against the super check partial list of contest callsigns
- Running numbers in the sent exchange
- In CW, Enter sends the messages of the QSO through the radio (ESM)
- Every part of a logged QSO can be corrected in place
- Periodic backups, ADIF and Cabrillo export

**Scoring**

- Live score with points and multipliers, defined per contest in a small
  text file: points by mode, band and continent; multipliers from the
  exchange, callsign prefixes, DXCC countries or individual stations
- A panel of worked and missing multipliers, and a hint when the station you
  are entering is a new one
- Ready-made contest files for WNA, WSA, the DARC CW-Ausbildungscontest and
  the OK DX RTTY Contest

**Radio**

- Live frequency and mode through Hamlib's `rigctld`; typing a frequency or
  mode in the logger tunes the radio
- llog finds the radio on the USB ports, configures `rigctld` and starts it
- Tested with an Elecraft KX2; an Icom IC-705 is supported but untested

**Information while you operate**

- QRZ.com lookup with name, location and locator
- Distance and beam heading (short and long path) from your locator
- Country, continent and CQ zone from a country file
- Whether you have worked the station before, from your main logbook (ADIF)
- DX cluster with a newest-first list and a band map, stations you noted to
  come back to, and sending your own spots

**What it does not do**

llog logs and scores. In CW it can send the standard messages of a
contest QSO through the radio, but there is no free keyboard sending, and it
does not play voice messages or decode digital modes. It is made for one operator and one radio, so there is no
networking between computers and no two-radio (SO2R) operation.

## Requirements

- Linux and a terminal; about 100 columns for logging, 142 or more for the
  DX cluster and band map panel
- Python 3.9 or newer (standard library only)
- Hamlib for radio control, e.g. `sudo apt install libhamlib-utils`
- Optional: a QRZ.com XML subscription for full lookup data, a `cty.dat`
  country file for country-based scoring, a DX cluster node

## Quick start

```
git clone https://github.com/Purple-Tentacle/llog
cd llog
mkdir -p ~/.config/llog/contests
cp examples/wsa.ini ~/.config/llog/contests/     # then enter your DOK in it
python3 llog.py wsa
```

The first start asks for your callsign and QRZ login. Then connect the radio
and press Alt-M, R, D to detect it and Alt-M, R, S to start `rigctld`. Type a
callsign, Space, the exchange, Enter: that is a QSO.

## Usage

```
python3 llog.py wsa                 # log file wsa.db in the current directory
python3 llog.py wsa wsa-2026-12.db  # explicit log file, e.g. one per month
python3 llog.py                     # lists the configured contests
```

Without a radio connection the logger still works; a typed frequency is then
used for the log only.

## Radio connection (rigctld)

llog talks to the radio through Hamlib's `rigctld`. It can set that up and
run it for you: open the menu with Alt-M and choose **Radio / rigctld**.

| Entry | What it does |
| --- | --- |
| Detect radio and save settings | Looks for a radio on the USB serial ports and writes what it finds to the `[rig]` section of `config.ini` |
| Start rigctld | Starts `rigctld` with these settings |
| Stop rigctld | Stops the `rigctld` that llog started |
| Start with llog: on/off | Whether llog starts `rigctld` by itself every time |

The top of the submenu shows the radio that is set up and whether `rigctld`
is running.

**Detection.** Icom radios connected by USB (IC-705, IC-7300, ...) are
recognised by their USB name. Elecraft radios (KX2, KX3, K3) sit behind a
plain USB serial cable, so llog asks every such port for its identity at
38400, 19200, 9600 and 4800 baud. That sends a few characters to each USB
serial adapter that is plugged in; unplug other serial devices first if they
might react to that. If several radios are found, llog asks which one to
use. Detection needs the serial port for itself, so stop `rigctld` first.

**Start with llog.** With this switched on, llog starts `rigctld` with the
saved settings and does not scan. Only if that fails because the saved radio
is not there (its USB device is missing, or `rigctld` gives up at once) does
llog look for a radio, save what it finds and start `rigctld` for it. With
several radios connected it asks which one to use.

**Running.** A `rigctld` started by llog is stopped again when llog quits.
Its messages go to `~/.config/llog/rigctld.log`; if it stops right after the
start, the message line shows the last line of that file. If a `rigctld` is
already running (started by you in another terminal), llog uses it and does
not start a second one.

The settings in `config.ini`, in case you want to set them by hand:

```
[rig]
rigctld_radio = KX2
rigctld_model = 2044
rigctld_device = /dev/serial/by-id/usb-FTDI_FT232R_USB_UART_XXXXXXXX-if00-port0
rigctld_speed = 38400
rigctld_options =
rigctld_autostart = no
```

`rigctld_options` takes extra `rigctld` options such as `--vfo`.

You can still start `rigctld` yourself instead:

```
rigctl -l | grep -i -e 705 -e kx2             # Hamlib model numbers
rigctld -m <model> -r /dev/ttyACM0 &          # Icom IC-705 over USB
rigctld -m <model> -r /dev/ttyUSB0 -s 38400 & # Elecraft KX2 with KXUSB cable
```

## Two entry rows (A and B)

There are two entry rows. Each row has its own frequency and mode and keeps
its own callsign and exchange, so a half-typed QSO in row A stays there while
you work someone in row B. `\` switches to the other row. A QSO is logged
with the frequency and mode of the row it was entered in, and typing a
frequency or mode changes the current row only.

How the radio follows a row switch is set by `vfo_switch` in the `[rig]`
section of `config.ini`:

| Value | Behaviour |
| --- | --- |
| `retune` (default) | llog remembers frequency and mode of both rows and retunes the radio's active VFO when you switch. The radio's own VFO B is never touched. A row you have not used yet starts on the current frequency. Works on every radio. |
| `vfo` | Row A is the radio's VFO A and row B its VFO B; switching sends a VFO select to the radio. Only for radios where VFO B can become the active VFO. With `rigctld --vfo` both VFOs are read continuously, otherwise only the active one. |

Use `retune` for Elecraft radios (KX2, KX3, K3): there VFO A is always the
active VFO and VFO B is only the split transmit frequency, so `vfo` does not
work.

Both of your rows share one receiver; this is quick switching between two
frequencies or modes, not listening to both.

## CW messages and ESM

llog can have the radio send the CW of a contest QSO. The radio keys the text
itself at its own keyer speed; llog only hands it over through `rigctld`.

### Message keys

F1 to F10 send messages. The keys and their meaning follow N1MM Logger, and
there is one set for **running** (you call CQ and stations answer you) and
one for **search and pounce** (you answer someone's CQ):

| Key | Running | Search and pounce |
| --- | --- | --- |
| F1 | CQ: `CQ TEST DA2IT DA2IT K` | QRL?: `QRL? DE DA2IT` |
| F2 | Exch: `5NN N13` | Exch: `TU 5NN N13` |
| F3 | TU: `TU DA2IT` | TU: `TU` |
| F4 | MyCall: `DA2IT` | MyCall: `DA2IT` |
| F5 | HisCall: the callsign in the call field | the same |
| F6 | B4: `DL1ABC QSO B4` | B4: `QSO B4` |
| F7 | QRZ: `DA2IT QRZ` | (none) |
| F8 | Agn: `AGN` | Agn: `AGN` |
| F9 | Nr?: `NR?` | Nr?: `NR?` |
| F10 | Call?: `CL?` | Call?: `CL?` |
| F11 | Auto CQ: repeats the F1 message with a pause | (none) |
| F12 | Wipe: clears the entry row | the same |

Switch between the two sets in the menu: Alt-M, then S ("Operating"). The
header shows `RUN` or `S&P`.

The second line from the bottom of the screen shows the message keys of the
current set with their labels. Keys without a message are left out. While
the radio is offline or in a mode without messages (RTTY, for example), the
message keys are hidden and the line says why.

### Repeated CQ (F11)

F11 in Run sends the F1 message again and again, with a pause after each
transmission. The key is highlighted while this is on. Any key ends it: F11
again, Esc (which also cuts a CQ that is being sent), or simply typing the
callsign of the station that answers. It also ends when the radio leaves CW.

The pause is set in the menu (Alt-M, then P) in seconds; decimals such as
`2.5` are allowed, the default is 3. It is kept in `config.ini` (`cq_pause`
in the `[cw]` section) and is shown next to the key.

llog cannot see when the radio has finished sending. It asks the radio for
its keyer speed and works out from it how long the message takes, and the
pause starts after that time. If the radio does not tell its speed, llog
assumes 20 WPM; at a slower speed the pause is then shorter than set.

Many terminals use F11 for full screen. If the key does not reach llog,
remove that shortcut in the terminal's settings.

### Voice messages in SSB

In SSB, AM and FM llog has no texts to send. It starts the voice memories
that are recorded in the radio instead, over the same connection as
everything else; no audio cable is needed. Two keys have a memory, the same
on every radio:

| Key | Memory of the radio | Record there |
| --- | --- | --- |
| F1 (Run only) | 1 | your CQ call |
| F4 | 2 | your callsign |

The other message keys have no function in these modes and are not shown.
F11 repeats memory 1 with the pause from the menu. llog watches the radio's
transmit state and starts the pause when the radio is back on receive, so
the length of the recording does not matter. If the radio does not transmit
after the command (for example because the memory is empty), llog says so
and ends the repeat. Esc stops a running message.

ESM uses the two memories as far as they go. When running, Enter in an empty
call field sends the CQ (F1); with a callsign it logs. In search and pounce,
Enter with a callsign sends your call (F4) and moves to the exchange, as
long as a field the contest requires is still empty; then it logs. The key
Enter would send is highlighted. With ESM off, Enter only logs.

Recording is done on the radio:

- **KX2 / KX3:** hold REC, tap 1 or 2, then XMIT to start and to stop
  (up to 15 seconds each). llog plays them with the commands for a tap on
  MSG and on 1 or 2 (`SWT11;SWT19;` and `SWT11;SWT27;`) and stops with Hamlib's "PTT off",
  which sends `RX;`.
- **IC-705:** VOICE > REC/SET > REC, memories T1 and T2; a microSD card is
  needed. llog uses Hamlib's `send_voice_mem` and, if the installed Hamlib
  refuses it, the CI-V command `28 00` directly (radio address A4, the
  default).
- **Other radios:** work if Hamlib supports `send_voice_mem` for them.

### RTTY with the KX2

The KX2 can decode RTTY and send text in RTTY by itself. When a KX2 is
connected and in RTTY (DATA mode, FSK D), llog uses that in two ways.

**Message keys and ESM.** F1 to F10, F11 (repeated CQ) and ESM work as in
CW, with the same sequence and the same placeholders, and send their texts
as RTTY. `{RST}` is sent as `599`, not as `5NN`.

RTTY has its own set of texts. As is usual in RTTY, the parts that must not
get lost in noise go out twice, the exchange and your callsign:

| Key | Running | Search and pounce |
| --- | --- | --- |
| F1 | `CQ TEST DA2IT DA2IT CQ` | `QRL? DE DA2IT` |
| F2 | `599 14 14` | `TU 599 14 14` |
| F3 | `TU DA2IT CQ` | `TU` |
| F4 | `DA2IT DA2IT` | `DA2IT DA2IT` |
| F5 | his callsign | his callsign |
| F6 | `K1ABC QSO B4` | `QSO B4` |
| F7 | `QRZ DA2IT DA2IT` | (none) |
| F8 | `AGN AGN` | `AGN AGN` |
| F9 | `NR? NR?` | `NR? NR?` |
| F10 | `CL? CL?` | `CL? CL?` |

These are the defaults. A contest file changes them with `rtty_run_f1` to
`rtty_run_f10` and `rtty_sp_f1` to `rtty_sp_f10`, written like the CW lines
(`label, text`). The CW lines `run_f1` ... do not affect RTTY, and the other
way round, so one contest file can hold both.

With F11, the pause starts when the radio has finished sending the CQ.

**Two lines directly above the entry rows:**

```
 RX  RYRYRY CQ CQ TEST DE K1ABC K1ABC K1ABC PSE K
 TX  K1ABC DE DA2IT 599 14
```

- **RX** is the text the radio decodes, as one running line; the newest
  text is at the right end. Without a signal the decoder produces random
  characters from the noise, as on the radio's own display.
- **TX** is a line for free text. Cursor up or Alt-T moves the cursor there
  from the QSO row. Type the text and press Enter: the line is sent, the
  cursor goes back to the QSO row, and the radio returns to receive when
  the text is out. Cursor down, Tab or Alt-T leave the line without
  sending; cursor up once more goes on to the QSO list, to edit a QSO.
- Letters, digits, space and `. , ? / -` can be sent; other characters are
  not accepted in the line and are left out of a message. While text goes
  out, the TX label is highlighted and the line shows what is still to
  come.
- **Esc** stops a transmission at once, from the QSO row as well. In the
  text line with nothing being sent, it clears the line, and on an empty
  line it takes the cursor back to the QSO row.

The lines appear and disappear with the mode; nothing has to be switched on.
All of this is for the KX2 only; with another radio in RTTY, Enter just
logs.

How it works: llog asks the radio for decoded text about three times a
second and hands over text to send ten characters at a time, the way the
ZeroRTTY app does, but through rigctld. rigctld needs about two seconds for
each of these pieces, so the frequency display lags while text goes out.
Before the first text is sent, llog checks once that the installed rigctld
passes a text with spaces to the radio unchanged; if not, it sends nothing
and says so. Decoded text that contains a `;` can lose the few characters
behind it, because rigctld stops reading there.

### ESM ("Enter sends message")

With ESM on, the Enter key sends whatever comes next in the QSO, depending
on what is in the entry row, and logs the QSO when it is complete. You type
the callsign, press Enter, type what you receive, press Enter.

| Entry row | Running: Enter sends | Search and pounce: Enter sends |
| --- | --- | --- |
| call field empty | F1 | F4 |
| callsign typed | F5 + F2 as one transmission, `DL1ABC 5NN N13` | F4, again on every Enter |
| Enter again, received exchange still missing | F8 | F4 |
| received exchange typed | F3, and the QSO is logged | F2, and the QSO is logged |

On the message key line, the keys that Enter would send now are highlighted,
and the right end of the line says it in words: `Enter: F5+F2`,
`Enter: F3 + log`, `Enter: dupe warning`. It follows what you type.

Details:

- If you correct the callsign after your exchange went out, the closing
  message repeats it: `DL1ABD TU DA2IT`.
- If you typed callsign and exchange before the first Enter, that Enter still
  sends your exchange, and the next one closes and logs.
- Sending F2 by hand counts: after F5 and F2, Enter continues with F8 or F3.
- A running number is fixed when it is first sent and stays with that QSO
  until it is logged; the other entry row gets the next number meanwhile.
- Dupes: by default a station you have already worked is handled like any
  other caller, and you get the usual warning on the Enter that would log
  it; press Enter again to send the closing message and log it anyway. With
  `esm_work_dupes = no` in the contest file, the first Enter on a dupe sends
  F6 and no exchange when you are running, and sends nothing when you search
  and pounce. A second Enter works the station anyway.
- `esm_required` names the fields that must be filled before Enter logs:
  `exch` (default), `loc`, both, or nothing. With nothing required, the
  second Enter always logs.
- `esm_empty` is the key Enter sends in an empty call field when running:
  `f1` (CQ, default) or for example `f7` (QRZ).

ESM is switched on and off in the menu (Alt-M, then E). It is on by default,
and the choice is kept in `config.ini` (`enter_sends` in the `[cw]` section).
With ESM off, Enter only logs. The message keys work either way.

### Settings in the contest file

Each key is a line `run_f<n>` or `sp_f<n>` with a label for the key line, a
comma, and the text. These are the defaults; a contest file only needs the
lines it changes.

```
run_f1 = CQ, CQ TEST {MYCALL} {MYCALL} K
run_f2 = Exch, {RST} {EXCH}
run_f3 = TU, TU {MYCALL}
run_f4 = MyCall, {MYCALL}
run_f5 = HisCall, {CALL}
run_f6 = B4, {CALL} QSO B4
run_f7 = QRZ, {MYCALL} QRZ
run_f8 = Agn, AGN
run_f9 = Nr?, NR?
run_f10 = Call?, CL?

sp_f1 = QRL?, QRL? DE {MYCALL}
sp_f2 = Exch, TU {RST} {EXCH}
sp_f3 = TU, TU
sp_f4 = MyCall, {MYCALL}
sp_f5 = HisCall, {CALL}
sp_f6 = B4, QSO B4
sp_f7 =
sp_f8 = Agn, AGN
sp_f9 = Nr?, NR?
sp_f10 = Call?, CL?

esm_empty = f1
esm_work_dupes = yes
esm_required = exch
esm_start = run
```

| Placeholder | Replaced by |
| --- | --- |
| `{MYCALL}` | your callsign |
| `{CALL}` | the callsign in the call field |
| `{RST}` | the report you send, with N for 9: `5NN` |
| `{EXCH}` | the exchange you send, including a running number |
| `{HISNAME}` | the first word of the received exchange field, the other operator's name in a contest that exchanges names: `GL {HISNAME} TU {MYCALL} SST` |
| `{GREET}` | `GM` before 12:00, `GA` until 18:00, then `GE`, by the local time of your computer |

A line with nothing after the `=` removes that key. ESM then skips that
message but still does the step, for example logging without a TU.

All of this only happens while the radio is in CW; in any other mode, or
without a radio connection, nothing is transmitted and Enter logs as usual.
Esc shortly after a message stops it: Elecraft radios are sent their own
back-to-receive command, other radios Hamlib's stop command.

## ATU tune

"ATU tune" in the menu (Alt-M, then T) starts an antenna tuner cycle on the
radio, the same as pressing its ATU button. The radio transmits a carrier while it tunes, so check the frequency
first. The command is chosen by `tune_command` in the `[rig]` section:

| Value | Command sent to rigctld |
| --- | --- |
| `auto` (default) | KX2: `w SWT20;`, KX3: `w SWT44;` (the radio's ATU button), any other radio: `G TUNE` (Hamlib's generic tune operation) |
| anything else | sent to rigctld as written, e.g. `w SWT20;` |

## Contest simulation

llog can simulate a contest for CW practice, in the manner of Morse Runner:
simulated stations send CW over the computer's sound, and you work and log
them with the same keys as in a real contest. In Run you call CQ and they
answer; in search and pounce they call CQ on the band, appear in a simulated
DX cluster, and you go to them. It uses the
contest file you started llog with, so the exchange, the message keys, ESM,
the dupe check and the scoring are those of that contest. Any contest whose
file does not fix another mode than CW can be simulated.

**Nothing is transmitted and the real log is not touched.** While the
simulation runs, your messages go to the loudspeaker only, whatever the
radio is doing, and the QSOs go into a log of their own that exists only in
memory and is gone when the simulation ends. The header shows `SIMULATION`.
Spotting, exports, backups and the QRZ lookup are off meanwhile; the QRZ
line says so.

### Starting and settings

Alt-M, then M opens the simulation menu:

| Entry | What it does |
| --- | --- |
| Start / Stop the simulation | Stopping shows how many QSOs you logged and how many of them were correct, and the score |
| Speed | Speed in WPM of the stations and of your own messages, 5 to 60 |
| Farnsworth speed | The characters keep the speed above, and the gaps between characters and words are stretched until the text as a whole runs at this lower speed. 0 switches it off. It applies to the stations, not to your own messages |
| Stations calling at once | The most stations that answer a CQ at the same time, 1 to 8. With 1 there is exactly one caller at a time; above that the number varies, and the callers are on slightly different pitches so that they can be told apart |

The settings are kept in the `[sim]` section of `config.ini` (`wpm`,
`farnsworth`, `activity`, also `pitch` for the tone in Hz) and can be changed
while the simulation runs.

The simulation follows the operating mode of the main menu (Alt-M, S): Run or
search and pounce. It can be switched while the simulation runs.

### Running

With ESM on:

1. Enter in the empty row (or F1) calls CQ. One or more stations answer
   with their callsign.
2. Type a callsign and press Enter: your message with his callsign and your
   exchange goes out. If you typed his callsign exactly, he sends his
   exchange. If you typed only a part of it or have one character wrong, he
   repeats his callsign. Otherwise nobody answers.
   If you copied only a part, type what you have with a question mark where
   the rest is missing (`DL1?`, `?ABC`, `DL?BC`, even `F?`) and press F5, or
   Enter with ESM on: only that goes out, and the stations it fits repeat their callsigns. What
   stands before the first question mark is taken as the beginning of the
   callsign, what stands after the last one as its end. Complete the
   callsign and press Enter. (Enter asks back like this on the air as
   well, when you are running with ESM.)
3. Type his exchange and press Enter: TU goes out and the QSO is logged.
   The message line says at once whether you copied it correctly, and if
   not, what the callsign or the exchange really was. The QSO list shows
   it too: during the simulation the Name column is a Result column, with
   `correct` in green, or in red the callsign and exchange the station
   really sent.
4. After the TU the stations still waiting call again, new ones join, and
   you carry on. A station that is not answered three times gives up.

F8 (AGN) and F9 (NR?) make the station repeat its exchange, F10 (CL?) its
callsign, F7 (QRZ) makes everybody call again, F6 (QSO B4) sends the station
in the call field away, and Esc stops your own message. F11 repeats the CQ.

### Search and pounce, with a simulated DX cluster

In search and pounce the band around your frequency is populated with
stations calling CQ, twelve to twenty of them within about 12 kHz, each on a
frequency of its own. Every band you go to gets its own. Stations come and go
over time.

The panel on the right becomes a simulated DX cluster and band map with one
spot per station, marked `SIM`; real spots are not shown while the simulation
runs. About two of three stations take part in the contest. The others just
call CQ, and their spots say things like `CQ DX`, `POTA DE-0123` or nothing
at all, so the comment does not always tell: listen to what the station
sends. A contest station calls with the contest's CQ (taken from your F1
message), the others with `CQ CQ DE ...`.

You hear a station only while your frequency is within 400 Hz of its own,
and its pitch moves as you tune, as on a receiver: tuning away cuts it off
at once, and tuning onto a station that is sending lets you hear the rest of
its text. A station that hears you call waits with its next CQ and answers
you first. Go to a spot with the
panel keys (PgDn and Enter, or Ctrl-PgDn), by typing the frequency, or by
tuning the radio. Then, with ESM on:

1. Enter sends your callsign (F4). The station answers with your callsign
   and its exchange, after finishing its own transmission.
2. Type the exchange and press Enter: your exchange goes out, the station
   says TU, and the QSO is logged and checked.
   He ends with the contest's own TU message (`run_f3`), with his
   callsign and your name in it: `TU K1ABC`, in the SST `GL CHRIS TU K1ABC SST`.

F8 and F9 make it repeat its exchange, F10 its callsign. A station that is
not in the contest answers with an ordinary report and no exchange; logging
it counts as a mistake. A station you have already worked on that band
answers `QSO B4`. Calling where nobody is gets no answer.

### What the stations send

The callsigns come from the check partial file (`MASTER.SCP`) and the
worked-before file if you have them, and are invented otherwise. Their
exchange follows from the contest file: a running number if you send one, the
CQ zone of their country for a zone contest, otherwise a multiplier of the
contest's list (`N47` for `N[0-9][0-9]`), preceded by `5NN` if your own
exchange message contains the report. Three lines in the contest file adjust
this:

| Option | Example | Meaning |
| --- | --- | --- |
| `sim_countries` | `DL` | Only stations from these countries call (prefixes as in the country file) |
| `sim_exchange` | `{NAME} {SPC}` | What the stations send: text with `{NR}` (running number), `{ZONE}` (CQ zone), `{MULT}` (a multiplier of the contest), `{NAME}` (a first name), `{SPC}` (US state, Canadian province or `DX`, by callsign), `{DOK}` |
| `sim_reply` | `{GREET} {MYNAME} {EXCH}` | What a station that answers your CQ sends when it is its turn: `{EXCH}` is its exchange from above, `{GREET}` one of `GM`, `GA`, `GE` (picked at random, not by the time of day), `{MYNAME}` the first word of your `exchange_sent`. Without this line it sends the exchange alone. It is logged as before: only the exchange goes into the field |

### Sound

llog produces the sound itself and plays it through a program of the system:
`aplay` (ALSA), `paplay` (PulseAudio) or `pw-cat` (PipeWire), whichever is
installed, tried in this order. Another program can be named with `player`
in `[sim]`; it gets raw sound on its standard input (16 bit, mono, 8000
samples per second), for example `player = aplay -q -t raw -f S16_LE -r 8000
-c 1 -D hw:1 -`.

## DX cluster and band map

A panel on the right side of the screen shows what is on the band of the current entry row. It follows the band when you QSY or switch rows, and Alt-B switches
between two views:

- **Newest first:** cluster spots and stations you stored for later, newest
  on top: frequency, callsign, age in minutes (`12m`) and the spotter's comment, as far
  as the width allows (a full comment needs a terminal about 170 columns
  wide).
- **Band map:** the same entries sorted by frequency, plus every station in
  your log on that band at the frequency you worked it. A `>` marks where
  the current row is tuned: in front of the stations on that frequency
  (within 200 Hz), or on a line of its own between its neighbours when no
  station is there.

The age is how long ago the spot arrived, the station was stored, or, for a
station from your log, the QSO was made; anything older than 999 minutes
shows `>999`.

Stations you have already worked on that band (by the contest's dupe rules)
are shown dimmed; stored stations are marked with `*`.

**Storing a station for later.** Type the callsign and press Alt-L (or Ctrl-J):
the station is noted on the current frequency and mode, together with the
received exchange and the locator if you had already entered them, and the
entry row is cleared. When you take the station from the panel later, the
exchange and locator are filled in again. Ctrl-Enter does the same in terminals that send it as a key of its
own; many send a plain Enter instead, so check what yours does before relying
on it. Stored stations are kept in the log file, so they survive a restart.
They disappear when you log the station on that band, or when you highlight
one and press Del.

**Going to a station.** PgDn and PgUp move a highlight through the panel. In
the band map the first press starts from your frequency: PgDn goes to the
next station above, PgUp to the next below. Enter in an empty call field
takes the highlighted entry: the current row is tuned to its frequency (and
mode, for a stored station) and the callsign is filled in. You can go on to
the next one directly: as long as the call field still holds the station you
took, untouched, a new highlight and Enter replace it with that station and
nothing is sent. Once you edit the callsign or move to another field, Enter
belongs to the QSO again. Esc removes the highlight.

**Ctrl-PgDn and Ctrl-PgUp** take an entry in one step, without highlighting
it first: the row is tuned and the callsign filled in at once.

- **Newest first:** the first Ctrl-PgDn takes the first entry of the list,
  each further one the next entry below. Ctrl-PgUp takes the last entry
  first, then the one above.
- **Band map:** Ctrl-PgDn takes the next entry above the current frequency,
  Ctrl-PgUp the next one below.

They replace a station taken from the panel before, but not a callsign you
typed or edited yourself; press Esc first in that case. Some terminals use
these keys to switch between their tabs; then the keys do not reach llog.

Alt-S spots a station on the cluster: the callsign in the call field on the
current row's frequency, or, if the call field is empty, the last logged QSO
on the frequency it was logged with. llog asks for an optional comment; Enter
sends the spot, Esc cancels. A spot is public and cannot be withdrawn. The
message line then shows the node's answer: that the spot was accepted (it
came back from the node), or the node's own text if it refused it.

**Telnet window.** The bottom right corner shows the telnet session with the
cluster node as it comes in: the node's spots of all bands, its answers and
messages, and the spots you send (marked `>`). It starts at the height of
the multiplier line and ends above the message line; the list of spots ends
above it. Several spaces in a row are shown as one, so that a spot line fits;
longer lines are cut off. The cluster menu (Alt-M, D, then W) hides the window and shows
it again; the choice is kept in `config.ini` (`telnet_window` in
`[cluster]`). The window is also left out when no cluster node is configured
or the terminal is too low for it.

The panel needs a terminal at least 142 columns wide; on narrower terminals
it is hidden. It works without a cluster node too, with stored and worked
stations only.

### Contests entered as non-assisted

Many contests have a category without "QSO finding assistance", which rules
out the DX cluster and every other source of spots. When the contest file
says `category_assisted = NON-ASSISTED`, llog switches all of it off for that
contest: it does not connect to the cluster node or the SOTA node, fetches no
POTA spots, shows no telnet window, Alt-S sends no spot, and there is no QRZ
lookup (so no name, and no locator filled in from it). The panel says
so and still shows your own entries: stations stored for later and, in the
band map, the stations in your log. Nothing in `config.ini` is changed, so
other contests use the cluster as before. Check partial, the country file
and the worked-before file are not affected.

### Cluster menu and filters

Alt-M, then D opens the cluster menu. It shows the node and its state, has
the switch for the telnet window, and sets the filters that decide which
cluster spots the panel shows:

| Entry | What it does |
| --- | --- |
| Spotters from | Only spots sent by stations in the named places, for example `EU`: a station spotted from another continent is often not audible here |
| DX stations from | Only spotted stations in the named places, for example `DL` for WNA and WSA |
| POTA spots, SOTA spots | Switch the two extra sources on and off (see below) |
| Comment contains | Only spots with one of the given words in their comment or source, for example `pota, sota` (several words separated by commas; upper and lower case do not matter) |
| Comment does not contain | Hides spots with one of the given words in their comment or source, for example `ft8, ft4` (several words separated by commas) |
| Worked stations | Hide stations you have already worked (dupes) instead of dimming them; in the band map this also hides the stations from your log |
| Skimmer spots | Hide automatic spots, recognised by a spotter callsign ending in `-#` |
| New multipliers only | Only stations that would be a new multiplier |
| Login at the DX node, Login at the SOTA node | The callsign llog logs in with, see below |
| Clear all filters | Switches every filter off |

Places are continents (`EU NA SA AS AF OC`) and country prefixes as the
country file uses them (`DL OK G K`), several separated by spaces or commas;
an empty entry means all. These two filters need the country file `cty.dat`
(see "Files you provide") and do nothing without it.

"New multipliers only" works where the callsign tells the multiplier:
country, prefix or `mult_calls` multipliers. In contests whose multipliers
come from the received exchange, such as DOKs, a spot cannot show them and
the filter has no effect.

The filters apply to the spots of all sources. Stations you stored for later are always
shown, except that "Worked stations: hidden" also hides them once worked.
While entries are hidden, the panel title says how many (`filter: 12
hidden`). The telnet window always shows everything. Switches in this menu
leave it open, so several can be set in a row; Esc goes back.

The settings are global, not per contest, and are kept in the `[cluster]`
section of `config.ini`: `spot_from`, `spot_dx`, `spot_comment`, `spot_exclude`,
`hide_worked`, `hide_skimmer`, `new_mults_only`, `pota`, `sota`.

### Login callsigns

"Login at the DX node" (Alt-M, D, then L) sets the callsign llog uses at your
cluster node, and "Login at the SOTA node" (O) the one for the SOTA node. A
login is a callsign, optionally with a number from -1 to -15, such as
`DA2IT-2`. After a change llog leaves the node and connects again at once
with the new login.

This helps when a node still holds an old session of yours, for example
after the computer crashed, and answers the login with "Another session
...": log in with another number. It also lets you use different logins at
the two nodes: the two logins are independent of each other. An empty entry
means your station callsign. The logins are kept in
`config.ini` as `call` and `sota_call` in `[cluster]`.

When llog quits, it logs out of the nodes with their `bye` command.

### POTA and SOTA spots

Besides the DX cluster, the panel can show the spots of Parks on the Air and
Summits on the Air. Both are off by default; switch them on in the cluster
menu (Alt-M, D, then P or S). Neither needs the DX cluster node to be
configured.

- **POTA** spots come from the POTA service (`api.pota.app`), fetched once a
  minute over the internet.
- **SOTA** spots come from SOTA's own DX cluster node,
  `cluster.sota.org.uk` port 7300, which llog connects to by telnet in
  addition to your normal node, with your station callsign unless you set
  another login. This
  connection is not shown in the telnet window. llog does not use the SOTA
  web API: its terms do not allow programs like this one without approval.
  Another node can be set with `sota_host` and `sota_port` in `[cluster]`.

Every spot in the panel names its source between the age and the comment:

```
 14244.0 DL1CR          2m POTA DE-0988 SSB qrv now
 14062.0 DL3ABC/P       5m SOTA DM/NS-001 cw cq sota
 14025.0 K1ABC          0m DX   CQ TEST
```

For POTA the comment starts with the park reference and the mode; for SOTA
it is the comment of the spot as the SOTA node sends it. A station spotted on
several sources is shown once, with its newest spot. The filters treat these
spots like cluster spots: the source counts as part of the comment, so
"Comment contains: `pota, sota`" shows exactly these two sources (plus
cluster spots that mention the words), and POTA spots that come from the
Reverse Beacon Network count as skimmer spots. Spots older than `minutes`
are left out, as for the cluster. The menu entries show the state: the
number of POTA spots of the last fetch or why it failed, and whether the
SOTA node is connected.

### Node settings

Add the node to `config.ini`:

```
[cluster]
host = dxspider.co.uk
port = 7300
minutes = 30
call =
```

llog connects by telnet, logs in with `call` (your station callsign if left
empty; some nodes want a login like `DA2IT-1` for a second connection), asks the node for its
last 50 spots (`sh/dx 50`) and then collects new spots as they arrive. Spots
of all bands are kept in memory for `minutes`, so changing band only changes
what is displayed; nothing is fetched again. Leave `host` empty to switch the
cluster off.

### Testing the cluster functions without a real node

Do not send made-up spots to a real cluster: they are passed on to nodes and
users worldwide. `tools/fake_cluster.py` is a small local cluster for this:

```
python3 tools/fake_cluster.py
```

Then set `host = 127.0.0.1` and `port = 7300` in the `[cluster]` section. It
sends a made-up spot every 20 seconds, answers the startup `sh/dx`, and
echoes the spots you send with Alt-S. With `call = REFUSE` it refuses your
spots, so you can see how llog shows that.

## Files and settings

llog keeps its settings in one folder and writes each contest log into the
folder you start it from.

### Overview

| File | Where | Created by | What it is for |
| --- | --- | --- | --- |
| `config.ini` | `~/.config/llog/` | llog, on the very first start | Settings for llog itself: your station, QRZ login, radio, DX cluster, backup, CW options |
| `<name>.ini` | `~/.config/llog/contests/` | llog, the first time you start a contest with that name | Settings for one contest: rules, exchange, messages |
| `<name>.db` | the folder you start llog in | llog, at the first start of the contest | The contest log (SQLite) |
| `backups/<name>-<date>-<time>.db` | next to the log file | llog, every few minutes and on quit | Copies of the log |
| `<name>.adi` | next to the log file | menu, "Export ADIF" | ADIF export |
| `<CALL>-<date>-1.cbr` | next to the log file | menu, "Export Cabrillo" | Cabrillo export |
| `cty.dat` | `~/.config/llog/` | you (download) | Country file, for country scoring and the country shown for a callsign |
| `MASTER.SCP` | `~/.config/llog/` | you (download) | Callsign list for check partial |
| an ADIF file of earlier QSOs | anywhere, named in a setting | you | "Worked before" information |
| `rigctld.log` | `~/.config/llog/` | llog, when it starts `rigctld` | Output of `rigctld`, for troubleshooting |

### Settings for llog: `config.ini`

Everything that stays the same from contest to contest is in
`~/.config/llog/config.ini`. llog asks a few questions on the very first
start and writes the file; after that you edit it with a text editor. A few
settings are also written by the menu (radio detection, start `rigctld` with
llog, ESM on or off, auto CQ pause, telnet window, cluster filters).

| Section | Settings |
| --- | --- |
| `[station]` | `call`, `email`; optional paths `country_file`, `scp_file`, `worked_before` |
| `[qrz]` | `username`, `password` for the callsign lookup |
| `[rig]` | `host` and `port` of `rigctld`, `vfo_switch`, `tune_command`, and the `rigctld_*` settings the radio menu writes |
| `[cluster]` | `host`, `port`, `call`, `minutes`, `telnet_window`, and the spot filters the cluster menu writes |
| `[backup]` | `minutes`, `keep`, `folder` |
| `[cw]` | `enter_sends` (ESM on or off), `cq_pause` (seconds between repeated CQs) |
| `[sim]` | Contest simulation: `wpm`, `farnsworth`, `activity`, `pitch`, `player` |

The QRZ password is stored in `config.ini` in plain text (file mode 600); the
environment variables `QRZ_USERNAME` and `QRZ_PASSWORD` override the file.

### Settings for a contest: `contests/<name>.ini`

Everything that belongs to one contest is in
`~/.config/llog/contests/<name>.ini`, in a single `[contest]` section. The
name is the one you start llog with: `python3 llog.py wna` uses `contests/wna.ini`.

There are two ways to get such a file:

- **Let llog ask.** Start llog with a new name. It asks for the contest
  name, your exchange, the category, the `SPECIFIC` header, your locator,
  the dupe rule, points and multipliers, and writes the file.
- **Copy an example.** The `examples` folder has ready-made files (`wna.ini`,
  `wsa.ini`, `ok-dx-rtty.ini`, `darc-cwa.ini`, `cq-ww-cw.ini`,
  `k1usn-sst.ini`). Copy one to
  `~/.config/llog/contests/` and fill in your exchange and locator.

The file holds the contest name for the log header, the exchange you send
(with `#` for a running number), `call` if you use a different callsign in
this contest, `locator`, `mode`, the categories, the dupe rules, the scoring
(`points`, `multipliers` and the `mult_*` options), the message keys
(`run_f1` to `run_f10`, `sp_f1` to `sp_f10`), the ESM options and
`worked_before`. The sections "Dupe checking", "Scoring", "CW messages and
ESM" and "Exchange and running number" describe them.

Two settings can be given in both files; the contest file wins: `email`, and
`worked_before`.

A contest file can also live elsewhere: give llog the path instead of a name,
for example `python3 llog.py ~/contests/wna-2026.ini`.

### The contest log

The log of a contest is one SQLite file. llog creates it in **the folder you
are in when you start llog**, named after the contest: `python3 llog.py wna`
creates or opens `wna.db` there. Starting the same contest again from the
same folder continues that log; starting it from another folder begins a new,
empty one.

To choose the file yourself, name it as the second argument:

```
python3 llog.py wna ~/logs/wna-2026-12.db
```

This is also how you keep several runs of the same contest apart, since the
contest file stays the same and only the log file changes. The exports and
the `backups` folder are always written next to the log file in use (the
backup folder can be changed with `folder` in `[backup]`).

### Files you provide

- **`cty.dat`** (country file from www.country-files.com): put it in
  `~/.config/llog/`, or next to `llog.py`, or name another place with
  `country_file` in `[station]`. Needed for contests that score by country or
  continent; it also provides the country shown for a callsign.
- **`MASTER.SCP`** (from www.supercheckpartial.com): the same places, or
  `scp_file` in `[station]`. Without it check partial only knows
  the callsigns in your log and in the worked-before file.
- **Worked-before ADIF**: any ADIF file, named with `worked_before` in the
  contest file or in `[station]`.

### Another settings folder

`--config-dir <folder>` makes llog use that folder instead of
`~/.config/llog/` for `config.ini`, `contests/`, `cty.dat` and `MASTER.SCP`.

## Backup

Every QSO is written to the log file at once. In addition llog copies the
log file every 5 minutes, and once more when you quit, if anything has
changed since the last copy. The copies go to a `backups` folder next to the
log file, named `<logname>-<UTC date>-<time>.db`, and the 50 newest are
kept.

```
[backup]
minutes = 5
keep = 50
folder =
```

"Backup now" in the menu (Alt-M, then B) writes such a copy immediately,
with the same name pattern and in the same folder.

`minutes = 0` switches the periodic backup off. `folder` can point somewhere else, for
example a USB stick. A backup is a complete log file: to go back to one, copy
it to the place of the log file, or start llog with it directly
(`python3 llog.py wsa backups/wsa-20261201-190500.db`).

## Locator and distance

Each entry row has a locator field. After the QRZ lookup (Tab or Space after
the callsign) it is filled with the locator from QRZ; type over it if the
station gives a different one, for example when portable. A locator you typed
or emptied by hand is not overwritten for that callsign.

Set your own locator in the contest file:

```
locator = JO31AA
```

The QSO list then shows the distance in km for every QSO that has a locator.
For the station you are entering, the QRZ line shows distance and bearing,
e.g. `[JO40AB: 163 km, SP 105° / LP 285°]`. The distance is along the short
great-circle path between the centres of the two locators (4, 6 or 8
characters). The bearing is the direction to point an antenna, with 0° north
and 90° east: `SP` for the short path and `LP` for the long path, which is
the opposite direction. If a station has no locator but a country file is present, the
QRZ line shows a rough distance and bearing to the middle of its country. The locator of a logged QSO can be changed in the list like any
other cell. The ADIF export contains `GRIDSQUARE`, `MY_GRIDSQUARE` and
`DISTANCE`.

## Check partial

While you type a callsign, llog shows known callsigns that contain what you
have typed so far (from three characters on), to the right of the entry rows.
It helps to complete a callsign you only copied in part and to catch typing
errors: a callsign nobody has ever used in a contest is worth a second look.
If what you typed is itself a known callsign, it comes first and is
underlined; then callsigns starting with it, then the others. The number in
the title is the total number of matches, of which as many are shown as fit.

The callsigns come from three places: this contest's log, the worked-before
file, and a `MASTER.SCP` file, the "super check partial" list of active
contest callsigns that other contest loggers use as well. Download it from
www.supercheckpartial.com and save it as `~/.config/llog/MASTER.SCP` (or set
`scp_file = /path/to/MASTER.SCP` in the `[station]` section of `config.ini`).
Without that file the check still works with your own log and the
worked-before file.

Check partial needs a terminal wide enough for it to fit between the entry
rows and the panel on the right, which is the case from 142 columns on, and
between about 115 and 141 columns, where no panel is shown.

## Worked before

llog can tell you whether you have worked a station before, based on an ADIF
file, for example an export of your main logbook. Set the file in the
`[station]` section of `config.ini`:

```
[station]
worked_before = ~/logbook.adi
```

A contest file may name its own file with the same key, which then replaces
the one from `config.ini` for that contest.

As soon as the call field holds a callsign, a line above the QRZ line shows
what the file knows:

```
Worked before: 2 QSOs, last 2026-11-03 2m FM  |  bands 70cm 2m  |  N13  |  Horst  |  JO31SW
```

That is the number of QSOs, date, band and mode of the last one, all bands
worked, and DOK (or received exchange), name and locator as far as the file
has them. `DL1ABC/P` is also matched against `DL1ABC`. A station that is not
in the file shows `Worked before: no`.

This is information only: nothing is filled into the entry fields and it has
no effect on dupe checking or scoring, which look at the contest log alone.
The file is read once at startup, so export it again and restart llog to
bring it up to date.

## Dupe checking

While you type a callsign, llog shows a red `DUPE` line with the earlier QSO.
A dupe is not blocked: the first Enter warns, a second Enter logs it anyway.

The rules are set in the contest file:

| Option | Values | Meaning |
| --- | --- | --- |
| `dupe_check` | `band` (default) | A station counts once per band |
| | `band_mode` | Once per band and mode class |
| | `mode` | Once per mode class, on any band |
| | `once` | Once in the whole contest |
| | `off` | No dupe check |
| `dupe_ignore_suffix` | `no` / `yes` | `yes`: `DL1ABC/P` and `DL1ABC` are the same station |
| `dupe_exchange` | `no` / `yes` | `yes`: a station counts again when it sends a different exchange (rovers and mobiles that changed location) |
| `dupe_minutes` | `0` or a number | A station may be worked again after this many minutes; `0` = never |

Mode classes are CW, phone (SSB, FM and AM together) and digital.

Settings for some contests:

| Contest | Setting |
| --- | --- |
| WNA, WSA, CQ WW, CQ WPX, ARRL RTTY Roundup | `dupe_check = band` |
| IARU HF Championship | `dupe_check = band_mode` |
| ARRL November Sweepstakes | `dupe_check = once` |
| ARRL 10 GHz and Up | `dupe_check = band`, `dupe_exchange = yes` |

Always check the current rules of the contest you enter.

Example `contests/wsa.ini`:

```
[contest]
contest = WSA
exchange_sent = N99
category_operator = SINGLE-OP
specific = N99
dupe_check = band
dupe_ignore_suffix = no
dupe_exchange = no
dupe_minutes = 0
```

## Scoring

Scoring is set in the contest file as well:

| Option | Example | Meaning |
| --- | --- | --- |
| `points` | `FM:2, SSB:4, CW:6` | QSO points, see below. Empty = 1 point per QSO. |
| `multipliers` | `N[0-9][0-9], WN, DVN` | Received exchanges that count as a multiplier. If the exchange has several words (`001 N13`), each word is checked. Entries are exact values or patterns (`?` one character, `*` any text, `[0-9]` one digit). `*` alone makes every different exchange a multiplier. |
| `mult_exclude` | `NM, #` | Received exchanges that never count as a multiplier, even if `multipliers` matches them. Same patterns; `#` stands for any plain number, such as a serial number. |
| `mult_prefix` | `yes` | Every callsign prefix counts as a multiplier (`DL1`, `DK5`, `OK1`; the usual WPX definition, so `DL1ABC/7` is `DL7` and `EA8/DL1ABC` is `EA8`) |
| `mult_country` | `yes` | Every DXCC country counts as a multiplier |
| `mult_word` | `last` | Which word of the received exchange can be the multiplier: `any` (the default), `first` or `last`. With `last`, `AL MA` counts as Massachusetts and not as Alabama (K1USN SST: name, then state) |
| `mult_country_exclude` | `K, VE` | Countries (prefixes as in the country file) that do not count as a country multiplier, for contests where their stations count by state or province instead |
| `mult_zone` | `yes` | Every CQ zone counts as a multiplier. The zone is the first number from 1 to 40 in the received exchange; `05` and `5` are the same zone. Shown as `Z5` |
| `mult_calls` | `OK` | Every station from the listed countries (by their main prefix) counts as a multiplier of its own. Ignored when you operate from one of these countries yourself. |
| `mult_per` | `band` (default) or `contest` | Whether a multiplier counts once per band or once in the whole contest |

**Points.** Each entry is `condition:points`, and conditions can be combined
with `+`:

| Condition | Matches |
| --- | --- |
| `CW`, `SSB`, `FM`, `AM`, `RTTY` | the mode |
| `PH`, `DIG` | any phone mode, any digital mode |
| `80M`, `40M`, `2M`, `70CM`, ... | the band |
| `SAME` | station on your own continent |
| `DX` | station on another continent |
| `OWN` | station in your own country |
| `*` | everything |

For each QSO the entry with the most matching conditions wins, so
`SAME:1, DX:2, 40M+SAME:3, 40M+DX:6` gives 1 or 2 points in general and 3 or
6 on 40 m. A QSO that matches no entry scores 0. A station in your own
country is also on your own continent; where both `OWN` and `SAME` have an
entry, `OWN` wins, so `DX:3, SAME:1, OWN:0` (CQ WW) gives 0 points inside your
country.

The score is the sum of QSO points times the number of multipliers, or just
the points when no multipliers are configured. Dupes (according to the dupe
rules) get no points and no multiplier.

With scoring configured, llog shows the score in the header, the points of
each QSO in the list (`+M` marks a new multiplier, `+2M` two of them), a green `NEW MULTIPLIER`
line while you enter a station that brings one, and writes `CLAIMED-SCORE`
into the Cabrillo file. `python3 llog.py wsa wsa.db --score` prints the score
per band.

Multipliers are shown in a panel below the QSO list. Those named explicitly
in the contest file (`WN`, `O05`, ...) are always listed, with the ones
already worked highlighted in green. All other multipliers (patterns such as
`N[0-9][0-9]`, countries, stations) appear in the panel, in green, once they
have been worked. With `mult_per = band` the panel shows the band the radio
is on. The panel follows edits and deletions of QSOs.

**Country file.** `SAME`, `DX`, `OWN`, `mult_country` and `mult_calls` need to
know the country and continent of a callsign. llog takes that from a
`cty.dat` country file, the same file other contest loggers use. Download it
from www.country-files.com and save it as `~/.config/llog/cty.dat` (or set
`country_file = /path/to/cty.dat` in the `[station]` section of `config.ini`).
With a country file present, the QRZ line also shows country, continent and
CQ zone of the callsign being entered. Portable calls are resolved by their
prefix (`EA8/DL1ABC` is Canary Islands); `/MM` has no country.

**Other contest file options**

| Option | Example | Meaning |
| --- | --- | --- |
| `call` | `OK/DA2IT` | Callsign for this contest, if it differs from the one in `config.ini` |
| `run_f1` ... `sp_f10`, `esm_...` | | CW message keys and ESM settings, see "CW messages and ESM" |
| `mode` | `RTTY` | Log every QSO with this mode, whatever the radio reports (useful when the radio is in a generic data mode). While a radio is connected, the entry rows and the header still show the mode the radio is really in, and when the two differ a warning appears above the entry rows, the mode in the row is highlighted and the header adds `(logged as RTTY)` |
| `category_band`, `category_mode`, `category_power` | `ALL`, `RTTY`, `LOW` | Written as `CATEGORY-BAND` etc. into the Cabrillo header |
| `category_assisted`, `category_overlay`, `category_station`, `category_transmitter` | `ASSISTED` | More `CATEGORY-...` lines of the Cabrillo header, for contests that ask for them; left out when empty |
| `location`, `club`, `operators` | `DX` | The `LOCATION`, `CLUB` and `OPERATORS` lines of the Cabrillo header; left out when empty |

Ready-made contest files are in `examples/`: `wna.ini`, `wsa.ini`,
`ok-dx-rtty.ini`, `darc-cwa.ini` (DARC CW-Ausbildungscontest) and
`cq-ww-cw.ini` (CQ World-Wide DX Contest, CW) and `k1usn-sst.ini` (K1USN
Slow Speed Test). Copy them to `~/.config/llog/contests/` and adjust the
marked lines:

```
mkdir -p ~/.config/llog/contests
cp examples/*.ini ~/.config/llog/contests/
```

The score is your claimed score; the organiser's evaluation is what counts.

## Keys

The bottom line of the screen lists the keys for logging and the panel, the
line above it the CW message keys.

| Key | Action |
| --- | --- |
| Enter | Log the QSO. In CW with ESM on: send the messages of the QSO first (see "CW messages and ESM") |
| Alt-T, or cursor up from the QSO row | RTTY text line (KX2 in RTTY): type text and send it with Enter |
| F1 to F10 | Send a CW message; F11 repeats the CQ with a pause; F12 clears the entry row |
| Tab / Shift-Tab | Next / previous field |
| Space | Jump from callsign to exchange |
| Esc | Clear the entry line, and stop a CW message that is being sent |
| `\` | Switch to the other entry row (A/B) |
| `<frequency>` Enter | QSY (`7030.5` = kHz, below 1000 = MHz, e.g. `144.3`) |
| `CW` / `SSB` / `FM` / `AM` / `RTTY` Enter | Set mode |
| Up / Down | Edit a logged QSO in the list (see below) |
| PgDn / PgUp | Highlight a station in the panel; Enter in an empty call field takes it |
| Ctrl-PgDn / Ctrl-PgUp | Take the next / previous panel entry at once: first or last entry in the list, next one up or down in the band map |
| Alt-B | Switch the panel between newest first and band map |
| Alt-L or Ctrl-J | Store the station in the call field for later |
| Del | Remove the highlighted stored station |
| Alt-S | Spot a station on the DX cluster (asks for a comment first) |
| Alt-D | Delete the QSO entered last, or the selected one while editing |
| Alt-M | Menu: export ADIF (`<logfile>.adi`), export Cabrillo (`<CALL>-<date>-1.cbr`), backup now, radio setup, ESM on/off, Run or S&P, auto CQ pause, DX cluster menu, simulation menu, ATU tune, quit |
| Ctrl-X | Quit directly, without the menu |

While the active row has no frequency (no radio connected and none typed),
a warning `NO FREQUENCY in row A: ...` stands above the entry rows and the
empty frequency is highlighted: without a frequency no QSO is logged and ESM
sends nothing. This is the same during the simulation, which does not
start without a frequency.

Alt and a letter needs a terminal that sends Alt as an Escape prefix, which
is the usual setting on Linux.

### Menu

Alt-M opens a small menu in the middle of the screen. Up and Down move, Enter
selects, Esc goes back one level or closes it; the letter in front of an entry selects it directly
(`A` for ADIF, `C` for Cabrillo, `B` for a backup, `R` for the radio menu,
`E` for the ESM switch, `S` for Run or search and pounce, `P` for the auto CQ pause, `D` for the DX cluster menu, `M` for the simulation menu, `T` for ATU tune, `Q` to quit). The exports are written
next to the log file and the message line shows the file name.

### Editing a QSO

Cursor Up moves an edit cursor into the QSO list; Up and Down move through
the log, and Down past the last QSO returns to QSO entry. The selected QSO is
edited in place, cell by cell: time (UTC, `2026-12-01 18:45:00`), callsign,
frequency (kHz), mode, both reports and both exchanges. Tab and Shift-Tab
move between the cells.

Enter saves, Esc cancels, Alt-D deletes the selected QSO. Moving to another QSO
with Up or Down discards unsaved changes. Whatever is typed in the entry rows
is left untouched while you edit. The log is kept in time order, so a QSO
whose time was changed moves to its new place in the list and exports.

Exports also work without the UI:

```
python3 llog.py wsa wsa-2026-12.db --export-adif out.adi --export-cabrillo out.cbr
```

## Exchange and running number

`exchange_sent` in the contest file is the text you send. A `#` in it is
replaced by a running number with at least three digits:

| `exchange_sent` | You send |
| --- | --- |
| `N99` | `N99` for every QSO |
| `#` | `001`, `002`, `003`, ... |
| `# N99` | `001 N99`, `002 N99`, ... |

The next number is shown under "Exch sent" and is stored with the QSO when
you log it. It is always one more than the highest number already in the log,
so deleting a QSO never makes a number repeat, and a log continued on another
day carries on counting. `serial_start = 100` in the contest file makes a new
log start at another number. The sent exchange of a logged QSO can be
corrected in the QSO list like any other cell.

The received exchange is a free-text field, so a received number is typed as
the station sends it.


### Pre-filling the received exchange

llog can suggest the received exchange as soon as the call field holds a
callsign. `exchange_prefill` in the contest file names the sources, in the
order in which they are tried:

```
exchange_prefill = log, history
```

| Source | Suggests | Useful for |
| --- | --- | --- |
| `log` | What the station gave you in an earlier QSO of this contest (on another band or mode); `DL1ABC/P` counts as `DL1ABC` | Every contest with a fixed exchange |
| `history` | The DOK, or else the received exchange, of the station's last QSO in the worked-before file (see "Worked before") | DOK contests such as WNA and WSA |
| `zone` | The usual CQ zone of the station's country, from the country file (`05` for `K1ABC`) | Contests whose exchange is the CQ zone |

For example `log, history` for WNA and WSA, and `log, zone` for CQ WW. The
suggestion follows the callsign while you type and is empty when no source
knows the station.

The suggestion is only that. A station may have a new DOK, large countries
span several zones, and what counts is what the station sends. To correct
it, go to the exchange field and type: the first key replaces the
suggestion. An exchange you typed or emptied yourself is not touched again.
The same applies to a suggested locator.

**Locator.** The locator field is filled from the QRZ lookup. As long as QRZ
gives none (no lookup yet, no locator on file there, or QRZ switched off as in
a NON-ASSISTED contest), llog uses the locator of the station's last QSO in
the worked-before file. When QRZ answers later with a locator, that one
replaces the one from the file, unless you have typed in the field.

**Contests with a running number.** When your own exchange contains `#`,
the others send a number too, which is new in every QSO. llog then suggests
only the fixed part of the earlier exchange (`N13` out of `017 N13`),
followed by a space, and typing does not replace it: the number you type is
added behind it (`N13 042`). The order makes no difference for the
multiplier. If the earlier exchange was a number only, nothing is suggested.

With ESM, a suggested exchange does not shorten the QSO. When running, Enter
still sends the callsign and your exchange first and logs on the second
Enter. In search and pounce, Enter first sends your call (F4), although the
exchange field is already filled, and the next Enter sends your exchange and
logs; if you called the station yourself with F4, the next Enter finishes.

## Test

```
python3 test/run_test.py
```

Runs the real UI in a pseudo-terminal against a simulated `rigctld`.
The QRZ lookup is only tested against a sample XML response.
