# SPDX-License-Identifier: GPL-3.0-or-later
# _lzma filter specifiers and chains (plan q2g2 G2-11): the properties of _encode_filter_properties and
# _decode_filter_properties, the specifier errors (CPython's texts), and liblzma's checks of a chain and of each
# filter's options, for FORMAT_XZ, FORMAT_ALONE and FORMAT_RAW, encoder and decoder.
import _lzma
from _lzma import LZMACompressor, LZMADecompressor, _decode_filter_properties as dec, _encode_filter_properties as enc

L1, L2, DELTA, X86 = _lzma.FILTER_LZMA1, _lzma.FILTER_LZMA2, _lzma.FILTER_DELTA, _lzma.FILTER_X86
BCJ = [_lzma.FILTER_X86, _lzma.FILTER_POWERPC, _lzma.FILTER_IA64, _lzma.FILTER_ARM, _lzma.FILTER_ARMTHUMB, _lzma.FILTER_SPARC]


def t(f, *a, **k):
    try:
        r = f(*a, **k)
        print(repr(r) if not isinstance(r, (LZMACompressor, LZMADecompressor)) else 'ok')
    except BaseException as e:
        print(type(e).__name__, e)


# properties
for spec in [{'id': L1}, {'id': L1, 'preset': 9 | _lzma.PRESET_EXTREME}, {'id': L1, 'dict_size': 1}, {'id': L1, 'lc': 0, 'lp': 4, 'pb': 4},
             {'id': L1, 'lc': 5}, {'id': L1, 'lc': 4, 'lp': 1}, {'id': L1, 'pb': 5},
             {'id': L2}, {'id': L2, 'lc': 9}, {'id': DELTA}, {'id': DELTA, 'dist': 256}, {'id': DELTA, 'dist': 0}, {'id': DELTA, 'dist': 257},
             {'id': X86}, {'id': X86, 'start_offset': 0x40}, {'id': _lzma.FILTER_IA64, 'start_offset': 1},
             {'id': _lzma.FILTER_SPARC, 'start_offset': 0xFFFFFFFF}, {'id': 10}, {'id': 11}, {'id': 0x100}, {}, {'id': L2, 'preset': 10}]:
    t(enc, spec)
for d in [0, 1, 4095, 4096, 4097, 6144, 8191, 8192, 12288, 1 << 20, (1 << 20) + 1, 3 << 29, (3 << 29) + 1, 1 << 31, 0xFFFFFFFF]:
    t(enc, {'id': L2, 'dict_size': d})
    t(dec, L2, enc({'id': L2, 'dict_size': d}))
# (ID 11, RISC-V, is left out: liblzma 5.6+ decodes its properties, older ones refuse it, so CPython differs by build)
for fid, props in [(DELTA, b'\x05'), (DELTA, b'\xff'), (DELTA, b''), (DELTA, b'\x00\x00'),
                   (L1, b']\x00\x00\x80\x00'), (L1, b']\x00\x00'), (L1, b'\xe1\x00\x00\x00\x00'), (L1, b'\xe0\x00\x00\x00\x00'),
                   (L1, bytes([4 * 9 + 1]) + b'\x00' * 4), (L1, b'\x00' * 5),
                   (L2, b'\x00'), (L2, b'\x13'), (L2, b'\x27'), (L2, b'\x28'), (L2, b'\x29'), (L2, b'\x40'), (L2, b''),
                   (X86, b''), (X86, b'@\x00\x00\x00'), (X86, b'\x00' * 4), (X86, b'\x01\x02\x03'), (_lzma.FILTER_ARM, b'\x04\x00\x00\x00'),
                   (10, b''), (0x100, b''), (L2, bytearray(b'\x01')), (L2, memoryview(b'\x02'))]:
    t(dec, fid, props)
t(dec, X86, {})
t(dec, -1, b'')
t(dec, 2 ** 64, b'')
t(dec, 'a', b'')

# specifier errors
for filters in [['zz'], 'zz', {}, 3, [3], [None], [{}], [{'xyzzy': 1}], [{'id': 98765}], [{'id': -1}], [{'id': 2 ** 64}],
                [{'id': 'x'}], [{'id': L2, 'foo': 1}], [{'id': DELTA, 'foo': 1}], [{'id': X86, 'foo': 1}],
                [{'id': L2, 'preset': 10}], [{'id': L2, 'preset': 'a'}], [{'id': L2, 'preset': -1}], [{'id': L2, 'lc': -1}],
                [{'id': L2, 'lc': 2 ** 32}], [{'id': L2, 'lc': 'a'}], [{'id': L2, 'mf': -1}], [{'id': L2, 'mode': 2 ** 40}],
                [{'id': DELTA, 'dist': 'x'}], [{'id': X86, 'start_offset': -1}], [{'id': L2, 1: 2}],
                [{'id': X86}] * 5, (({'id': L2, 'preset': 1},)), [{'id': L2, 'preset': 1}]]:
    t(LZMACompressor, filters=filters)

