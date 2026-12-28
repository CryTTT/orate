"""Universal local Speech Normalizer & Math/LaTeX Verbalizer for Orate TTS.

Turns raw on-screen text (math equations, LaTeX, Unicode symbols, finance/currency,
tech units, code identifiers, URLs, emails, markdown, and emojis) into clean, natural,
human-spoken English in <1 ms BEFORE Kokoro-82M / eSpeak-NG phonemizes it.

Design principles:
- 100% deterministic, local, zero-cloud, zero-LLM (<1 ms per paragraph)
- Prose-safe: preserves normal hyphenated words ('real-time', 'on-device'), acronyms
  ('ONNX', 'CPU', 'GitHub', 'PySide6'), dates ('12/27/2026'), and normal punctuation
- Handles nested LaTeX (\frac, \sqrt, \int, \sum, \lim), Unicode math (², √, ℝ, ∈, ∀, ∃),
  ASCII math (10^-3, 7 * 8, f'(x), P(A|B), O(n log n)), finance ($4.50, ₹500, $1.5M),
  units (100ms, 16kHz, 650MB, 60fps, 2.5x), URLs/emails, abbreviations, and emojis.
"""

from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------------------
# Lookup Tables
# ---------------------------------------------------------------------------

_SUPERSCRIPT_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ", "0123456789+-=()ni")
_SUBSCRIPT_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼ", "0123456789+-=()aeoxhklmnpstij")

_GREEK_UNICODE = {
    "α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ϵ": "epsilon",
    "ζ": "zeta", "η": "eta", "θ": "theta", "ϑ": "theta", "ι": "iota", "κ": "kappa",
    "λ": "lambda", "μ": "mu", "ν": "nu", "ξ": "xi", "π": "pi", "ρ": "rho",
    "σ": "sigma", "ς": "sigma", "τ": "tau", "υ": "upsilon", "φ": "phi", "ϕ": "phi",
    "χ": "chi", "ψ": "psi", "ω": "omega",
    "Γ": "Gamma", "Δ": "delta", "Θ": "Theta", "Λ": "Lambda", "Ξ": "Xi",
    "Π": "Pi", "Σ": "Sigma", "Φ": "Phi", "Ψ": "Psi", "Ω": "Omega",
}

_BLACKBOARD_UNICODE = {
    "ℝ": "the real numbers",
    "ℤ": "the integers",
    "ℕ": "the natural numbers",
    "ℚ": "the rational numbers",
    "ℂ": "the complex numbers",
    "ℙ": "probability",
    "𝔼": "expected value",
}

_MATH_UNICODE_SYMBOLS = {
    "∞": " infinity ",
    "±": " plus or minus ",
    "∓": " minus or plus ",
    "×": " times ",
    "÷": " divided by ",
    "≠": " not equal to ",
    "≤": " less than or equal to ",
    "≥": " greater than or equal to ",
    "≈": " is approximately ",
    "≡": " is equivalent to ",
    "≅": " is congruent to ",
    "∝": " is proportional to ",
    "∈": " in ",
    "∉": " not in ",
    "⊂": " is a subset of ",
    "⊆": " is a subset of or equal to ",
    "⊃": " is a superset of ",
    "⊇": " is a superset of or equal to ",
    "∪": " union ",
    "∩": " intersect ",
    "∅": " the empty set ",
    "∀": " for all ",
    "∃": " there exists ",
    "∄": " there does not exist ",
    "¬": " not ",
    "∧": " and ",
    "∨": " or ",
    "⇒": " implies ",
    "⇐": " is implied by ",
    "⇔": " if and only if ",
    "↔": " if and only if ",
    "→": " to ",
    "←": " from ",
    "↦": " maps to ",
    "∑": " sum of ",
    "∏": " product of ",
    "∫": " integral of ",
    "∬": " double integral of ",
    "∮": " contour integral of ",
    "∂": " partial ",
    "∇": " nabla ",
    "∴": " therefore ",
    "∵": " because ",
    "∠": " angle ",
    "⊥": " perpendicular to ",
    "∥": " parallel to ",
    "⋅": " times ",
    "·": ", ",
    "−": " minus ",
    "°": " degrees ",
}

