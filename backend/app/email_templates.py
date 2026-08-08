"""Plain-text and HTML email templates for outbound email (spec 020 / ADR-0009).

Templates are Python string templates (str.format), not Jinja2 or Mako —
the emails are short, factual, Turkish-language plain text. A template
engine is over-engineering for "Sayın vekil, {deadline_type} süresi
{due_date} tarihinde dolacaktır."

Each template has a subject_template, body_template, and optional
html_template. The caller passes kwargs; render_template does the
formatting. Missing kwargs raise KeyError (not silently empty) — a
reminder email with a blank due_date is worse than no email.

HTML templates (ADR-0015) use inline CSS — no external stylesheets, no
tracking pixels, no JavaScript. The HTML is simple: a header, the
deadline details in a table, and a footer.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EmailTemplate:
    subject_template: str
    body_template: str
    html_template: str | None = None


_HTML_BASE = """\
<!DOCTYPE html>
<html lang="tr">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;padding:0;font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#333;background:#f4f4f4;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f4f4;padding:20px;">
    <tr><td align="center">
      <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:8px;overflow:hidden;border:1px solid #ddd;">
        <tr><td style="background:#1a365d;padding:20px 24px;">
          <span style="font-size:18px;font-weight:bold;color:#fff;">PatentFlow TR</span>
        </td></tr>
        <tr><td style="padding:24px;">
{content}
        </td></tr>
        <tr><td style="padding:16px 24px;background:#f9f9f9;border-top:1px solid #eee;font-size:12px;color:#888;">
          Bu e-posta PatentFlow TR tarafından otomatik olarak gönderilmiştir.
        </td></tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""


_TEMPLATES: dict[str, EmailTemplate] = {
    "deadline_reminder": EmailTemplate(
        subject_template="{deadline_type} süresi yaklaşıyor — {application_no}",
        body_template=(
            "Sayın vekil,\n\n"
            "{application_no} numaralı dosyada {deadline_type} süresi "
            "{due_date} tarihinde dolacaktır ({days_until_due} gün kaldı).\n"
            "Açıklama: {description}\n\n"
            "PatentFlow TR\n"
        ),
        html_template=_HTML_BASE.format(
            content="""\
          <p style="margin:0 0 16px;">Sayın vekil,</p>
          <p style="margin:0 0 16px;">
            <strong>{application_no}</strong> numaralı dosyada
            <strong>{deadline_type}</strong> süresi
            <strong>{due_date}</strong> tarihinde dolacaktır
            ({days_until_due} gün kaldı).
          </p>
          <table role="presentation" width="100%" cellpadding="8" cellspacing="0" style="border-collapse:collapse;margin:0 0 16px;">
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;width:140px;">Süre Türü</td><td style="border:1px solid #ddd;">{deadline_type}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Dosya No</td><td style="border:1px solid #ddd;">{application_no}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Son Tarih</td><td style="border:1px solid #ddd;">{due_date}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Kalan Gün</td><td style="border:1px solid #ddd;">{days_until_due}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Açıklama</td><td style="border:1px solid #ddd;">{description}</td></tr>
          </table>"""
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
        html_template=_HTML_BASE.format(
            content="""\
          <p style="margin:0 0 16px;">Sayın vekil,</p>
          <p style="margin:0 0 16px;color:#c0392b;font-weight:bold;">
            <strong>{application_no}</strong> numaralı dosyada
            <strong>{deadline_type}</strong> süresi
            <strong>{due_date}</strong> tarihinde dolmuştu
            ({days_overdue} gün gecikti).
          </p>
          <table role="presentation" width="100%" cellpadding="8" cellspacing="0" style="border-collapse:collapse;margin:0 0 16px;">
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;width:140px;">Süre Türü</td><td style="border:1px solid #ddd;">{deadline_type}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Dosya No</td><td style="border:1px solid #ddd;">{application_no}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Son Tarih</td><td style="border:1px solid #ddd;">{due_date}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Gecikme</td><td style="border:1px solid #ddd;color:#c0392b;font-weight:bold;">{days_overdue} gün</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Açıklama</td><td style="border:1px solid #ddd;">{description}</td></tr>
          </table>
          <p style="margin:0;color:#c0392b;font-weight:bold;">Acilen işlem yapılması gerekmektedir.</p>"""
        ),
    ),
    "tebligat_client_notify": EmailTemplate(
        subject_template="Yeni tebliğ bildirimi — {application_no}",
        body_template=(
            "Sayın {client_name},\n\n"
            "{application_no} numaralı dosyanız için yeni bir tebliğ alınmıştır.\n\n"
            "Tebliğ No: {evrak_no}\n"
            "Tebliğ Tarihi: {teblig_tarihi}\n"
            "Açıklama: {belge_aciklamasi}\n\n"
            "Bu tebliğe ilişkin yapılması gereken işlemler tarafınızca değerlendirilecektir.\n"
            "Sorularınız için bizimle iletişime geçebilirsiniz.\n\n"
            "Saygılarımızla,\n"
            "{firm_name}\n"
        ),
        html_template=_HTML_BASE.format(
            content="""\
          <p style="margin:0 0 16px;">Sayın {client_name},</p>
          <p style="margin:0 0 16px;">
            <strong>{application_no}</strong> numaralı dosyanız için yeni bir tebliğ alınmıştır.
          </p>
          <table role="presentation" width="100%" cellpadding="8" cellspacing="0" style="border-collapse:collapse;margin:0 0 16px;">
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;width:140px;">Tebliğ No</td><td style="border:1px solid #ddd;">{evrak_no}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Tebliğ Tarihi</td><td style="border:1px solid #ddd;">{teblig_tarihi}</td></tr>
            <tr><td style="background:#f0f4f8;border:1px solid #ddd;font-weight:bold;">Açıklama</td><td style="border:1px solid #ddd;">{belge_aciklamasi}</td></tr>
          </table>
          <p style="margin:0 0 16px;">Bu tebliğe ilişkin yapılması gereken işlemler tarafınızca değerlendirilecektir.</p>
          <p style="margin:0;">Sorularınız için bizimle iletişime geçebilirsiniz.</p>
          <p style="margin:16px 0 0;">Saygılarımızla,<br>{firm_name}</p>"""
        ),
    ),
}


def render_template(template_key: str, **kwargs: object) -> tuple[str, str, str | None]:
    """Render an email template. Returns (subject, body, html_body).

    When the template has no html_template, html_body is None.

    Raises KeyError if template_key is unknown or a required kwarg is
    missing — a partially-rendered email is worse than no email.
    """
    template = _TEMPLATES.get(template_key)
    if template is None:
        raise KeyError(f"Unknown email template: {template_key}")

    subject = template.subject_template.format(**kwargs)
    body = template.body_template.format(**kwargs)
    html_body = template.html_template.format(**kwargs) if template.html_template else None
    return subject, body, html_body


# Kept for backwards compatibility — older code may import TEMPLATES.
TEMPLATES = _TEMPLATES
