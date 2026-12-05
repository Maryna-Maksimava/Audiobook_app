# Audiobook app — build summary

Source: `BA_Maksimava_Maryna.md` (full conversion). Section refs `§` point there. Academic/market/survey/refs dropped.

## What
Self-hosted client-server system: upload PDF/EPUB/DOCX → server pipeline → multi-voice, emotion-aware audiobook with synced text player. Playback starts when the first chunk is ready. Web client (+ Android wrapper, iPhone PWA). RU primary, EN secondary.

Differentiators vs. existing tools: open/self-hostable, no recurring cost, dialogue/narrator voices, emotion → synthesis params, clickable sentence-synced text, start before full render.

## Architecture
- Thin clients (web app; Android wrapper; PWA on iOS) → API → job queue → independent stage workers → object storage.
- Phone never synthesises; it only plays server-generated chunks. Needs network while listening. Offline = out of scope. On-device is a documented fallback only for fast neutral voices (unmeasured).
- Min 2 independent backend services (API, text analysis, TTS) over a message queue; containers; CI/CD; OpenAPI 3.0.
- Reference stack (replaceable): Python REST API, relational DB, message queue, S3-compatible storage, Docker Compose, **one worker process per TTS model**.
- Hosting: Docker Compose package, one command, on a GPU PC or cloud GPU VM. No public service operated. Demo: phone → home network or tunnel.
- Reference HW: PC with consumer RTX-class GPU.

## Pipeline (chunks of 20–50 sentences)
| # | Stage | In → Out |
|---|---|---|
| 1 | Extraction | file → plain text + chapters (from doc structure only: EPUB nav doc, PDF bookmarks/headings; none → 1 chapter) |
| 2 | Preprocess | numbers/dates/abbrevs → speakable (Should) |
| 3 | Segment | sentences + dialogue/narration flag (dashes, quotes) |
| 4 | Emotion tag | sentence → 1 of 6: joy, sadness, surprise, fear, anger, neutral |
| 5 | Synthesis | chunk + voice + label → per-sentence audio + duration |
| 6 | Encode | AAC (iOS compat), loudness normalised |
| 7 | Delivery | manifest: sentences with text, audio URL, duration |

- Delivery: plain HTTPS + range requests; client **polls manifest** for ready chunks. No streaming protocol.
- Chunking gives: early playback, per-chunk retry, voice switch re-queues only remaining chunks.
- Retry: redeliver up to 3×, then mark `failed`; player skips + shows notice.
- Click on ungenerated sentence → prioritise in queue, show "preparing".
- Voice switch: keep generated audio, cancel pending after the current sentence, re-queue the rest with the new voice. Warn and keep the voice if it does not support the book's language.

## Data model
- **User**: Google id, email, display name
- **Book**: owner, file ref, status, language
- **Chapter**
- **Segment** (central entity): text, position, dialogue flag, emotion label, voice, status pending/done/failed, audio ref, duration. Enables highlight, click-seek, resume, voice switch.
- **Voice**: name, class, model, language
- **Job/Progress**: chunk states, playback position

## TTS models (candidates, verify Russian quality + licences before commit)
| Model | Expression control | HW | Licence |
|---|---|---|---|
| Kokoro | none (speed only), fixed style per voice | 82M, CPU or small GPU | Apache-2.0 (espeak-ng dep is GPLv3) |
| Qwen3-TTS | text instructions (1.7B), reference clip (Base) | 0.6B/1.7B, consumer GPU | Apache-2.0 |
| Chatterbox | "exaggeration" param (EN documented), ref clip; multilingual incl. RU | ~0.5B, GPU | MIT; **repo retired Aug 2026** |

- Hide models behind **one voice interface**. Two voice classes: fast neutral (default) vs. slower expressive (GPU).
- Emotion → params: style hint if the model supports it; otherwise **fallback to rate/pause/volume** (required for every model).
- Expressive control in Russian is unproven. Test early on single sentences (R1).

## Emotion classifier
- 6 classes, sentence-level. Train on CEDR (~9.4k RU short texts, mostly social media/news → domain shift on fiction).
- Compare: rule-based baseline, TF-IDF+LogReg, RuBERT, zero-shot LLM.
- Test set: 200–300 hand-labelled public-domain book sentences. Metric macro-F1.
- Invalid/empty text → `neutral`, log, don't raise.
- Labels only change style, never filter content.

