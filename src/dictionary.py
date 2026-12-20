"""100% local self-learning Personal Dictionary & Post-Transcription Corrector for Orate.

Learns automatically when you edit a misheard word after Orate pastes (e.g. 'orange' -> 'Orate',
'forate' -> 'Orate', 'clawed' -> 'Claude'), applies learned rules in <1ms for both Parakeet
and Whisper, and feeds custom vocabulary into Whisper's initial_prompt.
"""

from __future__ import annotations

import difflib
import json
import re
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from .config import APPDATA_DIR

DICTIONARY_PATH = APPDATA_DIR / "dictionary.json"

# Never auto-replace ultra-common function words (prevents normal sentence edits from polluting dictionary)
_STOP_WORDS = frozenset(
    {
        "a", "an", "the", "and", "or", "but", "if", "so", "as", "at", "by", "for", "in",
        "of", "on", "to", "up", "it", "is", "be", "am", "are", "was", "were", "been",
        "has", "have", "had", "do", "does", "did", "can", "will", "would", "could",
        "should", "may", "might", "must", "shall", "not", "no", "yes", "ok", "okay",
        "i", "me", "my", "we", "us", "our", "you", "your", "he", "him", "his", "she",
        "her", "they", "them", "their", "this", "that", "these", "those", "here", "there",
        "what", "when", "where", "which", "who", "whom", "why", "how", "all", "any",
        "both", "each", "few", "more", "most", "other", "some", "such", "than", "too",
        "very", "just", "also", "now", "then", "well", "from", "with", "about", "into",
        "over", "after", "before", "under", "between", "out", "off", "down", "only",
        "really", "actually", "going", "want", "make", "like", "know", "think", "good",
        "one", "two", "three", "new", "old", "get", "got", "go", "see", "use", "work",
    }
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")


def _phonetic_key(word: str) -> str:
    """Fast, pure-Python phonetic skeleton (rough Metaphone-style consonant reduction)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return ""
    # Common English phonetic normalizations
    for src, dst in (
        ("ph", "f"),
        ("ght", "t"),
        ("kn", "n"),
        ("wr", "r"),
        ("wh", "w"),
        ("ck", "k"),
        ("qu", "kw"),
        ("sh", "s"),
        ("ch", "c"),
        ("th", "t"),
        ("dg", "j"),
        ("x", "ks"),
        ("c", "k"),
        ("q", "k"),
        ("z", "s"),
        ("v", "f"),
    ):
        w = w.replace(src, dst)
    # Collapse repeated chars
    dedup = [w[0]]
    for ch in w[1:]:
        if ch != dedup[-1]:
            dedup.append(ch)
    s = "".join(dedup)
    # Keep first char + strip inner vowels
    if len(s) <= 2:
        return s
    return s[0] + re.sub(r"[aeiouy]", "", s[1:])


def _looks_like_asr_correction(wrong: str, right: str) -> bool:
    """Return True if changing `wrong` -> `right` looks like fixing a speech mishearing."""
    w_clean = wrong.strip().lower()
    r_clean = right.strip().lower()
    if not w_clean or not r_clean or w_clean == r_clean:
        return False
    if len(w_clean) < 2 or len(r_clean) < 2:
        return False
    if len(w_clean) > 36 or len(r_clean) > 36:
        return False
    if w_clean in _STOP_WORDS or r_clean in _STOP_WORDS:
        return False
    # Ignore pure numbers
    if w_clean.isdigit() or r_clean.isdigit():
        return False

    # Character similarity
    char_ratio = difflib.SequenceMatcher(None, w_clean, r_clean).ratio()
    # Phonetic skeleton similarity (e.g. 'orange'->'orng' vs 'orate'->'ort', 'clawed'->'klt' vs 'claude'->'klt')
    pk_w = _phonetic_key(w_clean)
    pk_r = _phonetic_key(r_clean)
    phon_ratio = difflib.SequenceMatcher(None, pk_w, pk_r).ratio() if (pk_w and pk_r) else 0.0

    # Intentional capitalization / camelCase / acronym / technical word (e.g., Orate, FastAPI, Claude, Supabase)
    is_proper_or_tech = (
        any(c.isupper() for c in right[1:])  # camelCase / acronym
        or (right[0].isupper() and not wrong[0].isupper())  # user capitalized a name/brand
        or any(c in right for c in ("_", "-", "."))
    )

    if phon_ratio >= 0.62 or char_ratio >= 0.56:
        return True
    if is_proper_or_tech and (phon_ratio >= 0.45 or char_ratio >= 0.42):
        return True
    return False


def _match_casing(original: str, replacement: str) -> str:
    """Use exact replacement casing if it has intentional capitals; else preserve sentence-start caps."""
    if any(c.isupper() for c in replacement):
        return replacement
    if original and original[0].isupper():
        return replacement[0].upper() + replacement[1:]
    return replacement


@dataclass
class DictionaryRule:
    wrong: str
    right: str
    source: str = "manual"  # "auto" | "manual"
    created_at: float = 0.0
    hits: int = 0


class DictionaryStore:
    """Thread-safe local personal dictionary with auto-learning from text edits."""

    def __init__(self, path: Path = DICTIONARY_PATH) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._rules: list[DictionaryRule] = []
        self._words: list[str] = []  # Standalone custom vocabulary terms
        self._load()

    def _load(self) -> None:
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            self._rules = [
                DictionaryRule(
                    wrong=str(r.get("wrong", "")).strip(),
                    right=str(r.get("right", "")).strip(),
                    source=str(r.get("source", "manual")),
                    created_at=float(r.get("created_at", 0.0)),
                    hits=int(r.get("hits", 0)),
                )
                for r in data.get("rules", [])
                if r.get("wrong") and r.get("right")
            ]
            self._words = [str(w).strip() for w in data.get("words", []) if str(w).strip()]
        except Exception:
            self._rules = []
            self._words = []

    def _save_unlocked(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "rules": [asdict(r) for r in self._rules],
            "words": self._words,
        }
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._path)

    def list_rules(self) -> list[DictionaryRule]:
        with self._lock:
            return list(self._rules)

    def list_words(self) -> list[str]:
        with self._lock:
            return list(self._words)

    def add_rule(self, wrong: str, right: str, source: str = "manual") -> Optional[DictionaryRule]:
        w = re.sub(r"\s+", " ", wrong).strip()
        r = re.sub(r"\s+", " ", right).strip()
        if not w or not r or w.lower() == r.lower():
            return None
        with self._lock:
            wl = w.lower()
            for existing in self._rules:
                if existing.wrong.lower() == wl:
                    existing.right = r
                    existing.source = source
                    self._ensure_word_unlocked(r)
                    self._save_unlocked()
                    return existing
            rule = DictionaryRule(wrong=w, right=r, source=source, created_at=time.time(), hits=0)
            self._rules.insert(0, rule)
            self._ensure_word_unlocked(r)
            self._save_unlocked()
            return rule

    def add_word(self, word: str) -> bool:
        w = re.sub(r"\s+", " ", word).strip()
        if not w:
            return False
        with self._lock:
            added = self._ensure_word_unlocked(w)
            if added:
                self._save_unlocked()
            return added

    def _ensure_word_unlocked(self, word: str) -> bool:
        wl = word.lower()
        if any(existing.lower() == wl for existing in self._words):
            return False
        self._words.insert(0, word)
        return True

    def remove_rule(self, wrong: str) -> None:
        wl = wrong.strip().lower()
        with self._lock:
            self._rules = [r for r in self._rules if r.wrong.lower() != wl]
            self._save_unlocked()

    def remove_word(self, word: str) -> None:
        wl = word.strip().lower()
        with self._lock:
            self._words = [w for w in self._words if w.lower() != wl]
            self._save_unlocked()

    def clear_all(self) -> None:
        with self._lock:
            self._rules.clear()
            self._words.clear()
            self._save_unlocked()

    def whisper_prompt(self) -> str:
        """Build a concise custom vocabulary hint for faster-whisper's initial_prompt."""
        with self._lock:
            seen: set[str] = set()
            terms: list[str] = []
            for r in self._rules:
                k = r.right.lower()
                if k not in seen:
                    seen.add(k)
                    terms.append(r.right)
            for w in self._words:
                k = w.lower()
                if k not in seen:
                    seen.add(k)
                    terms.append(w)
        if not terms:
            return ""
        # Keep prompt concise so Whisper doesn't hallucinate it on short clips
        return ", ".join(terms[:35]) + "."

    def apply(self, text: str) -> str:
        """Apply learned exact replacements + tight phonetic custom-word fixes in <1ms."""
        if not text:
            return text
        with self._lock:
            rules = sorted(self._rules, key=lambda r: len(r.wrong), reverse=True)
            words = list(self._words)

        out = text
        changed_hits = False

        # 1. Exact word-boundary learned replacements (longest phrases first)
        for rule in rules:
            pattern = re.compile(r"(?<!\w)" + re.escape(rule.wrong) + r"(?!\w)", re.IGNORECASE)

            def _sub(match: re.Match) -> str:
                nonlocal changed_hits
                rule.hits += 1
                changed_hits = True
                return _match_casing(match.group(0), rule.right)

            out = pattern.sub(_sub, out)

        # 2. Tight phonetic/edit-distance matching for standalone custom single words (only high-confidence matches)
        single_words = [w for w in words if " " not in w and len(w) >= 4]
        if single_words:
            word_index = [(w, w.lower(), _phonetic_key(w)) for w in single_words]

            def _fix_token(match: re.Match) -> str:
                tok = match.group(0)
                tl = tok.lower()
                if len(tl) < 4 or tl in _STOP_WORDS:
                    return tok
                tpk = _phonetic_key(tl)
                for target, target_l, target_pk in word_index:
                    if tl == target_l:
                        return _match_casing(tok, target)
                    if tpk and tpk == target_pk:
                        ratio = difflib.SequenceMatcher(None, tl, target_l).ratio()
                        if ratio >= 0.72:
                            return _match_casing(tok, target)
                return tok

            out = _TOKEN_RE.sub(_fix_token, out)

        if changed_hits:
            with self._lock:
                self._save_unlocked()

        return out

    def extract_edit_corrections(
        self,
        pasted_text: str,
        before_box: str,
        after_box: str,
    ) -> list[tuple[str, str]]:
        """Diff the pasted span before vs after user editing to extract clean word corrections.

        Only learns substitutions anchored by unchanged neighboring words so full sentence
        rewrites or unrelated typing never create bogus rules.
        """
        if not pasted_text or not after_box or before_box == after_box:
            return []

        pasted_tokens = _TOKEN_RE.findall(pasted_text)
        if not pasted_tokens:
            return []

        # Locate the pasted region inside `after_box` using a sliding anchor window
        before_tokens = _TOKEN_RE.findall(before_box) if before_box else pasted_tokens
        after_tokens = _TOKEN_RE.findall(after_box)
        if not after_tokens:
            return []

        # Find where `pasted_tokens` sits in `before_tokens` (usually at the end or middle)
        pasted_low = [t.lower() for t in pasted_tokens]
        before_low = [t.lower() for t in before_tokens]
        start_idx = -1
        for i in range(len(before_low) - len(pasted_low), -1, -1):
            if before_low[i : i + len(pasted_low)] == pasted_low:
                start_idx = i
                break

        if start_idx >= 0:
            # Slice a narrow window around the pasted region in both before & after
            win_before = before_tokens[max(0, start_idx - 2) : start_idx + len(pasted_tokens) + 2]
            # Approximate corresponding window in after_tokens
            est_end = min(len(after_tokens), start_idx + len(pasted_tokens) + 8)
            win_after = after_tokens[max(0, start_idx - 2) : est_end]
        else:
            win_before = pasted_tokens
            win_after = after_tokens[-min(len(after_tokens), len(pasted_tokens) + 8) :]

        if not win_before or not win_after:
            return []

        matcher = difflib.SequenceMatcher(
            None,
            [t.lower() for t in win_before],
            [t.lower() for t in win_after],
            autojunk=False,
        )

        # Require that the user kept most of the pasted text intact (not a total delete/rewrite)
        if matcher.ratio() < 0.55:
            return []

        learned: list[tuple[str, str]] = []
        opcodes = matcher.get_opcodes()
        for idx, (tag, i1, i2, j1, j2) in enumerate(opcodes):
            if tag != "replace":
                continue
            # Only clean 1-to-1, 1-to-2, or 2-to-1 substitutions
            if (i2 - i1) > 2 or (j2 - j1) > 2:
                continue

            # Require at least one unchanged anchor neighbor (unless single-word dictation)
            has_anchor = (
                len(pasted_tokens) <= 2
                or (idx > 0 and opcodes[idx - 1][0] == "equal")
                or (idx + 1 < len(opcodes) and opcodes[idx + 1][0] == "equal")
            )
            if not has_anchor:
                continue

            wrong_phrase = " ".join(win_before[i1:i2]).strip()
            right_phrase = " ".join(win_after[j1:j2]).strip()
            if _looks_like_asr_correction(wrong_phrase, right_phrase):
                learned.append((wrong_phrase, right_phrase))

        return learned
