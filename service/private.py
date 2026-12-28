"""The words of temporary chats. They stay in memory: the database gets a mark in their place, and on the way to the page, to a file the person
saves, or to the model the mark becomes the words again. When the program ends, however it ends, nobody can read them any more."""
import json, re, secrets

MARK = re.compile('\x02[0-9a-f]{32}\x03')
WITHIN = re.compile(r'\\u0002([0-9a-f]{32})\\u0003')   # the same in a text that is JSON itself, such as what is kept beside an answer


class Words:
    def __init__(self): self.kept = {}

    def hide(self, text):
        if not text: return text
        mark = f'\x02{secrets.token_hex(16)}\x03'
        self.kept[mark] = text
        return mark

    def show(self, v, change=str):
        """The same value with the words in it. `change`: what each has to go through first, such as html.escape."""
        if isinstance(v, str):
            if '\\u0002' in v: v = WITHIN.sub(lambda m: json.dumps(self.kept[mark])[1:-1] if (mark := f'\x02{m[1]}\x03') in self.kept else m[0], v)
            return MARK.sub(lambda m: change(self.kept.get(m[0], '')), v) if '\x02' in v else v
        if isinstance(v, dict): return {k: self.show(x, change) for k, x in v.items()}
        if isinstance(v, (list, tuple)): return [self.show(x, change) for x in v]
        return v
