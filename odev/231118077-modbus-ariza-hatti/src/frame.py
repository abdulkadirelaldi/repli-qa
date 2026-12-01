"""Modbus RTU çerçeve katmanı: kullanıcının yapıştırdığı hex baytları bulur, CRC'yi doğrular,
exception cevabını çözer. Tamamen deterministiktir; LLM'e hiç gitmeden kesin teşhis koyar.

    >>> analyze("01 83 02 c0 f1")["clip_id"]
    'EXC_ILLEGAL_ADDR_01'
"""

import re

EXCEPTION_NAMES = {
    0x01: "Illegal Function",
    0x02: "Illegal Data Address",
    0x03: "Illegal Data Value",
    0x04: "Server Device Failure",
    0x05: "Acknowledge",
    0x06: "Server Device Busy",
    0x08: "Memory Parity Error",
    0x0A: "Gateway Path Unavailable",
    0x0B: "Gateway Target Failed To Respond",
}
EXCEPTION_CLIPS = {
    0x01: "EXC_ILLEGAL_FUNC_01",
    0x02: "EXC_ILLEGAL_ADDR_01",
    0x03: "EXC_ILLEGAL_ADDR_01",
    0x04: "EXC_SLAVE_FAIL_01",
    0x06: "EXC_SLAVE_FAIL_01",
}
MIN_BYTES = 4  # adres + fonksiyon + 2 bayt CRC: en kısa anlamlı RTU çerçevesi

_HEX_BYTE = re.compile(r"^(?:0x)?([0-9a-f]{2})$")
_HEX_BLOB = re.compile(r"^(?:0x)?((?:[0-9a-f]{2}){4,})$")


def crc16(data: bytes) -> int:
    """Modbus CRC-16 (polinom 0xA001, başlangıç 0xFFFF). Hatta önce düşük bayt gider."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def extract_frame(q_norm: str) -> bytes | None:
    """Normalize edilmiş metinden en uzun ardışık hex bayt dizisini çıkarır.

    Türkçe'de "de", "be", "ad" gibi kelimeler de hex gibi görünür; bu yüzden en az 4 bayt
    ve baytların en az yarısında rakam şartı aranır.
    """
    best: list[int] = []
    run: list[int] = []
    digit_ok = lambda bs: sum(any(c.isdigit() for c in f"{b:02x}") for b in bs) * 2 >= len(bs)
    for tok in q_norm.split() + [""]:
        m = _HEX_BYTE.match(tok)
        blob = None if m else _HEX_BLOB.match(tok)
        if m:
            run.append(int(m.group(1), 16))
            continue
        if blob and not run:
            cand = list(bytes.fromhex(blob.group(1)))
            if len(cand) > len(best) and digit_ok(cand):
                best = cand
            continue
        if len(run) > len(best) and digit_ok(run):
            best = run
        run = []
    return bytes(best) if len(best) >= MIN_BYTES else None


def analyze(q_norm: str) -> dict | None:
    """Çerçeve yoksa None. Varsa {clip_id, reason, frame}; geçerli normal çerçevede clip_id None."""
    frame = extract_frame(q_norm)
    if frame is None:
        return None
    hex_str = frame.hex(" ").upper()
    calc = crc16(frame[:-2])
    got = frame[-2] | (frame[-1] << 8)
    if calc != got:
        return {
            "clip_id": "CRC_ERROR_01",
            "reason": f"Çerçeve [{hex_str}] için CRC uyuşmuyor: hesaplanan 0x{calc:04X}, çerçevedeki 0x{got:04X}.",
            "frame": hex_str,
        }
    addr, fc = frame[0], frame[1]
    if fc & 0x80 and len(frame) == 5:
        code = frame[2]
        name = EXCEPTION_NAMES.get(code, "bilinmeyen")
        clip = EXCEPTION_CLIPS.get(code)
        if clip:
            return {
                "clip_id": clip,
                "reason": (f"Geçerli exception cevabı (CRC doğru): slave {addr}, fonksiyon 0x{fc & 0x7F:02X}, "
                           f"exception {code:02X} ({name})."),
                "frame": hex_str,
            }
    # CRC doğru ve normal bir çerçeve: teşhis yok, ama kullanıcıya bilgi olarak dön.
    return {
        "clip_id": None,
        "reason": f"Çerçeve [{hex_str}] geçerli (CRC doğru, slave {addr}, fonksiyon 0x{fc:02X}); hata görünmüyor.",
        "frame": hex_str,
    }
