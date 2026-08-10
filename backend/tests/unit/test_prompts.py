"""Unit tests for centralized prompt builders (app/prompts.py).

Verifies that each prompt builder produces the expected structure:
- System prompts define role + constraints
- User prompts contain the runtime data
- JSON schema instructions are present
- ``###`` delimiters separate instructions from context
"""

from app.prompts import (
    build_claim_comparison_prompt,
    build_claim_decomposition_prompt,
    build_classification_prompt,
    build_keyword_extraction_prompt,
    build_novelty_risk_prompt,
    claim_comparison_system_prompt,
    claim_decomposition_system_prompt,
    classification_system_prompt,
    draft_system_prompt,
    draft_template_names,
    keyword_extraction_system_prompt,
    novelty_risk_system_prompt,
)

# --- AI Draft prompts (spec 005) ---

def test_draft_system_prompt_has_constraints():
    s = draft_system_prompt()
    assert "patent vekilinin" in s.lower() or "asistan" in s.lower()
    # Must mention not inventing dates/numbers
    assert "uydurma" in s.lower() or "icat" in s.lower()
    # Must mention it's a draft requiring review
    assert "taslak" in s.lower()


def test_draft_template_names():
    names = draft_template_names()
    assert "itiraz" in names
    assert "savunma" in names
    assert "email" in names


# --- Classification prompts (spec 034) ---

def test_classification_system_prompt():
    s = classification_system_prompt()
    assert "classification" in s.lower()
    assert "JSON" in s
    assert "Turkish" in s or "turkish" in s.lower()


def test_build_classification_prompt_contains_schema():
    p = build_classification_prompt("both", "A new method for nitrogen synthesis")
    assert "suggestions" in p
    assert '"code"' in p
    assert '"reasoning"' in p
    assert '"confidence"' in p
    assert '"scheme"' in p
    assert "###" in p
    assert "A new method for nitrogen synthesis" in p


def test_build_classification_prompt_scheme_context():
    """Spec 034: prompt must include top-level scheme structure."""
    p = build_classification_prompt("both", "test disclosure")
    assert "CPC sections" in p
    assert "IPC sections" in p
    assert "A (Human Necessities)" in p


def test_build_classification_prompt_scheme_instruction():
    p_ipc = build_classification_prompt("ipc", "test")
    assert "IPC classification codes only" in p_ipc

    p_cpc = build_classification_prompt("cpc", "test")
    assert "CPC classification codes only" in p_cpc

    p_both = build_classification_prompt("both", "test")
    assert "both IPC and CPC" in p_both


# --- Claim decomposition prompts (spec 035) ---

def test_claim_decomposition_system_prompt():
    s = claim_decomposition_system_prompt()
    assert "claim analysis" in s.lower()
    assert "JSON" in s
    assert "Turkish" in s or "turkish" in s.lower()


def test_build_claim_decomposition_prompt():
    p = build_claim_decomposition_prompt("Bir görüntü işleme yöntemi")
    assert '"elements"' in p
    assert '"text"' in p
    assert '"order"' in p
    assert "###" in p
    assert "Bir görüntü işleme yöntemi" in p


# --- Claim comparison prompts (spec 035) ---

def test_claim_comparison_system_prompt():
    s = claim_comparison_system_prompt()
    assert "comparison" in s.lower()
    assert "source_snippet" in s
    assert "EXACT" in s or "exact" in s.lower()
    assert "JSON" in s


def test_build_claim_comparison_prompt():
    elements = '[{"text": "element 1", "order": 1}]'
    prior_art = "The prior art describes a method."
    p = build_claim_comparison_prompt(elements, prior_art)
    assert '"verdict"' in p
    assert '"source_snippet"' in p
    assert '"reasoning"' in p
    assert '"argument_opportunity"' in p
    assert "###" in p
    assert elements in p
    assert prior_art in p


# --- Prior-art keyword extraction prompts (spec 033) ---

def test_keyword_extraction_system_prompt():
    s = keyword_extraction_system_prompt()
    assert "patent search" in s.lower()
    assert "JSON" in s


def test_build_keyword_extraction_prompt():
    p = build_keyword_extraction_prompt("A new encryption method")
    assert '"keywords"' in p
    assert '"cpc_classes"' in p
    assert '"ipc_classes"' in p
    assert "###" in p
    assert "A new encryption method" in p


# --- Novelty risk prompts (spec 033) ---

def test_novelty_risk_system_prompt():
    s = novelty_risk_system_prompt()
    assert "novelty" in s.lower()
    assert "Turkish" in s
    assert "legal conclusion" in s.lower() or "legal" in s.lower()
    assert "JSON" in s


def test_build_novelty_risk_prompt():
    p = build_novelty_risk_prompt("A new encryption method", "- Patent A\n- Patent B")
    assert '"risk"' in p
    assert '"summary"' in p
    assert "###" in p
    assert "A new encryption method" in p
    assert "- Patent A" in p
