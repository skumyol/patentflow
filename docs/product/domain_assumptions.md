# Domain Assumptions

Status: Draft  
Owner: Product Architect

## Known from client context

- Client uses Marksoft as their existing operational program.
- Marksoft appears to handle IP file tracking, CRM, reminders, bulletin/opposition workflows, documents, reports, and accounting.
- The client/user finds embedded AI in Marksoft complex, slow, or less usable than web AI tools.
- The user wants support for questions, visual edits, objections, defence petitions, and client communication.
- The product should focus on daily workflow usability and AI-assisted legal/operational drafting.

## Assumptions to validate

- The first version should focus on patents and utility models, not all IP types.
- Marksoft can export data via CSV/Excel or database reports.
- Direct EPATS integration may not be available or permitted initially.
- Official letters are mostly PDF-based and may contain extractable text, but some may need OCR.
- Turkish is the primary drafting language, with English support for foreign clients.
- The firm will require role-based permissions and audit logs.
- A private deployment may be preferred due to client confidentiality.

## Open questions

1. Does the firm manage patent renewals internally or outsource annuities?
2. Are annual fee reminders handled in Marksoft today?
3. Does the firm need PCT national phase workflows in MVP?
4. Does the firm need EP validation workflows in MVP?
5. Who approves legal drafts?
6. Who is allowed to export a final petition?
7. Can client documents be processed by external LLM APIs?
8. What documents are considered highly confidential?
9. What retention/deletion policy is required?
10. Which data fields can be imported from Marksoft?
