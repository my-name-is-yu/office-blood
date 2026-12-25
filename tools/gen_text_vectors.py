#!/usr/bin/env python3
"""Writes text/unicode_vectors_tests.blood: random strings with the answers of ICU 74, an independent
implementation of UAX #9 and UAX #14, to test office.text against.

Usage: gen_text_vectors.py [COUNT [SEED]] > text/unicode_vectors_tests.blood

Needs libicuuc.so.74. Line breaks that Unicode 15.1 changed, next to quotes and U+0020, are not generated, since
the tables are those of 15.0.
"""
import ctypes as C
import random
import sys

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 160
random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 14)
icu = C.CDLL("libicuuc.so.74")
icu.ubrk_open_74.restype = C.c_void_p
icu.ubrk_open_74.argtypes = [C.c_int, C.c_char_p, C.c_void_p, C.c_int32, C.c_void_p]
for name in ("ubrk_next_74", "ubrk_getRuleStatus_74"):
    getattr(icu, name).argtypes = [C.c_void_p]
    getattr(icu, name).restype = C.c_int32
icu.ubrk_close_74.argtypes = [C.c_void_p]
icu.ubidi_open_74.restype = C.c_void_p
icu.ubidi_setPara_74.argtypes = [C.c_void_p, C.c_void_p, C.c_int32, C.c_uint8, C.c_void_p, C.c_void_p]
icu.ubidi_getLevels_74.restype = C.POINTER(C.c_uint8)
icu.ubidi_getLevels_74.argtypes = [C.c_void_p, C.c_void_p]
icu.ubidi_getDirection_74.argtypes = [C.c_void_p]
icu.ubidi_close_74.argtypes = [C.c_void_p]


def utf16(s):
    data = s.encode("utf-16-le")
    offsets, k = [], 0
    for c in s:
        offsets.append(k)
        k += 2 if ord(c) > 0xFFFF else 1
    return C.create_string_buffer(data + b"\0\0"), k, offsets


def line_breaks(s):
    """One digit per character: 0 no break before it, 1 allowed, 2 required."""
    text, n, offsets = utf16(s)
    error = C.c_int(0)
    it = icu.ubrk_open_74(2, b"en", text, n, C.byref(error))
    assert error.value <= 0
    kinds = {}
    while (at := icu.ubrk_next_74(it)) >= 0:
        kinds[at] = "2" if icu.ubrk_getRuleStatus_74(it) >= 100 else "1"
    icu.ubrk_close_74(it)
    return "".join(kinds.get(k, "0") if k else "0" for k in offsets)


REMOVED = {0xAD, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E}


def bidi_levels(s, base):
    """One character per character, from "0" up; "." where the level is up to the implementation."""
    text, n, offsets = utf16(s)
    error = C.c_int(0)
    b = C.c_void_p(icu.ubidi_open_74())
    icu.ubidi_setPara_74(b, text, n, base, None, C.byref(error))
    assert error.value <= 0
    if icu.ubidi_getDirection_74(b) != 2 and any(0x202A <= ord(c) <= 0x2069 or 0x660 <= ord(c) <= 0x669 for c in s):
        # ICU gives all of the text one level when nothing in it needs to be turned around.
        icu.ubidi_close_74(b)
        return None
    levels = icu.ubidi_getLevels_74(b, C.byref(error))
    out = "".join("." if ord(c) in REMOVED else chr(ord("0") + levels[k]) for c, k in zip(s, offsets))
    icu.ubidi_close_74(b)
    return out


def quoted(s):
    return '"' + "".join("\\u{%04X}" % ord(c) for c in s) + '"'