_LATEX_COMMANDS = {
    "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta",
    "epsilon": "epsilon", "varepsilon": "epsilon", "zeta": "zeta", "eta": "eta",
    "theta": "theta", "vartheta": "theta", "iota": "iota", "kappa": "kappa",
    "lambda": "lambda", "mu": "mu", "nu": "nu", "xi": "xi", "pi": "pi",
    "rho": "rho", "sigma": "sigma", "tau": "tau", "upsilon": "upsilon",
    "phi": "phi", "varphi": "phi", "chi": "chi", "psi": "psi", "omega": "omega",
    "Gamma": "Gamma", "Delta": "delta", "Theta": "Theta", "Lambda": "Lambda",
    "Xi": "Xi", "Pi": "Pi", "Sigma": "Sigma", "Phi": "Phi", "Psi": "Psi", "Omega": "Omega",
    "infty": "infinity",
    "pm": "plus or minus", "mp": "minus or plus",
    "times": "times", "cdot": "times", "div": "divided by",
    "neq": "not equal to", "ne": "not equal to",
    "leq": "less than or equal to", "le": "less than or equal to",
    "geq": "greater than or equal to", "ge": "greater than or equal to",
    "approx": "is approximately", "equiv": "is equivalent to", "sim": "is similar to",
    "propto": "is proportional to",
    "in": "in", "notin": "not in",
    "subset": "is a subset of", "subseteq": "is a subset of or equal to",
    "supset": "is a superset of", "supseteq": "is a superset of or equal to",
    "cup": "union", "cap": "intersect", "emptyset": "the empty set", "varnothing": "the empty set",
    "forall": "for all", "exists": "there exists", "neg": "not", "lnot": "not",
    "land": "and", "lor": "or",
    "to": "approaches", "rightarrow": "to", "leftarrow": "from",
    "Rightarrow": "implies", "implies": "implies",
    "Leftrightarrow": "if and only if", "iff": "if and only if",
    "mapsto": "maps to",
    "partial": "partial", "nabla": "nabla",
    "therefore": "therefore", "because": "because",
    "sin": "sine", "cos": "cosine", "tan": "tangent",
    "csc": "cosecant", "sec": "secant", "cot": "cotangent",
    "arcsin": "arc sine", "arccos": "arc cosine", "arctan": "arc tangent",
    "sinh": "hyperbolic sine", "cosh": "hyperbolic cosine", "tanh": "hyperbolic tangent",
    "log": "log", "ln": "natural log", "exp": "e to the",
    "det": "determinant", "max": "max", "min": "min", "arg": "arg",
    "sum": "the sum of", "prod": "the product of", "int": "the integral of",
    "lim": "the limit of",
    "dots": "dot dot dot", "ldots": "dot dot dot", "cdots": "dot dot dot",
    "circ": "composed with", "degree": "degrees",
    "perp": "perpendicular to", "parallel": "parallel to",
    "langle": "", "rangle": "", "left": "", "right": "", "big": "", "Big": "", "bigg": "",
    "quad": " ", "qquad": " ", "displaystyle": "", "limits": "",
}

_COMMON_FRACTIONS = {
    ("1", "2"): "one half",
    ("1", "3"): "one third",
    ("2", "3"): "two thirds",
    ("1", "4"): "one fourth",
    ("3", "4"): "three fourths",
    ("1", "5"): "one fifth",
    ("2", "5"): "two fifths",
    ("3", "5"): "three fifths",
    ("4", "5"): "four fifths",
    ("1", "8"): "one eighth",
    ("3", "8"): "three eighths",
    ("5", "8"): "five eighths",
    ("7", "8"): "seven eighths",
}

_CURRENCY_NAMES = {
    "$": ("dollar", "dollars", "cent", "cents"),
    "€": ("euro", "euros", "cent", "cents"),
    "£": ("pound", "pounds", "penny", "pence"),
    "₹": ("rupee", "rupees", "paisa", "paise"),
    "¥": ("yen", "yen", "sen", "sen"),
}

_MAGNITUDE_WORDS = {
    "k": "thousand", "K": "thousand",
    "m": "million", "M": "million",
    "b": "billion", "B": "billion",
    "t": "trillion", "T": "trillion",
}

_UNIT_MAP = {
    "ms": "milliseconds",
    "ns": "nanoseconds",
    "us": "microseconds",
    "µs": "microseconds",
    "μs": "microseconds",
    "khz": "kilohertz",
    "mhz": "megahertz",
    "ghz": "gigahertz",
    "hz": "hertz",
    "kb": "kilobytes",
    "mb": "megabytes",
    "gb": "gigabytes",
    "tb": "terabytes",
    "pb": "petabytes",
    "kbps": "kilobits per second",
    "mbps": "megabits per second",
    "gbps": "gigabits per second",
    "fps": "frames per second",
    "wpm": "words per minute",
    "rpm": "r p m",
    "px": "pixels",
    "km": "kilometers",
    "cm": "centimeters",
    "mm": "millimeters",
    "kg": "kilograms",
    "mg": "milligrams",
    "ml": "milliliters",
    "km/h": "kilometers per hour",
    "mph": "miles per hour",
    "m/s": "meters per second",
}

_KNOWN_MIXED_CASE = {
    "PySide", "PySide6", "PyQt", "PyTorch", "OpenAI", "ChatGPT", "GitHub", "GitLab",
    "YouTube", "JavaScript", "TypeScript", "PowerShell", "OneDrive", "LinkedIn",
    "WhatsApp", "DeepMind", "HuggingFace", "FastAPI", "NumPy", "SciPy", "iPhone",
    "iPad", "macOS", "iOS", "WiFi", "LaTeX", "TeX", "TensorFlow", "WhisperFlow",
}


# ---------------------------------------------------------------------------
# Brace-Aware LaTeX Parser Helpers
# ---------------------------------------------------------------------------

def _read_braced_arg(s: str, idx: int) -> tuple[str, int]:
    """Read a {braced} argument or single token starting at idx."""
    n = len(s)
    while idx < n and s[idx].isspace():
        idx += 1
    if idx >= n:
        return "", idx
    if s[idx] == "{":
        depth = 0
        start = idx + 1
        i = idx
        while i < n:
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
                if depth == 0:
                    return s[start:i], i + 1
            i += 1
        return s[start:], n
    if s[idx] == "\\":
        m = re.match(r"\\[A-Za-z]+", s[idx:])
        if m:
            return m.group(0), idx + len(m.group(0))
        return s[idx : idx + 2], min(n, idx + 2)
    return s[idx], idx + 1


def _verbalize_exponent(exp_text: str) -> str:
    e = exp_text.strip()
    if not e:
        return ""
    if e == "2":
        return " squared"
    if e == "3":
        return " cubed"
    if e.startswith("-"):
        rest = _verbalize_math_expr(e[1:].strip())
        return f" to the minus {rest}"
    inner = _verbalize_math_expr(e)
    return f" to the power of {inner}"


