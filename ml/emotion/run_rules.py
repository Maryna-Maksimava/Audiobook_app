"""Rule baseline (ab_textprep.emotion_rules) on every evaluation set."""
from ab_textprep.emotion_rules import classify

from common import EVAL_SETS, save, splits

if __name__ == "__main__":
    s = splits()
    for name in EVAL_SETS:
        if name in s:
            save("rules", name, s[name], [classify(t) for t in s[name]["text"]])
