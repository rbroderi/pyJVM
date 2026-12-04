# N6 curses probe E: colours, modes, terminal functions (ticket 6: the 55 module functions).
# Case shape of plan 2.2. TERM=xterm on a 24x80 pty: has_colors, 8 colours, cannot change colours.
import os
print(os.name)
if os.name == "posix":
    from probe_util import *
    begin()
    try:
        import curses, _curses, io
        NS.update(curses=curses, _curses=_curses, io=io)

        def rows(title, stmts):
            section(title)
            for s in stmts:
                x(s)

        x("stdscr = _curses.initscr()")
        rows("E1 colours before start_color", [
            "_curses.has_colors()", "_curses.can_change_color()", "_curses.has_extended_color_support()", "_curses.color_pair(1)", "_curses.color_pair(0)", "_curses.pair_number(256)",
            "_curses.pair_content(1)", "_curses.color_content(1)", "_curses.init_pair(1, 1, 2)", "_curses.init_color(1, 0, 0, 0)", "_curses.use_default_colors()",
            "[hasattr(_curses, n) for n in ('COLORS', 'COLOR_PAIRS')]",
        ] + (["_curses.assume_default_colors(-1, -1)"] if hasattr(_curses, "assume_default_colors") else []))
        rows("E2 start_color and pairs", [
            "_curses.start_color()", "(_curses.COLORS, _curses.COLOR_PAIRS)", "_curses.start_color()", "_curses.has_colors()", "_curses.can_change_color()", "_curses.has_extended_color_support()",
            "_curses.init_pair(1, 1, 2)", "_curses.pair_content(1)", "_curses.color_pair(1)", "_curses.pair_number(256)", "_curses.color_pair(0)", "_curses.color_pair(63)", "_curses.color_pair(64)",
            "_curses.color_pair(255)", "_curses.color_pair(256)", "_curses.color_pair(-1)", "_curses.color_pair(2**20)", "_curses.color_pair(2**31)", "_curses.color_pair(2**40)", "_curses.color_pair('a')",
            "_curses.color_pair()", "_curses.color_pair(1, 2)", "_curses.pair_number(0)", "_curses.pair_number(256 | _curses.A_BOLD)", "_curses.pair_number(2**20)", "_curses.pair_number(-1)",
            "_curses.pair_number('a')", "_curses.pair_number(2**40)",
            "_curses.init_pair(99999999, 1, 2)", "_curses.init_pair(64, 1, 2)", "_curses.init_pair(63, 1, 2)", "_curses.pair_content(63)", "_curses.init_pair(0, 1, 2)", "_curses.init_pair(-1, 1, 2)",
            "_curses.init_pair(1, -2, 2)", "_curses.init_pair(1, 8, 2)", "_curses.init_pair(1, 100, 2)", "_curses.init_pair(1, 1, 8)", "_curses.init_pair(1, 1, -2)", "_curses.init_pair(1, -1, -1)",
            "_curses.init_pair(1, 1)", "_curses.init_pair(1)", "_curses.init_pair('a', 1, 1)", "_curses.init_pair(1, 2**40, 1)", "_curses.init_pair(2**40, 1, 1)", "_curses.init_pair(1, 1, 1, 1)",
            "_curses.pair_content(0)", "_curses.pair_content(64)", "_curses.pair_content(-1)", "_curses.pair_content(99999999)", "_curses.pair_content(2**40)", "_curses.pair_content('a')",
            "_curses.pair_content()", "_curses.pair_content(1, 2)", "_curses.pair_content(5)",
            "_curses.use_default_colors()", "_curses.init_pair(1, -1, -1)", "_curses.pair_content(1)", "_curses.init_pair(2, -1, 3)", "_curses.pair_content(2)", "_curses.init_pair(3, 4, -1)", "_curses.pair_content(3)",
            "_curses.init_pair(4, -2, 1)", "_curses.use_default_colors(1)",
        ] + (["_curses.assume_default_colors(7, 0)", "_curses.pair_content(0)", "_curses.assume_default_colors(-1, -1)", "_curses.pair_content(0)", "_curses.assume_default_colors(100, 100)",
              "_curses.assume_default_colors(-2, 0)", "_curses.assume_default_colors(0, -2)", "_curses.assume_default_colors(1)", "_curses.assume_default_colors('a', 1)", "_curses.assume_default_colors(2**40, 1)"]
             if hasattr(_curses, "assume_default_colors") else []))
        rows("E3 colour content", [
            "{i: _curses.color_content(i) for i in range(8)}", "_curses.color_content(8)", "_curses.color_content(-1)", "_curses.color_content(99999999)", "_curses.color_content(2**40)",
            "_curses.color_content('a')", "_curses.color_content()", "_curses.color_content(1, 2)", "_curses.init_color(1, 1000, 0, 0)", "_curses.init_color(1, 0, 0, 0)", "_curses.init_color(1, 1001, 0, 0)",
            "_curses.init_color(1, -1, 0, 0)", "_curses.init_color(8, 0, 0, 0)", "_curses.init_color(-1, 0, 0, 0)", "_curses.init_color(1, 0, 0)", "_curses.init_color(1, 'a', 0, 0)", "_curses.init_color(1, 2**40, 0, 0)",
            "_curses.init_color(2**40, 0, 0, 0)", "_curses.init_color(1, 1, 2, 3, 4)",
            "stdscr.addstr(5, 0, 'col', _curses.color_pair(1))", "stdscr.inch(5, 0) & _curses.A_COLOR == _curses.color_pair(1)", "stdscr.chgat(5, 0, 3, _curses.color_pair(2))", "stdscr.inch(5, 0) & _curses.A_COLOR == _curses.color_pair(2)",
            "stdscr.attron(_curses.color_pair(3))", "stdscr.addstr(6, 0, 'x')", "stdscr.inch(6, 0) & _curses.A_COLOR == _curses.color_pair(3)", "stdscr.attroff(_curses.color_pair(3))", "stdscr.bkgd(' ', _curses.color_pair(1))",
            "stdscr.getbkgd() & _curses.A_COLOR == _curses.color_pair(1)",
        ])
        rows("E4 mode functions and their flag forms", [
            "_curses.cbreak()", "_curses.cbreak(True)", "_curses.cbreak(False)", "_curses.cbreak(0)", "_curses.cbreak(1)", "_curses.cbreak(1, 2)", "_curses.cbreak('a')", "_curses.cbreak(None)", "_curses.cbreak(-1)",
            "_curses.nocbreak()", "_curses.nocbreak(1)", "_curses.echo()", "_curses.echo(False)", "_curses.echo(True)", "_curses.echo(1, 2)", "_curses.echo('a')", "_curses.noecho()", "_curses.noecho(1)",
            "_curses.nl()", "_curses.nl(False)", "_curses.nl(True)", "_curses.nl(1, 2)", "_curses.nonl()", "_curses.nonl(1)", "_curses.raw()", "_curses.raw(False)", "_curses.raw(True)", "_curses.raw('a')", "_curses.noraw()",
            "_curses.noraw(1)", "_curses.qiflush()", "_curses.qiflush(False)", "_curses.qiflush(True)", "_curses.qiflush(1, 2)", "_curses.noqiflush()", "_curses.noqiflush(1)",
            "_curses.intrflush(True)", "_curses.intrflush(False)", "_curses.intrflush()", "_curses.intrflush(1, 2)", "_curses.intrflush('a')", "_curses.meta(True)", "_curses.meta(False)", "_curses.meta()", "_curses.meta('a')",
            "_curses.meta(1, 2)", "_curses.curs_set(0)", "_curses.curs_set(1)", "_curses.curs_set(2)", "_curses.curs_set(3)", "_curses.curs_set(-1)", "_curses.curs_set(1)", "_curses.curs_set('a')", "_curses.curs_set()",
            "_curses.curs_set(2**40)", "_curses.curs_set(1, 2)",
            "_curses.has_ic()", "_curses.has_il()", "_curses.has_ic(1)", "_curses.baudrate()", "_curses.baudrate(1)", "_curses.erasechar()", "_curses.killchar()", "_curses.erasechar(1)", "_curses.killchar(1)",
            "type(_curses.erasechar()).__name__", "_curses.longname()", "_curses.termname()", "_curses.longname(1)", "_curses.termname(1)", "_curses.termattrs()", "type(_curses.termattrs()).__name__", "_curses.termattrs(1)",
            "_curses.termattrs() & _curses.A_BOLD != 0", "_curses.termattrs() & _curses.A_UNDERLINE != 0",
        ])
        rows("E5 saved modes, beeps, delays", [
            "_curses.def_prog_mode()", "_curses.reset_prog_mode()", "_curses.def_shell_mode()", "_curses.reset_shell_mode()", "_curses.savetty()", "_curses.resetty()", "_curses.def_prog_mode(1)",
            "_curses.reset_prog_mode(1)", "_curses.def_shell_mode(1)", "_curses.reset_shell_mode(1)", "_curses.savetty(1)", "_curses.resetty(1)",
            "_curses.beep()", "_curses.flash()", "_curses.beep(1)", "_curses.flash(1)", "_curses.delay_output(1)", "_curses.delay_output(0)", "_curses.delay_output(-1)", "_curses.delay_output('a')", "_curses.delay_output()",
            "_curses.delay_output(2**40)", "_curses.napms(1)", "_curses.napms(0)", "_curses.napms(-1)", "_curses.napms('a')", "_curses.napms()", "_curses.napms(2**40)", "_curses.napms(1, 2)",
            "_curses.doupdate()", "_curses.endwin()", "_curses.isendwin()", "_curses.reset_shell_mode()", "_curses.reset_prog_mode()", "_curses.isendwin()", "stdscr.refresh()", "_curses.isendwin()",
        ])
        rows("E6 getsyx setsyx", [
            "stdscr.move(3, 4)", "_curses.getsyx()", "stdscr.refresh()", "_curses.getsyx()", "_curses.setsyx(5, 6)", "_curses.getsyx()", "stdscr.getyx()", "_curses.setsyx(-1, -1)", "_curses.getsyx()",
            "stdscr.leaveok(True)", "_curses.getsyx()", "stdscr.leaveok(False)", "_curses.getsyx()", "_curses.setsyx(100, 100)", "_curses.getsyx()", "_curses.setsyx(1)", "_curses.setsyx()", "_curses.setsyx('a', 1)",
            "_curses.setsyx(2**40, 1)", "_curses.getsyx(1)", "_curses.setsyx(1, 2, 3)",
        ])
        rows("E7 escdelay tabsize resize", [
            "_curses.get_escdelay()", "_curses.set_escdelay(50)", "_curses.get_escdelay()", "_curses.set_escdelay(0)", "_curses.set_escdelay(-1)", "_curses.set_escdelay(2**40)", "_curses.set_escdelay('a')",
            "_curses.set_escdelay()", "_curses.get_escdelay(1)", "_curses.set_escdelay(1000)", "_curses.get_escdelay()",
            "_curses.get_tabsize()", "_curses.set_tabsize(4)", "_curses.get_tabsize()", "_curses.set_tabsize(0)", "_curses.set_tabsize(-1)", "_curses.set_tabsize(2**40)", "_curses.set_tabsize('a')", "_curses.set_tabsize()",
            "_curses.get_tabsize(1)", "stdscr.addstr(8, 0, '\\tx')", "stdscr.getyx()", "_curses.set_tabsize(8)", "_curses.get_tabsize()",
            "_curses.is_term_resized(24, 80)", "_curses.is_term_resized(25, 80)", "_curses.is_term_resized(24, 81)", "_curses.is_term_resized(0, 0)", "_curses.is_term_resized(-1, -1)", "_curses.is_term_resized('a', 1)",
            "_curses.is_term_resized(1)", "_curses.is_term_resized(2**40, 1)", "_curses.is_term_resized()",
            "_curses.resize_term(30, 100)", "(_curses.LINES, _curses.COLS)", "stdscr.getmaxyx()", "_curses.is_term_resized(30, 100)", "_curses.is_term_resized(24, 80)", "(curses.LINES, curses.COLS)",
            "_curses.resizeterm(20, 60)", "(_curses.LINES, _curses.COLS)", "stdscr.getmaxyx()", "(curses.LINES, curses.COLS)", "_curses.resizeterm(24, 80)", "(_curses.LINES, _curses.COLS)", "stdscr.getmaxyx()",
            "_curses.resize_term(24, 80)", "_curses.resize_term(0, 0)", "_curses.resizeterm(0, 0)", "_curses.resize_term(-1, 5)", "_curses.resizeterm(5, -1)", "_curses.resize_term(1)", "_curses.resizeterm()", "_curses.resize_term('a', 1)",
            "_curses.resizeterm(2**40, 1)", "(_curses.LINES, _curses.COLS)", "_curses.update_lines_cols()", "(_curses.LINES, _curses.COLS)", "_curses.update_lines_cols(1)",
            "_curses.resize_term(10, 20)", "stdscr.getmaxyx()", "w = _curses.newwin(5, 5)", "w.getmaxyx()", "_curses.resize_term(24, 80)", "w.getmaxyx()", "stdscr.getmaxyx()",
        ])
        rows("E8 getwin putwin round trip", [
            "w = _curses.newwin(4, 12, 1, 2)", "w.addstr(0, 0, 'abc', _curses.A_BOLD)", "w.addstr(1, 0, 'x\\u00e9\\u4e2d')", "w.addch(2, 0, _curses.ACS_ULCORNER)", "w.move(3, 5)",
            "bio = io.BytesIO()", "w.putwin(bio)", "len(bio.getvalue()) > 0", "c = _curses.getwin(io.BytesIO(bio.getvalue()))", "c.getmaxyx()", "c.getbegyx()", "c.getyx()",
            "[c.instr(y, 0, 12) for y in range(4)] == [w.instr(y, 0, 12) for y in range(4)]", "c.inch(0, 0) == w.inch(0, 0)", "c.inch(2, 0) == w.inch(2, 0)", "c.encoding", "type(c) is type(w)",
            "c.addstr(0, 0, 'zz')", "c.instr(0, 0, 3)", "w.instr(0, 0, 3)", "c.refresh()", "w.refresh()",
        ])
        rows("E9 filter use_env", [
            "_curses.use_env(False)", "_curses.use_env(True)", "_curses.use_env()", "_curses.use_env('a')", "_curses.use_env(1, 2)", "_curses.filter()", "_curses.filter(1)",
            "_curses.endwin()", "_curses.isendwin()",
        ])
    finally:
        end()
else:
    from probe_util import winrows
    winrows()