def _verbalize_latex(expr: str) -> str:
    """Recursively convert a LaTeX math expression into clear spoken English."""
    s = expr.strip()
    if not s:
        return ""

    # Strip spacing commands like \, \; \! \:
    s = re.sub(r"\\[,;:! ]", " ", s)

    # 1. Big operators with bounds: \int_{a}^{b}, \sum_{a}^{b}, \prod_{a}^{b}, \lim_{a}
    # Note: use (?![A-Za-z]) instead of \b because '_' is a regex word char (\int_0 has no \b before _)!
    def _expand_big_ops(text: str) -> str:
        out: list[str] = []
        i = 0
        n = len(text)
        while i < n:
            m = re.match(r"\\(int|sum|prod|lim)(?![A-Za-z])", text[i:])
            if not m:
                out.append(text[i])
                i += 1
                continue
            op = m.group(1)
            j = i + len(m.group(0))
            low, high = None, None
            # Read optional _... and ^... in either order
            for _ in range(2):
                while j < n and text[j].isspace():
                    j += 1
                if j < n and text[j] == "_":
                    low, j = _read_braced_arg(text, j + 1)
                elif j < n and text[j] == "^":
                    high, j = _read_braced_arg(text, j + 1)
                else:
                    break
            if op == "lim" and low is not None:
                out.append(f" the limit as {_verbalize_latex(low)} of ")
            elif low is not None and high is not None:
                names = {"int": "the integral", "sum": "the sum", "prod": "the product"}
                out.append(
                    f" {names[op]} from {_verbalize_latex(low)} to {_verbalize_latex(high)} of "
                )
            elif low is not None:
                names = {"int": "the integral over", "sum": "the sum over", "prod": "the product over"}
                out.append(f" {names[op]} {_verbalize_latex(low)} of ")
            else:
                out.append(f" {_LATEX_COMMANDS[op]} ")
            i = j
        return "".join(out)

    s = _expand_big_ops(s)

    # 2. \frac{num}{den} and \dfrac / \tfrac
    while True:
        m = re.search(r"\\[dt]?frac(?![A-Za-z])", s)
        if not m:
            break
        num, pos = _read_braced_arg(s, m.end())
        den, pos = _read_braced_arg(s, pos)
        num_s = _verbalize_latex(num).strip()
        den_s = _verbalize_latex(den).strip()
        if (num.strip(), den.strip()) in _COMMON_FRACTIONS:
            rep = _COMMON_FRACTIONS[(num.strip(), den.strip())]
        elif " " in num_s and any(w in num_s for w in ("plus", "minus")):
            rep = f"{num_s}, all over {den_s},"
        else:
            rep = f"{num_s} over {den_s}"
        s = s[: m.start()] + f" {rep} " + s[pos:]

    # 3. \sqrt[n]{x} or \sqrt{x}
    while True:
        m = re.search(r"\\sqrt(?![A-Za-z])", s)
        if not m:
            break
        pos = m.end()
        while pos < len(s) and s[pos].isspace():
            pos += 1
        root_n = ""
        if pos < len(s) and s[pos] == "[":
            end_b = s.find("]", pos + 1)
            if end_b != -1:
                root_n = s[pos + 1 : end_b].strip()
                pos = end_b + 1
        body, pos = _read_braced_arg(s, pos)
        body_s = _verbalize_latex(body).strip()
        if root_n == "3":
            rep = f"cube root of {body_s}"
        elif root_n:
            rep = f"{root_n}th root of {body_s}"
        else:
            rep = f"square root of {body_s}"
        s = s[: m.start()] + f" {rep} " + s[pos:]

    # 4. \mathbb{R}, \text{...}, \mathrm{...}, \mathbf{...}, \operatorname{...}
    while True:
        m = re.search(r"\\(mathbb|text|textrm|textbf|mathrm|mathbf|mathit|mathcal|operatorname)\b", s)
        if not m:
            break
        cmd = m.group(1)
        arg, pos = _read_braced_arg(s, m.end())
        if cmd == "mathbb":
            bb = {"R": "the real numbers", "Z": "the integers", "N": "the natural numbers",
                  "Q": "the rational numbers", "C": "the complex numbers", "E": "expected value", "P": "probability"}
            rep = bb.get(arg.strip(), arg.strip())
        else:
            rep = arg.strip()
        s = s[: m.start()] + f" {rep} " + s[pos:]

    # 5. Exponents ^{...} / ^x and subscripts _{...} / _x inside LaTeX
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "^":
            arg, j = _read_braced_arg(s, i + 1)
            out.append(_verbalize_exponent(arg))
            i = j
        elif ch == "_":
            arg, j = _read_braced_arg(s, i + 1)
            out.append(f" sub {_verbalize_latex(arg)} ")
            i = j
        else:
            out.append(ch)
            i += 1
    s = "".join(out)

    # 6. Replace remaining \command tokens
    def _cmd_rep(match: re.Match) -> str:
        cmd = match.group(1)
        if cmd in _LATEX_COMMANDS:
            val = _LATEX_COMMANDS[cmd]
            return f" {val} " if val else " "
        return f" {cmd} "

    s = re.sub(r"\\([A-Za-z]+)", _cmd_rep, s)
    s = s.replace("{", " ").replace("}", " ")

    # Implicit multiplication before parenthesis in algebra: n(n + 1) -> n times n plus 1
    s = re.sub(r"\b([a-zA-Z])\s*\(([^()]{1,24})\)", lambda m: (
        f"{m.group(1)} times {m.group(2)}"
        if m.group(1) not in ("f", "g", "h", "P", "Q", "R", "O")
        else m.group(0)
    ), s)
    # 7. Split implicit math multiplications like 4ac -> 4 a c, 2a -> 2 a, dx -> d x
    s = _expand_implicit_math_tokens(s)

    # 8. Verbalize operators inside LaTeX math mode
    s = _verbalize_math_expr(s, in_math_mode=True)
    return re.sub(r"\s{2,}", " ", s).strip()


