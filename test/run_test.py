"""End-to-end test: fake rigctld + the real UI driven through a pty."""
import configparser, os, pty, select, socket, sqlite3, sys, threading, time, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "llog.py")
state = {"vfo": "A", "freq": {"A": 14060000, "B": 432200000},
         "mode": {"A": "CW", "B": "FM"}, "cmds": []}


def fake_rigctld(server):          # plain rigctld (no --vfo): acts on active VFO
    while True:
        conn, _ = server.accept()
        threading.Thread(target=fake_client, args=(conn,), daemon=True).start()


def fake_client(conn):
    if True:
        f = conn.makefile("r")
        for line in f:
            line = line.strip()
            state["cmds"].append(line)
            v = state["vfo"]
            if line == "f":
                conn.sendall(f"{state['freq'][v]}\n".encode())
            elif line == "m":
                conn.sendall(f"{state['mode'][v]}\n500\n".encode())
            elif line == "v":
                conn.sendall(f"VFO{v}\n".encode())
            elif line == "\\chk_vfo":
                conn.sendall(b"CHKVFO 0\n")
            elif line == "\\dump_caps":
                conn.sendall(b"Caps dump for model: 2044\nModel name:\tKX2\n"
                             b"Mfg name:\tElecraft\n")
            elif line == "t":
                state["t"] = state.get("t", 0) + 1
                if state["t"] % 4 == 2:        # as rigctld after a timeout of the
                    conn.close(); break        # radio: the connection is dropped
                if state["t"] % 4 == 0:
                    conn.sendall(b"RPRT -5\n"); continue
                conn.sendall(b"1\n" if time.time() < state.get("tx", 0) else b"0\n")
            elif line == "w TQ; f;":               # the probe before RTTY text is sent
                time.sleep(state.get("raw_delay", 0))    # the real rigctld takes 2 s here
                conn.sendall(b"TQ0;\x00")
            elif line.endswith("TB;") and line.startswith("w "):
                # a KX2 in RTTY: KY text goes into a 9 character buffer that
                # empties while we are asked; TB returns decoded text
                if line.startswith("w KY "):
                    time.sleep(state.get("raw_delay", 0))
                    chunk = line[5:-4]
                    state["rtty_sent"] = state.get("rtty_sent", "") + chunk
                    state["rtty_buf"] = state.get("rtty_buf", "") + chunk
                    state["tx"] = time.time() + 3600
                buf = state.get("rtty_buf", "")[3:]
                if state.get("rtty_buf") and not buf and (
                        "\x04" in state["rtty_sent"] and not state.get("no_eot")):
                    state["tx"] = 0                    # end of the over
                state["rtty_buf"] = buf
                text, state["rtty_rx"] = state.get("rtty_rx", "")[:40], state.get("rtty_rx", "")[40:]
                conn.sendall(f"TB{min(len(buf), 9)}{len(text):02d}{text};\x00".encode("latin-1"))
            elif line.startswith("w "):
                if line.startswith("w SWT11;") and state.get("recorded", True):
                    state["tx"] = time.time() + 2      # a voice memory plays for 2 s
                conn.sendall(b"\n")
            elif line == "T 0":
                if not state.get("slow"):
                    state["tx"] = 0
                conn.sendall(b"RPRT 0\n")
            elif line == "l KEYSPD":
                conn.sendall(b"40\n")
            elif line.startswith("b ") or line == "\\stop_morse":
                conn.sendall(b"RPRT 0\n")
            elif line.startswith("V VFO"):
                state["vfo"] = line[-1]; conn.sendall(b"RPRT 0\n")
            elif line.startswith("F "):
                state["freq"][v] = int(line.split()[1]); conn.sendall(b"RPRT 0\n")
            elif line.startswith("M "):
                state["mode"][v] = line.split()[1]; conn.sendall(b"RPRT 0\n")
            else:
                conn.sendall(b"RPRT -1\n")


server = socket.socket(); server.bind(("127.0.0.1", 0)); server.listen()
port = server.getsockname()[1]
threading.Thread(target=fake_rigctld, args=(server,), daemon=True).start()

def fake_cluster(srv):             # DX cluster node: login prompt, then spots
    conn, _ = srv.accept()
    conn.sendall(b"\xff\xfb\x01login: ")
    state["cluster_login"] = conn.recv(100)
    conn.sendall(b"Hello\r\n"
                 b"DX de DL1AAA:     14025.0  K1ABC        CQ TEST                        2153Z\r\n"
                 b"DX de DL2BBB-#:    7033.0  DK9ZZ        cq                             2154Z\r\n"
                 b"DX de DL2BBB-#:    7012.0  DJ5ZZ        cq                             2153Z\r\n"
                 b"DX de DL3CCC:     14060.0  DL1ABC/P     wsa                            2155Z JO31\r\n")
    state["cluster_rx"] = b""
    while True:
        data = conn.recv(1000)
        if not data:
            break
        state["cluster_rx"] += data
        if b"DX " in data:           # the node refuses the spot
            conn.sendall(b"Sorry DA2IT-1, you are not registered\r\n"
                         b"DA2IT-1 de TEST-2 22-Nov-2026 2200Z dxspider >\r\n")


csrv = socket.socket(); csrv.bind(("127.0.0.1", 0)); csrv.listen()
threading.Thread(target=fake_cluster, args=(csrv,), daemon=True).start()

work = os.path.join(HERE, "work"); os.makedirs(work, exist_ok=True)
db = os.path.join(work, "t.db")
import shutil; shutil.rmtree(work); os.makedirs(work)
os.makedirs(os.path.join(work, "contests"), exist_ok=True)
open(os.path.join(work, "config.ini"), "w").write(f"""[station]
call = DA2IT
email = test@example.org
[qrz]
username =
password =
[rig]
host = 127.0.0.1
port = {port}
[cluster]
host = 127.0.0.1
port = {csrv.getsockname()[1]}
call = da2it-1
[cw]
cq_pause = 1
[sim]
player = cat
wpm = 40
""")
EX = os.path.join(os.path.dirname(HERE), "examples")
open(os.path.join(work, "contests", "wsa.ini"), "w").write(
    open(os.path.join(EX, "wsa.ini")).read()
    .replace("exchange_sent =", "exchange_sent = N99")
    .replace("specific =", "specific = N99")
    .replace("locator =", "locator = JO31AA"))

pid, fd = pty.fork()
if pid == 0:
    os.environ["TERM"] = "xterm"; os.environ["LINES"] = "30"; os.environ["COLUMNS"] = "160"
    os.execv(sys.executable, [sys.executable, APP, "wsa", db, "--config-dir", work])

screen = b""
def pump(sec):
    global screen
    end = time.time() + sec
    while time.time() < end:
        if select.select([fd], [], [], 0.05)[0]:
            try: screen += os.read(fd, 65536)
            except OSError: return
def send(s, wait=0.6):
    os.write(fd, s.encode()); pump(wait)

pump(1.5)
send("dl1abc/p\r", 1.0)                                       # ESM in CW: Enter sends the call
assert "b DL1ABC/P 5NN N99" in state["cmds"]                 # his call and my exchange
send("o05"); send("\r", 1.0)                                  # cursor is in the exchange; QSO 1
assert "b TU DA2IT" in state["cmds"]                         # logged with a TU
send("\x1bOP", 1.0)                                           # F1 in CW: sends the CQ message
assert "b CQ TEST DA2IT DA2IT K" in state["cmds"]
send("\x1b")                                                  # Esc right after: stop sending
send("\r", 1.0)                                               # Enter, empty call field, CW
assert state["cmds"].count("b CQ TEST DA2IT DA2IT K") == 2     # ESM: empty Enter calls CQ again
n_cq = state["cmds"].count("b CQ TEST DA2IT DA2IT K")
send("\x1b[23~", 1.0)                                         # F11: repeated CQ, 1 s pause
assert b"Auto CQ on" in screen or b"CW: CQ TEST" in screen
pump(8.0)                                                     # CQ takes 5.1 s at 40 WPM
assert state["cmds"].count("b CQ TEST DA2IT DA2IT K") == n_cq + 2 and "l KEYSPD" in state["cmds"]
send("d", 0.5); send("\x7f")                                  # typing stops it
pump(8.0); assert state["cmds"].count("b CQ TEST DA2IT DA2IT K") == n_cq + 2
send("\x1b[18~", 1.0)                                         # F7 in Run: QRZ
assert "b DA2IT QRZ" in state["cmds"]
send("dl1abc/p\r"); assert b"DUPE" in screen                 # dupe: 1st Enter warns
send("\x1b")                                                 # Esc, not logged
send("7030.5\r", 1.2)                                         # QSY via logger
send("ssb\r", 1.2)                                            # mode via logger
n_cw = sum(c.startswith("b ") for c in state["cmds"])
send("\r", 0.5)                                               # empty Enter in SSB, ESM: CQ memory
assert state["cmds"].count("w SWT11;SWT19;") == 1 and b"Voice memory 1 (CQ)" in screen
send("\x1b", 1.0); n_rx = state["cmds"].count("T 0"); assert n_rx
state["cmds"][:] = [c for c in state["cmds"] if c not in ("w SWT11;SWT19;", "T 0")]
# SSB: F1 and F4 start the radio's voice memories 1 and 2, F11 repeats memory 1
send("\x1bOP", 0.5); assert "w SWT11;SWT19;" in state["cmds"] and b"Voice memory 1 (CQ)" in screen
send("\x1bOP", 0.3); assert state["cmds"].count("w SWT11;SWT19;") == 1    # still running
pump(3.0); assert b"Voice memory 1 sent." in screen                       # the message line follows
send("\x1bOS", 0.5); assert "w SWT11;SWT27;" in state["cmds"]             # F4: my call
state["slow"] = True                     # a radio that keeps reporting transmit after the stop
send("\x1b", 0.4); assert "T 0" in state["cmds"]                     # Esc stops it
send("\x1bOS", 0.5); assert state["cmds"].count("w SWT11;SWT27;") == 2 # and F4 works at once
state["slow"] = False; send("\x1b", 1.0)
send("\x1bOQ", 0.5); assert b"F2 has no voice message" in screen
pump(1.0); send("\x1b[23~", 0.5)                                          # F11, pause 1 s
pump(7.5)                                # 2 s message + 1 s pause: 0, ~3.3, ~6.6 s
assert state["cmds"].count("w SWT11;SWT19;") == 4, state["cmds"].count("w SWT11;SWT19;")
send("\x1b", 1.0); pump(4.0); assert state["cmds"].count("w SWT11;SWT19;") == 4
state["recorded"] = False; send("\x1b[23~", 0.5); pump(5.0)               # empty memory
assert state["cmds"].count("w SWT11;SWT19;") == 5 and b"did not transmit" in screen and b"Auto CQ off" in screen
state["recorded"] = True
assert sum(c.startswith("b ") for c in state["cmds"]) == n_cw
# KX2 in RTTY: two lines above the entry rows, decoded text and a line to send text
was_mode = state["mode"]["A"]; state["mode"]["A"] = "RTTY"; state["rtty_rx"] = "CQ CQ DE K1ABC K1ABC\r\nPSE K;"
state["raw_delay"] = 2.1                 # as measured on the KX2: raw replies with text arrive after 2 s
pump(5.0); txt = screen
assert b"CQ CQ DE K1ABC K1ABC PSE K;" in txt and b"(Up or Alt-T: type text to send)" in txt and b"Enter: F1" in txt
assert "w TQ; f;" in state["cmds"] and "w TB;" in state["cmds"]
send("\x1bt", 0.5); assert b"RTTY text: Enter sends" in screen
send("k1abc de da2it; 599 14 k\r", 0.5)
pump(12.0); state["raw_delay"] = 0
assert state["rtty_sent"] == "K1ABC DE DA2IT 599 14 K\x04", repr(state["rtty_sent"])   # ';' never reaches the radio
assert "w KY K1ABC DE D;TB;" in state["cmds"] and state["tx"] == 0
send("\x1bt", 0.3); send("test test test test test test\r", 0.3); send("\x1b", 1.5)   # Esc stops a running text
assert "T 0" in state["cmds"] and b"sending stopped." in screen and len(state["rtty_sent"]) < 24 + 29
state["tx"] = 0; state["rtty_buf"] = ""; n_t0 = state["cmds"].count("T 0")
state["no_eot"] = True; state["rtty_sent"] = ""; send("\x1bt", 0.3); send("ee\r", 0.3); pump(7.0)   # radio stays on transmit: PTT off
assert state["rtty_sent"] == "EE\x04" and state["cmds"].count("T 0") == n_t0 + 1 and b"stayed on transmit" in screen
state["no_eot"] = False; state["tx"] = 0
send("\x1b", 0.3); send("\x1b", 0.5)        # leaves the line: the QSO typed next must land in the call field
# the message keys and ESM send in RTTY too, with 599 instead of 5NN; nothing goes through the CW command
state["rtty_sent"] = ""; send("\x1bOP", 0.3); pump(5.0)                    # F1
assert state["rtty_sent"] == "CQ TEST DA2IT DA2IT CQ\x04", repr(state["rtty_sent"])   # the RTTY set of messages
state["rtty_sent"] = ""; send("ok9rt\r", 0.3); pump(4.0)                   # ESM, Run: his call + exchange
assert state["rtty_sent"] == "OK9RT 599 N99 N99\x04", repr(state["rtty_sent"])    # the exchange goes out twice
send("\x1b", 0.5)                                                           # the row is cleared, nothing logged
state["rtty_sent"] = ""; send("\x1bOA", 0.3); send("hi\r", 0.3); pump(2.5)     # Up: text line; Enter sends and goes back
assert state["rtty_sent"] == "HI\x04"; send("zz", 0.3); send("\x7f\x7f", 0.3) # typing lands in the call field again
state["rtty_sent"] = ""; send("\x1b[23~", 0.5); pump(13.0)                  # F11: the CQ is repeated, pause 1 s
n_rcq = state["rtty_sent"].count("CQ TEST DA2IT DA2IT CQ\x04"); assert n_rcq >= 2, state["rtty_sent"]
send("z", 0.3); send("\x7f", 0.3); pump(5.0)                                 # a key ends it; the running CQ finishes
n_rcq = state["rtty_sent"].count("CQ TEST"); pump(6.0); assert state["rtty_sent"].count("CQ TEST") == n_rcq
state["mode"]["A"] = was_mode; pump(2.5); n_tb = state["cmds"].count("w TB;")
pump(1.5); assert state["cmds"].count("w TB;") == n_tb       # not in RTTY: the radio is not asked for text
# contest simulation from the menu: sound to a player (here: cat), nothing to the radio, nothing in the log
n_b = sum(c.startswith("b ") for c in state["cmds"])
send("\x1bm", 0.3); send("m", 0.3); assert b"Start the simulation" in screen and b"Speed: 40 WPM" in screen
send("s", 0.5); assert b"SIMULATION" in screen and b"SIMULATION started" in screen
mark = len(screen); send("\x1bOP", 0.5)
assert b": CQ TEST DA2IT DA2IT K ...  (Esc stops)" in screen[mark:]         # F1 goes to the loudspeaker ("SIM: ...")
pump(3.0); send("\x1bm", 0.3); send("m", 0.3); assert b"Stop the simulation" in screen
send("s", 0.5); assert b"Simulation ended: 0 QSOs logged" in screen
assert sum(c.startswith("b ") for c in state["cmds"]) == n_b                # the radio was not keyed
# Ctrl-PgDn / Ctrl-PgUp arrive as key sequences; they reach llog as keys and are not typed into the field
send("zz1", 0.3); send("\x1b[6;5~", 0.5); assert b"Esc clears it" in screen
send("\x1b[5;5~", 0.3); send("\x1b[1;5P", 0.3)                              # and an unknown sequence is dropped
send("\x7f\x7f\x7f", 0.3)                                                   # exactly the three typed characters
assert sum(c.startswith("b ") for c in state["cmds"]) == n_cw
send("dk2xyz\t"); send("57\t"); send("55\t"); send("nm\t"); send("jo40\r")   # QSO 2 with RSTs and locator
send("oops1x\r"); send("\x1bd"); send("y")                     # QSO 3, Alt-D delete
UP, BTAB = "\x1bOA", "\x1b[Z"
send("dl9"); send(UP)                                         # typed text stays in row
send("\t" * 6); send("\x7f\x7f"); send("o05\r")               # edit QSO 2 exchange in list
send(UP); send(UP); send("x"); send("\x1b")                   # edit QSO 1, cancel
send("\x7f\x7f\x7f")                                          # remove "dl9" again
send("oops2x\r"); send(UP); send("\x1bd"); send("y")            # delete selected QSO
send(UP); send(UP); send("\x7f\x7f"); send("\r")               # QSO 1: DL1ABC/P -> DL1ABC
send(UP); send("\t"); send("\x7f" * 6); send("7040\t")         # QSO 2: frequency,
send("\x7f" * 3); send("cw"); send(BTAB * 3)                   # mode, back to time cell
send("\x7f" * 2); send("\r")                                  # bad time refused
assert b"Time must look like" in screen
send("59\r")                                                  # time fixed, saved
send("dl7");  send("\\", 1.2)                                  # leave text in row A, go to VFO B
send("432200\r", 1.2); send("fm\r", 1.2)                       # row B: own frequency and mode
send("db1xx\r"); send("\\", 1.2)                              # QSO in row B, back to A
send("\x7f\x7fk3aa\r")                                        # row A kept "DL7": DLK3AA
send("\x1b[6~"); send("\x1b[6~"); send("\x1b[5~")              # PgDn PgDn PgUp: latest 40m spot
send("\r", 1.2); send("\r")                                   # take it (QSY + call), log it
send("\x1bs"); send("\x1b")                                    # Alt-S: spot last QSO, cancel
send("\x1bs"); send("tnx Qso\r", 1.2)                           # Alt-S again, comment, send
assert b"you are not registered" in screen and b"dxspider >" not in screen
send("dl8zz\n"); send("dl8yy"); send("\x1bl")                   # Ctrl-J and Alt-L: store for later
send("\x1bb")                                                  # Alt-B: band map
send("\x1bm"); send("t", 1.5)                                  # Alt-M, T: ATU tune
send("\x1bm"); send("b")                                       # Alt-M, B: backup now
send("\x1bm"); send("r"); send("\x1b"); send("\x1b")           # Radio submenu, back, close
send("\x1bm"); send("\x1b")                                   # Alt-M, Esc: menu closed again
send("\x1bm"); send("\r")                                     # Alt-M, Enter: ADIF
send("\x1bm"); send("\x1bOB"); send("\r")                     # Alt-M, Down, Enter: Cabrillo                            # F2, F3 exports
send("\x1b[24~")                                              # F12 wipes the row, does not quit
send("\x1bm"); send("q", 1.0)                                  # Alt-M, Q: quit
os.waitpid(pid, 0)

