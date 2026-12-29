"""5 s samples of the voices for the voice picker (US-08): `python -m ab_tts.samples [voice ...]`.

Run once on the machine with the model (`make voice-samples`, after `make tts-env`). Each sample is the same
Russian sentence, so the voices can be compared; it goes to `voices/<model>/<voice>.m4a` in the shared
storage (`BLOB_DIR`), where `library` finds it (`GET /voices` gives `sample_url` only for a voice whose file
exists). A sample that is already there is kept unless `--force`.
"""
import argparse
import io
import logging

from ab_common import log, storage

from . import adapters
from .encode import to_m4a

MODEL = "qwen3-tts-1.7b"            # tts_model.code of the seeded voices
VOICES = ["ryan", "serena"]
TEXT = {"ru": "Здравствуйте! Я прочитаю вам эту книгу — спокойно, ясно и с выражением.",
        "en": "Hello! I will read this book to you, calmly, clearly and with feeling."}

lg = logging.getLogger("tts.samples")


def key(voice: str, model: str = MODEL) -> str:
    return f"voices/{model}/{voice}.m4a"


def main(argv: list[str] | None = None) -> None:
    log.setup("tts")
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("voices", nargs="*", default=VOICES)
    a.add_argument("--language", default="ru", choices=sorted(TEXT))
    a.add_argument("--force", action="store_true")
    args = a.parse_args(argv)
    store = storage.default()
    todo = [v for v in args.voices if args.force or not store.path(key(v)).exists()]
    if not todo:
        lg.info("all samples exist; nothing to do (--force makes them again)")
        return
    model = adapters.load()
    for v in todo:
        samples, rate = model.synth(TEXT[args.language], args.language, v, None)
        data, ms = to_m4a(samples, rate)
        store.put(key(v), io.BytesIO(data))
        lg.info("sample %s: %.1f s -> %s", v, ms / 1000, key(v))


if __name__ == "__main__":
    main()