def _expand_implicit_math_tokens(s: str) -> str:
    """Separate glued algebraic terms like '4ac', '2a', 'mc', 'dx' without breaking English words."""
    # Number immediately followed by 1-2 single variables (4ac -> 4 a c, 2a -> 2 a, 3x -> 3 x)
    s = re.sub(r"\b(\d+)([a-zA-Z])([a-zA-Z])?\b", lambda m: (
        f"{m.group(1)} {m.group(2)}" + (f" {m.group(3)}" if m.group(3) else "")
        if (m.group(2) + (m.group(3) or "")).lower() not in ("st", "nd", "rd", "th", "am", "pm", "ms", "kb", "mb", "gb", "tb", "hz", "px", "km", "cm", "mm", "kg", "mg", "ml")
        else m.group(0)
    ), s)
    # Differentials like dx, dy, dt, dz -> d x, d y
    s = re.sub(r"\bd([xyztn])\b", r"d \1", s)
    return s


def _verbalize_math_expr(s: str, in_math_mode: bool = False) -> str:
    """Convert Unicode and ASCII math notation into natural spoken English."""
    # 1. Blackboard bold & Greek Unicode (space-separated so Δx -> 'delta x', not 'deltax')
    for sym, word in _BLACKBOARD_UNICODE.items():
        if sym in s:
            s = s.replace(sym, f" {word} ")
    for sym, word in _GREEK_UNICODE.items():
        if sym in s:
            s = s.replace(sym, f" {word} ")

    # 2. Temperature degrees before generic degree symbol
    s = re.sub(r"(\d+(?:\.\d+)?)\s*°\s*C\b", r"\1 degrees Celsius", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*°\s*F\b", r"\1 degrees Fahrenheit", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*°", r"\1 degrees", s)

    # 3. Unicode cube root & square root: √(x + y), √16, ∛8
    s = re.sub(r"∛\s*\(([^)]+)\)", r" cube root of \1 ", s)
    s = re.sub(r"∛\s*([A-Za-z0-9.]+)", r" cube root of \1 ", s)
    s = re.sub(r"√\s*\(([^)]+)\)", r" square root of \1 ", s)
    s = re.sub(r"√\s*([A-Za-z0-9.]+)", r" square root of \1 ", s)
    s = s.replace("√", " square root of ")

    # 4. Unicode superscripts (mc², x², 10⁻³, xⁿ)
    def _uni_sup(m: re.Match) -> str:
        raw = m.group(0).translate(_SUPERSCRIPT_MAP)
        return _verbalize_exponent(raw)

    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ]+", _uni_sup, s)

    # 5. Unicode subscripts (x₁, aᵢ)
    def _uni_sub(m: re.Match) -> str:
        raw = m.group(0).translate(_SUBSCRIPT_MAP)
        return f" sub {raw} "

    s = re.sub(r"(?<=[A-Za-z])[₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼ]+", _uni_sub, s)

    # 6. ASCII caret exponents: 10^-3, e^x, x^2, 2^(n+1), b^{2}
    def _caret_braced(m: re.Match) -> str:
        return _verbalize_exponent(m.group(1))

    s = re.sub(r"\^\{([^}]+)\}", _caret_braced, s)
    s = re.sub(r"\^\(([^)]+)\)", _caret_braced, s)
    s = re.sub(r"\^(-?[A-Za-z0-9.]+)", _caret_braced, s)

    # 7. Math subscripts (single letter base like x_i, x_1, a_n -> 'x sub i'; NOT multi-letter snake_case!)
    s = re.sub(r"\b([A-Za-z])_\{([^}]+)\}", r"\1 sub \2", s)
    s = re.sub(r"\b([A-Za-z])_([A-Za-z0-9]+)\b", r"\1 sub \2", s)

    # 8. Norm ‖x‖, conditional probability P(A|B), and Big-O O(n log n)
    s = re.sub(r"‖([^‖]+)‖", r" norm of \1 ", s)
    s = re.sub(r"\bP\s*\(\s*([^|()]+?)\s*\|\s*([^|()]+?)\s*\)", r"P of \1 given \2", s)
    s = re.sub(r"\bO\s*\(([^)]+)\)", r"big O of \1", s)

    # 9. Derivatives & function notation: f''(x), f'(x), f(x), L(theta), P(B)
    s = re.sub(r"\b([fghpqrLFGHPR])''\s*\(([^)]+)\)", r"\1 double prime of \2", s)
    s = re.sub(r"\b([fghpqrLFGHPR])'\s*\(([^)]+)\)", r"\1 prime of \2", s)
    s = re.sub(r"\b([fghLPQR])\s*\(([^()]{1,28})\)", r"\1 of \2", s)

    # 10. Context-sensitive arrow: 'delta x → 0' -> 'approaches'
    s = re.sub(r"(\bdelta\s+[A-Za-z0-9]+\s*)(?:→|->)", r"\1 approaches ", s)

    # 11. Unicode math symbols
    for sym, word in _MATH_UNICODE_SYMBOLS.items():
        if sym in s:
            s = s.replace(sym, word)

    # 12. Multi-character ASCII math/logic operators
    s = s.replace("<=>", " if and only if ")
    s = s.replace("!=", " not equal to ")
    s = s.replace("<=", " less than or equal to ")
    s = s.replace(">=", " greater than or equal to ")
    s = s.replace("===", " equals ")
    s = s.replace("==", " equals ")
    s = s.replace("=>", " implies ")
    s = s.replace("->", " to ")
    s = s.replace("&&", " and ")
    s = s.replace("||", " or ")

    # 13. Algebraic glued tokens like 'mc squared' -> 'm c squared', 'ax squared' -> 'a x squared', 'bx' -> 'b x'
    s = re.sub(r"\bmc\b(?=\s+squared)", "m c", s)
    s = re.sub(r"\b([abc])([xyz])\b(?=\s+(?:squared|cubed|plus|minus|equals))", r"\1 \2", s)
    s = _expand_implicit_math_tokens(s)

    # 14. Spaced arithmetic operators (prose-safe!)
    # Multiplication '*' between numbers/vars (7 * 8, a * b)
    s = re.sub(r"(?<=[A-Za-z0-9)])\s*\*\s*(?=[A-Za-z0-9(])", " times ", s)
    # Subtraction: spaced ' - ' between math terms or leading '-b'/'-3' in math mode
    s = re.sub(r"(?<=[A-Za-z0-9)])\s+-\s+(?=[A-Za-z0-9(])", " minus ", s)
    if in_math_mode:
        s = re.sub(r"(?:(?<=^)|(?<=[\s(,=]))-\s*([A-Za-z0-9])", r" minus \1", s)
        s = s.replace("+", " plus ")
        s = s.replace("=", " equals ")
    else:
        # Negative numbers like '-5', '-3.14' (when preceded by start, space, '(', '=', ',')
        s = re.sub(r"(?:(?<=^)|(?<=[\s(,=]))-(\d+(?:\.\d+)?)\b", r"minus \1", s)
        s = re.sub(r"(?<=[A-Za-z0-9)])\s*\+\s*(?=[A-Za-z0-9(])", " plus ", s)
        s = re.sub(r"\s*=\s*", " equals ", s)

    # 15. Division / fractions (skip dates like 12/27/2026!)
    # Common numeric fractions like 3/4, 1/2
    def _frac_num(m: re.Match) -> str:
        pair = (m.group(1), m.group(2))
        if pair in _COMMON_FRACTIONS:
            return _COMMON_FRACTIONS[pair]
        return f"{m.group(1)} over {m.group(2)}"

    # Spaced '20 / 4' -> '20 divided by 4'
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s+/\s+(\d+(?:\.\d+)?)\b", r"\1 divided by \2", s)
    # Standalone simple fraction '3/4' (not part of a 3-part date like 12/27/2026)
    s = re.sub(r"(?<![\d/])\b([1-9])\s*/\s*([2-9])\b(?![\d/])", _frac_num, s)
    # Math expression division like 'P of A intersect B / P of B', 'a/b', or 'h / 2 pi'
    s = re.sub(r"\b([a-zA-Z])\s*/\s*([a-zA-Z0-9]+)\b", r"\1 over \2", s)
    s = re.sub(r"\)\s*/\s*(?=[A-Za-z0-9(])", ") over ", s)
    s = re.sub(r"(?<=[A-Za-z0-9])\s*/\s*(?=[A-Za-z]\s+of\b)", " over ", s)

    # 16. Strict '<' and '>' comparisons (avoid HTML tags like <div>)
    s = re.sub(r"(?<=[A-Za-z0-9)])\s+<\s+(?=[A-Za-z0-9(-])", " is less than ", s)
    s = re.sub(r"(?<=[A-Za-z0-9)])\s+>\s+(?=[A-Za-z0-9(-])", " is greater than ", s)
    if in_math_mode:
        s = re.sub(r"\s*<\s*", " is less than ", s)
        s = re.sub(r"\s*>\s*", " is greater than ", s)

    # Clean leftover math parentheses that might read awkwardly if empty
    s = re.sub(r"\(\s*\)", "", s)
    return s