## Functional requirements (Must = MVP)
**Must**
- US-01 Google sign-in; server verifies ID token; invalid/expired → rejected, no session
- US-02 Upload PDF/EPUB/DOCX ≤100 MB; other types/oversize → error, nothing stored; text PDFs only (no OCR)
- US-03 Library lists only the user's files + status; delete removes text, audio, DB rows
- US-04 Chapters + sentences automatically
- US-07 Emotion label per sentence
- US-08 ≥2 voice classes; 5 s preview button
- US-09 Chunked generation + progress; play before done
- US-10 Emotion changes reading (style hint or rate/pause/volume)
- US-13 Play/pause/seek/speed (1.5× no pitch shift)/sleep timer; audio starts ≤2 s
- US-14 Text view with current sentence highlighted + scrolled into view
- US-15 Click sentence to jump (≤2 s)
- US-21 Classifier eval + listening test harness (research deliverable)

**Should**: US-05 text normalisation, US-06 dialogue detection, US-12 dialogue voice, US-11 voice switch mid-listen, US-16 resume position, US-17 chapter list, US-19 Android wrapper + iPhone PWA, US-22 logs/queue metrics, US-23 one-command deploy.
**Could**: US-18 "Open with" intake, US-20 export audio files with chapter marks.
**Drop order if short on time**: dialogue voices (12) → voice switch (11) → mobile wrappers (19) → export (20).

## Non-functional (testable)
- NFR-1 Time to first audio ≤30 s p95 (300-page EPUB, standard voice, reference PC)
- NFR-2 RTF ≤0.5 standard voices, ≤1.0 expressive on the reference GPU. If slower: pre-generate, player shows ready position
- NFR-3 Manifest API ≤300 ms p95 at 10 concurrent users
- NFR-4 HTTPS (TLS ≥1.2); Google ID token verified server-side; 0 cross-user file access in the access-control tests
- NFR-5 Upload ≤100 MB, 3 allowed types, others 100 % rejected
- NFR-6 No queued job lost on worker kill (fault-injection test); ≥95 % uptime during demo
- NFR-7 Usability: task success ≥80 %, SUS ≥68 (≥5 users)
- NFR-8 WCAG 2.1 AA on 4 key screens: 0 critical violations, contrast ≥4.5:1, full keyboard operation of the player
- NFR-9 ≥70 % line coverage on pipeline + API
- NFR-10 100 % endpoints in OpenAPI 3.0; one-command start; CI tests on each commit

## Screens (mockups M1–M4, Fig 2.2 / media/image4.png)
Four key screens, not named in text; look at the image for exact layout. Likely upload/voice select, library, generation progress, player.

## Out of scope
OCR; header/footer heuristics for PDFs; per-character voices; TTS training/fine-tuning; voice cloning of real people; commercial TTS APIs as the main engine; native iOS; native UI; social; payments; public hosted service; on-device synthesis; word-level highlight; offline phone mode; app-store publication; languages beyond RU/EN.

## Gotchas / constraints
- Google OAuth is blocked in embedded webviews → the mobile wrappers need a native sign-in plugin.
- AAC output for iOS compatibility.
- Synthetic voices must be labelled as synthetic.
- Privacy: no tracking, no third-party sharing, no model training on documents, logs kept 30 days, delete-on-user-delete.
- Show attributions for models and datasets in the app. Verify the licence of each model and dataset (incl. CEDR) before use.
- PDF extraction is weak (columns, footnotes). Show the extracted text so the user sees what will be read.
- Measure RTF of each model in the first sprint (R9). Baselines for KPI-1/2 are measured before implementation.

## KPIs (to build measurement hooks for)
- KPI-1: time from "confirm upload" to first playable chunk, ≤30 s p95 (20 runs)
- KPI-2: macro-F1 ≥ rule baseline (aim +0.10)
- KPI-3: MOS(emotion-aware) − MOS(neutral) ≥ +0.3, or a documented non-result (≥10 listeners, 3 passages, blind, random order)
- KPI-4: ≥80 % unaided "upload and listen" success (≥5 users)

## Top risks → mitigation
- R1/R2: RU emotion/quality weak → shortlist 3 models, listen first, keep the fallback.
- R3: classifier domain shift → hand-labelled book set.
- R4: scope → MoSCoW drop order above.
- R5/R9: GPU cost / slow expressive voices → small voices by default, chunked pre-gen, auto-shutdown cloud.
- R6: bad PDF extraction → structure-only chapters, text PDFs only.

## Open questions (not decided in the doc)
- Concrete stack: framework, DB, queue broker, object store, frontend framework, Android wrapper tech (Capacitor?).
- Auth session mechanism after Google token verification (JWT/cookie).
- Voice catalogue: which voices per model, sample generation.
- Exact dialogue detection rules for RU (dashes) vs EN (quotes).
- Chunk size within 20–50 and the sentence-splitter library for RU.
