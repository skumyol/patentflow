# Interaction Flow: Upload Official Letter → AI Draft

Status: Draft

## Flow

```text
User opens Matter Cockpit
  → Uploads official letter
    → System extracts text/OCR
      → System classifies document
        → System extracts facts/action/deadline candidates
          → User reviews and accepts/rejects
            → User opens AI Draft Studio
              → Selects task: Client Email or Petition Draft
                → System builds matter context
                  → AI generates draft
                    → User edits
                      → Reviewer approves
                        → User exports or shares
```

## Critical safeguards

- Extracted facts require review.
- Deadline candidates require review.
- AI draft is not final.
- Export requires permission.
- Every important action is audited.