# ---------------------------------------------------------------------------
# General Real-World Text Normalizers (Currency, Units, URLs, Code, Emojis)
# ---------------------------------------------------------------------------

def _verbalize_currencies(s: str) -> str:
    # e.g. $1.5M, €2B, ₹500, $4.50, $100
    def _rep_mag(m: re.Match) -> str:
        sym, num, mag = m.group(1), m.group(2), m.group(3)
        _, plural, _, _ = _CURRENCY_NAMES[sym]
        return f"{num} {_MAGNITUDE_WORDS[mag]} {plural}"

    s = re.sub(r"([$€£₹¥])\s*(\d+(?:\.\d+)?)\s*([kKmMbBtT])\b", _rep_mag, s)

    def _rep_val(m: re.Match) -> str:
        sym, whole, cents = m.group(1), m.group(2), m.group(3)
        sing, plural, c_sing, c_pl = _CURRENCY_NAMES[sym]
        w_clean = whole.replace(",", "")
        cur_w = sing if w_clean == "1" else plural
        if cents is not None:
            c_int = int(cents)
            if c_int == 0:
                return f"{whole} {cur_w}"
            cur_c = c_sing if c_int == 1 else c_pl
            return f"{whole} {cur_w} and {c_int} {cur_c}"
        return f"{whole} {cur_w}"

    s = re.sub(r"([$€£₹¥])\s*(\d{1,3}(?:,\d{3})*|\d+)(?:\.(\d{2}))?\b", _rep_val, s)
    # Indian Rs. 500
    s = re.sub(r"\bRs\.?\s*(\d[\d,]*)", r"\1 rupees", s)
    return s


