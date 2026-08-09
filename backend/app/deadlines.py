"""Deadline rule library (spec 023, ADR-005).

Rules live as data, not branching code, so an attorney can read and correct
them without reading Python. Every rule carries a ``legal_source`` — when it
is ``None`` the rule is unverified, and every deadline it produces is created
with ``status = needs_review`` regardless of confidence (ADR-005 point 2).

All five rules ship unverified. The engine is deliberately useful-but-distrusted
until the legal review lands.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # Function bodies import it lazily to avoid a circular import with
    # app.models; the annotation needs a static-visible name.
    from app.models import DeadlineRuleConfig


@dataclass(frozen=True)
class DeadlineRule:
    rule_id: str           # stable key, stored on Deadline.rule_id
    action_keyword: str    # lowercased substring matched in OCR text
    offset_days: int       # statutory offset in calendar days
    basis: str             # "notification_date" | "publication_date"
                           # | "filing_date" | "priority_date"
    legal_source: str | None   # null = unverified (ADR-005)
    description_tr: str    # Turkish, shown in explainability UI


RULES: list[DeadlineRule] = [
    DeadlineRule(
        rule_id="itiraz",
        action_keyword="itiraz",
        offset_days=180,
        basis="publication_date",
        legal_source=None,
        description_tr="Yayına karşı itiraz süresi (6 ay)",
    ),
    DeadlineRule(
        rule_id="cevap",
        action_keyword="cevap",
        offset_days=90,
        basis="notification_date",
        legal_source=None,
        description_tr="Tebligata karşı cevap süresi (3 ay)",
    ),
    DeadlineRule(
        rule_id="eksiklik_giderme",
        action_keyword="eksiklik giderme",
        offset_days=60,
        basis="notification_date",
        legal_source=None,
        description_tr="Eksik evrak giderme süresi (2 ay)",
    ),
    DeadlineRule(
        rule_id="inceleme_talebi",
        action_keyword="inceleme talebi",
        offset_days=1095,
        basis="filing_date",
        legal_source=None,
        description_tr="İnceleme talebi süresi (3 yıl)",
    ),
    DeadlineRule(
        rule_id="arastirma_talebi",
        action_keyword="araştırma talebi",
        offset_days=450,
        basis="priority_date",
        legal_source=None,
        description_tr="Araştırma talebi süresi (15 ay)",
    ),
]

_RULES_BY_ID: dict[str, DeadlineRule] = {r.rule_id: r for r in RULES}


def find_rule(action: str | None) -> DeadlineRule | None:
    """Match an extracted action keyword to a rule.

    The action from ``ExtractedData.action`` is a lowercased keyword like
    ``"itiraz"`` or ``"inceleme talebi"``. We match it against each rule's
    ``action_keyword`` with a substring check (the extraction already
    normalises case and diacritics for the keyword set, but the rule
    keywords include Turkish characters like ``ş`` so we compare both the
    raw and a folded form).
    """
    if action is None:
        return None
    folded = action.replace("i̇", "i").casefold()
    for rule in RULES:
        rule_folded = rule.action_keyword.replace("i̇", "i").casefold()
        if rule_folded in folded:
            return rule
    return None


def get_rule_by_id(rule_id: str) -> DeadlineRule | None:
    """Look up a rule by its stable ID — used by the review queue to
    surface ``description_tr`` without a second data structure.

    Falls back to the hardcoded RULES list. For DB-backed per-firm rules,
    use ``get_rule_for_firm`` instead.
    """
    return _RULES_BY_ID.get(rule_id)


def find_rule_for_firm(
    db, firm_id: uuid.UUID, action: str | None
) -> DeadlineRuleConfig | None:
    """Match an extracted action keyword to a firm's DB-backed rules
    (spec 029). Returns the active DeadlineRuleConfig row or None.

    Uses the same substring-fold matching as find_rule.

    Pre-seed fallback: if the firm has no rows in deadline_rule_configs
    yet (it never opened the rules settings UI, which is where lazy
    seeding happens), match against the hardcoded RULES list instead —
    otherwise extraction would silently drop every rule-derived deadline
    until someone visited the settings page. Once the firm has any rows
    at all — even all inactive — the DB is authoritative and inactive
    rules are not matched (spec 029 AC #7).
    """
    if action is None:
        return None
    from app.models import DeadlineRuleConfig

    rules = (
        db.query(DeadlineRuleConfig)
        .filter_by(firm_id=firm_id, is_active=True)
        .all()
    )
    folded = action.replace("i̇", "i").casefold()

    if not rules:
        # Distinguish "pre-seed, no rows" from "all rows inactive". Only
        # the former falls back to the hardcoded list; the latter must
        # respect the firm's choice to deactivate (AC #7).
        any_row = (
            db.query(DeadlineRuleConfig)
            .filter_by(firm_id=firm_id)
            .first()
        )
        if any_row is None:
            for rule in RULES:
                rule_folded = rule.action_keyword.replace("i̇", "i").casefold()
                if rule_folded in folded:
                    return DeadlineRuleConfig(
                        id=uuid.uuid4(),
                        firm_id=firm_id,
                        rule_id=rule.rule_id,
                        action_keyword=rule.action_keyword,
                        offset_days=rule.offset_days,
                        basis=rule.basis,
                        legal_source=rule.legal_source,
                        description_tr=rule.description_tr,
                        is_active=True,
                    )
            return None

    for rule in rules:
        rule_folded = rule.action_keyword.replace("i̇", "i").casefold()
        if rule_folded in folded:
            return rule
    return None


def get_rule_for_firm(
    db, firm_id: uuid.UUID, rule_id: str
) -> DeadlineRuleConfig | None:
    """Look up a firm's DB-backed rule by rule_id (spec 029).

    Falls back to the hardcoded RULES list if not found in the DB (for
    deadlines created before the migration).
    """
    from app.models import DeadlineRuleConfig

    rule = (
        db.query(DeadlineRuleConfig)
        .filter_by(firm_id=firm_id, rule_id=rule_id)
        .first()
    )
    if rule is not None:
        return rule
    # Fallback: construct a DeadlineRuleConfig-like object from the
    # hardcoded list for backward compatibility.
    hardcoded = _RULES_BY_ID.get(rule_id)
    if hardcoded is not None:
        return DeadlineRuleConfig(
            id=uuid.uuid4(),
            firm_id=firm_id,
            rule_id=hardcoded.rule_id,
            action_keyword=hardcoded.action_keyword,
            offset_days=hardcoded.offset_days,
            basis=hardcoded.basis,
            legal_source=hardcoded.legal_source,
            description_tr=hardcoded.description_tr,
            is_active=True,
        )
    return None
