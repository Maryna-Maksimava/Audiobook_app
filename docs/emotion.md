# Emotion classifier

Kind: study doc (thesis item 6, BA US-07, US-21, KPI-2). State 2026-12-30: four methods are compared with the rule baseline on the CEDR test set; the best one, a fine-tuned ruBert-base, labels every sentence in the `annotate` worker. The book test set is drawn (250 sentences from nine public-domain stories) and waits for the owner's labels.

## 1. The task

Every sentence of a book gets one of six labels: joy, sadness, surprise, fear, anger, neutral (`SUMMARY.md`, "Emotion tag"). The label travels with the sentence to the speech worker. For voices that follow emotion hints (Qwen3-TTS presets, D31) the worker turns the label into a short English instruction such as "Speak in a sad, quiet tone" (`workers/tts/src/ab_tts/worker.py`, `INSTRUCT`). A neutral sentence gets no hint.

The metric is macro-F1: the F1 score of each class, averaged with equal weight. Plain accuracy would reward a model that calls everything neutral, the largest class. The BA target (KPI-2): at least the rule baseline, aim +0.10.

## 2. Data

**CEDR** (Corpus for Emotions Detecting in Russian-language text sentences; Sboev, Naumov, Rybka, 2021; `sagteam/cedr_v1` on Hugging Face, config `main`). Licence: the dataset card and its GitHub repository state Apache License 2.0; the texts themselves come from LiveJournal posts, Lenta.ru news and Twitter. Each sentence has zero or more of joy, sadness, surprise, fear, anger; zero means neutral.

| Split | Sentences | Left out (two or more labels) | Used |
|---|---|---|---|
| train | 7 528 | 107 | 7 421: 90 % train, 10 % dev (stratified, seed 13) |
| test | 1 882 | 20 | 1 862 |

Multi-label sentences (1.4 %) are left out so that each sentence has exactly one class, as the app needs. The dev set chooses the training settings (the C of the logistic regression, the epoch of the BERT models); the test set is used only for the numbers below.

**Domain shift.** CEDR is social media and news; the app reads fiction. CEDR was also collected by searching for emotive marker words, so its emotional sentences say their emotion out loud more often than a novel does. The CEDR score is therefore an upper bound for books. The **book test set** (200–300 sentences of public-domain Russian fiction, labelled by hand) measures the real domain (§5).

## 3. Methods

All code is in `ml/emotion/` and runs in its own environment `.venv-ml` (`make emotion-env`, `make emotion-train`).

```mermaid
flowchart LR
    C[("CEDR<br/>train / dev / test")] --> R["rules<br/>marker words"]
    C --> T["TF-IDF +<br/>logistic regression"]
    C --> BT["rubert-tiny2<br/>fine-tuned"]
    C --> BB["ruBert-base<br/>fine-tuned"]
    C --> L["Qwen3-4B-Instruct<br/>zero-shot"]
    R & T & BT & BB & L --> E["results/*.json<br/>report.py → REPORT.md"]
    BB --> O["export_onnx.py<br/>model.onnx"] --> A["annotate worker<br/>(CPU, onnxruntime)"]
```

1. **Rules (baseline)**, `workers/textprep/src/ab_textprep/emotion_rules.py`. A hand-made list of marker stems per emotion ("счаст", "плак", "страш", "злоб", "удив", …). Every word that starts with a stem counts for its emotion, unless "не" or "ни" stands right before it ("не рад"). The emotion with most markers wins; "!" strengthens joy, anger and surprise when they already have a marker; "?!" alone means surprise; no marker means neutral. It lives in the worker, not in `ml/`, because it is also the fallback when no trained model is installed.
2. **TF-IDF + logistic regression**, `run_tfidf.py`. Word 1–2-grams and character 2–5-grams (character n-grams catch Russian word endings), balanced class weights, C chosen on dev (C = 2).
3. **rubert-tiny2 fine-tuned**, `run_bert.py tiny`. `cointegrated/rubert-tiny2` (29 M parameters, MIT). A classification layer on top, all weights trained: AdamW, learning rate 5e-5, batch 32, linear warm-up and decay, up to 8 epochs; best dev epoch kept (4).
4. **ruBert-base fine-tuned**, `run_bert.py base`. `ai-forever/ruBert-base` (178 M parameters, Apache-2.0), same recipe with learning rate 3e-5, up to 4 epochs; best dev epoch 2. Training takes 25 s per epoch on the RTX 3060.
5. **Zero-shot LLM**, `run_llm.py`. `Qwen/Qwen3-4B-Instruct-2507` (Apache-2.0), no training. The sentence goes into a prompt that lists the six labels. Instead of letting the model write freely, the answer is read from its next-token scores, restricted to the first token of each label word, so it is always one of the six.

