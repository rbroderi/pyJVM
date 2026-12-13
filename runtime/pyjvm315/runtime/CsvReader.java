// SPDX-License-Identifier: GPL-3.0-or-later WITH AdditionRef-pyJVM-Linking-Exception
package pyjvm315.runtime;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * The {@code _csv.reader} object: CPython's parser state machine ({@code parse_process_char}), state for state. The parser
 * keeps its state in the reader object (not in locals), so an input iterator that calls back into the same reader sees what
 * CPython shows.
 */
final class CsvReader {
    private CsvReader() {}

    static final int EOL = -2;

    private static final int START_RECORD = 0, START_FIELD = 1, ESCAPED_CHAR = 2, IN_FIELD = 3, IN_QUOTED_FIELD = 4,
        ESCAPE_IN_QUOTED_FIELD = 5, QUOTE_IN_QUOTED_FIELD = 6, EAT_CRNL = 7, AFTER_ESCAPED_CRNL = 8;

    static final class Rd {
        CsvModule.State st;
        Object input;
        Object dialectObj;
        CsvDialect.D d;
        ArrayList<Object> fields;
        int state;
        final StringBuilder field = new StringBuilder();
        /** The length of the current field in code points. */
        long fieldLen;
        boolean unquotedField;
        long lineNum;
    }

    static Rd state(Object self) { return NativeTypes.state(self, Rd.class, "_csv.reader"); }

    /** {@code csv_reader}. */
    static Object reader(CsvModule.State st, List<Object> args, Map<Object, Object> kw) {
        Rd r = new Rd();
        r.st = st;
        parseReset(r);
        List<Object> a = CsvModule.unpack("reader", 1, 2, args);
        r.input = PyRuntime.iter(a.get(0));
        Object dialect = CsvModule.callDialect(st, a.size() > 1 ? a.get(1) : CsvDialect.ABSENT, kw);
        r.dialectObj = dialect;
        r.d = CsvModule.dialectState(dialect);
        return NativeTypes.newInstance(st.readerC, r);
    }

    private static void parseReset(Rd r) {
        r.fields = new ArrayList<>();
        r.field.setLength(0);
        r.fieldLen = 0;
        r.state = START_RECORD;
        r.unquotedField = false;
    }

    public static Object iter(Object self) {
        state(self);
        return self;
    }

    /** {@code Reader_iternext}. */
    public static Object next(Object self) {
        Rd r = state(self);
        parseReset(r);
        do {
            Object line = PyRuntime.iterStep(r.input);
            if (line == PyRuntime.ITER_END) {
                if (r.fieldLen != 0 || r.state == IN_QUOTED_FIELD) {
                    if (r.d.strict) throw r.st.error("unexpected end of data");
                    saveField(r);
                    break;
                }
                throw new PyException("StopIteration", null);
            }
            if (!(NativeSubclass.unwrap(line) instanceof String s)) {
                throw r.st.error("iterator should return strings, not " + PyRuntime.typeName(line) + " (the file should be opened in text mode)");
            }
            reentered(r);
            r.lineNum++;
            for (int i = 0; i < s.length(); ) {
                int c = s.codePointAt(i);
                i += Character.charCount(c);
                processChar(r, c);
            }
            processChar(r, EOL);
        } while (r.state != START_RECORD);
        reentered(r);
        ArrayList<Object> fields = r.fields;
        r.fields = null;
        return fields;
    }

    /** The input iterator called back into this reader and it finished a row: the outer call has lost its field list. */
    private static void reentered(Rd r) {
        if (r.fields == null) throw r.st.error("iterator has already advanced the reader");
    }

    private static void saveField(Rd r) {
        int quoting = r.d.quoting;
        Object value;
        if (r.unquotedField && r.fieldLen == 0 && (quoting == CsvDialect.QUOTE_NOTNULL || quoting == CsvDialect.QUOTE_STRINGS)) {
            value = null;
        } else {
            String text = r.field.toString();
            if (r.unquotedField && r.fieldLen != 0 && (quoting == CsvDialect.QUOTE_NONNUMERIC || quoting == CsvDialect.QUOTE_STRINGS)) {
                value = parseFloat(text);
            } else {
                value = text;
            }
            r.fieldLen = 0;
            r.field.setLength(0);
        }
        reentered(r);
        r.fields.add(value);
    }