def _verbalize_units_and_numbers(s: str) -> str:
    # Version numbers: v1.3.0 -> version 1 point 3 point 0
    def _ver_rep(m: re.Match) -> str:
        parts = m.group(1).split(".")
        return "version " + " point ".join(parts)

    s = re.sub(r"\bv(\d+(?:\.\d+)+)\b", _ver_rep, s)

    # Multiplier: Unicode '×' (21×) OR decimal '2.5x' OR '10x'+'21x' OR '2x faster/real-time/speed/zoom'
    # (Preserves algebraic terms like '2x', '3x' in equations!)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*×\b", r"\1 times", s)
    s = re.sub(r"\b(\d+\.\d+)\s*x\b", r"\1 times", s)
    s = re.sub(r"\b(\d{2,})\s*x\b", r"\1 times", s)
    s = re.sub(r"\b(\d+)\s*x(?=\s+(?:real-time|faster|slower|speed|zoom|more|better|larger|bigger))", r"\1 times", s, flags=re.IGNORECASE)

    # Calendar dates MM/DD/YYYY (e.g. 12/27/2026 -> December 27, 2026)
    _months = (
        "", "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    )

    def _date_rep(m: re.Match) -> str:
        mo, dy, yr = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= mo <= 12 and 1 <= dy <= 31:
            return f"{_months[mo]} {dy}, {yr}"
        return m.group(0)

    s = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", _date_rep, s)

    # Version slash pairs like 'Windows 10/11' -> 'Windows 10 and 11'
    s = re.sub(r"\b(Windows|macOS|iOS|Android|Python)\s+(\d+)/(\d+)\b", r"\1 \2 and \3", s, flags=re.IGNORECASE)

    # Approximate tilde ~200, ~650 MB -> about 200
    s = re.sub(r"~\s*(\d)", r"about \1", s)

    # Technical & metric units attached to numbers (100ms, 16kHz, 650 MB, 60fps, 120 WPM)
    unit_pat = "|".join(sorted((re.escape(k) for k in _UNIT_MAP), key=len, reverse=True))

    def _unit_rep(m: re.Match) -> str:
        num, raw_u = m.group(1), m.group(2)
        spoken = _UNIT_MAP.get(raw_u.lower(), raw_u)
        if num == "1" and spoken.endswith("s") and not spoken.endswith("ss") and " per " not in spoken and spoken != "hertz":
            spoken = spoken[:-1]
        return f"{num} {spoken}"

    s = re.sub(rf"\b(\d+(?:\.\d+)?)\s*({unit_pat})\b", _unit_rep, s, flags=re.IGNORECASE)

    # Compact magnitudes like 10k, 2.5M (standalone numbers)
    s = re.sub(
        r"\b(\d+(?:\.\d+)?)([kKmMbB])\b",
        lambda m: f"{m.group(1)} {_MAGNITUDE_WORDS[m.group(2)]}",
        s,
    )

    # Percent
    s = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", s)
    return s


def _verbalize_web_and_prose_symbols(s: str) -> str:
    # Markdown links [label](url) -> label
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)

    # Bare URLs -> clean readable domain (e.g. https://github.com/CryTTT/orate -> github dot com)
    def _url_rep(m: re.Match) -> str:
        url = m.group(0).rstrip(".,);:")
        dom = re.sub(r"^https?://(?:www\.)?", "", url).split("/")[0]
        return dom.replace(".", " dot ") if dom else ""

    s = re.sub(r"https?://\S+", _url_rep, s)

    # Email addresses -> user at domain dot com
    def _email_rep(m: re.Match) -> str:
        return f"{m.group(1)} at {m.group(2).replace('.', ' dot ')}"

    s = re.sub(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b", _email_rep, s)

    # Common shorthand & symbols (keep uppercase 'VS Code' untouched!)
    s = re.sub(r"\be\.g\.(?=\s|,|\)|$)", "for example", s, flags=re.IGNORECASE)
    s = re.sub(r"\bi\.e\.(?=\s|,|\)|$)", "that is", s, flags=re.IGNORECASE)
    s = re.sub(r"\betc\.(?=\s|,|\)|$)", "et cetera", s, flags=re.IGNORECASE)
    s = re.sub(r"\bvs\.?(?=\s)", "versus", s)
    s = re.sub(r"\bw/o\b", "without", s, flags=re.IGNORECASE)
    s = re.sub(r"\bw/", "with ", s, flags=re.IGNORECASE)
    s = re.sub(r"\band/or\b", "and or", s, flags=re.IGNORECASE)
    s = re.sub(r"\b([A-Za-z]{2,})/([A-Za-z]{2,})\b", r"\1 or \2", s)

    # Number sign (#1 -> number 1) and section (§ 4 -> section 4)
    s = re.sub(r"#(\d+)\b", r"number \1", s)
    s = re.sub(r"§\s*(\d+)", r"section \1", s)
    s = s.replace("©", " copyright ").replace("™", "").replace("®", "")

    # Ampersand between words (R&D, fast & local)
    s = re.sub(r"(?<=\w)\s*&\s*(?=\w)", " and ", s)

    # Em-dash / en-dash -> natural pause
    s = s.replace("\u2014", ", ").replace("\u2013", ", ")
    # Smart quotes -> plain quotes
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")

    # Strip emojis & decorative dingbats / box-drawing characters so eSpeak never reads icon names
    s = re.sub(
        r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2500-\u259F\uFE0F\u200D]+",
        " ",
        s,
    )
    return s