LINE = [ord(c) for c in "aZé0189 -/\t.,:;!?%$()[]{}|+#&"] + [
    0xA0, 0xAD, 0xB0, 0xB4, 0x2010, 0x2013, 0x2014, 0x2019, 0x2026, 0x200B, 0x200D, 0x2060, 0x20AC, 0x2103, 0x300, 0x301,
    0x3000, 0x3001, 0x3002, 0x300C, 0x300D, 0x3005, 0x3042, 0x3041, 0x30FC, 0x30FB, 0x4E00, 0x65E5, 0xFF08, 0xFF09,
    0xFF01, 0xFF05, 0xFF10, 0x5D0, 0x5D1, 0x1100, 0x1161, 0x11A8, 0xAC00, 0xAC01, 0x1F1E6, 0x1F1E7, 0x1F466, 0x1F3FB, 0x261D,
    0xFFFC, 0x0A, 0x0D, 0x2028, 0x0F0B, 0x25A0, 0x2460, 0x2191, 0x2116,
]
BIDI = [ord(c) for c in "ab1 2+-,.:$%!&()[]<>"] + [
    0x5D0, 0x5D1, 0x5D2, 0x627, 0x628, 0x661, 0x662, 0x300, 0x5B0, 0xA0, 0x200E, 0x200F, 0x61C, 0x202A, 0x202B, 0x202C,
    0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0xAD, 0x3008, 0x3009, 0x65E5,
]


def line_case():
    while True:
        s = "".join(chr(random.choice(LINE)) for _ in range(random.randint(2, 14)))
        changed = any(a in " \u200b" and b in "\u2019.,:;" or a in "\u2019" and b in " \u200b" for a, b in zip(s, s[1:]))
        if not changed:
            return s


print("/// Data made by tools/gen_text_vectors.py. Do not edit.")
print("namespace office.text")
print("\npriv const LINE_VECTORS: [str; %d] = [" % (COUNT * 2))
for _ in range(COUNT):
    s = line_case()
    print(f"    {quoted(s)}, \"{line_breaks(s)}\",")
print("]")
print("\n/// The text, the levels in a left-to-right paragraph and those in a right-to-left one.")
print("priv const BIDI_VECTORS: [str; %d] = [" % (COUNT * 3))
made = 0
while made < COUNT:
    s = "".join(chr(random.choice(BIDI)) for _ in range(random.randint(2, 16)))
    # Levels at the end of a line are not the paragraph's business.
    s += "a" if ord(s[-1]) in {0x20, 0x2066, 0x2067, 0x2068, 0x2069} | REMOVED else ""
    ltr, rtl = bidi_levels(s, 0), bidi_levels(s, 1)
    if ltr and rtl:
        print(f"    {quoted(s)}, \"{ltr}\", \"{rtl}\",")
        made += 1
print("]")
print('''
test "line breaks agree with ICU" {
    let out: Vec<LineBreak> = []
    let wrong = ""
    for i in 0..LINE_VECTORS.len() / 2 {
        let text = LINE_VECTORS[i * 2].clone()
        unicode_break_opportunities(text, mut out)
        let got = ""
        let at: u64 = 0
        while at < text.len() {
            got.push(match out[at] { .No => "0", .Allowed => "1", .Required => "2" })
            at += std.text.decode_char(text, at).len
        }
        assert out.len() == text.len()
        if got != LINE_VECTORS[i * 2 + 1] { wrong.push("$i: $got not ${LINE_VECTORS[i * 2 + 1]}\n") }
    }
    std.r#test.assert_eq("line breaks: $wrong", wrong, "")
}

test "bidirectional levels agree with ICU" {
    let b = Bidi.new()
    let wrong = ""
    for i in 0..BIDI_VECTORS.len() / 3 {
        let text = BIDI_VECTORS[i * 3].clone()
        for base in [0u8, 1u8] {
            b.resolve(text, base)
            let got = std.bytes.Bytes.new()
            let at: u64 = 0
            while at < text.len() {
                got.push_byte(if is_removed(char_info(std.text.decode_char(text, at).c).bidi_class()) { '.' } else { '0' + b.levels[at] })
                at += std.text.decode_char(text, at).len
            }
            let (seen, right) = (got.to_str()?, BIDI_VECTORS[i * 3 + 1 + base.to_u64()].clone())
            if seen != right { wrong.push("$i base $base: $seen not $right\n") }
        }
    }
    std.r#test.assert_eq("levels: $wrong", wrong, "")
}''')
