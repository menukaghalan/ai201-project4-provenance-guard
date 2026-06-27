# Provenance Guard

Provenance Guard is a Flask backend for creative sharing platforms. It accepts text submissions, classifies whether the content appears AI-generated or human-written, returns a confidence score and reader-facing transparency label, records every decision in a structured audit log, and lets creators appeal classifications.

## Architecture Overview

Submission flow:

```text
POST /submit -> validate text + creator_id -> Groq LLM classifier
-> stylometric heuristics -> combined confidence score
-> transparency label -> structured audit log -> JSON response
```

Appeal flow:

```text
POST /appeal -> find original content_id -> save creator reasoning
-> update status to under_review -> structured audit log -> confirmation response
```

The system uses two independent detection signals. The LLM signal makes a holistic semantic and stylistic judgment. The stylometric signal measures structural features such as sentence length variation, vocabulary diversity, punctuation density, and casual markers. The final label is based on the combined score, not either signal alone.

## How To Run Locally

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Create a `.env` file:

```txt
GROQ_API_KEY=your_key_here
```

Run the Flask app:

```powershell
python app.py
```

The app runs at:

```txt
http://localhost:5000
```

If `GROQ_API_KEY` is missing or the Groq API call fails, the project uses a local fallback approximation for the LLM signal so the demo still works. The response and audit log show whether the LLM signal came from `groq_llm` or `local_fallback`.

## API Endpoints

### POST /submit

Request:

```json
{
  "text": "The submitted creative text",
  "creator_id": "test-user-1"
}
```

Response:

```json
{
  "attribution": "likely_ai",
  "confidence": 0.732,
  "content_id": "generated-uuid",
  "creator_id": "test-user-1",
  "label": "Our system found strong signs that this content may have been AI-generated. This label is based on multiple signals and may be appealed by the creator.",
  "signals": {
    "llm_score": 0.78,
    "llm_source": "groq_llm",
    "stylometric_score": 0.643,
    "stylometric_metrics": {}
  },
  "status": "classified"
}
```

### POST /appeal

Request:

```json
{
  "content_id": "generated-uuid",
  "creator_reasoning": "I wrote this myself from personal experience."
}
```

Response:

```json
{
  "content_id": "generated-uuid",
  "message": "Appeal received and content marked under review.",
  "status": "under_review"
}
```

### GET /log

Returns recent audit log entries:

```json
{
  "entries": []
}
```

## Detection Signals

### Signal 1: Groq LLM Classifier

The first signal asks Groq's `llama-3.3-70b-versatile` model to estimate whether the text appears AI-generated. It returns an AI-likelihood score from `0.0` to `1.0`.

Why I chose it:

The LLM can evaluate holistic qualities such as generic transitions, overly balanced wording, unnatural explanatory structure, and semantic flow.

What it misses:

It may misclassify polished human writing, formal essays, non-native English writing, or very short texts. It can also be inconsistent because AI detection is not a solved problem.

### Signal 2: Stylometric Heuristics

The second signal measures observable text features:

- Sentence length variation
- Type-token ratio, or vocabulary diversity
- Punctuation density
- Casual marker count
- Average sentence length

Why I chose it:

This signal is structurally different from the LLM signal. It does not ask a model for a judgment; it measures properties of the text directly.

What it misses:

It can misread poetry, short posts, formal human essays, intentionally simple prose, or AI text that has been edited by a person.

## Confidence Scoring

Both signals return AI-likelihood scores from `0.0` to `1.0`.

```txt
combined_score = (0.65 * llm_score) + (0.35 * stylometric_score)
```

Thresholds:

```txt
0.00 - 0.30 = likely_human
0.31 - 0.69 = uncertain
0.70 - 1.00 = likely_ai
```

I intentionally made `likely_ai` require a score of at least `0.70` because a false positive is harmful on a creative platform. A borderline score like `0.51` should not produce the same label as a high-confidence score like `0.95`.

Example high-confidence AI-style submission:

```txt
Artificial intelligence represents a transformative paradigm shift in modern society. It is important to note that while the benefits of AI are numerous, it is equally essential to consider the ethical implications. Furthermore, stakeholders across various sectors must collaborate to ensure responsible deployment.
```

