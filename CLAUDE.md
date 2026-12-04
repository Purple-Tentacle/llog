# Working on llog

Notes for anyone changing this project, written for an AI assistant picking
it up in a new session. The user documentation is `README.md`.

## The project

- llog is a contest logger for the Linux terminal. The whole program is the
  single file `llog.py`: Python 3.9+, standard library only, `curses` UI,
  SQLite log. Do not add third-party packages.
- The radio is reached through Hamlib's `rigctld` over TCP. The owner's
  radios are an Elecraft KX2 (KXUSB cable) and an Icom IC-705.
- Station settings are in `~/.config/llog/config.ini`, one file per contest
  in `~/.config/llog/contests/`, ready-made ones in `examples/`.
- Work goes directly to `main` on GitHub (`Purple-Tentacle/llog`).

## How the owner wants to work

- Ask, do not assume. Build what is clear, then list every decision you made
  on your own at the end of the reply, with a question where it could
  reasonably go the other way.
- Keep the connection between PC and radio to one USB cable where possible.
- New behaviour is switched on by a setting or a menu entry, not silently.

## Rules for changes

1. Run the whole test before every push, and never push while it fails:

   ```
   python3 test/run_test.py > /tmp/t.out 2>&1; echo exit $?; tail -1 /tmp/t.out
   ```

   It must end with `ALL OK` and exit code 0. It takes about two minutes.
   Do not judge the result through a pipe such as `| tail`, which hides the
   exit code.
2. Every new feature and every reported bug gets a test in
   `test/run_test.py`. The test drives the real UI in a pseudo-terminal
   against a fake `rigctld` and a fake cluster node, plus direct checks.
3. Update `README.md` in the same commit as the feature.
4. When editing by script, check that the text to replace occurs exactly
   once before replacing it.
5. Say how well each thing is verified, and keep the levels apart:
   simulated radio in the test, the real KX2, read in a manual or on the
   organiser's page, or from memory.
6. Do not guess an external interface twice. If a radio command, a rigctld
   behaviour or a web service does not act as expected, ask for the real
   output (a `curl` or `rigctl` call, the text in the menu) before changing
   code again.

## What is verified on the real KX2

Row switching by retune, radio detection, CW sending with the message keys,
voice memories 1 and 2 (`SWT11;SWT19;` and `SWT11;SWT27;`), stopping with
Hamlib's "PTT off", repeated CQ on F11, ESM in Run and S&P. In RTTY (FSK D)
rigctld reports the mode as `RTTY`, and `w TB;` returns the decoded text.
Sending from llog's RTTY text line works (the message keys, F11 and ESM in
RTTY use the same path but have only run in the test): `w KY TEXT;TB;`
reaches the radio as a whole, is transmitted, and the radio goes back to receive by itself. The
IC-705 has not run with llog at all.

## The contest simulation

The menu's simulation (class `Sim`, `SimAudio`) plays CW through a system
sound player and swaps `App.log` for an in-memory log while it runs. Two
things must stay true: while `App.sim` is set nothing may reach the radio or
the cluster (`send_text` returns before the rig code), and the real log must
come back in `sim_stop`. In S&P the panel shows only the simulation's own
spots (`Sim.spots`), never mixed with real ones. It was developed without a sound device. The owner
has run it on Ubuntu with `aplay` and the first test sounded right; the
player command lines for `paplay` and `pw-cat` are from memory and have
never been used.

## Things learned the hard way

- On Elecraft radios VFO A is always the operating VFO, hence the retune
  design for the two entry rows.
- A raw command through rigctld (`w ...`): rigctld (Hamlib 4.6.5, measured
  on the KX2 with `tools/rigraw.py`) waits for one reply per `;` in the
  line, each read up to the next `;`, and ends each with a NUL byte, not a
  line feed. `w TB;` and `w TQ;TB;` return in 0.03 s. Every command in the
  line that the radio does not answer (`SWT..;`, `RX;`, `KY ..;`) costs a
  2 second timeout, during which rigctld serves nobody; a query behind it
  (`w KY TEXT;TB;`) gets its reply delivered, but only after those 2
  seconds. Use Hamlib's own commands where one exists.
- Hamlib's `b` (send_morse) answers `RPRT -1` in RTTY: it is for CW only.
- `rigctld -t` is the TCP port. The option to change the terminator of raw
  commands belongs to the `rigctl` client, not to rigctld.
- rigctld drops a client connection after a radio timeout. Anything that
  polls must reconnect.
- The terminal cannot tell Ctrl-Enter from Enter, and often takes F10 and
  F11 for itself.

## External services

- **SOTA web API: do not use it.** Its terms do not allow AI-written
  software to connect without approval, and its old endpoints are retired.
  SOTA spots come from SOTA's own cluster node, `cluster.sota.org.uk:7300`.
- **POTA** spots come from `api.pota.app/spot/activator`, once a minute and
  only when switched on.
- **DX cluster:** never send made-up spots to a real node; use
  `tools/fake_cluster.py` for testing. Log out with `bye` on quit.
- A contest entered as NON-ASSISTED gets no cluster, no spots and no QRZ
  lookup.