def _verbalize_code_identifiers(s: str) -> str:
    """Make multi-word snake_case and camelCase identifiers readable when reading docs/code."""
    # Multi-char snake_case: auto_learn_edits -> auto learn edits (single-char x_i already handled!)
    s = re.sub(r"\b([A-Za-z]{2,})_([A-Za-z0-9_]+)\b", lambda m: m.group(0).replace("_", " "), s)

    # camelCase: getUserName -> get User Name (skip known brands/acronyms!)
    def _camel_rep(m: re.Match) -> str:
        word = m.group(0)
        if word in _KNOWN_MIXED_CASE:
            return word
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", word)

    s = re.sub(r"\b[A-Za-z]*[a-z][A-Z][A-Za-z]*\b", _camel_rep, s)
    return s


def _strip_markdown_safely(s: str) -> str:
    """Remove Markdown formatting WITHOUT destroying math '*' or '_' operators."""
    # Headings -> paused sentence
    s = re.sub(r"(?m)^\s{0,3}#{1,6}\s+([^\n]+)$", r"\1.", s)
    # Blockquotes & list bullets
    s = re.sub(r"(?m)^\s*>\s?", "", s)
    s = re.sub(r"(?m)^\s*[-*•]\s+", "", s)
    # Code fences & inline backticks
    s = s.replace("```", " ").replace("`", "")
    # Bold / italic / strikethrough ONLY when hugging inner text (never spaced math '7 * 8' or 'x_i'!)
    s = re.sub(r"\*\*([^*\n]+?)\*\*", r"\1", s)
    s = re.sub(r"__([^_\n]+?)__", r"\1", s)
    s = re.sub(r"~~([^~\n]+?)~~", r"\1", s)
    s = re.sub(r"(?<!\w)\*([^\s*][^*\n]*?[^\s*])\*(?!\w)", r"\1", s)
    return s


_LETTERLIKE_SPECIAL = {
    "\u210e": "h",          # ℎ Planck constant italic h
    "\u210f": " h bar ",    # ℏ reduced Planck constant
    "\u2113": "l",          # ℓ script small l
    "\u2118": "P",          # ℘ Weierstrass p
    "\u2111": "Im",         # ℑ imaginary part
    "\u211c": "Re",         # ℜ real part
    "\u212c": "B",          # ℬ script B
    "\u2130": "E",          # ℰ script E
    "\u2131": "F",          # ℱ script F
    "\u210b": "H",          # ℋ script H
    "\u2110": "I",          # ℐ script I
    "\u2112": "L",          # ℒ script L
    "\u2133": "M",          # ℳ script M
    "\u2135": " aleph ",    # ℵ aleph
    "\u2061": "",           # invisible function application (MathML!)
    "\u2062": "",           # invisible times (MathML!)
    "\u2063": "",           # invisible separator (MathML!)
    "\u2064": "",           # invisible plus (MathML!)
    "\u200b": "",           # zero-width space
    "\ufeff": "",           # BOM
}


def _normalize_math_alphanumerics(s: str) -> str:
    """Convert Unicode Mathematical Alphanumeric Symbols (U+1D400-U+1D7FF like 𝑁, 𝑐, 𝑟, 𝑥, 𝛼)
    to plain ASCII/Greek letters so eSpeak NEVER reads them as 'letter 1 d 4 4 1'!

    Preserves superscripts (², ³), subscripts (₁, ₂), and blackboard bold sets (ℝ, ℤ, ℕ, ℚ, ℂ).
    """
    out: list[str] = []
    for ch in s:
        cp = ord(ch)
        if ch in _LETTERLIKE_SPECIAL:
            out.append(_LETTERLIKE_SPECIAL[ch])
        elif 0x1D400 <= cp <= 0x1D7FF:
            # Double-struck math letters (𝕏, 𝔽, etc.) -> plain letter; italic/bold/script/Greek -> base char
            norm = unicodedata.normalize("NFKC", ch)
            out.append(norm)
        else:
            out.append(ch)
    return "".join(out)