assert [f for f in os.listdir(os.path.join(work, "backups")) if f.startswith("t-")]  # on quit
rows = sqlite3.connect(db).execute(
    "SELECT call,freq_hz,mode,rst_s,rst_r,exch_s,exch_r FROM qso").fetchall()
print(rows)
assert rows == [("DL1ABC", 14060000, "CW", "599", "599", "N99", "O05"),
                ("DK2XYZ", 7040000, "CW", "57", "55", "N99", "O05"),
                ("DB1XX", 432200000, "FM", "59", "59", "N99", ""),
                ("DK3AA", 7030500, "SSB", "59", "59", "N99", ""),
                ("DJ5ZZ", 7012000, "SSB", "59", "59", "N99", "")], rows
assert "F 7012000" in state["cmds"]
assert sorted(sqlite3.connect(db).execute("SELECT call, freq_hz FROM later").fetchall()) == \
    [("DL8YY", 7012000), ("DL8ZZ", 7012000)]
assert state["cluster_rx"].count(b"DX ") == 1, state["cluster_rx"]
assert b"DX 7012.0 DJ5ZZ tnx Qso\r\n" in state["cluster_rx"]
# default vfo_switch = retune: no VFO select, row A is retuned when coming back
assert not any(c.startswith("V ") for c in state["cmds"])
assert state["cmds"].count("F 7030500") == 2 and "M LSB -1" in state["cmds"]
assert "F 432200000" in state["cmds"] and "M FM 0" in state["cmds"]
assert "w SWT20;" in state["cmds"] and b"sent: w SWT20;" in screen
assert sqlite3.connect(db).execute(
    "SELECT ts FROM qso WHERE call='DK2XYZ'").fetchone()[0].endswith(":59")
assert "F 7030500" in state["cmds"] and "M LSB 0" in state["cmds"], state["cmds"][-20:]
for name in sorted(os.listdir(work)):
    if name.endswith((".adi", ".cbr")):
        print("-----", name); print(open(os.path.join(work, name)).read())
assert b"| KX2 |" in screen                    # radio name from rigctld in the header

spec = importlib.util.spec_from_file_location("llog", APP)
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
s, c = m.parse_qrz('<?xml version="1.0"?><QRZDatabase version="1.34" '
    'xmlns="http://xmldata.qrz.com"><Callsign><call>DL1ABC</call><fname>Jörg</fname>'
    '<name>Muster</name><addr2>Münster</addr2><country>Germany</country>'
    '<grid>JO31</grid></Callsign><Session><Key>abc</Key></Session></QRZDatabase>')
assert s["Key"] == "abc" and c["fname"] == "Jörg" and c["grid"] == "JO31"
assert m.parse_freq("144300") == 144300000 and m.parse_freq("14.060") == 14060000
assert m.cabrillo_freq(144300000) == "144" and m.cabrillo_freq(7030500) == "7030"
assert m.parse_ts("2026-12-01 18:45") == "2026-12-01 18:45:00"
assert m.parse_ts("18:45") is None and m.khz_text(7030500) == "7030.5"
# rig thread against a rigctld in --vfo mode: both VFOs are read and addressed
vstate = {"freq": {"A": 144300000, "B": 432200000}, "cmds": []}
def fake_vfo_rigctld(srv):
    conn, _ = srv.accept()
    for line in conn.makefile("r"):
        p = line.split(); vstate["cmds"].append(line.strip())
        if p[0] == "\\chk_vfo": conn.sendall(b"CHKVFO 1\n")
        elif p[0] == "v": conn.sendall(b"VFOA\n")
        elif p[0] == "f": conn.sendall(f"{vstate['freq'][p[1][-1]]}\n".encode())
        elif p[0] == "m": conn.sendall(b"FM\n15000\n")
        elif p[0] == "F": vstate["freq"][p[1][-1]] = int(p[2]); conn.sendall(b"RPRT 0\n")
        else: conn.sendall(b"RPRT 0\n")
srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen()
threading.Thread(target=fake_vfo_rigctld, args=(srv,), daemon=True).start()
rig = m.Rig("127.0.0.1", srv.getsockname()[1], retune=False); rig.start(); time.sleep(1)
assert rig.vfo_mode and rig.online and rig.freq == {"A": 144300000, "B": 432200000}
rig.set_freq("B", 433500000); time.sleep(1)
assert "F VFOB 433500000" in vstate["cmds"] and rig.freq["B"] == 433500000
rig.select("B"); time.sleep(1); assert "V VFOB" in vstate["cmds"]
app3 = m.App(m.load_config(work, "wsa"), m.Log(os.path.join(work, "c.db")))
app3.manual_freq["A"] = 14060000
app3.cluster.feed("DX de DL1AAA:     14025.0  K1ABC        CQ TEST                        2153Z")
assert app3.panel_rows()[0]["text"] == " 14025.0 K1ABC          0m DX   CQ TEST"   # age, not the time
app3.cluster._spots[("K1ABC", "20m")]["seen"] -= 754
assert app3.panel_rows()[0]["text"] == " 14025.0 K1ABC         12m DX   CQ TEST"
app3.cluster._spots[("K1ABC", "20m")]["seen"] += 754
# band map: spots, stored and worked stations by frequency, with our position
app3.cluster.feed("DX de DL1AAA:     14010.0  W1AW         cq                             2154Z")
app3.cluster.feed("DX de DL1AAA:      7010.0  DK9ZZ        other band                     2154Z")
app3.log.add(ts="2026-12-01 18:10:00", mycall="DA2IT", call="DL1WKD", freq_hz=14040000,
             mode="SSB", rst_s="59", rst_r="59", exch_s="N99", exch_r="N01")
app3.log.add(ts="2026-12-01 18:11:00", mycall="DA2IT", call="W1AW", freq_hz=14010500,
             mode="SSB", rst_s="59", rst_r="59", exch_s="N99", exch_r="")
app3.val["call"] = "DL8ZZ"; app3.manual_freq["A"] = 14050000; app3.store_for_later()
assert app3.val["call"] == "" and app3.log.later_rows("20m")[0]["call"] == "DL8ZZ"
app3.manual_freq["A"] = 14030000
view = lambda: [(r["kind"], r["call"], r["worked"]) for r in app3.panel_rows()]
assert view() == [("stored", "DL8ZZ", False), ("spot", "W1AW", True), ("spot", "K1ABC", False)]
app3.toggle_view()
assert view() == [("spot", "W1AW", True), ("spot", "K1ABC", False), ("here", "", False),
                  ("worked", "DL1WKD", True), ("stored", "DL8ZZ", False)], view()
assert app3.panel_rows()[4]["text"].startswith("*14050.0 DL8ZZ") and \
    app3.panel_rows()[2]["text"].startswith(">14030.0")
app3.manual_freq["A"] = 14040100                             # tuned onto DL1WKD
rows3 = app3.panel_rows()
assert [r["kind"] for r in rows3] == ["spot", "spot", "worked", "stored"]   # no extra line
assert rows3[2]["text"].startswith(">14040.0 DL1WKD") and not rows3[1].get("here")
app3.manual_freq["A"] = 14030000
app3.spot_step(+1); assert app3.spot == "DL1WKD"            # next above our frequency
app3.spot_step(+1); assert app3.spot == "DL8ZZ"
app3.spot = ""; app3.spot_step(-1); assert app3.spot == "K1ABC"   # next below
app3.spot = "DL8ZZ"; assert app3.spot_take() and app3.val["call"] == "DL8ZZ"
assert app3.manual_freq["A"] == 14050000
app3.enter()                                                 # logging removes "stored"
assert not app3.log.later_rows("20m") and app3.log.count() == 3
# a stored station keeps the received exchange and the locator typed so far
app3.qrz.cache["DL6XX"] = {"name": "", "qth": "", "country": "", "grid": "JO62qm"}
app3.val.update(call="DL6XX", exch="N07", loc="JN58"); app3.store_for_later()
assert app3.val == dict.fromkeys(m.FIELDS, "")
app3.spot = "DL6XX"; assert app3.spot_take()
app3.sync_prefill()                                          # QRZ must not replace JN58
assert (app3.val["call"], app3.val["exch"], app3.val["loc"]) == ("DL6XX", "N07", "JN58")
app3.enter(); assert app3.log.newest()["exch_r"] == "N07" and app3.log.newest()["grid"] == "JN58"
app3.val["call"] = "DL6XY"; app3.store_for_later(); app3.spot = "DL6XY"; app3.spot_take()
assert app3.val["exch"] == "" and app3.val["loc"] == ""       # nothing stored, nothing invented
app3.clear(); app3.spot = "DL6XY"; app3.spot_delete()
old_db = os.path.join(work, "old.db"); con_old = sqlite3.connect(old_db)   # log from before this change
con_old.execute("CREATE TABLE later (call TEXT, band TEXT, freq_hz INTEGER, mode TEXT, seen REAL, PRIMARY KEY (call, band))")
con_old.execute("INSERT INTO later VALUES ('DL5OLD', '20m', 14020000, 'CW', 1.0)"); con_old.commit(); con_old.close()
assert m.Log(old_db).later_rows("20m") == [{"call": "DL5OLD", "freq_hz": 14020000, "mode": "CW",
                                            "seen": 1.0, "exch": "", "loc": ""}]
app3.val["call"] = "DL7YY"; app3.store_for_later(); app3.spot = "DL7YY"
app3.spot_delete(); assert not app3.log.later_rows("20m")
app3.toggle_view(); assert app3.view == "newest"
# a multiplier inside a longer exchange ("001 N13")
mr = {"mults": ["N[0-9][0-9]", "DVN"], "mult_per": "band"}
F2M = 144300000
assert m.mult_key(mr, "001 N13", F2M) == ("2m", "N13") and m.mult_key(mr, "n13", F2M) == ("2m", "N13")
assert m.mult_key(mr, "dvn 5", F2M) == ("2m", "DVN") and m.mult_key(mr, "001 NM", F2M) is None
# worked-before information from an ADIF file
adi = os.path.join(work, "logbook.adi")
open(adi, "w").write("""Exported logbook <ADIF_VER:5>3.1.4 <EOH>
<CALL:5>DK2NI <QSO_DATE:8>20261103 <TIME_ON:4>1905 <BAND:2>2m <MODE:2>FM <NAME:5>Horst <GRIDSQUARE:6>JO31SW <DARC_DOK:3>N13 <EOR>
<call:5>dk2ni <qso_date:8>20251007 <time_on:6>190000 <freq:8>432.2000 <mode:3>SSB <eor>
<CALL:5>W1AW <QSO_DATE:8>20240101 <BAND:3>20M <MODE:2>CW <COMMENT:12>with <odd> x <SRX_STRING:5>05 CT <EOR>
<QSO_DATE:8>20240101 <EOR>
""")
recs = m.parse_adif(open(adi).read())
assert len(recs) == 4 and recs[2]["COMMENT"] == "with <odd> x" and recs[1]["CALL"] == "dk2ni"
hist = m.CallHistory(adi)
e = hist.lookup("DK2NI/P")
assert (e["count"], e["last"], e["band"], e["mode"], e["bands"]) == (2, "20261103", "2m", "FM", ["70cm", "2m"])
assert hist.text(e) == ("Worked before: 2 QSOs, last 2026-11-03 2m FM  |  bands 70cm 2m  |  "
                        "N13  |  Horst  |  JO31SW")
assert hist.text(hist.lookup("W1AW")) == "Worked before: 1 QSO, last 2024-01-01 20m CW  |  bands 20m  |  05 CT"
assert hist.lookup("DL1XYZ") is None and not m.CallHistory("").calls
c5 = m.load_config(work, "wsa"); c5["station"]["worked_before"] = adi
assert m.load_history(c5).lookup("DK2NI")
# country file, continent points, country and station multipliers (OK DX RTTY)
open(os.path.join(work, "cty.dat"), "w").write("""Fed. Rep. of Germany:      14:  28:  EU:   51.00:   -10.00:    -1.0:  DL:
    DA,DB,DC,DD,DE,DF,DG,DH,DI,DJ,DK,DL,DM,DN,DO,DP,DQ,DR,Y2;
Czech Republic:            15:  28:  EU:   50.00:   -16.00:    -1.0:  OK:
    OK,OL;
United States:             05:  08:  NA:   37.53:    91.67:     5.0:  K:
    AA,AB,K,N,W,=W1AW(5)[8],K7(3)[6],KH6(31)[61]<21.12/157.48>{OC}~10.0~;
Canary Islands:            33:  36:  AF:   28.32:    15.85:     0.0:  EA8:
    EA8,EH8;
Spain:                     14:  37:  EU:   40.37:     4.88:    -1.0:  EA:
    EA,EH;
African Italy:             33:  37:  AF:   35.67:   -12.67:    -1.0:  *IG9:
    IG9,IH9;
Canada:                    05:  09:  NA:   44.35:    78.75:     5.0:  VE:
    VA,VE,VO,VY;
France:                    14:  27:  EU:   46.00:    -2.00:    -1.0:  F:
    F,TM;
""")
cty = m.CountryFile(os.path.join(work, "cty.dat"))
# cluster filters from the DX cluster menu (they need the country file above)
appf = m.App(m.load_config(work, "wsa"), m.Log(os.path.join(work, "f.db")))
appf.manual_freq["A"] = 14030000
for line in ("DX de DL1AAA:     14025.0  K1ABC        CQ TEST                        2153Z",
             "DX de K7XYZ:      14010.0  DL5QQ        wsa contest                    2154Z",
             "DX de OK1RR-#:    14012.0  EA3ZZ        CW 20 dB                       2154Z"):
    appf.cluster.feed(line)
appf.log.add(ts="2026-12-01 18:11:00", mycall="DA2IT", call="DL5QQ", freq_hz=14010500,
             mode="SSB", rst_s="59", rst_r="59", exch_s="N99", exch_r="")
appf.val["call"] = "EA8ZZ"; appf.manual_freq["A"] = 14050000; appf.store_for_later()
shown = lambda: sorted(r["call"] for r in appf.panel_rows())
def menu(*keys):
    appf.menus = [appf.main_menu()]
    for key in keys:
        for ch in key: appf.key(None, ch)
assert shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"] and appf.filtered == 0
menu("d", "f", "eu\r"); assert appf.cfg["cluster"]["spot_from"] == "EU" and not appf.menus
assert shown() == ["EA3ZZ", "EA8ZZ", "K1ABC"] and appf.filtered == 1      # spotter K7XYZ is NA
menu("d", "f", "eu, k\r"); assert shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"]
menu("d", "f", "\r"); assert appf.cfg["cluster"]["spot_from"] == "" and "all" in appf.msg
menu("d", "d", "dl ea\r"); assert shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ"]   # stored EA8ZZ always stays
menu("d", "d", "\r")
menu("d", "k"); assert shown() == ["DL5QQ", "EA8ZZ", "K1ABC"] and "Skimmer spots are hidden" in appf.msg
assert appf.menus[-1]["title"] == "DX cluster" and appf.menus[-1]["index"] == 8
assert "Skimmer spots: hidden" in appf.menus[-1]["items"][8][1]
appf.key(None, "k"); assert shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"]
appf.key(None, "h"); assert shown() == ["EA3ZZ", "EA8ZZ", "K1ABC"]          # DL5QQ is in the log
appf.toggle_view(); assert shown() == ["EA3ZZ", "EA8ZZ", "K1ABC"]; appf.toggle_view()   # band map too
appf.key(None, "h")
menu("d", "c", "cq test\r"); assert shown() == ["EA8ZZ", "K1ABC"] and appf.filtered == 2
drawn = []; appf.menus = []; appf.warn_attr = appf.good_attr = 0
appf.draw(type("S", (), {"erase": lambda s: None, "getmaxyx": lambda s: (40, 203),
    "addstr": lambda s, y, x, t, a=0: drawn.append(t), "move": lambda s, *a: None,
    "refresh": lambda s: None})())
assert any("filter: 2 hidden" in t for t in drawn)
menu("d", "n"); assert "no effect" in appf.msg and shown() == ["EA8ZZ", "K1ABC"]   # WSA: DOK multipliers
menu("d", "x"); assert shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"] and "filters are off" in appf.msg
savedf = configparser.ConfigParser(); savedf.read(os.path.join(work, "config.ini"))
assert savedf["cluster"]["hide_skimmer"] == "no" and savedf["cluster"]["spot_comment"] == ""
appf.cfg["contest"]["mult_country"] = "yes"; appf.scoring = m.score_rules(appf.cfg); appf._score = (None, None)   # country multipliers
menu("d", "n"); assert "no effect" not in appf.msg and shown() == ["EA3ZZ", "EA8ZZ", "K1ABC"]   # DL is worked
menu("d", "x")
# POTA and SOTA spots from their own services, marked by source
import http.server, json
from datetime import datetime, timezone
POTA = [{"spotId": 1, "activator": "DL1CR", "frequency": "14244", "mode": "SSB", "reference": "DE-0988",
         "spotTime": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "spotter": "DL1CR",
         "comments": "qrv now", "source": "Web", "name": "Kulturroute"},
        {"spotId": 2, "activator": "KC5JEC", "frequency": "14074.5", "mode": "FT8", "reference": "US-11782",
         "spotTime": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "spotter": "VE7CC-#",
         "comments": "RBN -10 dB", "source": "RBN"},
        {"activator": "bad", "frequency": "x"}, {"activator": "DL9OLD", "frequency": "14200", "spotter": "DL1",
         "spotTime": "2020-01-01T00:00:00"}]
got = m.parse_pota(json.dumps(POTA))
assert [(x["call"], x["freq_hz"], x["band"], x["comment"], x["skimmer"], x["source"]) for x in got] == [
    ("DL1CR", 14244000, "20m", "DE-0988 SSB qrv now", False, "POTA"),
    ("KC5JEC", 14074500, "20m", "US-11782 FT8 RBN -10 dB", True, "POTA"),
    ("DL9OLD", 14200000, "20m", "", False, "POTA")]
