"""A real-world calculator.

Features:
  - Correct order of operations and parentheses:  (2 + 3) * 4
  - Exact decimal maths, so 0.1 + 0.2 gives 0.3 (not 0.30000000000000004)
  - Real-world percentages:  200 + 10%  ->  220,   50% -> 0.5
  - Powers (^), negative numbers, and `ans` for the previous result
  - Friendly errors instead of crashes
  - No eval(), so typed input can never run code

Usage:
    python calculator.py                  # interactive mode
    python calculator.py "200 + 10%"      # one-shot mode
"""

import re
import sys
from decimal import Decimal, InvalidOperation

TOKEN_RE = re.compile(r"\s*(?:(\d+\.?\d*|\.\d+)|(ans)|(.))")
MAX_EXPONENT = 1000


class CalcError(ValueError):
    """Raised for any problem with the user's expression."""


# ---------- step 1: turn text into tokens ----------

def tokenize(text):
    tokens = []
    for match in TOKEN_RE.finditer(text.strip().lower()):
        number, word, other = match.groups()
        if number is not None:
            tokens.append(("NUM", Decimal(number)))
        elif word:
            tokens.append(("ANS", None))
        else:
            tokens.append(("OP", other))
    return tokens


# ---------- step 2: parse tokens following the order of operations ----------
# expr    := term (('+' | '-') term)*
# term    := unary (('*' | '/') unary)*
# unary   := ('-' | '+') unary | power
# power   := postfix ('^' unary)?
# postfix := primary '%'*
# primary := NUMBER | 'ans' | '(' expr ')'

class Parser:
    def __init__(self, tokens, ans):
        self.tokens = tokens
        self.pos = 0
        self.ans = ans

    def peek(self):
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return (None, None)

    def accept(self, *ops):
        kind, value = self.peek()
        if kind == "OP" and value in ops:
            self.pos += 1
            return value
        return None

    def parse(self):
        if not self.tokens:
            raise CalcError("Nothing to calculate.")
        value = self.expr()
        if self.pos < len(self.tokens):
            raise CalcError(f"Unexpected '{self.peek()[1]}'.")
        return value

    def expr(self):
        value, _ = self.term()
        while op := self.accept("+", "-"):
            right, is_percent = self.term()
            if is_percent:
                right = value * right  # 200 + 10% means 200 + (10% of 200)
            value = value + right if op == "+" else value - right
        return value

    def term(self):
        value, is_percent = self.unary()
        while op := self.accept("*", "/"):
            right, _ = self.unary()
            is_percent = False
            if op == "*":
                value *= right
            else:
                if right == 0:
                    raise CalcError("Cannot divide by zero.")
                value /= right
        return value, is_percent

    def unary(self):
        if self.accept("-"):
            value, _ = self.unary()
            return -value, False
        if self.accept("+"):
            return self.unary()
        return self.power()

    def power(self):
        base, is_percent = self.postfix()
        if self.accept("^"):
            exponent, _ = self.unary()
            if abs(exponent) > MAX_EXPONENT:
                raise CalcError("That exponent is too large.")
            return base ** exponent, False
        return base, is_percent

    def postfix(self):
        value = self.primary()
        is_percent = False
        while self.accept("%"):
            value /= 100
            is_percent = True
        return value, is_percent

    def primary(self):
        kind, value = self.peek()
        if kind == "NUM":
            self.pos += 1
            return value
        if kind == "ANS":
            self.pos += 1
            return self.ans
        if self.accept("("):
            inner = self.expr()
            if not self.accept(")"):
                raise CalcError("Missing closing ')'.")
            return inner
        if kind is None:
            raise CalcError("The expression ended unexpectedly.")
        raise CalcError(f"Unexpected '{value}'.")


# ---------- calculator with memory ----------

class Calculator:
    def __init__(self):
        self.ans = Decimal(0)
        self.history = []

    def evaluate(self, text):
        try:
            result = Parser(tokenize(text), self.ans).parse()
        except ArithmeticError:
            raise CalcError("That calculation is not possible.")
        self.ans = result
        self.history.append(f"{text.strip()} = {format_number(result)}")
        return result


def format_number(value):
    """Show up to 10 decimal places, no trailing zeros, no scientific notation."""
    try:
        value = value.quantize(Decimal("1e-10"))
    except InvalidOperation:
        pass  # number too large to round this way; show it as is
    return format(value.normalize(), "f")


# ---------- command line ----------

def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    calc = Calculator()

    if argv:
        try:
            print(format_number(calc.evaluate(" ".join(argv))))
        except CalcError as err:
            raise SystemExit(f"Error: {err}")
        return

    print("Calculator. Type an expression, 'history', or 'quit'.")
    print("Examples: (2 + 3) * 4    200 + 10%    ans / 2    2 ^ 10")
    while True:
        try:
            line = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not line:
            continue
        if line.lower() in ("quit", "exit", "q"):
            break
        if line.lower() == "history":
            print("\n".join(calc.history) or "No calculations yet.")
            continue
        try:
            print(format_number(calc.evaluate(line)))
        except CalcError as err:
            print(f"Error: {err}")


if __name__ == "__main__":
    main()