    /** {@code PyFloat_FromString(field)}: the text's Unicode digits and spaces count as in {@code float(str)}. */
    private static Object parseFloat(String text) {
        byte[] raw = new byte[text.length()];
        for (int i = 0; i < raw.length; i++) {
            char ch = text.charAt(i);
            if (ch < 128) raw[i] = (byte) ch;
            else if (Character.isDigit(ch)) raw[i] = (byte) ('0' + Character.digit(ch, 10));
            else if (Character.isWhitespace(ch) || Character.isSpaceChar(ch)) raw[i] = ' ';
            else raw[i] = '?';
        }
        return FloatText.parse(raw, text);
    }

    private static void addChar(Rd r, int c) {
        long limit = r.st.fieldLimit;
        if (r.fieldLen >= limit) throw r.st.error("field larger than field limit (" + limit + ")");
        r.field.appendCodePoint(c);
        r.fieldLen++;
    }

    private static void endOfLine(Rd r, int c) {
        saveField(r);
        r.state = c == EOL ? START_RECORD : EAT_CRNL;
    }

    /** {@code parse_process_char}. */
    private static void processChar(Rd r, int c) {
        CsvDialect.D d = r.d;
        switch (r.state) {
            case START_RECORD:
                if (c == EOL) return;
                if (c == '\n' || c == '\r') {
                    r.state = EAT_CRNL;
                    return;
                }
                r.state = START_FIELD;
                startField(r, d, c);
                return;
            case START_FIELD:
                startField(r, d, c);
                return;
            case ESCAPED_CHAR:
                if (c == '\n' || c == '\r') {
                    addChar(r, c);
                    r.state = AFTER_ESCAPED_CRNL;
                    return;
                }
                addChar(r, c == EOL ? '\n' : c);
                r.state = IN_FIELD;
                return;
            case AFTER_ESCAPED_CRNL:
                if (c == EOL) return;
                inField(r, d, c);
                return;
            case IN_FIELD:
                inField(r, d, c);
                return;
            case IN_QUOTED_FIELD:
                if (c == EOL) return;
                if (c == d.escapechar) {
                    r.state = ESCAPE_IN_QUOTED_FIELD;
                } else if (c == d.quotechar && d.quoting != CsvDialect.QUOTE_NONE) {
                    r.state = d.doublequote ? QUOTE_IN_QUOTED_FIELD : IN_FIELD;
                } else {
                    addChar(r, c);
                }
                return;
            case ESCAPE_IN_QUOTED_FIELD:
                addChar(r, c == EOL ? '\n' : c);
                r.state = IN_QUOTED_FIELD;
                return;
            case QUOTE_IN_QUOTED_FIELD:
                quoteInQuotedField(r, d, c);
                return;
            case EAT_CRNL:
                if (c == '\n' || c == '\r') return;
                if (c == EOL) {
                    r.state = START_RECORD;
                    return;
                }
                throw r.st.error("new-line character seen in unquoted field - do you need to open the file with newline=''?");
            default:
                throw new IllegalStateException("csv parser state " + r.state);
        }
    }

    private static void startField(Rd r, CsvDialect.D d, int c) {
        r.unquotedField = true;
        if (c == '\n' || c == '\r' || c == EOL) {
            endOfLine(r, c);
        } else if (c == d.quotechar && d.quoting != CsvDialect.QUOTE_NONE) {
            r.unquotedField = false;
            r.state = IN_QUOTED_FIELD;
        } else if (c == d.escapechar) {
            r.state = ESCAPED_CHAR;
        } else if (c == ' ' && d.skipinitialspace) {
            // ignore spaces at the start of a field
        } else if (c == d.delimiter) {
            saveField(r);
        } else {
            addChar(r, c);
            r.state = IN_FIELD;
        }
    }

    private static void inField(Rd r, CsvDialect.D d, int c) {
        if (c == '\n' || c == '\r' || c == EOL) {
            endOfLine(r, c);
        } else if (c == d.escapechar) {
            r.state = ESCAPED_CHAR;
        } else if (c == d.delimiter) {
            saveField(r);
            r.state = START_FIELD;
        } else {
            addChar(r, c);
        }
    }

    private static void quoteInQuotedField(Rd r, CsvDialect.D d, int c) {
        if (d.quoting != CsvDialect.QUOTE_NONE && c == d.quotechar) {
            addChar(r, c);
            r.state = IN_QUOTED_FIELD;
        } else if (c == d.delimiter) {
            saveField(r);
            r.state = START_FIELD;
        } else if (c == '\n' || c == '\r' || c == EOL) {
            endOfLine(r, c);
        } else if (!d.strict) {
            addChar(r, c);
            r.state = IN_FIELD;
        } else {
            throw r.st.error("'" + new String(Character.toChars(d.delimiter)) + "' expected after '" + new String(Character.toChars(d.quotechar)) + "'");
        }
    }
}
