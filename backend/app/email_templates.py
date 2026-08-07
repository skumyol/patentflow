"""Plain-text email templates for outbound email (spec 020 / ADR-0009).

Templates are Python string templates (str.format), not Jinja2 or Mako —
the emails are short, factual, Turkish-language plain text. A template
engine is over-engineering for "Sayın vekil, {deadline_type} süresi
{due_date} tarihinde dolacaktır."

Each template has a subject_template and body_template. The caller passes
kwargs; _render_template does the formatting. Missing kwargs raise
KeyError (not silently empty) — a reminder email with a blank due_date
is worse than no email.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EmailTemplate:
    subject_template: str
    body_template: str


TEMPLATES: dict[str, EmailTemplate] = {
    "deadline_reminder": EmailTemplate(
        subject_template="{deadline_type} süresi yaklaşıyor — {application_no}",
        body_template=(
            "Sayın vekil,\n\n"
            "{application_no} numaralı dosyada {deadline_type} süresi "
            "{due_date} tarihinde dolacaktır ({days_until_due} gün kaldı).\n"
            "Açıklama: {description}\n\n"
            "PatentFlow TR\n"
        ),
    ),
    "deadline_overdue": EmailTemplate(
        subject_template="GECİKMİŞ: {deadline_type} süresi — {application_no}",
        body_template=(
            "Sayın vekil,\n\n"
            "{application_no} numaralı dosyada {deadline_type} süresi "
            "{due_date} tarihinde dolmuştu ({days_overdue} gün gecikti).\n"
            "Açıklama: {description}\n\n"
            "Acilen işlem yapılması gerekmektedir.\n\n"
            "PatentFlow TR\n"
        ),
    ),
}


def render_template(template_key: str, **kwargs: object) -> tuple[str, str]:
    """Render a plain-text email template. Returns (subject, body).

    Raises KeyError if template_key is unknown or a required kwarg is
    missing — a partially-rendered email is worse than no email.
    """
    template = TEMPLATES.get(template_key)
    if template is None:
        raise KeyError(f"Unknown email template: {template_key}")

    subject = template.subject_template.format(**kwargs)
    body = template.body_template.format(**kwargs)
    return subject, body
