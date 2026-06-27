# Provenance Guard Planning

## Overview

Provenance Guard is a backend service for creative sharing platforms. It accepts text submissions, analyzes whether they are more likely human-written or AI-generated, returns a confidence score with a transparency label, and records every decision in a structured audit log. The system also lets creators appeal a classification and marks appealed content as under review.

The goal is not to claim perfect AI detection. The goal is to combine multiple imperfect signals, communicate uncertainty clearly, and give creators a fair path to contest a decision.

## Architecture

```text
POST /submit
   |
   v
Validate text + creator_id
   |
   v
Signal 1: Groq LLM classifier
   |
   v
Signal 2: Stylometric heuristics
   |
   v
Combine scores into confidence
   |
   v
Generate transparency label
   |
   v
Write structured audit log
   |
   v
Return JSON response


POST /appeal
   |
   v
Find content_id
   |
   v
Save creator reasoning
   |
   v
Update status to under_review
   |
   v
Write appeal event to audit log
   |
   v
Return confirmation
```

A submission enters through `POST /submit` with raw text and a creator ID. The API validates the request, runs an LLM-based signal and a stylometric signal, combines both into one AI-likelihood confidence score, maps that score to an attribution result and transparency label, stores the decision in the audit log, and returns the structured classification response.

An appeal enters through `POST /appeal` with a `content_id` and the creator's reasoning. The system finds the original decision, updates the content status to `under_review`, logs the appeal alongside the original classification history, and returns a confirmation.

## Detection Signals

### Signal 1: Groq LLM Classifier

This signal asks a Groq-hosted LLM to judge whether the submitted text appears AI-generated or human-written. It captures holistic patterns that are difficult to express with simple rules, such as generic phrasing, overly balanced structure, unnatural transitions, and formulaic explanation.

Output:

```text
0.0 = very likely human-written
1.0 = very likely AI-generated
```

Why this signal is useful:

The LLM can evaluate meaning, tone, and rhetorical shape across the entire passage instead of only counting words or punctuation.

Blind spots:

The LLM may over-penalize polished academic writing, non-native English writing, formal blog posts, or heavily edited human writing. It can also be inconsistent on very short text because there is not enough evidence.

### Signal 2: Stylometric Heuristics

This signal measures structural features of the text using pure Python. The implementation looks at sentence length variation, vocabulary diversity, punctuation density, and casual markers. AI-generated text often has more uniform sentence structure and less idiosyncratic variation, while human writing often has more uneven pacing and more personal/casual markers.

Output:

```text
0.0 = stylometry looks human-written
1.0 = stylometry looks AI-generated
```

Why this signal is useful:

It is independent from the LLM signal. Instead of asking a model to make a semantic judgment, it measures observable text properties. This makes the final classification less dependent on one opaque signal.

Blind spots:

Stylometric rules can misread poems, lyrics, very short submissions, intentionally minimalist prose, formal essays, and edited writing. A human can write uniformly, and AI text can be edited to look more varied.

## Confidence Scoring And Uncertainty

The combined confidence score is an AI-likelihood score from `0.0` to `1.0`.

```text
combined_score = (0.65 * llm_score) + (0.35 * stylometric_score)
```

The LLM signal receives more weight because it evaluates the full text semantically, but the stylometric signal still has meaningful influence so the system remains multi-signal.

Score interpretation:

```text
0.00 - 0.30 = likely_human
0.31 - 0.69 = uncertain
0.70 - 1.00 = likely_ai
```

A score near `0.50` means the system does not have enough evidence to make a confident attribution claim. A score of `0.95` should produce a high-confidence AI label, while a score of `0.51` should produce an uncertain label. This avoids pretending borderline results are definitive.

False positives are more harmful than false negatives in this project because labeling a real creator's work as AI-generated can damage trust and attribution. For that reason, the `likely_ai` threshold is intentionally higher than `0.50`.

## Transparency Labels

The API returns one of three exact label variants:

| Variant | Exact label text |
| --- | --- |
| High-confidence AI | "Our system found strong signs that this content may have been AI-generated. This label is based on multiple signals and may be appealed by the creator." |
| High-confidence human | "Our system found strong signs that this content was likely written by a human. This label reflects the available evidence but is not a guarantee." |
| Uncertain | "Our system could not confidently determine whether this content was written by a human or generated by AI. Readers should treat the attribution as uncertain." |

These labels are intentionally plain-language. They avoid claiming certainty and remind readers that classifications can be appealed or uncertain.

## Appeals Workflow

Any creator with a `content_id` can submit an appeal through `POST /appeal`.

Request body:

```json
{
  "content_id": "existing-content-id",
  "creator_reasoning": "I wrote this myself from personal experience..."
}
```

When an appeal is received, the system:

1. Finds the original content decision in the audit log.
2. Saves the creator's reasoning.
3. Updates the content status to `under_review`.
4. Writes a structured appeal event to the audit log.
5. Returns a confirmation response.

A human reviewer opening the appeal queue would need to see the original text excerpt, original attribution result, confidence score, individual signal scores, creator ID, creator reasoning, and current status.

## API Design

### POST /submit

Accepts:

```json
{
  "text": "The submitted creative text",
  "creator_id": "creator-123"
}
```

Returns:

```json
{
  "content_id": "uuid",
  "creator_id": "creator-123",
  "attribution": "likely_ai | likely_human | uncertain",
  "confidence": 0.82,
  "label": "Transparency label text",
  "signals": {
    "llm_score": 0.88,
    "stylometric_score": 0.71
  },
  "status": "classified"
}
```

### POST /appeal

Accepts:

```json
{
  "content_id": "uuid",
  "creator_reasoning": "Creator explanation"
}
```

Returns:

```json
{
  "content_id": "uuid",
  "status": "under_review",
  "message": "Appeal received and content marked under review."
}
```

### GET /log

Returns recent structured audit log entries:

```json
{
  "entries": []
}
```

## Edge Cases

1. A short poem with repeated simple language may score as AI-like because sentence-length variation and vocabulary diversity are limited.
2. A formal human essay may score as AI-like because it has polished transitions, consistent sentence structure, and few casual markers.
3. A lightly edited AI draft may score as uncertain because human edits can add variation and personal phrasing.
4. Very short submissions may produce unreliable scores because both the LLM and stylometric heuristics have limited evidence.

## AI Tool Plan

### Milestone 3: Submission Endpoint And First Signal

Spec sections to provide to the AI tool:

- Architecture
- Detection Signals
- API Design

Request:

Generate a Flask app skeleton with `POST /submit`, `GET /log`, and a Groq LLM classifier function that returns a score between `0.0` and `1.0`.

Verification:

Run the endpoint with sample text, confirm it returns `content_id`, attribution, confidence, label, and signal score fields, then inspect `GET /log`.

### Milestone 4: Second Signal And Confidence Scoring

Spec sections to provide to the AI tool:

- Detection Signals
- Confidence Scoring And Uncertainty
- Architecture

Request:

Generate stylometric heuristics and combine both signals using the documented `0.65 / 0.35` weighting.

Verification:

Test at least four inputs: clearly AI-like, clearly human-like, formal human writing, and lightly edited AI-like writing. Confirm scores vary meaningfully.

### Milestone 5: Production Layer

Spec sections to provide to the AI tool:

- Transparency Labels
- Appeals Workflow
- API Design
- Architecture

Request:

Generate label mapping logic, the `POST /appeal` endpoint, rate limiting on `POST /submit`, and complete structured audit logging.

Verification:

Confirm all three label variants are reachable, appeals update status to `under_review`, rate limiting returns `429`, and `GET /log` shows at least three structured entries.