class Feeds(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(POTA).encode()
        if "broken" in self.path: body = b"<html>"
        self.send_response(200); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
web = http.server.HTTPServer(("127.0.0.1", 0), Feeds)
threading.Thread(target=web.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{web.server_address[1]}/"
appf.cfg["cluster"]["pota_url"] = base + "pota"
assert (appf.sota.host, appf.sota.port, appf.sota.source) == ("cluster.sota.org.uk", 7300, "SOTA")
SOTA_LINE = "DX de OK1XX:      14062.0  DL3ABC/P     DM/NS-001 cw cq sota           1010Z"
appf.sota.feed(SOTA_LINE); assert not appf.sota.active() and appf.sota.spots("20m") == []   # switched off
appf.web.fetch("pota"); assert appf.web.status["pota"] == "off" and shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"]
menu("d", "p"); assert appf.web.on("pota") and "POTA spots are fetched" in appf.msg
assert appf.menus[-1]["index"] == 1 and "POTA spots: on, fetching" in appf.menus[-1]["items"][1][1]
appf.key(None, "s"); assert appf.sota.active() and "SOTA cluster cluster.sota.org.uk" in appf.msg
assert "SOTA spots: on, connecting" in appf.menus[-1]["items"][2][1]; appf.menus = []
appf.web.fetch("pota"); assert appf.web.status == {"pota": "3 spots"}
n_tel = len(appf.cluster.lines); appf.sota.feed(SOTA_LINE)
assert len(appf.cluster.lines) == n_tel               # the SOTA node stays out of the telnet window
assert shown() == ["DL1CR", "DL3ABC/P", "DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC", "KC5JEC"]   # the 2020 spot is too old
texts = {r["call"]: r["text"] for r in appf.panel_rows()}
assert texts["DL1CR"] == " 14244.0 DL1CR          0m POTA DE-0988 SSB qrv now"
assert texts["DL3ABC/P"] == " 14062.0 DL3ABC/P       0m SOTA DM/NS-001 cw cq sota"
assert texts["K1ABC"] == " 14025.0 K1ABC          0m DX   CQ TEST" and texts["EA8ZZ"].endswith("m      stored")
menu("d", "c", "pota, sota\r"); assert shown() == ["DL1CR", "DL3ABC/P", "EA8ZZ", "KC5JEC"]   # several words; source counts
menu("d", "c", "sota\r"); assert shown() == ["DL3ABC/P", "EA8ZZ"]
menu("d", "c", "\r"); menu("d", "e", "ft8 , rbn,\r")           # negative filter: hide by word
assert appf.cfg["cluster"]["spot_exclude"] == "ft8, rbn" and "hidden" in appf.msg
assert shown() == ["DL1CR", "DL3ABC/P", "DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"] and appf.filtered == 1   # no KC5JEC
menu("d", "e", "pota, cq test\r"); assert shown() == ["DL3ABC/P", "DL5QQ", "EA3ZZ", "EA8ZZ"]   # source and phrase
menu("d", "c", "sota, wsa\r"); assert shown() == ["DL3ABC/P", "DL5QQ", "EA8ZZ"]                 # both filters together
appf.menus = [appf.main_menu()]; appf.menu_key("d")
assert appf.menus[-1]["items"][6][1] == "Comment does not contain: pota, cq test (change)"
menu("d", "e", "\r"); assert "No spots are hidden" in appf.msg and appf.cfg["cluster"]["spot_exclude"] == ""
menu("d", "c", "\r"); menu("d", "k"); assert "KC5JEC" not in shown() and "EA3ZZ" not in shown()   # RBN spot is a skimmer spot
appf.key(None, "k"); menu("d", "f", "eu\r"); assert "KC5JEC" not in shown() and "DL3ABC/P" in shown()
menu("d", "x")
appf.cfg["cluster"]["pota_url"] = base + "broken"; appf.web.fetch("pota")
assert appf.web.status["pota"].startswith("failed") and "DL1CR" in shown()   # keeps the last good list
appf.cfg["cluster"]["pota_url"] = base + "pota"
assert m.parse_pota(json.dumps({"total": 1, "spots": POTA}))[0]["call"] == "DL1CR"   # wrapped list
assert not hasattr(m, "parse_sota") and "sota_url" not in appf.cfg["cluster"]        # no SOTA web API
assert m._entries("[]") == [] and m._entries('{"error": "x"}') == [] and m._entries('["a"]') == []
menu("d", "s"); appf.menus = []; assert "DL3ABC/P" not in shown() and "SOTA spots are off" in appf.msg
# a cluster node that is switched on and off while llog runs (the SOTA node)
def tiny_node(srv):
    while True:
        conn, _ = srv.accept(); conn.sendall(b"login: "); tiny["logins"].append(conn.recv(100))
        conn.sendall(("Hello\r\n" + SOTA_LINE + "\r\n").encode())
        while True:
            data = conn.recv(100)
            if not data: break
            tiny["bye"].append(data)
        tiny["closed"] += 1
tiny = {"logins": [], "closed": 0, "on": False, "bye": []}
tsrv = socket.socket(); tsrv.bind(("127.0.0.1", 0)); tsrv.listen()
threading.Thread(target=tiny_node, args=(tsrv,), daemon=True).start()
node = m.Cluster("127.0.0.1", tsrv.getsockname()[1], "DA2IT", source="SOTA", enabled=lambda: tiny["on"])
node.start(); time.sleep(1.5); assert node.status == "off" and not tiny["logins"]
tiny["on"] = True; time.sleep(2.5)
assert node.status == "connected" and tiny["logins"] == [b"DA2IT\r\nsh/dx 50\r\n"]
assert [(x["call"], x["source"]) for x in node.spots("20m")] == [("DL3ABC/P", "SOTA")]
tiny["on"] = False; time.sleep(6.5)
assert node.status == "off" and tiny["closed"] == 1 and node.spots("20m") == []
assert tiny["bye"] == [b"bye\r\n"]                           # switched off: logged out as well
tiny["on"] = True; time.sleep(2.5); assert node.status == "connected"
node.relogin("DA2IT-2"); time.sleep(7)                        # new login: out and in again at once
assert node.status == "connected" and tiny["logins"][-1] == b"DA2IT-2\r\nsh/dx 50\r\n" and tiny["closed"] == 2
assert tiny["bye"] == [b"bye\r\n"] * 2
# the logins are set in the cluster menu
assert (appf.cluster.call, appf.sota.call) == ("DA2IT-1", "DA2IT")   # independent of each other
menu("d", "l", "da2it-3\r"); assert appf.cluster.call == "DA2IT-3" and appf.sota.call == "DA2IT"
assert appf.cfg["cluster"]["call"] == "DA2IT-3" and "DX node login is now DA2IT-3" in appf.msg
menu("d", "o", "da2it-4\r"); assert (appf.cluster.call, appf.sota.call) == ("DA2IT-3", "DA2IT-4")
menu("d", "l", "bad call!\r"); assert "not changed" in appf.msg and appf.cluster.call == "DA2IT-3"
menu("d", "l", "\r"); assert (appf.cluster.call, appf.sota.call) == ("DA2IT", "DA2IT-4")   # empty: station callsign
menu("d", "o", "\r"); assert appf.sota.call == "DA2IT" and appf.cfg["cluster"]["sota_call"] == ""
appf.menus = [appf.main_menu()]; appf.menu_key("d")
assert appf.menus[-1]["items"][10][1] == "Login at the DX node: DA2IT (change)"
menu("d", "p"); appf.menus = []; appf.web.fetch("pota"); assert shown() == ["DL5QQ", "EA3ZZ", "EA8ZZ", "K1ABC"]
look = lambda c: (lambda i: i and (i["prefix"], i["cont"], i["cq"]))(cty.lookup(c))
assert look("DA2IT") == ("DL", "EU", "14") and look("OL5Y") == ("OK", "EU", "15")
assert look("K7ABC") == ("K", "NA", "3") and look("KH6XX") == ("K", "OC", "31")
assert look("W1AW") == ("K", "NA", "5") and look("EA8/DL1XYZ") == ("EA8", "AF", "33")
assert look("DL1XYZ/EA8") == ("EA8", "AF", "33") and look("DL1ABC/P") == ("DL", "EU", "14")
assert look("EA3ABC/7") == ("EA", "EU", "14") and look("IG9ABC") == ("I", "AF", "33")
assert look("DL1ABC/MM") is None and look("ZZ9ZZ") is None
assert cty.lookup("K1ABC")["lon"] == -91.67 and cty.lookup("DL1ABC")["lon"] == 10.0   # east positive
c6 = m.load_config(work, os.path.join(EX, "ok-dx-rtty.ini"))
dr6, sr6 = m.dupe_rules(c6), m.score_rules(c6)
assert sr6["home"]["prefix"] == "DL" and sr6["has_mults"]
def rtty(*qsos):
    return [dict(id=i, ts=f"2026-12-19 10:{i:02d}:00", call=c, freq_hz=f, mode="RTTY",
                 exch_r=e) for i, (c, f, e) in enumerate(qsos, 1)]
r = m.compute_score(rtty(("OK1AAA", 14085000, "15"),      # 1 pt, mults OK + OK1AAA
                         ("OK1AAA", 3585000, "15"),       # 3 pt, mults OK + OK1AAA on 80m
                         ("K1ABC", 14086000, "05"),       # 2 pt (DX), mult K
                         ("K1ABC", 7045000, "05"),        # 6 pt, mult K on 40m
                         ("DL1ABC", 14087000, "14"),      # 1 pt, mult DL
                         ("OL5Y", 14088000, "15"),        # 1 pt, mult OL5Y (OK already)
                         ("EA8/DL1XYZ", 21085000, "33"),  # 2 pt (Africa), mult EA8
                         ("K1ABC", 14086000, "05"),       # dupe
                         ("ZZ9ZZ", 14089000, "99")),      # unknown country: 0 pt
                    dr6, sr6)
assert (r["points"], r["mults"], r["score"]) == (16, 9, 144), r
assert r["per_qso"][6] == (1, False, True) and r["per_qso"][8] == (0, True, False)
assert m.qso_mults(sr6, "OK2BBB", "15", 14085000) == [("20m", "dxcc:OK"), ("20m", "OK2BBB")]
app6 = m.App(c6, m.Log(os.path.join(work, "ok.db")))
app6.manual_freq["A"] = 14085000; app6.manual_mode["A"] = "SSB"
assert app6.mode() == "RTTY" and app6.default_rst() == "599"     # mode = RTTY forces it
# ... but the display shows what the radio is really in while one is connected
assert app6.shown_mode() == "RTTY" and app6.mode_text() == "RTTY"                 # no radio: the contest mode
app6.rig.online, app6.rig.mode["A"] = True, "CW"
assert app6.shown_mode() == "CW" and app6.mode_text() == "CW (logged as RTTY)" and app6.mode() == "RTTY"
app6.rig.mode["A"] = "USB"; assert app6.mode_text() == "SSB (logged as RTTY)"       # AFSK through a sound card
assert app6.mode_warning() == "MODE: radio is in SSB, the contest file says RTTY - QSOs are logged as RTTY"
drawn = []; app6.warn_attr, app6.good_attr = 7777, 0
app6.draw(type("S", (), {"erase": lambda s: None, "getmaxyx": lambda s: (40, 203),
    "addstr": lambda s, y, x, t, a=0: drawn.append((y, x, t, a)), "move": lambda s, *a: None,
    "refresh": lambda s: None})())
assert any("MODE: radio is in SSB" in t and a & 7777 == 7777 for y, x, t, a in drawn)       # shown as a warning
# no frequency in the active row: a standing warning, gone once one is typed
assert app6.freq() and app6.freq_warning() == "" and not any("NO FREQUENCY" in t for y, x, t, a in drawn)
keep6 = (app6.rig.online, dict(app6.manual_freq)); app6.rig.online = False; app6.manual_freq["A"] = app6.manual_freq["B"] = 0; app6.row = "A"
assert app6.freq_warning() == "NO FREQUENCY in row A: type one in kHz (e.g. 14030) and press Enter - no QSO without it"
drawn_f = []; app6.draw(type("S", (), {"erase": lambda s: None, "getmaxyx": lambda s: (40, 203),
    "addstr": lambda s, y, x, t, a=0: drawn_f.append((y, x, t, a)), "move": lambda s, *a: None,
    "refresh": lambda s: None})())
assert any("NO FREQUENCY in row A" in t and a & 7777 == 7777 for y, x, t, a in drawn_f)
assert any("---" in t and a & 7777 == 7777 and x == 5 for y, x, t, a in drawn_f)                # and the empty frequency itself
app6.val["call"] = "K1ABC"; app6.enter(); assert app6.msg.startswith("No frequency"); app6.val["call"] = ""
app6.val["call"] = "14030"; app6.focus = 0; app6.enter(); assert app6.freq() == 14030000 and app6.freq_warning() == ""
app6.rig.online = keep6[0]; app6.manual_freq.update(keep6[1])
assert any(t == "SSB  " and (y, x) == (35, 18) and a & 7777 == 7777 for y, x, t, a in drawn)  # and the mode of row A
app6.rig.mode["A"] = "RTTY"; assert app6.mode_text() == "RTTY"; assert app6.mode_warning() == ""
assert app3.mode_warning() == ""                                                  # no mode in the contest file: never
app6.rig.mode["A"] = ""; assert app6.shown_mode() == "RTTY"                         # mode not known yet
app6.rig.online = False
app6.val["call"] = "OK2BBB"; assert app6.new_mult() == "OK, OK2BBB"
app6.val["exch"] = "15"; app6.enter()
cab6 = os.path.join(work, "ok.cbr"); app6.log.export_cabrillo(cab6, c6); cab6 = open(cab6).read()
assert "CONTEST: OK-DX-RTTY" in cab6 and "CATEGORY-BAND: ALL" in cab6
assert "CATEGORY-POWER: LOW" in cab6 and "CATEGORY-MODE: RTTY" in cab6
assert "CLAIMED-SCORE: 2" in cab6 and "QSO: 14085 RY " in cab6 and " 599 14 " in cab6
# K1USN SST: 1 point per QSO; states and provinces (last word of the exchange) and DXCC countries as multipliers
ss = m.load_config(work, os.path.join(EX, "k1usn-sst.ini")); drs, srs = m.dupe_rules(ss), m.score_rules(ss)
assert len(srs["mults"]) == 62 and srs["mult_word"] == "last" and srs["mult_country_exclude"] == ["K", "VE"]
def sst(*qsos):
    return [dict(id=i, ts=f"2026-12-04 20:{i:02d}:00", call=c, freq_hz=f, mode="CW",
                 exch_r=e) for i, (c, f, e) in enumerate(qsos, 1)]
r = m.compute_score(sst(("K1ABC", 14030000, "AL MA"),        # Al in Massachusetts: MA, not Alabama, and no country K
                        ("AA1AA", 14031000, "BOB MA"),       # MA again: no new multiplier
                        ("K7ABC", 14032000, "ED OR"),        # OR
                        ("OK1AAA", 14033000, "PA DX"),       # Pa from the Czech Republic: country OK; PA is his name
                        ("DL1ABC", 14034000, "HANS DX"),     # own country counts as a country too
                        ("EA8XX", 14035000, "JOSE DX"),      # EA8
                        ("K1ABC", 7030000, "AL MA"),         # other band: a QSO, but MA counts once
                        ("K1ABC", 14030000, "AL MA"),        # dupe
                        ("OK2BBB", 14036000, "OK"),          # exchange OK: counted as the state OK; the country OK is worked
                        ("K7XYZ", 14037000, "TOM")),         # no state: no multiplier
                    drs, srs)
assert (r["points"], r["mults"], r["score"]) == (9, 7, 63), r       # MA counts again on 40 m
# the organiser's own scoring example: 12 QSOs, 7 state/province and 3 DX multipliers, counted per band, 120
B80, B40, B20 = 3530000, 7030000, 14030000
r = m.compute_score(sst(("K1VUT", B80, "DAVE MA"), ("N3QE", B80, "TIM MD"), ("VE3KI", B80, "RICH ON"),
                        ("DK9PY", B80, "ARMIN DX"), ("K4BAI", B40, "JOHN GA"), ("K1RV", B40, "PI MA"),
                        ("N1VH", B40, "MARTY MA"), ("K9ZO", B40, "AL IL"), ("K1DJ", B20, "RICH MA"),
                        ("DK9PY", B20, "ARMIN DX"), ("F6HKA", B20, "BERT DX"), ("K1RV", B20, "PI MA")),
                    drs, srs)
assert (r["points"], r["mults"], r["score"]) == (12, 10, 120), r
assert [n for _, _, n in r["per_qso"].values()] == [1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 0]
assert m.qso_mults(srs, "OK2BBB", "JAN OK", 14e6) == [("20m", "OK"), ("20m", "dxcc:OK")]     # the state OK and the country OK are two
assert m.qso_mults(srs, "K1ABC", "DX", 14e6) == [] and m.qso_points(srs, "K1ABC", "CW", 14e6) == 1
assert srs["mult_per"] == "band"
apps = m.App(ss, m.Log(os.path.join(work, "sst.db"))); apps.manual_freq["A"] = 14030000
assert apps.exch_sent() == "NAME DX" and apps.mode() == "CW"
apps.rig.online, apps.rig.mode["A"], apps.rig.freq["A"] = True, "CW", 14030000; sents = []; apps.rig.send_cw = sents.append
apps.val["call"] = "K1ABC"; apps.enter(); assert sents == ["K1ABC NAME DX"]                 # no report in the exchange
apps.val["exch"] = "AL MA"; assert apps.new_mult() == "MA"; apps.enter(); assert sents[-1] == "GL AL TU DA2IT SST"   # {HISNAME}
apps.fkey(3); assert sents[-1] == "GL TU DA2IT SST"                                          # nothing received: no name
apps.val["call"] = "OK1AAA"; apps.val["exch"] = "PA DX"; assert apps.new_mult() == "OK"
apps.fkey(1); assert sents[-1] == "CQ CQ SST DE DA2IT"
# S&P: greeting by the local time, his name, then name and DX
assert [m.greeting(h) for h in (0, 11, 12, 17, 18, 23)] == ["GM", "GM", "GA", "GA", "GE", "GE"]
apps.esm_mode = "sp"; apps.val["exch"] = "BOB MA"; real_lt = m.time.localtime
m.time.localtime = lambda *a: time.struct_time((2026, 12, 4, 21, 30, 0, 4, 338, 0)); apps.fkey(2); m.time.localtime = real_lt
assert sents[-1] == "GE BOB NAME DX", sents[-1]
apps.esm_mode = "run"; apps.val["exch"] = "PA DX"
apps.clear(); apps.cluster.feed("DX de DL1AAA:     14040.0  N2XX         CQ SST                         2153Z")
apps.cfg["cluster"]["new_mults_only"] = "yes"
assert [x["call"] for x in apps.panel_rows()] == ["N2XX"]       # his state is not in the spot: it stays
apps.cfg["cluster"]["new_mults_only"] = "no"
bad = m.load_config(work, os.path.join(EX, "k1usn-sst.ini")); bad["contest"]["mult_word"] = "middle"
try: m.score_rules(bad); assert False
except SystemExit as exc: assert "mult_word" in str(exc)
# CQ WW CW: points by continent and country, zone and country multipliers per band
cw = m.load_config(work, os.path.join(EX, "cq-ww-cw.ini"))
drw, srw = m.dupe_rules(cw), m.score_rules(cw)
def cwq(*qsos):
    return [dict(id=i, ts=f"2026-11-28 10:{i:02d}:00", call=c, freq_hz=f, mode="CW",
                 exch_r=e) for i, (c, f, e) in enumerate(qsos, 1)]
r = m.compute_score(cwq(("DL1ABC", 14010000, "14"),       # own country: 0 pt, mults Z14 + DL
                        ("OK1AAA", 14011000, "15"),       # same continent: 1 pt, Z15 + OK
                        ("K1ABC", 14012000, "05"),        # other continent: 3 pt, Z5 + K
                        ("K7ABC", 14013000, "3"),         # 3 pt, Z3 (K already)
                        ("AA1AA", 14014000, "5"),         # 3 pt, no new mult ('5' = '05')
                        ("K1ABC", 7012000, "05"),         # 3 pt, Z5 + K again on 40m
                        ("K1ABC", 14012000, "05"),        # dupe on 20m
                        ("EA8XX", 14015000, "33"),        # Africa: 3 pt, Z33 + EA8
                        ("W1AW/MM", 14016000, "08"),      # maritime mobile: zone only, 0 pt
                        ("OL5Y", 14017000, "41")),        # 1 pt, 41 is no zone; OK already
                    drw, srw)
assert (r["points"], r["mults"], r["score"]) == (17, 12, 204), r
assert r["per_qso"][1] == (0, False, 2) and r["per_qso"][5] == (3, False, 0) and r["per_qso"][7] == (0, True, 0)
assert r["per_qso"][9] == (0, False, 1) and r["per_qso"][10] == (1, False, 0)
assert m.zone_of("05") == "5" and m.zone_of("599 14") == "14" and m.zone_of("0") == "" and m.zone_of("N13") == ""
assert m.show_mult("zone:5") == "Z5" and m.qso_points(srw, "DL1ABC", "CW", 14e6) == 0
cw2 = m.load_config(work, os.path.join(EX, "cq-ww-cw.ini")); cw2["contest"]["points"] = "OWN:0, SAME:1, DX:3"
assert m.qso_points(m.score_rules(cw2), "DL1ABC", "CW", 14e6) == 0     # whatever the order
appw = m.App(cw, m.Log(os.path.join(work, "cqww.db")))
appw.manual_freq["A"] = 14012000; assert appw.mode() == "CW"
appw.val["call"] = "K1ABC"; assert appw.new_mult() == "K"
appw.val["exch"] = "05"; assert appw.new_mult() == "Z5, K"; appw.enter()
appw.val["call"] = "AA1AA"; appw.val["exch"] = "4"; assert appw.new_mult() == "Z4"
assert [t for row in appw.mult_panel(100) for t, _ in row][1:] == ["K", "Z5"]
appw.cluster.feed("DX de DL1AAA:     14025.0  N2XX         CQ                             2153Z")
appw.cluster.feed("DX de DL1AAA:     14026.0  OK2XX        CQ                             2153Z")
appw.cfg["cluster"]["new_mults_only"] = "yes"; appw.val["call"] = ""
assert [x["call"] for x in appw.panel_rows()] == ["OK2XX"]         # N2XX: country K and zone 5 are worked
appw.cfg["cluster"]["new_mults_only"] = "no"
# exchange_prefill = zone: the CQ zone of the country is filled in and can be typed over
appz = m.App(m.load_config(work, os.path.join(EX, "cq-ww-cw.ini")), m.Log(os.path.join(work, "cqwwz.db")))
appz.manual_freq["A"] = 14012000; EXZ = m.FIELDS.index("exch"); sentz = []
def typez(text):
    for ch in text: appz.entry_key(ch)
    appz.sync_prefill()
assert appz.prefill == ["log", "zone"]; typez("K7AB"); assert appz.val["exch"] == "03"
typez("\x7f"); assert appz.val["exch"] == "03"; typez("\x7f\x7f"); assert appz.val["exch"] == ""     # K7A, then K: no callsign left
typez("1ABC"); assert appz.val["exch"] == "05"; appz.clear()
typez("OK1AA"); assert appz.val["exch"] == "15" and appz.new_mult() == "Z15, OK"
appz.focus = EXZ; typez("1"); assert appz.val["exch"] == "1"; typez("4")     # typing replaces the zone
assert appz.val["exch"] == "14"; typez("\x7f\x7f"); assert appz.val["exch"] == ""   # emptied by hand: stays empty
appz.clear(); typez("ZZ9ZZ"); assert appz.val["exch"] == ""                  # unknown country: nothing
appz.clear(); typez("EA8XX"); appz.enter()                                  # without ESM: Enter logs with the zone
assert appz.log.rows()[-1]["exch_r"] == "33"
# with ESM: Run answers, then logs; S&P calls first although the exchange is already there
appz.rig.online, appz.rig.mode["A"] = True, "CW"; appz.rig.send_cw = sentz.append; appz.rig.freq["A"] = 14012000
typez("K1ABC"); appz.enter(); assert sentz == ["K1ABC 5NN 14"] and appz.focus == EXZ and appz.log.count() == 1
appz.enter(); assert sentz[-1] == "TU DA2IT" and appz.log.rows()[-1]["exch_r"] == "05"
appz.esm_mode = "sp"; typez("N2XX"); assert appz.val["exch"] == "05"
assert appz.key_line()[1] == "Enter: F4"; appz.enter()
assert sentz[-1] == "DA2IT" and appz.log.count() == 2 and appz.focus == EXZ
assert appz.key_line()[1] == "Enter: F2 + log"; appz.enter()
assert sentz[-1] == "TU 5NN 14" and appz.log.count() == 3
typez("OK2XX"); appz.fkey(4); appz.enter()                                  # called by hand with F4: Enter finishes
assert sentz[-2:] == ["DA2IT", "TU 5NN 14"] and appz.log.rows()[-1]["exch_r"] == "15"
typez("OL5Y"); appz.focus = EXZ; typez("15"); appz.enter()                  # zone typed by hand: as before
assert sentz[-1] == "TU 5NN 14" and appz.log.count() == 5
appz.esm_mode = "run"; appz.rig.online = False
appz.focus = 0; typez("K7ABC"); assert appz.val["exch"] == "03"; appz.focus = EXZ; typez("04"); appz.enter()   # he sent zone 4
appz.manual_freq["A"] = 7012000; typez("K7ABC"); assert appz.val["exch"] == "04"   # other band: his own zone, not the usual one
appz.clear(); typez("K7XYZ"); assert appz.val["exch"] == "03"; appz.clear()
# exchange_prefill = log, history: the DOK from this log or the worked-before file
hadi = os.path.join(work, "prefill.adi")
open(hadi, "w").write("<EOH><CALL:6>DL1HIS<QSO_DATE:8>20260101<DARC_DOK:3>N05<EOR><CALL:6>DL2NUM<QSO_DATE:8>20260101<SRX_STRING:3>017<EOR>")
ch = m.load_config(work, os.path.join(EX, "wna.ini")); ch["contest"]["exchange_sent"] = "N99"
ch["contest"]["worked_before"] = hadi; assert ch["contest"]["exchange_prefill"] == "log, history"
apph = m.App(ch, m.Log(os.path.join(work, "prefill.db"))); apph.manual_freq["A"] = 144300000
def typeh(text):
    for c in text: apph.entry_key(c)
    apph.sync_prefill()
typeh("DL1HIS"); assert apph.val["exch"] == "N05" and apph.new_mult() == "N05"       # from the file
apph.focus = EXZ; typeh("N"); assert apph.val["exch"] == "N"; typeh("07"); apph.enter()   # he has a new DOK: typed over
apph.manual_freq["A"] = 432200000; typeh("DL1HIS/P"); assert apph.val["exch"] == "N07"   # this log goes first, /P ignored
apph.clear(); typeh("DL2NUM"); assert apph.val["exch"] == "017"; apph.clear()
typeh("DL9NEW"); assert apph.val["exch"] == ""; apph.clear()
# the locator comes from the worked-before file as long as QRZ gives none
open(hadi, "a").write("<CALL:6>DL3LOC<QSO_DATE:8>20260102<GRIDSQUARE:6>jo40aa<EOR>")
ch["contest"]["exchange_sent"] = "N99"
appl = m.App(ch, m.Log(os.path.join(work, "prefill2.db"))); appl.manual_freq["A"] = 144300000
def typel(text):
    for c in text: appl.entry_key(c)
    appl.sync_prefill()
typel("DL3LOC"); assert appl.val["loc"] == "JO40AA" and appl.entry["A"]["loc_from"] == "history"
appl.qrz.cache["DL3LOC"] = {"name": "", "qth": "", "country": "", "grid": "JO41BB"}; appl.sync_prefill()
assert appl.val["loc"] == "JO41BB" and appl.entry["A"]["loc_from"] == "qrz"      # QRZ answered: its locator
appl.clear(); typel("DL3LOC"); assert appl.val["loc"] == "JO41BB"; appl.clear()
appl.qrz.cache["DL3LOC"] = {"name": "X", "qth": "", "country": "", "grid": ""}
typel("DL3LOC"); assert appl.val["loc"] == "JO40AA"                              # QRZ has none: the file
appl.focus = m.FIELDS.index("loc"); typel("J"); assert appl.val["loc"] == "J"    # typing replaces it
appl.qrz.cache["DL3LOC"]["grid"] = "JO41BB"; appl.sync_prefill(); assert appl.val["loc"] == "J"   # and stays
appl.clear(); typel("DL1HIS"); assert appl.val["loc"] == ""; appl.clear()        # no locator in the file
# with a running number in the exchange only the fixed part is suggested, the number is typed behind it
ch["contest"]["exchange_sent"] = "# N99"
typeh("DL2NUM"); assert apph.val["exch"] == ""; apph.clear()                         # a number only: nothing
typeh("DL1HIS"); assert apph.val["exch"] == "N07 "; apph.focus = EXZ; typeh("012")
assert apph.val["exch"] == "N07 012" and apph.new_mult() == "N07"; apph.enter()       # the multiplier is found in it
assert apph.log.rows()[-1]["exch_r"] == "N07 012" and apph.log.count() == 2
apph.manual_freq["A"] = 1296200000; typeh("DL1HIS"); assert apph.val["exch"] == "N07 "   # the number is not suggested again
apph.clear()
# band map with ESM: Enter on a second highlighted station takes it and sends nothing
appz.rig.online, appz.esm_mode, appz.view = True, "sp", "map"; appz.manual_freq["A"] = 14012000
for line in ("DX de DL1AAA:     14020.0  N3AA         CQ                             2153Z",
             "DX de DL1AAA:     14030.0  OK5ZZ        CQ                             2153Z"):
    appz.cluster.feed(line)
appz.clear(); n_cw = len(sentz); n_q = appz.log.count()
appz.key(None, m.curses.KEY_NPAGE); assert appz.spot == "N3AA" and appz.key_line()[1] == "Enter: takes N3AA"
appz.enter(); appz.sync_prefill(); assert (appz.val["call"], appz.val["exch"], appz.spot) == ("N3AA", "05", "")
assert appz.key_line()[1] == "Enter: F4"                       # no highlight: Enter would call him
appz.rig.freq["A"] = 14020000
appz.key(None, m.curses.KEY_NPAGE); assert appz.spot == "OK5ZZ" and "Enter takes it" in appz.msg
assert appz.key_line()[1] == "Enter: takes OK5ZZ"; appz.enter(); appz.sync_prefill()
assert (appz.val["call"], appz.val["exch"]) == ("OK5ZZ", "15") and len(sentz) == n_cw and appz.log.count() == n_q
appz.rig.freq["A"] = 14030000
appz.key(None, m.curses.KEY_PPAGE); assert appz.spot == "N3AA"
appz.entry_key("\x7f"); appz.entry_key("Z")                     # callsign edited by hand: Enter is ESM again
assert not appz.takes_spot() and appz.key_line()[1] == "Enter: F4"; appz.enter()
assert sentz[n_cw:] == ["DA2IT"] and appz.val["call"] == "OK5ZZ" and appz.focus == EXZ
# a stored station comes back with its exchange: in S&P it is still called first
appz.clear(); appz.spot = ""; appz.manual_freq["A"] = appz.rig.freq["A"] = 14040000
typez("OK7ST"); appz.focus = EXZ; typez("15"); appz.store_for_later(); assert appz.val["call"] == ""
appz.manual_freq["A"] = appz.rig.freq["A"] = 14012000; n_cw = len(sentz); n_q = appz.log.count()
appz.spot = "OK7ST"; appz.enter(); appz.rig.freq["A"] = 14040000
assert (appz.val["call"], appz.val["exch"]) == ("OK7ST", "15") and appz.key_line()[1] == "Enter: F4"
appz.enter(); assert sentz[n_cw:] == ["DA2IT"] and appz.log.count() == n_q and appz.focus == EXZ
assert appz.key_line()[1] == "Enter: F2 + log"; appz.enter()
assert sentz[n_cw:] == ["DA2IT", "TU 5NN 14"] and appz.log.rows()[-1]["call"] == "OK7ST"
appz.clear(); appz.spot = ""; appz.view = "newest"; appz.esm_mode = "run"; appz.rig.online = False
bad = m.load_config(work, os.path.join(EX, "cq-ww-cw.ini")); bad["contest"]["exchange_prefill"] = "dok"
try: m.App(bad, m.Log(os.path.join(work, "bad.db"))); assert False
except SystemExit as exc: assert "exchange_prefill" in str(exc)
# Ctrl-PgDn / Ctrl-PgUp take the next or previous panel entry at once
appj = m.App(m.load_config(work, "wsa"), m.Log(os.path.join(work, "jump.db"))); appj.manual_freq["A"] = 14030000
for n, (khz, call) in enumerate((("14010.0", "K1AA"), ("14050.0", "K2BB"), ("14020.0", "K3CC"))):
    appj.cluster.feed(f"DX de DL1AAA:     {khz}  {call}         CQ                             2153Z")
    appj.cluster._spots[(call, "20m")]["seen"] -= 100 - n       # K3CC is the newest, K1AA the oldest
taken = lambda: (appj.val["call"], appj.freq())
assert [x["call"] for x in appj.panel_rows()] == ["K3CC", "K2BB", "K1AA"]
appj.key(None, "CTRL-PGDN"); assert taken() == ("K3CC", 14020000) and appj.spot == ""    # newest first: the first entry
appj.key(None, "CTRL-PGDN"); assert taken() == ("K2BB", 14050000)                        # then the next
appj.key(None, "CTRL-PGDN"); appj.key(None, "CTRL-PGDN"); assert taken() == ("K1AA", 14010000) and "last entry" in appj.msg
appj.key(None, "CTRL-PGUP"); assert taken() == ("K2BB", 14050000)
appj.clear(); appj.key(None, "CTRL-PGUP"); assert taken() == ("K1AA", 14010000)          # nothing taken: the last entry
appj.key(None, "x"); appj.key(None, "CTRL-PGDN")                                          # a callsign edited by hand is kept
assert appj.val["call"] == "K1AAX" and "Esc clears it" in appj.msg
appj.clear(); appj.toggle_view(); appj.manual_freq["A"] = 14030000                        # band map: by frequency
appj.key(None, "CTRL-PGDN"); assert taken() == ("K2BB", 14050000)
appj.key(None, "CTRL-PGDN"); assert taken() == ("K2BB", 14050000) and "No entry above" in appj.msg
appj.key(None, "CTRL-PGUP"); assert taken() == ("K3CC", 14020000)
appj.key(None, "CTRL-PGUP"); assert taken() == ("K1AA", 14010000)
appj.key(None, "CTRL-PGUP"); assert taken() == ("K1AA", 14010000) and "No entry below" in appj.msg
appj.manual_freq["A"] = 7030000; appj.clear(); appj.key(None, "CTRL-PGDN"); assert "Nothing in the panel" in appj.msg
# ------------------------------------------------------------------ contest simulation
import random, array, fnmatch
assert abs(sum(t for _, t in m.morse_timing("PARIS PARIS", 20)) - m.cw_seconds("PARIS PARIS", 20)) < 1e-9
slow = m.morse_timing("PARIS PARIS", 20, 10)
assert abs(sum(t for _, t in slow) - 10.4747) < 0.01                       # overall 10 WPM ...
assert min(t for down, t in slow if down) == 0.06 and m.morse_timing("E E", 20, 25) == m.morse_timing("E E", 20)   # ... characters at 20
snd = m.morse_samples("E", 20, 0, 600)
assert len(snd) == 480 and snd[0] == 0 and abs(snd[1]) < 400 and 9000 < max(snd) < 9900   # 60 ms, soft start
rngt = random.Random(3)
assert all(len(v) == 3 and v[0] == "N" and v[1:].isdigit() for v in (m.sim_fill("N[0-9][0-9]", rngt) for _ in range(20)))
assert m.sim_fill("DVN", rngt) == "DVN" and m.sim_fill("[A-C]", rngt) in "ABC" and len(m.sim_fill("*", rngt)) == 3
assert m.calls_alike("K1AB", "K1ABC") and m.calls_alike("K1ABD", "K1ABC") and m.calls_alike("K1ABCD", "K1ABC")
assert not m.calls_alike("K1ABC", "K1ABC") and not m.calls_alike("DL1", "K1ABC") and not m.calls_alike("", "K1ABC")
assert m.calls_alike("K1A?", "K1ABC") and m.calls_alike("K1?C", "K1ABC") and m.calls_alike("?ABC", "K1ABC") and m.calls_alike("K1ABC?", "K1ABC")
assert m.calls_alike("K?", "K1ABC") and m.calls_alike("?C", "K1ABC") and m.calls_alike("?1A?", "K1ABC") and m.calls_alike("F?", "F6HKA")
assert not m.calls_alike("K2?", "K1ABC") and not m.calls_alike("C?K1", "K1ABC") and not m.calls_alike("?", "K1ABC")
assert not m.calls_alike("F?", "DF1AB") and not m.calls_alike("?AB", "K1ABC") and not m.calls_alike("1A?", "K1ABC")   # beginning and end count
assert m.same_exchange("5", "005") and m.same_exchange("bob ma", "BOB MA") and not m.same_exchange("BOB", "BOB MA")
class FakeAudio:
    error = ""
    def __init__(self): self.played, self.stopped = [], []
    def play(self, samples, tag=""): self.played.append((tag, len(samples))); return len(samples) / m.SIM_RATE
    def stop(self, tag): self.stopped.append(tag)
    def close(self): self.closed = True
# the mixer: two sounds at once are added and limited
mix = m.SimAudio(["cat"]); mix.play(array.array("h", [1000, 2000, 30000]), "a"); mix.play(array.array("h", [5, 5, 30000, 7]), "b")
assert list(mix.mix(2)) == [1005, 2005] and list(mix.mix(3)) == [32767, 7, 0] and mix.voices == []
mix.play(array.array("h", [9] * 10), "me"); mix.stop("me"); assert list(mix.mix(2)) == [0, 0]; mix.close()
# the simulated stations, with a clock that the test moves
sc = m.load_config(work, os.path.join(EX, "cq-ww-cw.ini")); sc["sim"]["wpm"] = "30"
T = [1000.0]; fa = FakeAudio()
sim = m.Sim(sc, m.score_rules(sc), cty, ["K1ABC", "OK1AAA", "DL1ABC", "EA8XX", "N2XX", "DA2IT", "BAD"], "DA2IT", fa,
            clock=lambda: T[0], rng=random.Random(5))
assert len(sim.pool) >= 300 and "DA2IT" not in sim.pool and "BAD" not in sim.pool and sim.sends_rst
assert sim.exchange_for("K1ABC") == "05" and sim.exchange_for("OK1AAA") == "15"        # CQ WW: the zone of the country
def op(keys, call=""):
    T[0] += sim.sent(keys, "X", call) + 0.01; sim.tick()
def wait(seconds=2.0):
    T[0] += seconds; sim.tick()
op([1]); assert len(sim.callers) == 1 and fa.played[0][0] == "me"            # CQ: one station (activity 1) ...
him = sim.callers[0]; wait(); assert fa.played[-1][0] == him["call"]          # ... sends its callsign
n_p = len(fa.played); op([5, 2], him["call"][:-1]); wait()                    # a part of his callsign: he repeats it
assert him["state"] == "calling" and fa.played[-1][0] == him["call"] and len(fa.played) == n_p + 2
n_p = len(fa.played); op([5], him["call"][:3] + "?"); wait()                 # "K1A?" with F5 alone: he repeats it too
assert him["state"] == "calling" and fa.played[-1][0] == him["call"] and len(fa.played) == n_p + 2
op([5, 2], "ZZ9ZZZ"); n_p = len(fa.played); wait(); assert len(fa.played) == n_p     # somebody else: silence
op([5, 2], him["call"]); assert him["state"] == "qso"; n_p = len(fa.played); wait()
assert len(fa.played) == n_p + 1                                              # his exchange
op([8]); n_p = len(fa.played); wait(); assert len(fa.played) == n_p + 1       # AGN: once more
assert sim.logged(him["call"], str(int(him["exch"]))) == f"Logged {him['call']}: correct"   # 5 = 05
op([3]); assert him not in sim.callers and len(sim.callers) == 1              # TU: he is done, the next one calls
two = sim.callers[0]; assert two["call"] != him["call"]
op([5, 2], two["call"]); wait()
assert "WRONG - the exchange was " + two["exch"] in sim.logged(two["call"], "39" if two["exch"] != "39" else "38")
op([3]); three = sim.callers[0]; op([5, 2], three["call"])
assert "WRONG - the callsign was " + three["call"] in sim.logged(three["call"] + "X", three["exch"])
assert sim.verdict == f"{three['call']} {three['exch']}"
op([3]); sim.callers = []; assert "nobody was in QSO" in sim.logged("K9XX", "05")
assert sim.summary() == "4 QSOs logged, 1 correct, 3 wrong"
op([1]); c = sim.callers[0]; op([7]); op([7]); assert c in sim.callers; op([7]); assert c not in sim.callers   # patience
op([1]); c = sim.callers[0]; op([6], c["call"]); assert c not in sim.callers                                      # QSO B4
op([1]); sim.stop_tx(); n_c = len(sim.callers); n_p = len(fa.played); wait(5); assert "me" in fa.stopped
sc["sim"]["activity"] = "5"; seen = set()
for _ in range(30):
    sim.callers = []; op([1]); seen.add(len(sim.callers)); assert len({c["pitch"] for c in sim.callers}) >= min(len(sim.callers), 2) - 1
assert seen <= {1, 2, 3, 4, 5} and len(seen) >= 3                             # pile-ups of different size
# other contests: the exchange comes from their rules
ws = m.load_config(work, os.path.join(EX, "wna.ini")); simw = m.Sim(ws, m.score_rules(ws), cty, [], "DA2IT", FakeAudio(), rng=random.Random(2))
assert all(any(fnmatch.fnmatchcase(v, pat) for pat in m.score_rules(ws)["mults"]) for v in [simw.exchange_for("DL1ABC") for _ in range(50)])
assert all(c.startswith(("DA", "DB", "DC", "DD", "DE", "DF", "DG", "DH", "DI", "DJ", "DK", "DL", "DM", "DN", "DO", "DP", "DQ", "DR")) for c in simw.pool[:100])   # sim_countries = DL
ws["contest"]["exchange_sent"] = "# N13"; parts = simw.exchange_for("DL1ABC").split()
assert len(parts) == 2 and parts[0].isdigit() and len(parts[0]) == 3          # with a running number
st = m.load_config(work, os.path.join(EX, "k1usn-sst.ini")); sims = m.Sim(st, m.score_rules(st), cty, [], "DA2IT", FakeAudio(), rng=random.Random(2))
name, where = sims.exchange_for("K1ABC").split(); assert name in m.SIM_NAMES and where in m.US_STATES and not sims.sends_rst
assert sims.exchange_for("VE3XX").split()[1] in m.VE_PROVINCES and sims.exchange_for("DL1ABC").split()[1] == "DX"
sims.qrg = 14030000; sims.tick(); byes = [x for x in sims.stations["20m"] if x["contest"]]
assert byes and all(x["bye"] == f"GL NAME TU {x['call']} SST" for x in byes)   # a running station ends with the contest's TU message
assert all(x["bye"] == "TU 73" for x in sims.stations["20m"] if not x["contest"])
# SST: a caller answers with a greeting and the operator's name in front (sim_reply); the greeting stays when he repeats
st["contest"]["exchange_sent"] = "CHRIS DX"; cs = {"call": "K1ABC", "exch": "BOB MA"}; said = sims.reply(cs)
assert said in ("GM CHRIS BOB MA", "GA CHRIS BOB MA", "GE CHRIS BOB MA") and all(sims.reply(cs) == said for _ in range(20))
assert m.same_exchange("BOB MA", cs["exch"])                                  # what is checked in the log is his exchange alone
del st["contest"]["sim_reply"]; assert sims.reply({"call": "K1ABC", "exch": "BOB MA"}) == "BOB MA"
assert sim.reply({"call": "K1ABC", "exch": "05"}) == "5NN 05"                 # other contests: as before, with the report
# S&P sound follows the tuning: away from a station it stops at once, onto it you hear the rest of its text
TS = [5000.0]; fh = FakeAudio()
simh = m.Sim(sc, m.score_rules(sc), cty, [], "DA2IT", fh, clock=lambda: TS[0], rng=random.Random(4))
simh.qrg = 14030000; simh.tick(); sth = simh.stations["20m"][0]
for x in simh.stations["20m"]: x["next"] = TS[0] + 1e6                       # everybody silent for now
simh.events = []; simh.qrg = sth["freq_hz"] + 100; end = simh.station_says(sth, "CQ TEST K1ABC K1ABC", TS[0])
simh.tick(); whole = fh.played[-1][1]; assert fh.played[-1][0] == sth["call"] and sth["tx"]["pitch"] == 500   # 100 Hz off: lower
TS[0] += 1.0; simh.tick(); assert len(fh.played) == 1                         # nothing changes while you stay
simh.qrg = sth["freq_hz"] + 5000; simh.tick(); assert fh.stopped[-1] == sth["call"] and sth["tx"]["pitch"] is None   # tuned away
TS[0] += 1.0; simh.qrg = sth["freq_hz"]; simh.tick()                         # back on him: the rest of the text, on pitch
assert fh.played[-1][0] == sth["call"] and abs(fh.played[-1][1] - (whole - 2 * m.SIM_RATE)) <= 2 and sth["tx"]["pitch"] == 600
simh.qrg = sth["freq_hz"] - 50; simh.tick(); assert sth["tx"]["pitch"] == 650 and len(fh.played) == 3   # retuned: new pitch
TS[0] = end + 0.1; simh.tick(); assert sth["tx"] is None
# reported: the beginning of his CQ was missing. A start noticed a moment late plays the whole text, and its end moves along
simh.events = []; simh.qrg = sth["freq_hz"]; sth["next"] = TS[0] + 1e6; end = simh.station_says(sth, "CQ TEST K1ABC K1ABC", TS[0])
TS[0] += 0.2; simh.tick(); assert fh.played[-1][0] == sth["call"] and fh.played[-1][1] == whole, (fh.played[-1], whole)
assert abs(sth["tx"]["end"] - (end + 0.2)) < 1e-6; TS[0] = end + 0.1; simh.tick(); assert sth["tx"] is not None
TS[0] = end + 0.3; simh.tick(); assert sth["tx"] is None
# a station does not start a CQ over somebody who is calling it, and answers without another CQ
sth["next"] = TS[0] + 1.0; simh.qrg = sth["freq_hz"]; n_p = len(fh.played)
took = simh.sent([4], "DA2IT", sth["call"], (), "sp"); assert sth["next"] >= TS[0] + took + 3
TS[0] += took + 0.01; simh.tick(); assert simh.partner is sth
TS[0] += 1.0; simh.tick(); tags = [t for t, _ in fh.played[n_p:]]
assert tags == ["me", sth["call"]] and sth["tx"]["text"] == "DA2IT 5NN " + sth["exch"]   # his answer, no CQ before it
# in llog: started from the menu, ESM works the stations, the real log and the radio stay untouched
sc["sim"]["player"] = "cat"; sc["sim"]["wpm"] = "30"
apps2 = m.App(sc, m.Log(os.path.join(work, "simreal.db"))); apps2.manual_freq["A"] = 14030000
apps2.log.add(ts="2026-11-28 10:00:00", mycall="DA2IT", call="K9REAL", freq_hz=14030000, mode="CW",
              rst_s="599", rst_r="599", exch_s="14", exch_r="04")
real_log = apps2.log; keyed = []; apps2.rig.send_cw = keyed.append
apps2.menus = [apps2.main_menu()]; assert apps2.menus[0]["items"][8] == ("m", "Simulation (CW practice) ...", "sim")
apps2.menu_key("m"); assert apps2.menus[-1]["title"] == "Simulation" and "Sound: cat" in apps2.menus[-1]["info"][3]
assert [i[1] for i in apps2.menus[-1]["items"]] == ["Start the simulation", "Speed: 30 WPM (change)",
    "Farnsworth speed: off (change)", "Stations calling at once: up to 5 (change)"]
apps2.menu_key("f")
for ch in "18\r": apps2.key(None, ch)
assert sc["sim"]["farnsworth"] == "18"; apps2.menus = [apps2.main_menu()]; apps2.menu_key("m")
assert "Farnsworth speed: 18 WPM" in apps2.menus[-1]["items"][2][1]
apps2.menu_key("a")
for ch in "9\r": apps2.key(None, ch)
assert "Not changed" in apps2.msg and sc["sim"]["activity"] == "5"
apps2.menus = [apps2.main_menu()]; apps2.menu_key("m"); apps2.menu_key("a")
for ch in "1\r": apps2.key(None, ch)
savedm = configparser.ConfigParser(); savedm.read(os.path.join(work, "config.ini"))
assert savedm["sim"]["activity"] == "1" and savedm["sim"]["farnsworth"] == "18"
apps2.menus = [apps2.main_menu()]; apps2.menu_key("m"); apps2.menu_key("s")
assert apps2.sim and apps2.log is not real_log and apps2.log.count() == 0 and "SIMULATION started" in apps2.msg
assert apps2.cw_ready() and apps2.mode() == "CW" and apps2.esm_mode == "run" and not apps2.menus
assert apps2.panel_rows() == []                                              # no frequency known yet: an empty band
live = apps2.sim.audio; apps2.sim.audio = fa2 = FakeAudio(); apps2.sim.clock = lambda: T[0]; apps2.sim.rng = random.Random(9)
assert apps2.key_line()[1] == "Enter: F1"; apps2.enter()                     # ESM: Enter in the empty row calls CQ
assert apps2.msg.startswith("SIM: CQ TEST DA2IT DA2IT") and fa2.played[0][0] == "me" and not keyed
T[0] += 20; apps2.sim_tick(); stn = apps2.sim.callers[0]
for ch in stn["call"]: apps2.key(None, ch)
apps2.sync_prefill(); apps2.enter(); T[0] += 20; apps2.sim_tick(); assert stn["state"] == "qso"
apps2.val["exch"] = stn["exch"]; apps2.enter()                              # TU and log
assert apps2.msg.startswith(f"Logged {stn['call']}: correct") and apps2.log.count() == 1 and real_log.count() == 1
assert apps2.log.rows()[0]["call"] == stn["call"] and not keyed and "Score:" in apps2.score_text()
assert apps2.log.rows()[0]["name"] == "correct"                             # the list's result column
n_p = len(fa2.played); apps2.val["call"] = "F?"; apps2.fkey(5)                # a part with ? is enough for F5
assert apps2.msg.startswith("SIM: F?") and len(fa2.played) == n_p + 1
apps2.val["call"] = "F"; apps2.fkey(5); assert "needs a callsign" in apps2.msg and len(fa2.played) == n_p + 1
# with ESM, Enter does the same (reported: 'EA?' and Enter said 'Not a valid callsign')
assert apps2.enter_sends() and apps2.esm_mode == "run"; apps2.val["call"] = "EA?"; apps2.focus = 0
assert apps2.esm_next()[0] == [5] and "Enter: F5" in apps2.key_line()[1]; apps2.enter()
assert apps2.msg.startswith("SIM: EA?") and len(fa2.played) == n_p + 2 and apps2.val["call"] == "EA?"
apps2.esm_mode = "sp"; apps2.enter(); assert apps2.msg == "Not a valid callsign."; apps2.esm_mode = "run"   # S&P: nothing to ask back
apps2.sim.stop_tx(); apps2.sim.callers = []; apps2.clear()
apps2.val["call"] = "K1ABC"; apps2.spot_send(); assert "not spotted" in apps2.msg; apps2.clear()
apps2.export("adif"); assert "not exported" in apps2.msg
apps2.menus = [apps2.main_menu()]; assert "RUNNING" in apps2.menus[0]["items"][8][1]
# search and pounce in the simulation: a simulated cluster, stations with and without the contest
apps2.menu_key("s"); assert apps2.esm_mode == "sp"; apps2.menus = []
apps2.manual_freq["A"] = 14030000; apps2.sim_tick()
spots = apps2.sim.stations["20m"]; assert len(spots) == 12 and apps2.sim.qrg == 14030000
assert all(m.band_of(x["freq_hz"]) == "20m" and 1000 <= abs(x["freq_hz"] - 14030000) <= 12000 for x in spots)
assert len({x["freq_hz"] for x in spots}) == 12 and 3 <= sum(x["contest"] for x in spots) <= 11   # both kinds
panel = apps2.panel_rows(); assert {r["call"] for r in panel} == {x["call"] for x in spots}
assert all(r["source"] == "SIM" for r in panel) and stn["call"] not in {r["call"] for r in panel}
apps2.cluster.feed("DX de DL1AAA:     14025.0  K1REAL       CQ                             2153Z")
assert "K1REAL" not in {r["call"] for r in apps2.panel_rows()}              # real spots stay out of the simulation
good = next(x for x in spots if x["contest"]); other = next(x for x in spots if not x["contest"])
assert good["cq"] == f"CQ TEST {good['call']} {good['call']} K" and other["cq"] == f"CQ CQ DE {other['call']} {other['call']} K"
# he is heard only on his frequency, with the pitch following the tuning
n_p = len(fa2.played); T[0] += 30; apps2.sim_tick(); assert len(fa2.played) == n_p     # nobody within 400 Hz of 14030
apps2.spot = good["call"]; apps2.enter(); apps2.sync_prefill()
assert (apps2.val["call"], apps2.freq()) == (good["call"], good["freq_hz"]) and apps2.key_line()[1] == "Enter: F4"
T[0] += 30; apps2.sim_tick(); T[0] += 0.1; apps2.sim_tick(); assert fa2.played[-1][0] == good["call"]   # his CQ
n_p = len(fa2.played); apps2.enter(); assert apps2.msg.startswith("SIM: DA2IT") and fa2.played[-1][0] == "me"
T[0] += 30; apps2.sim_tick(); T[0] += 30; apps2.sim_tick()
assert good["state"] == "qso" and apps2.sim.partner is good and fa2.played[-1][0] == good["call"]   # "DA2IT 5NN 05"
apps2.val["exch"] = good["exch"]; assert apps2.key_line()[1] == "Enter: F2 + log"; apps2.enter()
assert apps2.msg.startswith(f"Logged {good['call']}: correct") and apps2.log.count() == 2
assert next(r for r in apps2.panel_rows() if r["call"] == good["call"])["worked"]       # dimmed in the panel now
T[0] += 30; apps2.sim_tick(); T[0] += 30; apps2.sim_tick(); assert good["state"] == "cq" and apps2.sim.partner is None
live_st = lambda: apps2.sim.stations["20m"]                                  # (stations come and go meanwhile)
other = next(x for x in live_st() if not x["contest"])
# a station that is not in the contest: he answers, but logging him is a mistake
apps2.spot = other["call"]; apps2.enter(); apps2.enter(); T[0] += 30; apps2.sim_tick(); T[0] += 30; apps2.sim_tick()
assert apps2.sim.partner is other; apps2.val["exch"] = "14"; apps2.enter()
assert f"WRONG - {other['call']} is not in the contest" in apps2.msg
assert apps2.log.rows()[-1]["name"] == f"{other['call']} is not in the contest"
# calling where nobody is: no answer, and a QSO logged there counts as wrong
empty = next(hz for hz in range(14001000, 14060000, 500) if all(abs(hz - x["freq_hz"]) > 2000 for x in apps2.sim.stations["20m"]))
apps2.manual_freq["A"] = empty; apps2.sim.qrg = empty; n_p = len(fa2.played); apps2.val["call"] = "K9XX"; apps2.fkey(4)
T[0] += 30; apps2.sim_tick(); assert len(fa2.played) == n_p + 1 and apps2.sim.to_log is None
apps2.val["exch"] = "05"; apps2.enter(); assert "nobody was in QSO" in apps2.msg, apps2.msg
assert apps2.log.rows()[-1]["name"] == "nobody was in QSO with you"
# a wrong exchange, and a station worked before
third = next(x for x in live_st() if x["contest"] and x is not good)
apps2.spot = third["call"]; apps2.enter(); apps2.enter(); T[0] += 30; apps2.sim_tick(); T[0] += 30; apps2.sim_tick()
apps2.val["exch"] = "39" if third["exch"] != "39" else "38"; apps2.enter()
assert "WRONG - the exchange was " + third["exch"] in apps2.msg
assert apps2.log.rows()[-1]["name"] == f"{third['call']} {third['exch']}"    # result column: the right callsign and exchange
cur = apps2.sim.stations["20m"][-1]                                        # (stations come and go meanwhile)
assert apps2.sim.near(cur["freq_hz"] + 300) is cur and apps2.sim.near(cur["freq_hz"] + 450) is None
apps2.manual_freq["A"] = cur["freq_hz"]; apps2.sim.qrg = cur["freq_hz"]
apps2.sim.react_sp([4], cur["call"], {cur["call"]}); assert cur["state"] == "cq" and apps2.sim.to_log is None   # he says QSO B4 and goes on
# the band lives: stations come, and the list stays within bounds
for _ in range(60):
    T[0] += 45; apps2.sim_tick()
assert 12 <= len(apps2.sim.stations["20m"]) <= 20 and len({x["call"] for x in apps2.sim.stations["20m"]}) == len(apps2.sim.stations["20m"])
apps2.manual_freq["A"] = 7020000; apps2.sim_tick(); assert len(apps2.sim.stations["40m"]) == 12   # each band has its own
apps2.clear(); apps2.spot = ""; n_sim = apps2.log.count()
drawn = []; apps2.warn_attr = apps2.good_attr = 0; attrs = {}; apps2.right_attr, apps2.wrong_attr = 111, 222
apps2.draw(type("S", (), {"erase": lambda s: None, "getmaxyx": lambda s: (40, 203),
    "addstr": lambda s, y, x, t, a=0: (drawn.append(t), attrs.setdefault(t, a)), "move": lambda s, *a: None,
    "refresh": lambda s: None})())
assert any("SIMULATED cluster" in t for t in drawn) and any(t.startswith(" SIMULATION |") for t in drawn)
assert any("QRZ: off during the simulation" in t for t in drawn)
keep_s = dict(apps2.manual_freq); apps2.manual_freq["A"] = apps2.manual_freq["B"] = 0     # the simulation warns the same way
assert apps2.sim and "NO FREQUENCY in row" in apps2.freq_warning(); apps2.manual_freq.update(keep_s); assert not apps2.freq_warning()
assert any("Pts   Result" in t for t in drawn) and f"{third['call']} {third['exch']}" in drawn and "correct" in drawn
assert attrs["correct"] == 111 and attrs[f"{third['call']} {third['exch']}"] == 222      # green and red
apps2.menus = [apps2.main_menu()]; apps2.menu_key("m"); apps2.menu_key("s")
assert apps2.sim is None and apps2.log is real_log and apps2.log.count() == 1 and fa2.closed
assert apps2.msg.startswith("Simulation ended: 5 QSOs logged, 2 correct, 3 wrong") and not apps2.cw_ready()
assert "K1REAL" in {r["call"] for r in apps2.panel_rows()} or apps2.freq() != 14030000  # the real cluster is back
live.close()
rt = m.load_config(work, os.path.join(EX, "ok-dx-rtty.ini")); rt["sim"]["player"] = "cat"
appt = m.App(rt, m.Log(os.path.join(work, "simrtty.db"))); appt.sim_start(); assert appt.sim is None and "RTTY" in appt.msg
sc["sim"]["player"] = "no-such-player-xyz"; apps2.sim_start(); assert apps2.sim is None and "not started" in apps2.msg
# without a frequency the simulation does not start
keep_s = dict(apps2.manual_freq); apps2.manual_freq["A"] = apps2.manual_freq["B"] = 0; sc["sim"]["player"] = "cat"; apps2.sim_start()
assert apps2.sim is None and apps2.msg == "Simulation not started: NO FREQUENCY in row A: type one in kHz (e.g. 14030) and press Enter first.", apps2.msg
apps2.manual_freq.update(keep_s); sc["sim"]["player"] = "no-such-player-xyz"
# NON-ASSISTED in the contest file: no cluster, SOTA or POTA spots at all
cwn = m.load_config(work, os.path.join(EX, "cq-ww-cw.ini")); cwn["contest"]["category_assisted"] = "non-assisted"
cwn["cluster"]["pota"] = cwn["cluster"]["sota"] = "yes"; cwn["qrz"]["username"] = "someone"; cwn["qrz"]["password"] = "x"
appn = m.App(cwn, m.Log(os.path.join(work, "cqwwn.db"))); appn.manual_freq["A"] = 14012000
assert appn.unassisted and not appn.cluster.active() and not appn.sota.active() and not appn.web.on("pota")
appn.cluster.feed("DX de DL1AAA:     14026.0  OK2XX        CQ                             2153Z")
appn.sota.feed("DX de DL1AAA:     14027.0  OK3XX        CQ                             2153Z")
appn.web._spots["pota"] = m.parse_pota(json.dumps(POTA)); appn.web.fetch("pota")
assert appn.panel_rows() == [] and appn.web.status["pota"] == "off" and appn.web._spots["pota"] == []
appn.val["call"] = "OK2XX"; appn.spot_send(); assert "NON-ASSISTED" in appn.msg and not appn.prompt
appn.val["call"] = "OK9ST"; appn.store_for_later(); assert [x["call"] for x in appn.panel_rows()] == ["OK9ST"]  # own notes stay
appn.menus = [appn.main_menu()]; appn.menu_key("d"); assert "NON-ASSISTED" in appn.menus[-1]["info"][0]
appn.menu_key("p"); assert "NON-ASSISTED" in appn.msg and appn.cfg["cluster"]["pota"] == "no"; appn.menus = []
drawn = []; appn.warn_attr = appn.good_attr = 0
appn.draw(type("S", (), {"erase": lambda s: None, "getmaxyx": lambda s: (40, 203),
    "addstr": lambda s, y, x, t, a=0: drawn.append(t), "move": lambda s, *a: None,
    "refresh": lambda s: None})())
assert appn.qrz.user == "" and any("QRZ: off (NON-ASSISTED" in t for t in drawn)
appn.val["call"] = "OK2XX"; appn.leave_call_field(); assert not appn.qrz._busy and not appn.qrz.cache
assert any("no spots: NON-ASSISTED" in t for t in drawn) and not any("Cluster telnet" in t for t in drawn)
assert not appw.unassisted and appw.cluster.active()
cabw = os.path.join(work, "cqww.cbr"); appw.log.export_cabrillo(cabw, cw); cabw = open(cabw).read()
assert cabw.splitlines()[1:5] == ["CONTEST: CQ-WW-CW", "CALLSIGN: DA2IT", "LOCATION: DX", "CATEGORY-OPERATOR: SINGLE-OP"]
assert "CATEGORY-ASSISTED: ASSISTED" in cabw and "CATEGORY-BAND: ALL" in cabw and "CATEGORY-MODE: CW" in cabw
assert "CATEGORY-OVERLAY" not in cabw and "CLUB:" not in cabw and "CLAIMED-SCORE: 6" in cabw
assert "QSO: 14012 CW " in cabw and " DA2IT         599 14     K1ABC         599 05" in cabw
# the same contest operated from OK: own callsign per contest, no station multipliers
c7 = m.load_config(work, os.path.join(EX, "ok-dx-rtty.ini"))
c7["contest"]["call"] = "ok/da2it"; open(os.path.join(work, "contests", "okp.ini"), "w").write(
    "[contest]\n" + "\n".join(f"{k} = {v}" for k, v in c7["contest"].items() if v))
c7 = m.load_config(work, "okp"); sr7 = m.score_rules(c7)
assert c7["station"]["call"] == "OK/DA2IT" and sr7["home"]["prefix"] == "OK"
assert m.qso_mults(sr7, "OK2BBB", "15", 14085000) == [("20m", "dxcc:OK")]
assert m.qso_points(sr7, "OK2BBB", "RTTY", 3585000) == 3 and m.qso_points(sr7, "K1ABC", "RTTY", 3585000) == 6
# prefix and DOK multipliers (DARC CW-Ausbildungscontest)
for call, want in (("DL1ABC", "DL1"), ("DA2IT", "DA2"), ("9A2AA", "9A2"), ("3DA0RU", "3DA0"),
                   ("DL2025X", "DL2025"), ("DL1ABC/P", "DL1"), ("DL1ABC/7", "DL7"),
                   ("EA8/DL1ABC", "EA8"), ("LX/DL1ABC", "LX0"), ("DL1ABC/QRP", "DL1")):
    assert m.wpx_prefix(call) == want, (call, m.wpx_prefix(call))
c8 = m.load_config(work, os.path.join(EX, "darc-cwa.ini")); dr8, sr8 = m.dupe_rules(c8), m.score_rules(c8)
def cw(*qsos):
    return [dict(id=i, ts=f"2026-12-08 18:{i:02d}:00", call=c, freq_hz=3530000, mode="CW",
                 exch_r=e) for i, (c, e) in enumerate(qsos, 1)]
r = m.compute_score(cw(("DL1ABC", "H24"),     # prefix DL1 + DOK H24
                       ("DL1XYZ", "NM"),      # prefix known, NM is no multiplier
                       ("OK1AAA", "001"),     # prefix OK1, serial number is none
                       ("DK5ZZ", "H24"),      # prefix DK5, DOK known
                       ("DF0WN", "WN"),       # prefix DF0 + special DOK WN
                       ("DL1ABC", "H24")),    # dupe (every station once)
                    dr8, sr8)
assert (r["points"], r["mults"], r["score"]) == (5, 6, 30), r
assert [r["per_qso"][i][2] for i in range(1, 7)] == [2, 0, 1, 1, 2, 0]   # new mults per QSO
assert m.qso_mults(sr8, "DM6EE", "h33", 3530000) == [("", "H33"), ("", "pfx:DM6")]
app8 = m.App(c8, m.Log(os.path.join(work, "cwa.db"))); app8.manual_freq["A"] = 3530000
assert c8["contest"]["contest"] == "CWA" and app8.mode() == "CW" and app8.default_rst() == "599"
app8.val["call"] = "DM6EE"; app8.val["exch"] = "H33"; assert app8.new_mult() == "H33, DM6"
app8.enter(); assert [t for row in app8.mult_panel(80) for t, _ in row][1:] == ["DM6", "H33"]
# old style points still work, and no country file is needed for them
assert m.qso_points(m.score_rules(m.load_config(work, "wsa")), "DL1A", "FM", 144300000) == 2
# radio detection, config.ini editing and running rigctld from llog
tools = os.path.join(work, "bin"); os.makedirs(tools)
def script(name, body):
    path = os.path.join(tools, name)
    open(path, "w").write("#!" + sys.executable + "\n" + body); os.chmod(path, 0o755)
    return path
script("rigctl", 'print("""' + """ Rig #  Mfg                    Model                   Version         Status      Macro
     1  Hamlib                 Dummy                   20240709.0      Stable      RIG_MODEL_DUMMY
  2044  Elecraft               KX2                     20240604.21     Stable      RIG_MODEL_KX2
  3085  Icom                   IC-705                  20240831.5      Stable      RIG_MODEL_IC705""" + '""")\n')
fake_daemon = script("rigctld", """import socket, sys, time
if "-m" in sys.argv and sys.argv[sys.argv.index("-m") + 1] == "666":
    print("rig_open: error = IO error"); sys.exit(2)
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(("127.0.0.1", int(sys.argv[sys.argv.index("-t") + 1]))); srv.listen()
while True:
    srv.accept()[0].close()
""")
models = m.rigctl_models(os.path.join(tools, "rigctl"))
assert models["KX2"] == "2044" and models["IC-705"] == "3085" and m.rigctl_models("/nonexistent") == {}
byid = os.path.join(work, "by-id"); os.makedirs(byid)
for name in ("usb-FTDI_FT232R_USB_UART_A1B2C3-if00-port0", "usb-Icom_Inc._IC-705_IC-705_12345678-if00",
             "usb-Icom_Inc._IC-705_IC-705_12345678-if02", "usb-Silicon_Labs_CP2102_0001-if00-port0",
             "usb-1a86_USB_Serial-if00-port0"):
    open(os.path.join(byid, name), "w").close()
def fake_probe(path):
    return (("KX2", 38400) if "FTDI" in path else (None, "Permission denied") if "CP2102" in path
            else (None, ""))
radios, notes = m.detect_radios(byid, fake_probe)
assert [(r["radio"], os.path.basename(r["device"]), r["speed"]) for r in radios] == [
    ("KX2", "usb-FTDI_FT232R_USB_UART_A1B2C3-if00-port0", "38400"),
    ("IC-705", "usb-Icom_Inc._IC-705_IC-705_12345678-if00", "")]
assert len(notes) == 1 and "Permission denied" in notes[0]
assert m.detect_radios(os.path.join(work, "missing"))[0] == []
assert m.probe_elecraft(os.path.join(work, "missing"))[0] is None       # no such port
assert m.elecraft_model("OM AP----TB-I01;") == "KX2" and m.elecraft_model("OM APF---TBXI02;") == "KX3"
assert m.elecraft_model("OM APXSDFfLV---;") == "K3" and m.elecraft_model("OM APXSDFfLVR--;") == "K3S"
ini = os.path.join(work, "edit.ini")
open(ini, "w").write("; my settings\n[station]\ncall = DA2IT\n\n[rig]\n# keep me\nhost = 127.0.0.1\nport = 4532\n\n[cluster]\nhost = x\n")
m.set_ini_values(ini, "rig", {"port": "4533", "rigctld_radio": "KX2"})
assert open(ini).read() == ("; my settings\n[station]\ncall = DA2IT\n\n[rig]\n# keep me\nhost = 127.0.0.1\n"
                            "port = 4533\nrigctld_radio = KX2\n\n[cluster]\nhost = x\n")
m.set_ini_values(ini, "backup", {"keep": "50"}); assert open(ini).read().endswith("[cluster]\nhost = x\n[backup]\nkeep = 50\n")
free = socket.socket(); free.bind(("127.0.0.1", 0)); free_port = free.getsockname()[1]; free.close()
cdir = os.path.join(work, "rcfg"); os.makedirs(os.path.join(cdir, "contests"))
open(os.path.join(cdir, "config.ini"), "w").write(
    f"[station]\ncall = DA2IT\n[rig]\nhost = 127.0.0.1\nport = {free_port}\nrigctld_command = {fake_daemon}\n")
open(os.path.join(cdir, "contests", "t.ini"), "w").write("[contest]\ncontest = T\n")
appr = m.App(m.load_config(cdir, "t"), m.Log(os.path.join(work, "r.db")))
assert appr.rigctld.state() == "not running" and "not set up" in appr.rigctld.describe()
assert "No radio set up yet" in appr.rigctld.start()
real_detect = m.detect_radios
m.detect_radios = lambda: (radios, notes)                       # two radios: ask which one
appr.menus = [appr.main_menu()]; appr.menu_key("r")
assert appr.menus[-1]["title"] == "Radio" and appr.menus[-1]["info"][1] == "rigctld: not running"
appr.menu_key("d"); assert appr.menus[-1]["title"] == "Which radio?" and len(appr.menus[-1]["items"]) == 2
appr.menu_key("1")
saved = configparser.ConfigParser(); saved.read(os.path.join(cdir, "config.ini"))
assert (saved["rig"]["rigctld_radio"], saved["rig"]["rigctld_model"], saved["rig"]["rigctld_speed"]) == ("KX2", "2044", "38400")
assert saved["rig"]["rigctld_device"].endswith("usb-FTDI_FT232R_USB_UART_A1B2C3-if00-port0") and not appr.menus
assert "started" in appr.rigctld.start() and appr.rigctld.ours() and appr.rigctld.reachable()
assert open(appr.rigctld.log_path).readline().split()[1:5] == ["-m", "2044", "-r", saved["rig"]["rigctld_device"]]
assert appr.rigctld.state() == "running (started by llog)" and "already running" in appr.rigctld.start()
appr.menus = [appr.radio_menu()]; appr.menu_key("d"); assert "Stop rigctld first" in appr.msg
assert appr.rigctld.stop() == "rigctld stopped." and not appr.rigctld.reachable()
appr.cfg["rig"]["rigctld_model"] = "666"; assert "stopped at once: rig_open: error = IO error" in appr.rigctld.start()
appr.menus = [appr.radio_menu()]; appr.menu_key("o")
saved.read(os.path.join(cdir, "config.ini")); assert saved["rig"]["rigctld_autostart"] == "yes"
m.detect_radios = lambda: ([], ["ttyUSB0: Permission denied"]); appr.menus = [appr.radio_menu()]; appr.menu_key("d")
assert "dialout" in appr.msg
# automatic start: no scan while the saved radio works, a scan only when it is missing
scans = []
m.detect_radios = lambda: (scans.append(1), ([radios[0]], []))[1]
appr.cfg["rig"]["rigctld_model"] = "2044"; appr.autostart()
assert appr.rigctld.ours() and not scans and "started" in appr.msg
appr.rigctld.stop()
appr.cfg["rig"]["rigctld_device"] = os.path.join(byid, "usb-unplugged-if00")   # other radio now
appr.autostart()
assert scans == [1] and appr.rigctld.ours() and "started (KX2" in appr.msg
assert appr.cfg["rig"]["rigctld_device"] == radios[0]["device"]
appr.rigctld.stop()
appr.cfg["rig"]["rigctld_device"] = ""; m.detect_radios = lambda: (radios, [])   # two radios
appr.autostart(); assert appr.menus[-1]["title"] == "Which radio?" and not appr.rigctld.ours()
appr.menu_key("1"); assert appr.rigctld.ours() and not appr.menus
appr.rigctld.stop()
appr.cfg["rig"]["rigctld_device"] = ""; m.detect_radios = lambda: ([], [])
appr.autostart(); assert "No radio found by scanning either" in appr.msg and not appr.rigctld.ours()
m.detect_radios = real_detect
# super check partial
open(os.path.join(work, "MASTER.SCP"), "w").write("# VER20261101\nDL1ABC\nDL1ABD\nDK1AB\nK1ABC\nW1AB\nEA8/DL1ABX\nOK1XYZ\n")
cs = m.load_config(work, "wsa"); apps = m.App(cs, m.Log(os.path.join(work, "scp.db")))
assert apps.partial.path.endswith("MASTER.SCP") and len(apps.partial.calls) == 7
assert apps.partial.match("1A") == [] and apps.partial.match("zzz") == []
assert apps.partial.match("1ab") == ["DK1AB", "DL1ABC", "DL1ABD", "EA8/DL1ABX", "K1ABC", "W1AB"]
assert apps.partial.match("DL1AB") == ["DL1ABC", "DL1ABD", "EA8/DL1ABX"]
assert apps.partial.match("K1ABC")[0] == "K1ABC" and apps.partial.match("dk1ab")[:1] == ["DK1AB"]
apps.manual_freq["A"] = 144300000; apps.val["call"] = "DL1ABQ"; apps.enter()   # from this log too
apps.val["call"] = "L1AB"; assert apps.partial_matches() == ["DL1ABC", "DL1ABD", "DL1ABQ", "EA8/DL1ABX"]
# CW message placeholders
assert "T 0" in state["cmds"]                    # the fake radio reports itself as KX2
ccw = m.load_config(work, os.path.join(EX, "darc-cwa.ini")); ccw["contest"]["exchange_sent"] = "# N13"
appc = m.App(ccw, m.Log(os.path.join(work, "cw.db"))); appc.val["call"] = "dl1abc"
assert appc.keys_text([1]) == "CQ TEST DA2IT DA2IT K" and appc.keys_text([5, 2]) == "DL1ABC 5NN 001 N13"
appc.val["rst_s"] = "579"; assert appc.keys_text([2]) == "57N 001 N13"; appc.val["rst_s"] = ""
assert appc.fkeys["run"][1] == ("CQ", "CQ TEST {MYCALL} {MYCALL} K") and appc.fkeys["sp"][7] == ("", "")
ric = m.Rig("127.0.0.1", 1); ric.model = "IC-705"; sent = []
ric._cw = lambda command, *a: sent.append(command); ric.stop_cw(); time.sleep(0.2)
assert sent == ["\\stop_morse"]                          # other radios: Hamlib stop
assert appc.message_text("{call} 5nn {exch}  {nothing} k") == "DL1ABC 5NN 001 N13 K"
appc.fkey(1); assert appc.msg == "Rig offline - cannot send CW."
# ESM: Enter runs the CW QSO with the function-key messages; Run and S&P
appr.rig.online, appr.rig.mode["A"], sent_cw = True, "CW", []
appr.rig.send_cw = sent_cw.append
appr.manual_freq["A"] = 3530000; appr.rig.freq["A"] = 3530000
appr.cfg["contest"]["exchange_sent"] = "# N13"
EXCH = m.FIELDS.index("exch")
assert appr.enter_sends() and appr.esm_mode == "run" and appr.esm_required == ["exch"]
def lit():                                          # highlighted keys and the note of the key line
    segments, note = appr.key_line()
    return [text.split()[0] for text, on in segments if on], note
def press(expected):                                # Enter sends what the key line announces
    keys, note = lit(); n = len(sent_cw); appr.enter()
    assert sent_cw[n:] == [expected], (keys, note, sent_cw[n:])
    return keys, note
assert press("CQ TEST DA2IT DA2IT K") == (["F1"], "Enter: F1")           # Run, empty call field
appr.val["call"] = "7030"; assert lit() == ([], "Enter: QSY")
appr.val["call"] = "DL"; assert lit() == ([], "Enter: -")
appr.val["call"] = "DL1ABC"
assert press("DL1ABC 5NN 001 N13") == (["F2", "F5"], "Enter: F5+F2")      # his call + my exchange
assert appr.log.count() == 0 and appr.focus == EXCH
assert press("AGN") == (["F8"], "Enter: F8") and appr.log.count() == 0   # nothing received yet
appr.row = "B"; appr.rig.mode["B"] = "CW"; appr.rig.freq["B"] = 3540000
assert appr.exch_sent() == "002 N13" and appr.exch_sent("A") == "001 N13"   # 001 is taken by row A
appr.row = "A"; appr.val["exch"] = "H24"
assert press("TU DA2IT") == (["F3"], "Enter: F3 + log") and appr.log.count() == 1
assert appr.log.newest()["exch_s"] == "001 N13" and appr.exch_sent() == "002 N13"
appr.val["call"] = "DL1AB"; appr.enter(); appr.val["call"] = "DL1ABD"; appr.val["exch"] = "NM"
press("DL1ABD TU DA2IT")                                         # corrected call is repeated
assert sent_cw[-2] == "DL1AB 5NN 002 N13" and appr.log.newest()["call"] == "DL1ABD"
appr.val.update(call="DK5ZZ", exch="H01")                         # all typed first: exchange still goes out
press("DK5ZZ 5NN 003 N13"); assert appr.log.count() == 2
press("TU DA2IT"); assert appr.log.count() == 3
appr.val.update(call="DK5ZZ", exch="H01"); appr.enter()           # dupe: exchange, then the warning
assert lit() == ([], "Enter: dupe warning"); appr.enter()
assert "DUPE" in appr.msg and sent_cw[-1] == "DK5ZZ 5NN 004 N13" and appr.log.count() == 3
press("TU DA2IT"); assert appr.log.count() == 4
# the keys themselves: F2 by hand counts as "exchange sent"
appr.val["call"] = "DL4MAN"; appr.fkey(5); appr.fkey(2)
assert sent_cw[-2:] == ["DL4MAN", "5NN 005 N13"] and lit() == (["F8"], "Enter: F8")
appr.val["exch"] = "X01"; press("TU DA2IT"); assert appr.log.newest()["exch_s"] == "005 N13"
n = len(sent_cw); appr.fkey(5); assert len(sent_cw) == n and "needs a callsign" in appr.msg
appr.fkey(7); assert sent_cw[-1] == "DA2IT QRZ"
appr.log.delete(appr.log.newest()["id"])
# esm_work_dupes = no: a dupe is told QSO B4; a further Enter works it anyway
appr.esm_work_dupes = False; n_log = appr.log.count()
appr.val["call"] = "DK5ZZ"
assert press("DK5ZZ QSO B4") == (["F6"], "Enter: F6") and "told him" in appr.msg
assert appr.log.count() == n_log
appr.enter(); assert sent_cw[-1].startswith("DK5ZZ 5NN ")       # insisted: normal exchange
appr.val["exch"] = "H01"; press("TU DA2IT")                      # no second dupe question
assert appr.log.count() == n_log + 1
appr.val["call"] = "DL7NEW"; appr.enter(); assert sent_cw[-1].startswith("DL7NEW 5NN ")   # no dupe
appr.clear(); appr.esm_mode = "sp"; n = len(sent_cw)
appr.val["call"] = "DK5ZZ"; assert lit() == ([], "Enter: dupe, no call")
appr.enter()
assert len(sent_cw) == n and "not calling" in appr.msg           # S&P: no transmission
press("DA2IT")                                                   # second Enter calls anyway
appr.clear(); appr.esm_mode = "run"; appr.esm_work_dupes = True
appr.log.delete(appr.log.newest()["id"])
appr.fkeys["run"][3] = ("TU", "")                                 # a message switched off
appr.val["call"] = "DJ1AA"; appr.enter(); appr.val["exch"] = "X"; n = len(sent_cw)
assert lit() == ([], "Enter: log"); appr.enter()
assert len(sent_cw) == n and appr.log.count() == 5
# search & pounce, from the menu: other messages on the same keys
appr.menus = [appr.main_menu()]; assert appr.menus[0]["items"][5][1] == "Operating: Run, calling CQ (change)"
appr.menu_key("s"); assert appr.esm_mode == "sp" and "Search & pounce" in appr.msg
assert appr.key_line()[0][0] == (" S&P ", False) and (" F1 QRL? ", False) in appr.key_line()[0]
assert press("DA2IT") == (["F4"], "Enter: F4")                    # empty call field: my call
appr.val["call"] = "OK1AAA"; press("DA2IT"); press("DA2IT")
assert appr.log.count() == 5 and appr.focus == EXCH
appr.val["exch"] = "015"
assert press("TU 5NN " + appr.exch_sent()) == (["F2"], "Enter: F2 + log")
assert appr.log.newest()["call"] == "OK1AAA"
appr.fkey(1); assert sent_cw[-1] == "QRL? DE DA2IT"
appr.fkey(7); assert "F7 has no message in S&P" in appr.msg
appr.menus = [appr.main_menu()]; assert "Search & pounce" in appr.menus[0]["items"][5][1]
appr.menu_key("s"); assert appr.esm_mode == "run" and (" F1 CQ ", True) in appr.key_line()[0]
# no required field: the second Enter always logs
appr.esm_required = []; appr.fkeys["run"][3] = ("TU", "TU {MYCALL}")
appr.val["call"] = "DL9XX"; appr.enter(); assert appr.log.count() == 6
press("TU DA2IT"); assert appr.log.count() == 7
appr.esm_required = ["exch"]
appr.esm_empty = 7; assert press("DA2IT QRZ") == (["F7"], "Enter: F7")   # esm_empty = f7
appr.esm_empty = 1; del sent_cw[:]
# ESM off: Enter only logs; the keys still send
appr.menus = [appr.main_menu()]; assert appr.menus[0]["items"][4][1] == "ESM, Enter sends message: on (change)"
appr.menu_key("e"); assert not appr.enter_sends() and "ESM off" in appr.msg
assert lit() == ([], "")
appr.val["call"] = "DL2XYZ"; appr.enter(); assert appr.log.count() == 8 and not sent_cw
appr.enter(); assert not sent_cw and appr.msg == "Not a valid callsign."
saved.read(os.path.join(cdir, "config.ini")); assert saved["cw"]["enter_sends"] == "no"
assert not m.App(m.load_config(cdir, "t"), m.Log(os.path.join(work, "r2.db"))).enter_sends()   # kept
appr.menus = [appr.main_menu()]; assert "off" in appr.menus[0]["items"][4][1]
appr.fkey(1); assert sent_cw == ["CQ TEST DA2IT DA2IT K"]
appr.menu_key("e"); appr.enter(); assert sent_cw == ["CQ TEST DA2IT DA2IT K"] * 2
# repeated CQ on F11, pause from the menu
assert abs(m.cw_seconds("PARIS PARIS", 20) - 6.0 + 7 * 0.06) < 1e-9 and m.cw_seconds("", 20) == 0
assert m.cw_seconds("E E", 0) == m.cw_seconds("E E", m.CW_WPM_UNKNOWN)
del sent_cw[:]; appr.rig.wpm = 30; F11 = m.curses.KEY_F11
assert appr.cq_pause() == 3 and (" F11 Auto CQ 3s ", False) in appr.key_line()[0]
appr.menus = [appr.main_menu()]; assert "pause: 3 s" in appr.menus[0]["items"][6][1]
appr.menu_key("p"); assert appr.prompt and not appr.menus
for ch in "abc\r": appr.key(None, ch)
assert "not changed" in appr.msg and appr.cq_pause() == 3
appr.menus = [appr.main_menu()]; appr.menu_key("p")
for ch in "0,5\r": appr.key(None, ch)
assert appr.cq_pause() == 0.5 and "0.5 s" in appr.msg
saved.read(os.path.join(cdir, "config.ini")); assert saved["cw"]["cq_pause"] == "0.5"
appr.key(None, F11); assert appr.cq_auto and sent_cw == ["CQ TEST DA2IT DA2IT K"]
assert (" F11 Auto CQ 0.5s ", True) in appr.key_line()[0] and "pause 0.5 s" in appr.msg
appr.auto_cq_tick(); assert len(sent_cw) == 1                    # still sending
long = m.cw_seconds(sent_cw[0], 30)
appr.cq_sent = (time.time() - long - 0.4, sent_cw[0]); appr.auto_cq_tick(); assert len(sent_cw) == 1   # pause
assert appr.msg == "Auto CQ: next CQ in 1 s  (any key stops)"
appr.cq_sent = (time.time() - long - 0.6, sent_cw[0]); appr.auto_cq_tick(); assert len(sent_cw) == 2   # next CQ
appr.key(None, F11); assert not appr.cq_auto and appr.msg == "Auto CQ off."
appr.key(None, F11); assert appr.cq_auto and len(sent_cw) == 3
appr.key(None, "d"); assert not appr.cq_auto and appr.val["call"] == "D"    # typing ends it
appr.key(None, "\x7f")
appr.key(None, F11); appr.rig.mode["A"] = "RTTY"                  # radio leaves CW: it ends
appr.cq_sent = (0, sent_cw[0]); appr.auto_cq_tick()
assert not appr.cq_auto and "Auto CQ off" in appr.msg and len(sent_cw) == 4
appr.rig.mode["A"] = "CW"; appr.esm_mode = "sp"; appr.key(None, F11)
assert not appr.cq_auto and "Run only" in appr.msg and len(sent_cw) == 4
assert not any("F11" in text for text, _ in appr.key_line()[0])
appr.esm_mode = "run"; appr.save_setting("cw", cq_pause="3")
# the telnet window of the cluster panel is switched in the menu and kept
assert appr.telnet_window(); appr.menus = [appr.main_menu()]
assert appr.menus[0]["items"][7] == ("d", "DX cluster ...", "cluster")
appr.menu_key("d"); assert appr.menus[-1]["title"] == "DX cluster" and len(appr.menus) == 2
assert appr.menus[-1]["items"][0][1] == "Telnet window: shown (change)"
appr.menu_key("w"); assert not appr.telnet_window() and "hidden" in appr.msg
assert appr.menus[-1]["title"] == "DX cluster" and "hidden" in appr.menus[-1]["items"][0][1]   # stays open
saved.read(os.path.join(cdir, "config.ini")); assert saved["cluster"]["telnet_window"] == "no"
appr.menu_key("w"); assert appr.telnet_window()
appr.menu_key("\x1b"); assert len(appr.menus) == 1 and appr.menus[0]["index"] == 7
appr.menu_key("\x1b"); assert not appr.menus
# the RTTY lines: only with a KX2 in RTTY
assert m.rtty_text("cq de da2it; <test> @ 5nn/14?") == "CQ DE DA2IT TEST  5NN/14?"
assert m.parse_tb("TB305ABCDE;\n") == (3, "ABCDE") and m.parse_tb("TB000;\n") == (0, "") and m.parse_tb("RPRT -5\n") is None
assert m.parse_tb("TB040AB;\n") == (0, "AB;") and not m.tb_complete("TB040AB;") and m.tb_complete("TB002AB;")
assert m.raw_takes_spaces("TQ0;\n") and not m.raw_takes_spaces("TQ0;\n14025000\n") and not m.raw_takes_spaces("RPRT -1\n")
was_model = appr.rig.model
appr.rig.model, appr.rig.mode["A"] = "KX2", "RTTY"; appr.rig.rtty_enable = lambda on: None
assert appr.rtty_shown() and lit() == (["F1"], "Enter: F1")       # message keys and ESM as in CW
shown_keys = [t for t, _ in appr.key_line()[0]]
assert " F1 CQ " in shown_keys and " F10 Call? " in shown_keys and any("F11" in t for t in shown_keys)
appr.rig._rtty_rx = "ABC\r\nDEF\x07"; appr.rtty_tick(); assert appr.rtty_rx == "ABC DEF "
appr.key(None, "ALT-T"); assert appr.rtty_focus
for ch in "ab;c\x7f": appr.key(None, ch)
assert appr.rtty_line == "AB" and appr.val["call"] == ""             # typing goes to the RTTY line
appr.rig.rtty_note = "x"; appr.key(None, "\r"); assert "not sent: x" in appr.msg and appr.rtty_line == "AB"
appr.rig.rtty_note = ""; appr.key(None, "\r")
assert appr.rig._rtty_queue == "AB\x04" and appr.rtty_line == "" and appr.rig.rtty_busy() and appr.rig.rtty_left() == "AB"
assert not appr.rtty_focus                                           # sent: back in the QSO row
appr.key(None, "\x1b"); assert appr.rig._rtty_queue == "" and appr.rig._rtty_stop    # Esc there stops it too
appr.rig._rtty_stop = False
UPK, DOWNK = m.curses.KEY_UP, m.curses.KEY_DOWN
appr.key(None, UPK); assert appr.rtty_focus and not appr.edit         # Up: QSO row -> text line
appr.key(None, DOWNK); assert not appr.rtty_focus                     # Down: back
appr.key(None, UPK); appr.key(None, UPK); assert not appr.rtty_focus and appr.edit   # Up again: the QSO list
appr.key(None, "\x1b"); assert not appr.edit
appr.key(None, UPK); appr.key(None, "x"); appr.key(None, "\x1b"); appr.key(None, "\x1b"); assert not appr.rtty_focus
# message keys and ESM in RTTY: the CW texts, sent as RTTY, with 599 for 5NN
del sent_cw[:]; n_r = appr.log.count(); EXR = m.FIELDS.index("exch")
appr.fkey(1); assert appr.rig._rtty_queue == "CQ TEST DA2IT DA2IT CQ\x04" and "RTTY: CQ TEST" in appr.msg
appr.fkey(4); assert appr.rig._rtty_queue == "CQ TEST DA2IT DA2IT CQ DA2IT DA2IT\x04"    # added while waiting: one over
appr.rig._rtty_queue = ""
for ch in "DL7RY": appr.key(None, ch)
assert lit() == (["F2", "F5"], "Enter: F5+F2"); appr.enter()
assert appr.rig._rtty_queue == f"DL7RY 599 {appr.exch_sent()} {appr.exch_sent()}\x04" and appr.focus == EXR and appr.log.count() == n_r
appr.rig._rtty_queue = ""; appr.val["exch"] = "N01"; assert lit()[1] == "Enter: F3 + log"; appr.enter()
assert appr.rig._rtty_queue == "TU DA2IT CQ\x04" and appr.log.count() == n_r + 1 and not sent_cw
assert appr.log.rows()[-1]["mode"] == "RTTY" and appr.log.rows()[-1]["rst_s"] == "599"
# a contest file can set its own RTTY texts, apart from the CW ones
assert m.message_keys(appr.cfg)["rtty_sp"][2] == ("Exch", "TU {RST} {EXCH} {EXCH}") and m.message_keys(appr.cfg)["sp"][2][1] == "TU {RST} {EXCH}"
appr.cfg["contest"]["rtty_run_f3"] = "Bye, TU 73 {MYCALL}"; appr.fkeys = m.message_keys(appr.cfg)
appr.rig._rtty_queue = ""; appr.fkey(3); assert appr.rig._rtty_queue == "TU 73 DA2IT\x04"
appr.rig.mode["A"] = "CW"; del sent_cw[:]; appr.fkey(3); assert sent_cw == ["TU DA2IT"]; appr.rig.mode["A"] = "RTTY"
# F11 in RTTY: the pause starts when the radio has finished the text
appr.rig._rtty_queue = ""; assert (" F11 Auto CQ 3s ", False) in appr.key_line()[0]
appr.key(None, F11); assert appr.cq_auto and appr.rig._rtty_queue == "CQ TEST DA2IT DA2IT CQ\x04"
appr.auto_cq_tick(); assert appr.cq_idle == 0                        # still going out
appr.rig._rtty_queue = ""; appr.rig._rtty_tx = True; appr.auto_cq_tick(); assert appr.cq_idle == 0   # the radio still sends
appr.rig._rtty_tx = False; appr.auto_cq_tick(); assert appr.cq_idle and appr.rig._rtty_queue == ""
assert appr.msg.startswith("Auto CQ: next CQ in 3 s")
appr.cq_idle = time.time() - 3.1; appr.auto_cq_tick(); assert appr.rig._rtty_queue == "CQ TEST DA2IT DA2IT CQ\x04"
appr.key(None, F11); assert not appr.cq_auto; appr.rig._rtty_queue = ""
appr.key(None, "d"); assert appr.val["call"] == "D"; appr.key(None, "\x7f")
appr.rig.model = "IC-705"; assert not appr.rtty_shown(); appr.key(None, "ALT-T")
assert not appr.rtty_focus and "needs a KX2" in appr.msg and lit() == ([], "No messages in RTTY, Enter logs")
appr.rig.model = "KX2"; appr.key(None, "ALT-T"); appr.rig.mode["A"] = "CW"; appr.rtty_tick()
assert not appr.rtty_focus and not appr.rtty_shown()                 # leaving RTTY closes the line
appr.rig.model = was_model
# voice memories in SSB: F1 = memory 1 (Run), F4 = memory 2
voiced = []; appr.rig.mode["A"] = "USB"
def fake_voice(n): voiced.append(n); appr.rig.voice_busy = True
appr.rig.send_voice = fake_voice; appr.rig.voice_busy = False
assert [t for t, _ in appr.key_line()[0]] == [" RUN ", " F1 CQ ", " F4 MyCall ", " F11 Auto CQ 3s ", " F12 Wipe "]
appr.fkey(1); assert voiced == [1] and "Voice memory 1 (CQ)" in appr.msg and not sent_cw[4:]
appr.fkey(4); assert voiced == [1] and "still running" in appr.msg
appr.rig.voice_busy = False; appr.fkey(4); assert voiced == [1, 2]
appr.rig.voice_busy = False; appr.fkey(2); assert voiced == [1, 2] and "no voice message" in appr.msg
appr.esm_mode = "sp"; appr.fkey(1); assert voiced == [1, 2]
assert [t for t, _ in appr.key_line()[0]] == [" S&P ", " F4 MyCall ", " F12 Wipe "]
appr.esm_mode = "run"; appr.key(None, F11); assert appr.cq_auto and voiced == [1, 2, 1]
appr.auto_cq_tick(); assert len(voiced) == 3                    # still transmitting
appr.rig.voice_busy, appr.rig.voice_ok, appr.rig.voice_end = False, True, time.time()
appr.auto_cq_tick(); assert len(voiced) == 3 and appr.msg == "Auto CQ: next CQ in 3 s  (any key stops)"
appr.rig.voice_end = time.time() - 1.5; appr.auto_cq_tick(); assert appr.msg.startswith("Auto CQ: next CQ in 2 s")
appr.rig.voice_end = time.time() - 3.1; appr.auto_cq_tick(); assert len(voiced) == 4
appr.rig.voice_busy, appr.rig.voice_ok = False, False; appr.auto_cq_tick()
assert not appr.cq_auto and "Auto CQ off" in appr.msg and len(voiced) == 4
# ESM in SSB: Run sends CQ on an empty row, S&P my call until the exchange is there
appr.rig.voice_ok = True; n_log = appr.log.count(); del voiced[:]
if not appr.enter_sends(): appr.menus = [appr.main_menu()]; appr.menu_key("e")
assert lit() == (["F1"], "Voice memories of the radio, Enter: F1")
appr.enter(); assert voiced == [1]; appr.rig.voice_busy = False
appr.val["call"] = "DL7VOX"; assert lit()[0] == [] and lit()[1].endswith("Enter logs")
appr.enter(); assert voiced == [1] and appr.log.count() == n_log + 1       # Run with a call: logs
appr.esm_mode = "sp"; assert lit() == ([], "Voice memories of the radio, Enter logs")
appr.enter(); assert voiced == [1] and appr.msg == "Not a valid callsign."  # S&P, empty: nothing
appr.val["call"] = "DL8VOX"; assert lit()[0] == ["F4"]
appr.enter(); assert voiced == [1, 2] and appr.focus == EXCH and appr.log.count() == n_log + 1
appr.rig.voice_busy = False; appr.val["exch"] = "N01"; assert lit()[0] == []
appr.enter(); assert voiced == [1, 2] and appr.log.count() == n_log + 2
appr.val["call"] = "DL9VOX"; appr.menus = [appr.main_menu()]; appr.menu_key("e")   # ESM off
assert lit() == ([], "Voice memories of the radio"); appr.enter()
assert voiced == [1, 2] and appr.log.count() == n_log + 3
appr.menus = [appr.main_menu()]; appr.menu_key("e"); appr.esm_mode = "run"; appr.rig.mode["A"] = "CW"
# the commands: IC-705 through Hamlib, or as a CI-V command if Hamlib refuses
ric2 = m.Rig("127.0.0.1", 1); ric2.model = "IC-705"; raws = []
ric2._raw = lambda line, until=None: (raws.append(line), "RPRT -11")[1]
try: ric2._voice_run(2)
except OSError: pass                                            # no rigctld for the PTT watch
assert raws == ["\\send_voice_mem 2", "w \\0xfe\\0xfe\\0xa4\\0xe0\\0x28\\0x00\\0x02\\0xfd"], raws
del raws[:]; ric2._stop_voice()
assert raws == ["\\stop_voice_mem", "w \\0xfe\\0xfe\\0xa4\\0xe0\\0x28\\0x00\\0x00\\0xfd"]
ric2.model = "FT-891"; del raws[:]; assert ric2._voice_run(1) is False and "RPRT -11" in ric2.tune_info
appr.rig.online = False
assert lit() == ([], "Rig offline: no messages, Enter logs")
assert [t for t, _ in appr.key_line()[0]] == [" RUN ", " F12 Wipe "]          # no keys without a radio
appr.rig.online, appr.rig.mode["A"] = True, "RTTY"; assert lit() == ([], "No messages in RTTY, Enter logs")
assert [t for t, _ in appr.key_line()[0]] == [" RUN ", " F12 Wipe "]
appr.rig.online, appr.rig.mode["A"] = False, "CW"
# periodic backup
bdir = os.path.join(work, "bk"); c9 = m.load_config(work, "wsa"); c9["backup"]["folder"] = bdir
c9["backup"]["keep"] = "2"
app9 = m.App(c9, m.Log(os.path.join(work, "b.db"))); app9.manual_freq["A"] = 144300000
assert app9.auto_backup(force=True) is None                  # nothing changed yet
app9.val["call"] = "DL1AA"; app9.enter()
assert app9.auto_backup() is None                            # 5 minutes not over
app9.backup_at -= 301; first = app9.auto_backup()
assert first and sqlite3.connect(first).execute("SELECT call FROM qso").fetchall() == [("DL1AA",)]
app9.backup_at -= 301; assert app9.auto_backup() is None     # unchanged: no new copy
for call in ("DL1BB", "DL1CC"):
    time.sleep(1.1); app9.val["call"] = call; app9.enter(); assert app9.auto_backup(force=True)
assert len(os.listdir(bdir)) == 2 and os.path.basename(first) not in os.listdir(bdir)   # keep = 2
time.sleep(1.1); before = set(os.listdir(bdir)); app9.menus = [app9.main_menu()]; app9.menu_key("b")
assert app9.msg.startswith("Backup written: ") and len(os.listdir(bdir)) == 2
assert set(os.listdir(bdir)) != before and app9.auto_backup(force=True) is None
# running number in the sent exchange
assert m.next_exchange("N99", ["N99"]) == "N99"
assert m.next_exchange("#", []) == "001" and m.next_exchange("#", [], start=100) == "100"
assert m.next_exchange("#", ["001", "002", "N99"]) == "003"
assert m.next_exchange("#", ["001", "003"]) == "004"            # 002 deleted: no repeat
assert m.next_exchange("# N99", ["001 N99", "002 N99", "17"]) == "003 N99"
assert m.next_exchange("N99-#", ["N99-999"]) == "N99-1000"
c4 = m.load_config(work, "wsa"); c4["contest"]["exchange_sent"] = "# N99"
app4 = m.App(c4, m.Log(os.path.join(work, "s.db"))); app4.manual_freq["A"] = 144300000
for call in ("DL1AA", "DL1BB"):
    app4.val["call"] = call; app4.enter()
assert [q["exch_s"] for q in app4.log.rows()] == ["001 N99", "002 N99"]
assert app4.exch_sent() == "003 N99"
# locators and distance
assert m.is_locator("jo31") and m.is_locator("JO31AA") and m.is_locator("JO31AA55")
assert not m.is_locator("JO3") and not m.is_locator("ZZ99") and not m.is_locator("")
lat, lon = m.locator_position("JO31AA")
assert abs(lat - 51.0208) < 0.001 and abs(lon - 6.0417) < 0.001
assert m.distance_km("JO31AA", "JO31AA") == 0 and m.distance_km("JO31AA", "") is None
assert 138 <= m.distance_km("JO31AA", "JO41AA") <= 142       # 2 degrees east at 51N
assert m.bearing_deg("JO31AA", "JO41AA") in (89, 90) and m.bearing_deg("JO41AA", "JO31AA") in (270, 271)
assert m.bearing_deg("JO31AA", "JO32AA") == 0 and m.bearing_deg("JO32AA", "JO31AA") == 180
assert m.bearing_deg("JO31AA", "JO31AA") is None and m.bearing_deg("JO31AA", "") is None
assert m.paths(105) == "SP 105° / LP 285°" and m.paths(296) == "SP 296° / LP 116°"
assert 285 <= m.bearing_deg("JO31TV", "FN42NX") <= 300       # Germany to New England
assert m.great_circle(51.0, 6.0, 37.53, -91.67)[1] in range(295, 310)   # to mid USA
assert sqlite3.connect(db).execute(
    "SELECT grid FROM qso WHERE call='DK2XYZ'").fetchone()[0] == "JO40"
adif = open(os.path.join(work, "t.adi")).read()
assert "<MY_GRIDSQUARE:6>JO31AA" in adif and "<GRIDSQUARE:4>JO40" in adif
assert f"<DISTANCE:3>{m.distance_km('JO31AA', 'JO40')}" in adif
# locator pre-fill from the QRZ lookup
tcfg = m.load_config(work, "wsa")
app2 = m.App(tcfg, m.Log(os.path.join(work, "l.db")))
app2.qrz.cache["DL5ABC"] = {"name": "A", "qth": "", "country": "", "grid": "JO40ab"}
app2.val["call"] = "DL5ABC"; app2.sync_prefill()
assert app2.val["loc"] == "JO40AB" and app2.my_loc == "JO31AA"
app2.val["call"] = "DL5ABD"; app2.sync_prefill(); assert app2.val["loc"] == ""
app2.val["call"] = "DL5ABC"; app2.sync_prefill(); app2.focus = 4
for _ in range(6): app2.entry_key("\x7f")                     # user empties the field
app2.sync_prefill(); assert app2.val["loc"] == ""             # stays empty
for ch in "jn58": app2.entry_key(ch)
app2.sync_prefill(); assert app2.val["loc"] == "JN58"         # typed: not overwritten
# dupe rules
from datetime import datetime, timezone, timedelta
lg = m.Log(os.path.join(work, "d.db"))
lg.add(ts="2026-12-01 18:10:00", mycall="DA2IT", call="DL1ABC", freq_hz=144300000,
       mode="SSB", rst_s="59", rst_r="59", exch_s="N99", exch_r="N01")
R = lambda **k: dict({"check": "band", "ignore_suffix": False, "exchange": False,
                      "minutes": 0}, **k)
now = datetime(2026, 12, 1, 18, 30, tzinfo=timezone.utc)
d = lambda rules, call="DL1ABC", f=144250000, mode="FM", exch="": bool(
    lg.find_dupe(rules, call, f, mode, exch, now))
assert d(R()) and not d(R(), f=432200000)                    # once per band
assert not d(R(check="band_mode"), mode="CW")                # CW vs phone
assert d(R(check="band_mode"), mode="FM")                    # FM and SSB = phone
assert d(R(check="once"), f=432200000, mode="CW")
assert d(R(check="mode"), f=432200000) and not d(R(check="mode"), mode="CW")
assert not d(R(check="off"))
assert not d(R(), call="DL1ABC/P") and d(R(ignore_suffix=True), call="DL1ABC/P")
assert not d(R(), call="DL1AB")                              # no substring match
assert d(R(exchange=True)) and d(R(exchange=True), exch="N01")
assert not d(R(exchange=True), exch="N02")                   # moved: new exchange
assert d(R(minutes=30)) and not d(R(minutes=15))             # 20 minutes ago
# scoring with the shipped example files
def rules_for(name):
    c = m.load_config(work, os.path.join(EX, name))
    return m.dupe_rules(c), m.score_rules(c)
def rows(*qsos):
    return [dict(id=i, ts=f"2026-12-01 18:{i:02d}:00", call=c, freq_hz=f, mode=mo,
                 exch_r=e) for i, (c, f, mo, e) in enumerate(qsos, 1)]
V, U = 144300000, 432200000
dr, sr = rules_for("wna.ini")
r = m.compute_score(rows(("DL1A", V, "FM", "N01"),    # 2, mult N01 on 2m
                         ("DL1B", V, "SSB", "N01"),   # 4, same mult
                         ("DL1A", U, "CW", "N01"),    # 6, mult N01 on 70cm
                         ("DL1C", V, "FM", "NM"),     # 2, NM is no multiplier
                         ("DL1A", V, "FM", "N01"),    # dupe
                         ("DL1D", V, "FM", "WN"),     # 2, special DOK
                         ("DL1E", V, "FM", "O05")),   # 2, other district
                    dr, sr)
assert (r["points"], r["mults"], r["score"]) == (18, 3, 54), r
assert r["per_qso"][5] == (0, True, False) and r["bands"]["2m"]["dupes"] == 1
dr, sr = rules_for("wsa.ini")
r = m.compute_score(rows(("DL1A", V, "CW", "O05"), ("DL1B", V, "FM", "NOTO"),
                         ("DL1C", V, "SSB", "N01"), ("DL1D", V, "FM", "O07"),
                         ("DL1E", U, "FM", "O05"), ("DL1F", V, "FM", "NM")),
                    dr, sr)
assert (r["points"], r["mults"], r["score"]) == (18, 3, 54), r
assert "CLAIMED-SCORE: 44" in open(os.path.join(work, "DA2IT-" +
    datetime.now(timezone.utc).strftime("%Y-%m-%d") + "-1.cbr")).read()
import re; txt = re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]", b" ", screen)
assert b"NEW MULTIPLIER: O05" in txt and b"Score: 6x1=6" in txt
assert b"Mults" in txt and b"NOTO" in txt and b"O55" in txt
assert b"Detect radio and save settings" in txt and b"not set up yet" in txt
assert b"Newest" in txt and b"K1ABC" in txt and b"0m DX   CQ TEST" in txt
assert b"-- Cluster telnet 127.0.0.1 --" in txt and b"--- connected to 127.0.0.1:" in txt
assert b"Band map 40m" in txt and b"stored" in txt and state["cluster_login"].startswith(b"DA2IT-1\r\n")
assert state["cluster_rx"].endswith(b"bye\r\n")              # llog logs out of the node when it quits
cl = m.Cluster("", 0, "DA2IT")
cl.feed("DX de DL1AAA:     14025.0  K1ABC        CQ TEST                        2153Z")
cl.feed("DX de DL2BBB-#:    7030.5  DK9ZZ        cq                             2154Z")
cl.feed("DX de DL1AAA:     14027.3  K1ABC        QSY                            2156Z")
cl.feed("To ALL de DL1AAA: hello\x07\r"); cl.feed("DX de garbage"); cl.feed("  \r")
assert list(cl.lines)[-2:] == ["To ALL de DL1AAA: hello", "DX de garbage"] and len(cl.lines) == 5
assert [(x["call"], x["freq_hz"], x["time"]) for x in cl.spots("20m")] == \
    [("K1ABC", 14027300, "2156")] and len(cl.spots("40m")) == 1 and not cl.spots("2m")
cl._spots[("K1ABC", "20m")]["seen"] -= 31 * 60; assert not cl.spots("20m")   # expired
cl.call = "DA2IT-1"; cl._sent = (time.time(), "K9XX")
cl.feed("DA2IT-1 de TEST-2 22-Nov-2026 2200Z dxspider >"); assert cl.reply == ""
cl.feed("DX de DA2IT:      14030.0  K9XX         tnx                            2201Z")
assert cl.reply == "Cluster accepted the spot for K9XX."
cl.reply = ""; cl.feed("To ALL de DL1AAA: unrelated chatter"); assert cl.reply == ""
now_utc = datetime.now(timezone.utc)
cl.feed(f"  14010.0  W1AW        {now_utc:%d-%b-%Y %H%M}Z  sh/dx line                 <DL4DDD>")
cl.feed("  14011.0  W2OLD       01-Jan-2020 1200Z  long gone                  <DL4DDD>")
assert {x["call"] for x in cl.spots("20m")} == {"W1AW", "K9XX"}   # W2OLD expired
app = m.App.__new__(m.App)                      # panel logic without a terminal
c = m.load_config(work, os.path.join(EX, "wna.ini"))
app.scoring = m.score_rules(c); app.freq = lambda: V
app.score = lambda: {"seen": {("2m", "WN"), ("70cm", "DVN"), ("2m", "N01")}}
panel = app.mult_panel(30)
flat = [item for row in panel for item in row]
assert flat[0] == ("Mults 2m (2 worked):", False), flat
assert ("WN", True) in flat and ("DVN", False) in flat and len(panel) > 1
assert flat[-1] == ("N01", True) and len(flat) == 10      # 8 named + worked N01
app.freq = lambda: 0                            # no rig, no frequency typed yet
flat = [item for row in app.mult_panel(200) for item in row]
assert flat[0] == ("Mults all bands (3 worked):", False), flat
assert ("WN", True) in flat and ("DVN", True) in flat and ("N01", True) in flat
app.freq = lambda: V
print("ALL OK")
