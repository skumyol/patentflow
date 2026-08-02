# SOLID, applied to this stack

Not the textbook version — the specific mistake each principle catches, in
Python/FastAPI (backend) and React/TypeScript (frontend), because that's
what actually shows up in a junior's first few PRs here.

## S — Single Responsibility

**Mistake:** a route handler that validates input, calls the OCR encoder,
writes to three tables, and sends a notification, all inline.

```python
# Wrong: route does everything
@router.post("/documents/{id}/process")
async def process(id: UUID, db: Session = Depends(get_db)):
    doc = db.query(Document).get(id)
    image = download_from_s3(doc.storage_key)
    result = call_openrouter_api(image)   # HTTP call inline in the route
    doc.extracted_data = parse(result)
    db.commit()
    send_email(doc.uploaded_by)
```

**Fix:** the route calls a service function; the service owns the
extraction → persistence → notification sequence; each of those is
independently testable without spinning up FastAPI.

## O — Open/Closed

**Mistake:** adding a second OCR provider by inserting `if provider ==
"monkey": ... elif provider == "paddle": ...` inside the code that calls the
encoder.

**Fix:** each provider implements the same small interface
(`encode(image_bytes) -> dict`); adding a provider means adding a class, not
editing the call site. (We deliberately have **one** implementation right
now — [ADR-0001](adr/0001-ocr-vlm-model-selection.md) — the interface exists
so adding the second one later is additive, not a rewrite. Don't build the
second implementation speculatively; just don't paint yourself into a corner
on the first one.)

## L — Liskov Substitution

**Mistake:** a fallback OCR encoder that returns `None` on failure instead
of raising, while the primary raises — now the calling code has to
special-case which encoder it's talking to.

**Fix:** every `VisionEncoder` implementation either returns the same shape
of result or raises the same exception type. If a caller has to check "which
encoder is this" to know how to handle the response, the interface is
broken.

## I — Interface Segregation

**Mistake:** one giant `DocumentService` with 20 methods (CRUD, OCR
triggering, deadline logic, notification sending) that every caller depends
on in full, so a change to notification logic risks breaking something that
only used the CRUD methods.

**Fix:** split by what callers actually need — a repository for
persistence, a separate service for the OCR/extraction workflow, a separate
one for deadlines. A junior touching deadlines shouldn't need to understand
the OCR pipeline to make a safe change.

## D — Dependency Inversion

**Mistake:** a service function that calls `boto3` (S3) or `httpx` directly
against OpenRouter, so testing it requires mocking a third-party SDK, and
swapping local-disk storage for S3 means touching every call site.

**Fix:** depend on the small interfaces this repo defines (`Storage`,
`VisionEncoder`), inject the concrete implementation (local disk vs S3, via
config), and test against a fake implementation of the interface — no
network mocking required.

## The one rule that matters more than any of the above

**Don't build the abstraction before there's a second thing to abstract
over.** One `VisionEncoder` interface with one implementation is fine — it
costs nothing and pays off later. A `VisionEncoderFactory` with a plugin
registry for three encoders when only one exists is not SOLID, it's
speculative generality wearing a SOLID-shaped costume. If you're not sure
which this is, ask: "do I have two real cases right now, or one real case
and a guess about the future?" Only the first one earns the abstraction.
