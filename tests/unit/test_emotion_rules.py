"""ab_textprep.emotion_rules: the rule baseline (docs/emotion.md)."""
import pytest

from ab_textprep.emotion_rules import LABELS, classify


@pytest.mark.parametrize("text, label", [
    ("Наконец-то пришло письмо от брата, она была так счастлива!", "joy"),
    ("Я рад тебя видеть.", "joy"),
    ("Она тихо плакала у окна, и слёзы капали на письмо.", "sadness"),
    ("Вдруг дверь распахнулась.", "surprise"),
    ("Неужели это правда?!", "surprise"),
    ("Мне страшно идти туда одной.", "fear"),
    ("Он злобно посмотрел на неё и рявкнул.", "anger"),
    ("Деревня стояла на высоком берегу.", "neutral"),
    ("Я не рад этой новости.", "neutral"),                 # negation
    ("Что ты делаешь?!", "surprise"),                       # ?! with no marker
])
def test_rules(text, label):
    assert classify(text) == label


def test_labels_are_the_six_of_the_app():
    assert LABELS == ("joy", "sadness", "surprise", "fear", "anger", "neutral")


def test_worker_falls_back_to_rules_without_a_model(tmp_path):
    from ab_textprep import emotion
    m = emotion.load(str(tmp_path / "missing"))
    assert m.name == "rules" and m(["Мне страшно.", "Он сел."]) == ["fear", "neutral"]


def test_onnx_model_when_installed():
    """Runs only on a machine with the trained model (data/models/emotion/bert-tiny-onnx, ml/emotion)."""
    import pathlib
    folder = pathlib.Path(__file__).parents[2] / "data" / "models" / "emotion" / "bert-tiny-onnx"
    if not (folder / "model.onnx").exists():
        pytest.skip("no trained model on this machine")
    from ab_textprep import emotion
    m = emotion.load(str(folder))
    out = m(["Наконец-то пришло письмо, она была так счастлива!", "Она плакала всю ночь.", "Он сел за стол."] * 20)
    assert m.name == "bert-tiny-onnx" and len(out) == 60 and set(out) <= set(LABELS)
    assert out[:3] == ["joy", "sadness", "neutral"]