Expected behavior: high or upper-mid AI-likelihood score because the writing is formal, generic, uniform, and uses common AI-style phrasing.

Observed Groq-backed local test result:

```txt
attribution: likely_ai
confidence: 0.829
llm_score: 0.800
llm_source: groq_llm
stylometric_score: 0.883
label: high-confidence AI variant
```

Example lower-confidence/human-style submission:

```txt
ok so i finally tried that new ramen place downtown and honestly? underwhelming. the broth was fine but they put WAY too much sodium in it and i was thirsty for like three hours after. my friend got the spicy version and said it was better. probably won't go back unless someone drags me there
```

Expected behavior: lower AI-likelihood score because the writing has casual markers, uneven pacing, personal details, and informal punctuation.

Observed local test result:

```txt
attribution: likely_human
confidence: 0.237
llm_score: 0.200
llm_source: groq_llm
stylometric_score: 0.307
label: high-confidence human variant
```

Example uncertain submission:

```txt
I have been thinking a lot about remote work lately. There are real tradeoffs: flexibility and no commute on one side, isolation and blurred work-life boundaries on the other. Productivity seems to depend a lot on the person, the role, and whether the team communicates clearly.
```

Observed Groq-backed uncertain result:

```txt
attribution: uncertain
confidence: 0.375
llm_score: 0.200
llm_source: groq_llm
stylometric_score: 0.701
label: uncertain variant
```

## Transparency Labels

| Variant | Exact label text |
| --- | --- |
| High-confidence AI | "Our system found strong signs that this content may have been AI-generated. This label is based on multiple signals and may be appealed by the creator." |
| High-confidence human | "Our system found strong signs that this content was likely written by a human. This label reflects the available evidence but is not a guarantee." |
| Uncertain | "Our system could not confidently determine whether this content was written by a human or generated by AI. Readers should treat the attribution as uncertain." |

These labels avoid absolute claims. The AI label says "may have been" and explicitly mentions the creator can appeal. The uncertain label tells readers not to overinterpret the result.

## Appeals Workflow

Creators can contest a classification by sending `content_id` and `creator_reasoning` to `POST /appeal`.

When an appeal is submitted, the system:

1. Finds the original classification.
2. Saves the creator's reasoning.
3. Updates the classification status to `under_review`.
4. Writes a separate appeal event to the audit log.
5. Returns a confirmation response.

Automated reclassification is not included. A human reviewer would use the audit log to review the original result, signal scores, text excerpt, creator ID, and appeal reasoning.

## Rate Limiting

The submission endpoint uses Flask-Limiter:

```txt
10 submissions per minute
100 submissions per day
```

I chose these limits because a normal creator is unlikely to submit more than 10 pieces in a minute or 100 in a day. The minute limit blocks rapid scripted abuse, while the daily limit still leaves enough room for realistic testing and heavy but legitimate users.

To test rate limiting:

```powershell
1..12 | ForEach-Object {
  curl.exe -s -o NUL -w "%{http_code}`n" -X POST http://localhost:5000/submit `
    -H "Content-Type: application/json" `
    -d "{\"text\":\"This is a test submission for rate limit testing purposes only.\",\"creator_id\":\"ratelimit-test\"}"
}
```

Expected result: the first 10 requests return `200`, and later requests return `429`.

Observed local server behavior:

```txt
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 200
POST /submit -> 429
POST /submit -> 429
```

## Audit Log

Audit entries are stored in `audit_log.json` and exposed through `GET /log`.

Classification entry shape:

```json
{
  "timestamp": "2026-06-27T00:00:00+00:00",
  "event_type": "classification",
  "content_id": "uuid",
  "creator_id": "test-user-1",
  "text_excerpt": "Submitted text excerpt...",
  "attribution": "uncertain",
  "confidence": 0.512,
  "llm_score": 0.48,
  "llm_source": "groq_llm",
  "stylometric_score": 0.571,
  "signals_used": ["groq_llm", "stylometric_heuristics"],
  "status": "classified",
  "appeal_reasoning": null
}
```

Appeal entry shape:

```json
{
  "timestamp": "2026-06-27T00:00:00+00:00",
  "event_type": "appeal",
  "content_id": "uuid",
  "creator_id": "test-user-1",
  "original_attribution": "uncertain",
  "original_confidence": 0.512,
  "creator_reasoning": "I wrote this myself from personal experience.",
  "status": "under_review"
}
```

Sample `GET /log` entries from local testing:

```json
[
  {
    "appeal_reasoning": "I wrote this myself from personal experience. My writing can sound formal because I revise heavily before posting.",
    "attribution": "likely_ai",
    "confidence": 0.829,
    "content_id": "3096cdfc-0d07-4433-a3dd-c88757d60ef3",
    "creator_id": "demo-user",
    "event_type": "classification",
    "llm_reason": "The text contains overly formal and generic phrases commonly found in AI-generated content.",
    "llm_score": 0.8,
    "llm_source": "groq_llm",
    "signals_used": ["groq_llm", "stylometric_heuristics"],
    "status": "under_review",
    "stylometric_score": 0.883,
    "timestamp": "2026-06-27T22:23:16.160690+00:00"
  },
  {
    "appeal_reasoning": null,
    "attribution": "likely_human",
    "confidence": 0.237,
    "content_id": "e10234ba-e162-46cf-be86-cf68429fde23",
    "creator_id": "demo-human",
    "event_type": "classification",
    "llm_reason": "The text contains casual language and personal opinions, indicating a human author.",
    "llm_score": 0.2,
    "llm_source": "groq_llm",
    "signals_used": ["groq_llm", "stylometric_heuristics"],
    "status": "classified",
    "stylometric_score": 0.307,
    "timestamp": "2026-06-27T22:33:49.739361+00:00"
  },
  {
    "appeal_reasoning": null,
    "attribution": "uncertain",
    "confidence": 0.375,
    "content_id": "825fa35a-99d2-4a51-a6a2-19cb515bfefa",
    "creator_id": "demo-uncertain-groq",
    "event_type": "classification",
    "llm_reason": "The text has a personal tone and nuanced discussion.",
    "llm_score": 0.2,
    "llm_source": "groq_llm",
    "signals_used": ["groq_llm", "stylometric_heuristics"],
    "status": "classified",
    "stylometric_score": 0.701,
    "timestamp": "2026-06-27T22:35:44.385576+00:00"
  },
  {
    "content_id": "3096cdfc-0d07-4433-a3dd-c88757d60ef3",
    "creator_id": "demo-user",
    "creator_reasoning": "I wrote this myself from personal experience. My writing can sound formal because I revise heavily before posting.",
    "event_type": "appeal",
    "original_attribution": "likely_ai",
    "original_confidence": 0.829,
    "status": "under_review",
    "timestamp": "2026-06-27T22:24:48.272390+00:00"
  }
]
```

## Known Limitations

This system would likely struggle with short poetry because repeated words, short lines, and low vocabulary diversity can look AI-like to the stylometric signal. It may also misclassify formal human essays because polished transitions and consistent sentence structure resemble common AI output patterns.

The system should not be treated as a final authority. It is a transparency and triage tool that records evidence, expresses uncertainty, and supports appeals.

## Spec Reflection

The planning spec helped define the score thresholds before implementation, which prevented the code from becoming a simple binary classifier. The implementation diverged slightly by adding a local fallback for the Groq signal. I added this because local demos and grading checks should still work even if the API key is missing or the external request fails.

## AI Usage

I used AI assistance to draft the architecture, scoring plan, and endpoint structure from the assignment requirements. I revised the plan to use a higher threshold for AI classification because false positives are especially harmful for creators.

I also used AI assistance to generate the first version of the Flask routes, detector functions, and audit-log helpers. I adjusted the implementation to include explicit signal metadata, a local fallback path for the Groq signal, and exact transparency label text matching the README and planning document.

## Walkthrough Checklist

In the video walkthrough, show:

1. `planning.md` architecture and thresholds.
2. `POST /submit` returning attribution, confidence, signals, and label.
3. `GET /log` showing structured classification entries.
4. `POST /appeal` changing status to `under_review`.
5. `GET /log` showing the appeal event.
6. README sections for labels, rate limiting, audit log, limitations, and AI usage.