# liblzma's checks of the options (encoder)
for spec in [{'lc': 4, 'lp': 1}, {'lc': 5}, {'lp': 5}, {'pb': 5}, {'lc': 4, 'lp': 0}, {'dict_size': 100}, {'dict_size': 4095},
             {'dict_size': 4096}, {'dict_size': (3 << 29) + 1}, {'nice_len': 1}, {'nice_len': 300}, {'nice_len': 273},
             {'mode': 0}, {'mode': 7}, {'mf': 7}, {'mf': 0}, {'depth': 0}, {'depth': 2 ** 32 - 1}]:
    t(LZMACompressor, filters=[dict(spec, id=L2, preset=1)])
    t(LZMACompressor, _lzma.FORMAT_RAW, filters=[dict(spec, id=L1, preset=1)])
for fid in BCJ:
    for so in (0, 1, 2, 4, 16, 0x100):
        print(fid, so, end=' ')
        t(LZMACompressor, filters=[{'id': fid, 'start_offset': so}, {'id': L2, 'preset': 1}])
for dist in (0, 1, 256, 257):
    t(LZMACompressor, filters=[{'id': DELTA, 'dist': dist}, {'id': L2, 'preset': 1}])

# chains, per format
for chain in [[], [{'id': L2}, {'id': L2}], [{'id': L2}, {'id': DELTA}], [{'id': DELTA}], [{'id': X86}], [{'id': L1}],
              [{'id': DELTA}, {'id': L1}], [{'id': X86}, {'id': X86}, {'id': X86}, {'id': L2, 'preset': 1}],
              [{'id': DELTA}, {'id': X86}, {'id': DELTA}, {'id': L2, 'preset': 1}]]:
    t(LZMACompressor, filters=chain)
    t(LZMACompressor, _lzma.FORMAT_ALONE, filters=chain)
    t(LZMACompressor, _lzma.FORMAT_RAW, filters=chain)
    t(LZMADecompressor, _lzma.FORMAT_RAW, filters=chain)
t(LZMACompressor, _lzma.FORMAT_ALONE, filters=[{'id': L1, 'dict_size': 1}])
t(LZMACompressor, _lzma.FORMAT_ALONE, filters=[{'id': L1, 'lc': 4, 'lp': 1}])
t(LZMACompressor, _lzma.FORMAT_ALONE, filters=[{'id': L1, 'preset': 9 | _lzma.PRESET_EXTREME, 'dict_size': 1 << 16}])

# presets and checks (FORMAT_XZ checks the preset, then the check ID, then LZMA1, then the check's support)
for kw in [{'preset': 10}, {'preset': 0x40}, {'preset': 9 | _lzma.PRESET_EXTREME | 0x40}, {'preset': -1}, {'preset': 2 ** 32},
           {'preset': 'asdf'}, {'check': 3}, {'check': 16}, {'check': -2}, {'check': 15}, {'check': 3, 'preset': 10},
           {'check': 16, 'filters': [{'id': L1}]}, {'check': 3, 'filters': [{'id': L1}]}, {'check': 3, 'filters': [{'id': DELTA}]},
           {'check': 3, 'filters': [{'id': L2, 'lc': 5}]}, {'filters': [{'id': L1}, {'id': L2}]}]:
    t(LZMACompressor, **kw)
for kw in [{'preset': 10}, {'preset': 9 | _lzma.PRESET_EXTREME | 0x40}, {'preset': 0}, {'check': 0}, {'check': 1}]:
    t(LZMACompressor, _lzma.FORMAT_ALONE, **kw)

# the raw decoder ignores the encoder options and accepts any dictionary size, but checks the chain
for spec in [{'mf': 99}, {'mode': 9}, {'nice_len': 0}, {'dict_size': 100}, {'dict_size': 0}, {'lc': 4, 'lp': 1}, {'pb': 5}]:
    t(LZMADecompressor, _lzma.FORMAT_RAW, filters=[dict(spec, id=L2)])
    t(LZMADecompressor, _lzma.FORMAT_RAW, filters=[dict(spec, id=L1)])
t(LZMADecompressor, _lzma.FORMAT_RAW, filters=[{'id': _lzma.FILTER_IA64, 'start_offset': 1}, {'id': L2}])
t(LZMADecompressor, _lzma.FORMAT_RAW, filters=[{'id': DELTA, 'dist': 0}, {'id': L2}])
c = LZMACompressor(_lzma.FORMAT_RAW, filters=[{'id': L2, 'preset': 1}])
raw = c.compress(b'abc' * 50) + c.flush()
print(LZMADecompressor(_lzma.FORMAT_RAW, filters=[{'id': L2, 'dict_size': 100}]).decompress(raw) == b'abc' * 50)
