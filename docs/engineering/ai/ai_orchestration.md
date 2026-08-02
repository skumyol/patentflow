# AI Orchestration

## Components

- ContextBuilder
- PromptTemplateRegistry
- LLMClient
- OutputValidator
- SourceLinker
- SafetyChecker
- AIDraftRepository

## Flow

```text
User selects AI task
  → Permission check
  → ContextBuilder retrieves permitted matter context
  → Prompt contract selected
  → Prompt assembled
  → LLM called
  → Output validated against JSON schema
  → Safety checks run
  → Sources linked
  → Draft saved
  → User reviews
```

## Required metadata

Every AI run stores:

- user_id
- matter_id
- task_type
- model/provider
- prompt contract id
- input document ids
- output
- source links
- token usage if available
- confidence
- created_at

## Safety checks

- Missing required identifiers
- Date hallucination
- Application number mismatch
- Uncited factual claims
- Unsupported legal conclusion
- Forbidden finality language
