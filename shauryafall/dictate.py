"""Typing exactly what is said, word by word, without asking the model.
"type ..." or "लिखो ..." types the rest of that sentence; "start typing" or "लिखना शुरू करो" types everything until "stop typing"."""
import re

_END = r"[\s.!,?।]*"
ON = re.compile(rf"^(?:start (?:typing|writing|dictation)|dictation on|(?:लिखना|टाइप करना) (?:शुरू|चालू)(?: कर(?:ो| दो)?)?|"
                rf"likhna (?:shuru|chalu)(?: karo)?){_END}$", re.I)
OFF = re.compile(rf"(?:^|\s)(?:stop (?:typing|writing|dictation)|dictation off|(?:लिखना|टाइप करना) (?:बंद|रोक)(?: कर(?:ो| दो)?| दो)?|"
                 rf"likhna band(?: karo)?){_END}$", re.I)
LEAD = re.compile(r"^\s*(?:type|likho|लिखो|टाइप करो)(?:\s+(?:कि|की|ki|this|that)(?=\s))?[\s:,\-]+", re.I)
HOLD = re.compile(r"^(?:stop|लिखना|टाइप|likhna|dictation)$", re.I)     # may be the start of "stop typing"


def _plain(w):
    return w.lower().strip(" .,!?।\"'…")


class Dictation:
    def __init__(self):
        self.on = False
        self._new()

    def _new(self):
        self.prev, self.sent, self.last, self.line = [], 0, "", False

    def off(self):
        self.on = False
        self._new()

    def feed(self, text, final, may_start=True):
        """(what to type now, what to tell the user). None when this speech is not dictation."""
        text = text.strip()
        note = ""
        if final and ON.match(text):
            self.off()
            self.on = True
            return "", "Typing what you say. Say 'stop typing' to end."
        lead = LEAD.match(text)
        if not (self.on or self.line):
            if not (may_start and lead):
                return None
            self.line = True
        if final and self.on and (end := OFF.search(text)):
            text, note = text[:end.start()], "Typing stopped."
        words = text.split()
        skip = len(lead.group(0).split()) if self.line and lead else 0
        if final:
            k = self.sent
            if k:                               # the finished version may have a word more or less
                near = sorted((i for i, w in enumerate(words) if _plain(w) == self.last and abs(i + 1 - k) <= 3),
                              key=lambda i: abs(i + 1 - k))
                k = near[0] + 1 if near else min(k, len(words))
            out = words[max(k, skip):]
            self._new()
            if note:
                self.on = False
        else:
            same = 0
            for a, b in zip(self.prev, words):
                if _plain(a) != _plain(b):
                    break
                same += 1
            self.prev = words
            start = max(self.sent, skip)
            stop = next((i for i in range(start, same) if HOLD.match(_plain(words[i]))), same)
            out = words[start:stop]
            if out:
                self.sent, self.last = stop, _plain(words[stop - 1])
        return (" ".join(out) + " " if out else ""), note