## 4. Results on the CEDR test set

Full table with per-class F1 and the confusion matrix: `ml/emotion/results/REPORT.md` (generated).

| Method | macro-F1 | vs. rules | accuracy | Speed per sentence |
|---|---|---|---|---|
| Rules (baseline) | 0.494 | — | 0.533 | < 0.1 ms CPU |
| TF-IDF + logistic regression | 0.669 | +0.175 | 0.740 | 0.15 ms CPU |
| rubert-tiny2, fine-tuned | 0.726 | +0.233 | 0.798 | 0.8 ms CPU (ONNX) |
| **ruBert-base, fine-tuned** | **0.791** | **+0.297** | **0.843** | 23 ms CPU (ONNX), 0.6 ms GPU |
| Qwen3-4B-Instruct, zero-shot | 0.619 | +0.125 | 0.627 | 56 ms GPU |

What the numbers say:

- Every method beats the rule baseline by more than the +0.10 the BA asks for. The fine-tuned ruBert-base is best by a clear margin.
- **Anger is the hardest class** for all methods (F1 0.34–0.55). In the confusion matrix of ruBert-base, 41 of 121 angry sentences are called neutral: anger in CEDR is often sarcasm or a complaint without angry words.
- **The zero-shot LLM is below the trained models** and calls many neutral sentences emotional (neutral F1 0.58). Without training it does not learn CEDR's idea of "neutral". It is also the slowest and needs 8 GB of GPU memory, which the speech model uses.
- The rule baseline is weakest on sadness (0.31): many sad sentences in CEDR have no sad word at all.

## 5. The book test set (waits for labels)

**Stories.** Nine Russian classics from Wikisource in modern spelling, 3 000 sentences: Гоголь «Шинель», Тургенев «Муму», Толстой «Кавказский пленник» and «После бала», Чехов «Смерть чиновника», «Толстый и тонкий», «Хамелеон», «Тоска», Куприн «Чудесный доктор». All are public domain; they were chosen to cover every emotion (grief, fear, anger, joy, a turn from joy to horror). Files and editions: `ml/emotion/data/books/SOURCES.md`.

**Sheet.** `make emotion-sheet` (`ml/emotion/make_sheet.py`) prepares it from that folder. The books go through the app's own text preparation; sentences of 4–60 words form the pool. Half of the sheet is drawn at random. The other half is drawn from sentences that ruBert-base calls emotional, the same number per emotion, because in fiction most sentences are neutral and a random sample would hold only a handful of angry ones. Which half a sentence came from is kept in `book_test_meta.csv`, out of sight of the person labelling, and the report also gives each model's score on the random half alone, where no model influenced the choice.

The sheet drawn on 2026-12-30 holds 250 sentences: 125 random and 25 per emotion that the model saw. The person labelling opens `ml/emotion/data/book_test.xlsx` in Excel and picks one of the six labels (in Russian) from the drop-down list of each row; the sentence before is shown in grey for context, and the sheet starts with a short instruction. `make emotion-train` copies the labels into `book_test.csv` and reports every method on both sets; a partly labelled sheet is scored on the labelled rows.

## 6. In the app

`annotate` labels every sentence of a Russian chapter (`workers/textprep/src/ab_textprep/emotion.py`). The trained model runs as ONNX on the CPU with onnxruntime and the tokenizers library, so the worker image does not need PyTorch. The export was checked: ONNX and PyTorch give the same label on all 1 862 test sentences. The model folder comes from `data/models/emotion/<EMOTION_MODEL>` on the host, mounted read-only into the container; default `bert-base-onnx`. Without the folder (CI, a fresh install) the rule baseline labels the sentences. The text file records which one did, e.g. `"annotator": "rules-1+emotion:bert-base-onnx"`.

Cost: 23 ms per sentence on the CPU, so a 5 000-sentence book takes about two minutes, spread over the parallel chapter jobs (D26). A weaker server can use `EMOTION_MODEL=bert-tiny-onnx` (0.8 ms per sentence, macro-F1 0.726).

Checked 2026-12-30: unit tests of the rules and of the worker with and without a model (`tests/unit/test_emotion_rules.py`, `tests/unit/test_textprep.py`); the integration test expects a label on every sentence of the test book; on the dev stack the worker logged `emotions by bert-base-onnx`, and the test book got joy for "К Новому году приедет!", fear for "Руки у неё дрожали.", sadness for "Бабушка ничего не ответила.", neutral for the descriptive sentences.
