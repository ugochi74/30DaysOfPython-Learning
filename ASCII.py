"""Print the full ASCII table (codes 0-127) with decimal, hex, octal and character."""

CONTROL_NAMES = [
    "NUL", "SOH", "STX", "ETX", "EOT", "ENQ", "ACK", "BEL",
    "BS", "TAB", "LF", "VT", "FF", "CR", "SO", "SI",
    "DLE", "DC1", "DC2", "DC3", "DC4", "NAK", "SYN", "ETB",
    "CAN", "EM", "SUB", "ESC", "FS", "GS", "RS", "US",
]


def char_label(code):
    """Return a safe, visible label for an ASCII code."""
    if code < 32:
        return CONTROL_NAMES[code]
    if code == 32:
        return "SPACE"
    if code == 127:
        return "DEL"
    return chr(code)


def ascii_table():
    """Print every ASCII code from 0 to 127 as an aligned table."""
    print(f"{'Dec':>3}  {'Hex':>3}  {'Oct':>3}  Char")
    print("-" * 22)
    for code in range(128):
        print(f"{code:>3}  {code:>02X}h  {code:>03o}  {char_label(code)}")


if __name__ == "__main__":
    ascii_table()