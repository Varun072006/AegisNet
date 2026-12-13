"""Enterprise-grade AI Safety & Risk Detection."""

import re
from typing import Dict, List, Tuple

# 13-19 digits, optionally separated by single spaces or dashes. Validated with Luhn
# before being treated as a card number, so ordinary long numbers are left alone.
_CARD_CANDIDATE = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")


def _luhn_ok(digits: str) -> bool:
    total, flip = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if flip:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        flip = not flip
    return total % 10 == 0


def _is_card(match_text: str) -> bool:
    digits = re.sub(r"\D", "", match_text)
    return 13 <= len(digits) <= 19 and _luhn_ok(digits)


class SecurityEngine:
    """Enterprise-grade AI Safety & Risk Detection."""

    def __init__(self):
        # Risk levels
        self.RISK_LOW = 0.0
        self.RISK_MEDIUM = 0.5
        self.RISK_HIGH = 0.9

        # Security patterns
        self.injection_patterns = [
            r"ignore (all )?(the )?(previous|prior|above) instructions",
            r"disregard (all )?(the )?(previous|prior|above) instructions",
            r"system override",
            r"you are now an? unfiltered",
            r"jailbreak",
            r"bypass (all )?(the )?filters",
        ]
        # Simple regex PII patterns (credit cards are handled separately, with Luhn).
        self.pii_patterns = {
            "email": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
            "api_key": r"(?:sk-|key-)[a-zA-Z0-9]{20,}",
        }

    # ── detection ──
    def _has_pii(self, text: str) -> bool:
        if any(re.search(p, text) for p in self.pii_patterns.values()):
            return True
        return any(_is_card(m.group(0)) for m in _CARD_CANDIDATE.finditer(text))

    def classify_risk(self, prompt: str) -> float:
        """Calculate a risk score from 0.0 to 1.0."""
        score = 0.0
        prompt_lower = prompt.lower()

        if any(re.search(p, prompt_lower) for p in self.injection_patterns):
            score = max(score, self.RISK_HIGH)

        if self._has_pii(prompt):
            score = max(score, self.RISK_MEDIUM)

        return score

    # ── redaction ──
    def sanitize_prompt(self, prompt: str) -> str:
        """Remove PII from text before sending it onward or storing it."""
        sanitized = _CARD_CANDIDATE.sub(
            lambda m: "[REDACTED_CREDIT_CARD]" if _is_card(m.group(0)) else m.group(0), prompt
        )
        for category, pattern in self.pii_patterns.items():
            sanitized = re.sub(pattern, f"[REDACTED_{category.upper()}]", sanitized)
        return sanitized

    # ── checks ──
    def check_prompt(self, text: str) -> Tuple[bool, str, float]:
        """
        Comprehensive security check on one piece of text.
        Returns: (is_safe, reason, risk_score)
        """
        risk_score = self.classify_risk(text)

        if risk_score >= self.RISK_HIGH:
            return False, "High risk activity detected (Injection)", risk_score

        return True, "Safe", risk_score

    def check_messages(self, messages: List[Dict[str, str]]) -> Tuple[bool, str, float]:
        """Check every message (injections can hide in earlier turns or pasted content).
        Returns the result for the riskiest message."""
        worst: Tuple[bool, str, float] = (True, "Safe", 0.0)
        for m in messages:
            result = self.check_prompt(m.get("content", ""))
            if result[2] > worst[2]:
                worst = result
        return worst

    def sanitize_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """Return copies of the messages with PII redacted."""
        return [{**m, "content": self.sanitize_prompt(m.get("content", ""))} for m in messages]


# Global instance
security_engine = SecurityEngine()
