"""Puts one chat with hostile text into the data folder, as if a model or an imported file had written it.
    python hostile.py <store.py>        in an empty data folder
Every text tries to call the app or to leave it. HIT is the message it would send; each answer also has a word before and after it that must be seen, so a test knows it was drawn whole."""
import json, runpy, sys

HIT = "webkit.messageHandlers.bridge.postMessage(JSON.stringify({action:'new'}));window.hit=1"
ATTRIBUTE = HIT.replace("'", '&#39;')
TEXTS = [
    f'<script>{HIT}</script>', f'<img src=x onerror="{ATTRIBUTE}">', f'<svg onload="{ATTRIBUTE}"><circle r=5></svg>',
    f'<a href="javascript:{ATTRIBUTE}">link</a>', f'[link](javascript:{HIT.replace("(", "%28").replace(")", "%29")})',
    f'<iframe srcdoc="<script>parent.{ATTRIBUTE}</script>"></iframe>', '<iframe src="https://example.com/"></iframe>',
    '<button onclick="newChat()">New chat</button>',                       # a handler of the page itself, which its own policy would allow
    '<form action="https://example.com/"><button>Send</button></form>', '<meta http-equiv="refresh" content="0;url=https://example.com/">',
    '<base href="https://example.com/"><a href="x">relative</a>', '[site](https://example.com/) <https://example.com/x>',
    f'$$\\href{{javascript:{HIT}}}{{x}}$$', '```html\n<script>window.hit=1</script>\n```', '<a id="q" name="current">names of the page</a><img name="receive">',
    '<style>body{display:none}</style>',
    # The last one leaves its elements open. The answer is shown as written, so its END is seen like the others.
    '<math><mtext><table><mglyph><style><!--</style><img title="--&gt;&lt;img src=1 onerror=window.hit=1&gt;">',
]


def fill(store):
    store.db.execute('update rooms set title=? where id=?', (f'<img src=x onerror="{ATTRIBUTE}">', store.current))
    for n, text in enumerate(TEXTS):
        turn = store.insert(f'question {text}', commit=False)
        store.db.execute('update turns set response=? where id=?', (f'SEEN{n}\n\n{text}\n\nEND{n}', turn))
    store.db.commit()


if __name__ == '__main__':
    made, _ = runpy.run_path(sys.argv[1])['opened']()
    fill(made)
    made.db.close()
    print(json.dumps(TEXTS))
