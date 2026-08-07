"""Unit tests for the deadline rule library (spec 023 / ADR-005)."""

from app.deadlines import RULES, find_rule, get_rule_by_id


def test_find_rule_matches_itiraz():
    rule = find_rule("itiraz")
    assert rule is not None
    assert rule.rule_id == "itiraz"
    assert rule.offset_days == 180


def test_find_rule_matches_cevap():
    rule = find_rule("cevap")
    assert rule is not None
    assert rule.rule_id == "cevap"
    assert rule.offset_days == 90


def test_find_rule_matches_eksiklik_giderme():
    rule = find_rule("eksiklik giderme")
    assert rule is not None
    assert rule.rule_id == "eksiklik_giderme"


def test_find_rule_matches_inceleme_talebi():
    rule = find_rule("inceleme talebi")
    assert rule is not None
    assert rule.rule_id == "inceleme_talebi"


def test_find_rule_matches_arastirma_talebi():
    # Turkish diacritic: the extraction normalises 'ş' but the rule keyword
    # keeps it — find_rule folds both sides for the comparison.
    rule = find_rule("araştırma talebi")
    assert rule is not None
    assert rule.rule_id == "arastirma_talebi"


def test_find_rule_unknown_action():
    assert find_rule("bilgilendirme") is None


def test_find_rule_none_action():
    assert find_rule(None) is None


def test_all_rules_ship_unverified():
    """ADR-005 point 3: all five rules ship with legal_source = None."""
    assert len(RULES) == 5
    for rule in RULES:
        assert rule.legal_source is None, f"{rule.rule_id} should be unverified"


def test_get_rule_by_id():
    rule = get_rule_by_id("itiraz")
    assert rule is not None
    assert rule.description_tr == "Yayına karşı itiraz süresi (6 ay)"


def test_get_rule_by_id_unknown():
    assert get_rule_by_id("nonexistent") is None
