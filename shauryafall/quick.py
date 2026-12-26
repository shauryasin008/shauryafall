"""Open apps and sites the moment they are named, before the sentence is over. It only ever opens things."""
import re
from urllib.parse import quote_plus

SITES = {
    "instagram": ("insta(?:gram)?|इंस्टा(?:ग्राम)?", "https://www.instagram.com"),
    "youtube": ("you ?tube|यूट्यूब|यूटयूब", "https://www.youtube.com"),
    "whatsapp": ("whats ?app|व्हाट्सएप|वॉट्सऐप|व्हाट्सऐप", "https://web.whatsapp.com"),
    "snapchat": ("snap ?chat|स्नैपचैट", "https://web.snapchat.com"),
    "gmail": ("gmail|जीमेल", "https://mail.google.com"),
    "chatgpt": ("chat ?gpt", "https://chatgpt.com"),
    "g hub": ("(?:logitech )?(?:g[ -]?hub|जी ?हब)", "G HUB"),
    "github": ("git ?hub|गिटहब|गिट हब", "https://github.com"),
    "netflix": ("netflix|नेटफ्लिक्स", "https://www.netflix.com"),
    "amazon": ("amazon|अमेज़न|अमेजन", "https://www.amazon.in"),
    "flipkart": ("flipkart|फ्लिपकार्ट", "https://www.flipkart.com"),
    "facebook": ("facebook|फेसबुक", "https://www.facebook.com"),
    "google": ("google|गूगल", "https://www.google.com"),
    "browser": ("(?:default )?browser|ब्राउज़र|ब्राउजर", None),
    "chrome": ("(?:google )?chrome|क्रोम", "Google Chrome"),
    "spotify": ("spotify|स्पॉटिफाई", "Spotify"),
    "calculator": ("calculator|कैलकुलेटर", "Calculator"),
    "notepad": ("notepad|नोटपैड", "Notepad"),
}
# A name counts once the sentence also says to do something, wherever that stands: "मेरा browser है ना, उसको खोल के".
DO = re.compile(r"खोल|ओपन|चला|जाके|जाकर|जाओ|पे जा|पर जा|message (?:कर|भेज)|मैसेज (?:कर|भेज)|search कर|play कर|"
                r"\b(?:open|launch|go to|khol\w*|search for|play|message|text|send)\b(?! आ)", re.I)
# From here on the words may be the content of a message, not orders.
SAY = re.compile(r"\b(?:message|text|type|write|send|tell|reply)\b|मैसेज|लिख|बोल|भेज|कह", re.I)
ASKS = re.compile(r"\b(?:how|why|kaise|kyu\w*)\b|कैसे|क्यों", re.I)
NO_BEFORE = re.compile(r"\b(?:don'?t|do not|never|not|instead of)\s+(?:\w+\s+){0,2}$", re.I)
NO_AFTER = re.compile(r"\s*(?:को |तो |ko )?(?:नहीं|मत|nahi|mat\b)", re.I)


def to_open(text):
    """Names to open, in the order they were said."""
    if ASKS.search(text) or not DO.search(text):
        return []
    say = SAY.search(text)
    hits = {}
    for name, (word, _) in SITES.items():
        for m in re.finditer(rf"(?<!\w)(?:{word})(?!\w)(?!\s+chrome)", text, re.I):
            if NO_AFTER.match(text, m.end()) or NO_BEFORE.search(text[:m.start()]):
                continue
            if say and m.start() > say.start() and not re.search(r"\b(?:on|in)\s+(?:my )?$", text[:m.start()], re.I):
                continue
            hits.setdefault(name, m.start())
    return sorted(hits, key=hits.get)


