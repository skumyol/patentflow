# Test Strategy

## Test levels

- Unit tests
- API integration tests
- Permission tests
- UI tests
- AI contract tests
- Document parsing regression tests
- Deadline rule tests
- Import tests
- Security tests

## Must-have test suites

### Permission suite

Every module must prove unauthorized users cannot access restricted data.

### Deadline suite

Deadline calculations and overrides must be deterministic and audited.

### AI suite

AI outputs must pass schema validation and forbidden behavior checks.

### Parser suite

Known documents should extract expected fields or correctly report low confidence.

## Golden datasets

Use anonymized examples only.