def _collapse_katex_fragmented_math(s: str) -> str:
    """Clean KaTeX/MathJax/PDF copied math where symbols are split across lines/tabs and duplicated.

    Example copied from ChatGPT/KaTeX for (N_c, N_r):
      '(\\nN\\nc\\n,\\nN\\nr\\n)\\n(N\\nc\\n\\t\\n,N\\nr\\n\\t\\n)'
    Collapses single-token vertical math lines into '(N c, N r)' and removes the exact duplicate!
    """
    # Replace tabs with spaces first
    s = s.replace("\t", " ")

    # Collapse runs of 3+ short math-fragment lines (1-3 non-space chars each, e.g. '(\nN\nc\n,\nN\nr\n)')
    lines = s.split("\n")
    merged_lines: list[str] = []
    i = 0
    n = len(lines)
    while i < n:
        st = lines[i].strip()
        if st and len(st) <= 3 and re.match(r"^[A-Za-z0-9()\[\]{},.+\-*/=<>|_^α-ωΑ-Ω±×÷≠≤≥≈∞√∑∫∈∀∃]+$", st):
            j = i
            tokens: list[str] = []
            while j < n:
                t = lines[j].strip()
                if t == "":
                    # KaTeX puts blank lines inside the HTML duplicate layer right next to tabs
                    if j + 1 < n and lines[j + 1].strip() and len(lines[j + 1].strip()) <= 3:
                        j += 1
                        continue
                    break
                if len(t) <= 3 and re.match(r"^[A-Za-z0-9()\[\]{},.+\-*/=<>|_^α-ωΑ-Ω±×÷≠≤≥≈∞√∑∫∈∀∃]+$", t):
                    tokens.append(t)
                    j += 1
                else:
                    break
            if len(tokens) >= 3:
                # Re-join fragmented math tokens cleanly: keep '(' / ')' / ',' tight, space letters cleanly
                frag = " ".join(tokens)
                frag = re.sub(r"\(\s+", "(", frag)
                frag = re.sub(r"\s+\)", ")", frag)
                frag = re.sub(r"\s+,", ",", frag)
                merged_lines.append(frag)
                i = j
                continue
        merged_lines.append(lines[i])
        i += 1

    s = "\n".join(merged_lines)

    # Deduplicate KaTeX/MathJax dual-layer copy (MathML copy immediately followed by identical HTML copy!)
    # Compare whitespace-stripped alphanumeric signatures on adjacent lines or parenthesized groups
    def _sig(x: str) -> str:
        return re.sub(r"\s+", "", x)

    # 1) Adjacent duplicate parenthesized/math expressions like '(N c, N r) (N c, N r)' or across newline
    out_lines: list[str] = []
    for ln in s.split("\n"):
        if out_lines and ln.strip() and _sig(ln) == _sig(out_lines[-1]) and len(_sig(ln)) <= 60:
            continue
        out_lines.append(ln)
    s = "\n".join(out_lines)

    # 2) Same-line back-to-back KaTeX duplicate like '(N c, N r) (N c, N r)' or 'x = 2 x = 2'
    s = re.sub(
        r"(\([^()]{1,40}\))\s+\1",
        r"\1",
        s,
    )
    # Also catch '(N c, N r)(N c, N r)' with different internal spacing
    def _dedupe_adj_parens(text: str) -> str:
        pat = re.compile(r"(\([^()]{1,40}\))\s*(\([^()]{1,40}\))")
        while True:
            changed = False
            def _rep(m: re.Match) -> str:
                nonlocal changed
                if _sig(m.group(1)) == _sig(m.group(2)):
                    changed = True
                    return m.group(1)
                return m.group(0)
            text = pat.sub(_rep, text)
            if not changed:
                break
        return text

    return _dedupe_adj_parens(s)


# ---------------------------------------------------------------------------
# Public Entry Point
# ---------------------------------------------------------------------------

def normalize_for_speech(text: str) -> str:
    """Transform any highlighted text into crisp, natural spoken prose for Kokoro-82M."""
    if not text:
        return ""

    s = text.replace("\r\n", "\n").replace("\r", "\n")

    # 0. Normalize Unicode Mathematical Alphanumeric Symbols (𝑁 -> N, 𝑐 -> c, 𝛼 -> α)
    #    and clean KaTeX/MathJax multi-line + duplicate clipboard artifacts!
    s = _normalize_math_alphanumerics(s)
    s = _collapse_katex_fragmented_math(s)

    # 1. Extract and verbalize explicit LaTeX math delimiters FIRST (before currency/markdown touch '$'!)
    # Display math $$...$$ and \[...\]
    s = re.sub(r"\$\$(.+?)\$\$", lambda m: f" {_verbalize_latex(m.group(1))} ", s, flags=re.DOTALL)
    s = re.sub(r"\\\[(.+?)\\\]", lambda m: f" {_verbalize_latex(m.group(1))} ", s, flags=re.DOTALL)
    # Inline math \(...\)
    s = re.sub(r"\\\((.+?)\\\)", lambda m: f" {_verbalize_latex(m.group(1))} ", s, flags=re.DOTALL)
    # Inline $...$ (careful: NOT currency like "$50 and $100" — require no leading space & not pure money!)
    def _inline_dollar_latex(m: re.Match) -> str:
        inner = m.group(1)
        # Skip if it looks like currency text between two prices (e.g. "$50 and $100")
        if re.match(r"^\d[\d,.]*\s+[a-zA-Z]{2,}", inner):
            return m.group(0)
        return f" {_verbalize_latex(inner)} "

    s = re.sub(r"(?<!\\)\$([^\s$][^$\n]{0,240}?[^\s$]|[^\s$])\$(?!\d)", _inline_dollar_latex, s)

    # Also catch raw LaTeX commands pasted without $ delimiters (e.g. \frac{1}{2}, \sqrt{x})
    if "\\" in s and re.search(r"\\(?:frac|sqrt|sum|int|lim|alpha|beta|pi|theta|pm|neq|leq|geq|infty|mathbb)\b", s):
        s = _verbalize_latex(s)

    # 2. Markdown cleanup (math-safe!)
    s = _strip_markdown_safely(s)

    # 3. Web links, URLs, emails, abbreviations, emojis & decorative glyphs
    s = _verbalize_web_and_prose_symbols(s)

    # 4. Currencies ($4.50, $1.5M, ₹500, €20)
    s = _verbalize_currencies(s)

    # 5. Technical units, versions, multipliers & percents (100ms, 16kHz, v1.3.0, 2.5x, 50%)
    s = _verbalize_units_and_numbers(s)

    # 6. Unicode & ASCII math expressions (², √, ℝ, ∈, ∀, ∃, 10^-3, f'(x), P(A|B), O(n log n), 7 * 8)
    s = _verbalize_math_expr(s, in_math_mode=False)

    # 7. Code identifiers (snake_case & camelCase, preserving brands/acronyms)
    s = _verbalize_code_identifiers(s)

    # 8. Paragraph breaks & final whitespace cleanup
    s = re.sub(r"\n\s*\n+", ". ", s)
    s = re.sub(r"\n+", " ", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r",\s*([.;:!?])", r"\1", s)
    s = re.sub(r",\s*,+", ", ", s)
    s = re.sub(r"\.\s*\.+", ".", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s