# Whole sentences that are one key press. They are done at once, without asking the model. Nothing here sends or deletes.
_DO = r"(?: (?:करो|कर दो|करदो|कर|karo|kar do))?"
INSTANT = [(re.compile(rf"(?:please )?(?:{words})[\s.!,।]*", re.I), keys) for words, keys in (
    (rf"scroll down|(?:थोड़ा )?(?:नीचे|निचे|neeche|niche) (?:scroll|स्क्रॉल){_DO}|(?:scroll|स्क्रॉल) (?:नीचे|निचे|down){_DO}", "pagedown"),
    (rf"scroll up|(?:थोड़ा )?(?:ऊपर|upar|uper) (?:scroll|स्क्रॉल){_DO}|(?:scroll|स्क्रॉल) (?:ऊपर|up){_DO}", "pageup"),
    (rf"go back|पीछे जाओ|peeche jao|back जाओ", "alt+left"),
    (rf"refresh(?: (?:the )?page)?{_DO}|रिफ्रेश{_DO}", "f5"),
    (rf"copy(?: (?:this|it))?{_DO}|कॉपी{_DO}", "ctrl+c"),
    (rf"paste(?: it)?{_DO}|पेस्ट{_DO}", "ctrl+v"),
    (rf"undo(?: (?:that|it))?{_DO}", "ctrl+z"),
    (rf"select all{_DO}", "ctrl+a"),
    (rf"volume up|(?:volume|आवाज़|आवाज) (?:बढ़ाओ|बढ़ा दो|badhao)", "volumeup"),
    (rf"volume down|(?:volume|आवाज़|आवाज) (?:कम|घटाओ|kam){_DO}", "volumedown"),
    (rf"mute{_DO}|म्यूट{_DO}", "mute"),
    (rf"(?:pause|play|resume) (?:the )?(?:video|music|song)|(?:video|गाना|gana) (?:रोको|roko|चलाओ|chalao)", "playpause"),
    (rf"minimi[sz]e(?: (?:this|the window))?{_DO}", "win+down"),
    (rf"(?:take (?:a )?)?screenshot(?: (?:लो|ले लो|lo|le lo))?|स्क्रीनशॉट(?: (?:लो|ले लो))?", "win+printscreen"),
)]


# The usual next steps on a site that is in front, ready made: the address is known, so no model is asked.
_GO = r"(?:(?:open|show|go to) )?(?:my )?"
_END = r"(?: (?:खोलो|खोल दो|खोल दे|खोल|चलाओ|दिखाओ|kholo|khol do|chalao|dikhao))?[\s.!,।]*"
NEXT = [(re.compile(_GO + rf"(?:{words})" + _END, re.I), site, url) for words, site, url in (
    ("reels?|रील्स?", "Instagram", "instagram.com/reels/"),
    ("messages?|inbox|dms?|मैसेज", "Instagram", "instagram.com/direct/inbox/"),
    ("explore|एक्सप्लोर", "Instagram", "instagram.com/explore/"),
    ("shorts|शॉर्ट्स", "YouTube", "youtube.com/shorts/"),
    ("subscriptions", "YouTube", "youtube.com/feed/subscriptions"),
    ("history|हिस्ट्री", "YouTube", "youtube.com/feed/history"),
)]
YES = re.compile(r"(?:yes|yes,? allow(?: it)?|allow(?: it| karo| kar do)?|haan(?: karo| kar do)?|हाँ|हां|(?:हाँ|हां) कर दो|अलाउ(?: करो| कर दो)?)[\s.!,।]*", re.I)
NO = re.compile(r"(?:no|don'?t|cancel|nahi|mat karo|नहीं|मत करो)[\s.!,।]*", re.I)


def next_step(text, title):
    """(site, address) when the whole sentence names a usual next step on the site whose window is in front."""
    from .control import shows
    text = text.strip()
    return next(((site, url) for rx, site, url in NEXT if rx.fullmatch(text) and shows(title, site)), None)


_OPEN = re.compile(r"(?:please )?(?:(?:open|launch) (?P<a>.+?)(?: app)?|(?P<b>.+?) (?:खोलो|खोल दो|खोल दे|kholo|khol do))[\s.!,।]*", re.I)
_SEARCH = re.compile(r"(?:please )?(?:search(?: for)? (?P<a>.+?)|(?P<b>.+?) (?:search|सर्च) (?:करो|कर दो|karo))[\s.!,।]*", re.I)
_MORE = re.compile(r"(?<!\S)(?:and|then|और|फिर|aur|phir)(?!\S)", re.I)      # a longer order: that one needs the model
SEARCHES = (("YouTube", "youtube.com/results?search_query="), ("Google", "google.com/search?q="))


def open_app(text, apps):
    """The installed app when the whole sentence only says to open it, by its full name (or without the maker's name)."""
    if not (m := _OPEN.fullmatch(text.strip())):
        return None
    said = (m["a"] or m["b"]).strip().lower()
    return next((a for a in apps or () if said in (a.lower(), re.sub(r"^(?:microsoft|logitech|google) ", "", a.lower()))), None)


def search(text, title):
    """(site, address) for a plain search while YouTube or Google is in front."""
    from .control import shows
    m = _SEARCH.fullmatch(text.strip())
    if not m or _MORE.search(text):
        return None
    words = quote_plus((m["a"] or m["b"]).strip())
    return next(((site, url + words) for site, url in SEARCHES if shows(title, site)), None)


