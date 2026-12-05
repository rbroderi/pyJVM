# SPDX-License-Identifier: GPL-3.0-or-later
"""check_rows.py REF_DIR: check the measured rows of plan 3.3 and 3.4 against ref/probe_*-lin-31x.txt.

Each claim is (probe letter, row text as printed before ' -> ' or ' !! ', expected result text, lanes). The expected text
must be contained in the result part of that row (first row with that label). Prints MISS lines and a count per lane.
"""
import sys

ALL = ("313", "314", "315")
L13 = ("313",)
L1415 = ("314", "315")
L15 = ("315",)
E = "_curses.error: "
V = "builtins.ValueError: "
T = "builtins.TypeError: "

CLAIMS = [
    # 3.3 terminfo
    ("B", "_curses.setupterm('no-such-term-xyz', fd)", E + "setupterm: could not find terminal", ALL),
    ("B", "_curses.setupterm(5, fd)", T + "setupterm() argument 'term' must be str or None, not int", ALL),
    ("B", "_curses.setupterm('xterm', fd)", "-> None", ALL),
    ("B", "_curses.tigetstr('cup') == b'\\x1b[%i%p1%d;%p2%dH'", "-> True", ALL),
    ("B", "_curses.tigetnum('colors')", "-> 8", ALL),
    ("B", "_curses.tigetflag('am')", "-> 1", ALL),
    ("B", "_curses.tparm(_curses.tigetstr('cup'), 3, 5)", "-> b'\\x1b[4;6H'", ALL),
    ("B", "_curses.tparm('x')", T + "a bytes-like object is required, not 'str'", ALL),
    ("B", "_curses.tparm(b'x', 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)", T + "tparm() takes at most 10 arguments (11 given)", ALL),
    ("A", "_curses.tigetstr('cup')", E + "must call (at least) setupterm() first", L13),
    ("A", "_curses.tigetstr('cup')", E + "must call setupterm() first", L1415),
    # 3.3 before initscr (probe A)
    ("A", "_curses.newwin(5, 5)", E + "must call initscr() first", ALL),
    ("A", "_curses.color_pair(1)", E + "must call initscr() first", ALL),
    ("A", "_curses.endwin()", E + "must call initscr() first", ALL),
    ("A", "_curses.isendwin()", E + "must call initscr() first", ALL),
    ("A", "_curses.termname()", E + "must call initscr() first", ALL),
    ("A", "_curses.baudrate()", E + "must call initscr() first", ALL),
    ("A", "_curses.has_colors()", E + "must call initscr() first", ALL),
    ("A", "_curses.keyname(65)", E + "must call initscr() first", ALL),
    ("A", "_curses.unctrl(65)", E + "must call initscr() first", ALL),
    ("A", "_curses.napms(1)", E + "must call initscr() first", ALL),
    ("A", "_curses.getwin(None)", E + "must call initscr() first", ALL),
    # 3.3 after initscr
    ("A", "(_curses.LINES, _curses.COLS)", "-> (24, 80)", ALL),
    ("A", "stdscr.encoding", "-> 'UTF-8'", ALL),
    ("A", "_curses.termname()", "-> b'xterm'", ALL),
    ("A", "_curses.longname()", "-> b'xterm terminal emulator (X Window System)'", ALL),
    ("A", "(_curses.ACS_ULCORNER, _curses.ACS_HLINE)", "-> (4194412, 4194417)", ALL),
    ("E", "_curses.baudrate()", "-> 38400", ALL),
    ("E", "_curses.erasechar()", "-> b'\\x7f'", ALL),
    ("E", "_curses.killchar()", "-> b'\\x15'", ALL),
    ("A", "curses.initscr() is stdscr", "-> False", ALL),
    # 3.3 output (probe C)
    ("C", "w.getyx()", "-> (1, 8)", ALL),
    ("C", "w.instr(1, 2, 6)", "-> b'abc\\xc3\\xa9'", ALL),
    ("C", "w.inch(1, 2)", "-> 97", ALL),
    ("C", "w.addstr(1, 1, 5)", T + "expect bytes or str, got int", ALL),
    ("C", "w.addstr(1, 1, 'a\\0b')", "builtins.ValueError: embedded null character", ALL),
    ("C", "w.move(-1, -1)", E + "wmove() returned ERR", ALL),
    ("C", "_curses.newwin(500, 500, 2, 3).getmaxyx()", "-> (500, 500)", ALL),
    ("C", "w.refresh(0, 0, 0, 0, 3, 3)", T + "refresh() takes no arguments (6 given)", ALL),
    ("C", "w.addstr(999, 0, 'x')", E + "addwstr() returned ERR", L13),
    ("C", "w.addstr(999, 0, 'x')", E + "addwstr() returned ERR", ("314",)),
    ("C", "w.addstr(999, 0, 'x')", E + "mvwaddwstr() (called by addstr()) returned ERR", L15),
    ("C", "p.refresh()", "_curses.error: refresh() for a pad requires 6 arguments", L13),
    ("C", "p.refresh()", "_curses.error: refresh() for a pad requires 6 arguments", ("314",)),
    ("C", "p.refresh()", T + "refresh() for a pad requires 6 arguments", L15),
    ("C", "w.chgat(2, 0, 3, _curses.A_BOLD, 7)", "chgat requires 1 to 4 arguments", ALL),
    # 3.3 input (probe D)
    ("D", "stdscr.getch()", "-> -1", ALL),
    ("D", "_curses.keyname(_curses.KEY_LEFT)", "-> b'KEY_LEFT'", ALL),
    ("D", "_curses.keyname(1)", "-> b'^A'", ALL),
    ("D", "_curses.keyname(-1)", V + "invalid key number", ALL),
    ("D", "_curses.mousemask(_curses.ALL_MOUSE_EVENTS)", "-> (268435455, 0)", ALL),
    ("D", "_curses.getmouse()", E + "getmouse() returned ERR", ALL),
    # 3.3 colours (probe E)
    ("E", "_curses.has_colors()", "-> True", ALL),
    ("E", "_curses.can_change_color()", "-> False", ALL),
    ("E", "(_curses.COLORS, _curses.COLOR_PAIRS)", "-> (8, 64)", ALL),
    ("E", "_curses.has_extended_color_support()", "-> True", ALL),
    ("E", "_curses.pair_content(1)", "-> (1, 2)", ALL),
    ("E", "_curses.color_pair(1)", "-> 256", ALL),
    ("E", "_curses.pair_number(256)", "-> 1", ALL),
    ("E", "_curses.init_pair(99999999, 1, 2)", V + "Color pair is greater than COLOR_PAIRS-1 (63).", ALL),
    ("E", "{i: _curses.color_content(i) for i in range(8)}", "1: (680, 0, 0)", ALL),
    ("D", "_curses.has_key(_curses.KEY_LEFT)", "-> False", ALL),
    ("E", "_curses.get_escdelay()", "-> 1000", ALL),
    ("E", "_curses.get_tabsize()", "-> 8", ALL),
    ("E", "_curses.is_term_resized(24, 80)", "-> False", ALL),
    ("E", "_curses.curs_set(1)", "-> ", ALL),
    # 3.3 panels (probe F)
    ("F", "type(p1).__name__", "-> 'panel'", ALL),
    ("F", "P.top_panel() is p1", "-> True", ALL),
    ("F", "P.bottom_panel() is p1", "-> True", ALL),
    ("F", "p1.above() is None", "-> True", ALL),
    ("F", "p1.below() is None", "-> True", ALL),
    ("F", "p1.hidden()", "-> False", ALL),
    ("F", "p1.window() is w1", "-> True", ALL),
    ("F", "P.new_panel(5)", T + "new_panel() argument must be _curses.window, not int", ALL),
    # 3.4 lane differences
    ("A", "assume_default_colors", "-> False", L13),
    ("A", "assume_default_colors", "-> True", L1415),
    ("A", "'__module__' in _curses.window.__dict__", "-> False", L13),
    ("A", "'__module__' in _curses.window.__dict__", "-> True", L1415),
    ("D", "stdscr.getkey()", "_curses.error: no input", L13),
    ("D", "stdscr.getkey()", "_curses.error: no input", ("314",)),
    ("D", "stdscr.getkey()", "wgetch() (called by getkey()): no input", L15),
    ("D", "stdscr.get_wch()", "wget_wch() (called by get_wch()): no input", L15),
    ("E", "_curses.termattrs()", "-> 2164260608", ("313", "314")),
    ("E", "_curses.termattrs()", "-> -2130706688", L15),
    ("F", "p1.userptr()", "no userptr set", ("313", "314")),
    ("F", "p1.userptr()", "panel_userptr() (called by userptr()) returned NULL", L15),
]


def load(ref, probe, lane):
    rows = {}
    with open("%s/probe_%s-lin-%s.txt" % (ref, probe, lane), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            for sep in (" -> ", " !! "):
                i = line.find(sep)
                if i > 0:
                    rows.setdefault(line[:i], []).append(sep.strip() + " " + line[i + len(sep):])
                    break
    return rows


def main():
    ref = sys.argv[1]
    data = {(p, l): load(ref, p, l) for p in "ABCDEF" for l in ALL}
    ok = {l: 0 for l in ALL}
    miss = {l: 0 for l in ALL}
    for probe, label, want, lanes in CLAIMS:
        for lane in lanes:
            got = data[(probe, lane)].get(label)
            if got is None or not any(want in g for g in got):
                miss[lane] += 1
                print("MISS", lane, probe, label, "want", want, "got", got)
            else:
                ok[lane] += 1
    print("claims ok per lane", ok, "miss per lane", miss)


main()