def instant(text):
    """The key to press when the whole sentence is one simple command, else None."""
    text = text.strip()
    return next((keys for rx, keys in INSTANT if rx.fullmatch(text)), None)


# Said to the PC, most likely: something to do, a question, or something to remember.
ORDER = re.compile(
    r"खोल|ओपन|चला|दबा|जाके|जाकर|जाओ|मैसेज|लिख|बोल|भेज|बता|दिखा|बंद|हटा|मिटा|सर्च|ढूं|ढूँ|स्क्रीन|कॉपी|पेस्ट|कॉल|लगा|कर ?दो|कर ?दे|करो|"
    r"याद रख|नोट|क्या|कौन|कब|कहाँ|कहां|कितन|कैसे|क्यों|स्काई ?फॉल|"
    r"\b(?:open|close|launch|go to|click|press|scroll|play|pause|switch|minimi[sz]e|maximi[sz]e|search|find|show|tell|say|write|type|send|"
    r"message|text|reply|call|copy|paste|delete|remove|make|create|turn|set|take|screenshot|remember|note|important|"
    r"what|who|when|where|which|how|why|sky ?fall|khol\w*|kar ?do|karo|karde|bolo|bhej\w*|likh\w*|bata\w*|dikha\w*|band)\b", re.I)


def order(text):
    return bool(ORDER.search(text))


# ---- cutting a sentence into finished parts while it is still being said
END = re.compile(r"^(?:खोलो|खोल|खोलके|खोलकर|करो|कर|करके|करकर|दो|दे|दबाओ|चलाओ|जाओ|जाके|जाकर|kholo|karo|do)$", re.I)
JOIN = re.compile(r"^(?:और|फिर|then|and|aur|phir)$", re.I)
GO = re.compile(r"खोल|ओपन|चला|दबा|जाके|जाकर|जाओ|message|मैसेज|\b(?:open|launch|go|click|scroll|play|switch|minimi[sz]e|khol\w*)\b", re.I)
# These can lose something or need the whole sentence, so they wait for the pause.
WAIT = re.compile(r"बंद|हटा|मिटा|मत|नहीं|\b(?:close|delete|remove|clear|quit|send|don'?t|not|except|band|mat|nahi)\b|भेज", re.I)
MESSAGE = re.compile(r"^(?:message|मैसेज)$", re.I)


def plain(w):
    return w.lower().strip(" .,!?।\"'…")


class Cutter:
    """Feed it every version of the unfinished sentence; it hands out each part once, as soon as that part is settled."""
    def __init__(self):
        self.prev, self.sent, self.last = [], 0, ""

    def part(self, text):
        words = text.split()
        same = 0
        for a, b in zip(self.prev, words):
            if plain(a) != plain(b):
                break
            same += 1
        self.prev = words
        limit = same
        for i in range(self.sent, same):       # never cut inside something to be typed or said
            if SAY.search(words[i]):
                k = i + 1
                while MESSAGE.match(plain(words[i])) and k < same and re.match(r"कर|दो$|दे$|kar|do$|de$", plain(words[k])):
                    k += 1
                limit = k if k > i + 1 else i
                break
        if self.sent and SAY.search(" ".join(words[:self.sent])):
            return ""
        cut = 0
        for i in range(self.sent + 1, limit + 1):
            done = END.match(plain(words[i - 1])) and not (i < len(words) and re.match(r"के$|कर$|दो$|दे$|do$", plain(words[i])))
            if words[i - 1] in ("के", "ke") and i > 1 and re.match(r"खोल|कर|जा|khol|kar|ja", plain(words[i - 2])):
                done = True
            if done or (i < same and JOIN.match(plain(words[i]))):
                cut = i
        got = " ".join(words[self.sent:cut])
        if not got or not GO.search(got) or WAIT.search(got) or ASKS.search(text):
            return ""
        self.sent, self.last = cut, plain(words[cut - 1])
        return got

    def final(self, text):
        """What is left of the finished sentence."""
        words, k = text.split(), self.sent
        if k:                                  # the final version may have a word more or less
            near = sorted((i for i, w in enumerate(words) if plain(w) == self.last and abs(i + 1 - k) <= 3),
                          key=lambda i: abs(i + 1 - k))
            k = near[0] + 1 if near else min(k, len(words))
        self.prev, self.sent, self.last = [], 0, ""
        return " ".join(words[k:])


def target(name):
    return SITES[name][1]
