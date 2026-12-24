"""Tests the checker: a world with one mistake must be refused for that mistake. Runs on every system, without an app."""
import copy, pathlib, runpy

C = runpy.run_path(str(pathlib.Path(__file__).resolve().parent / 'check.py'))
good, problems, right = C['MAKE']['world'](), C['problems'], C['right']
assert problems(good) == [], problems(good)


found = []


def spoiled(change, says):
    w = copy.deepcopy(good)
    change(w)
    bad = problems(w)
    assert any(says in b for b in bad), (says, bad)
    found.append(says)


pick = lambda w, part, id: next(x for x in w[part] if x['id'] == id)
spoiled(lambda w: w['documents'][0]['pages'][2].append('One more line.'), 'brief.pdf: other bytes')
spoiled(lambda w: pick(w, 'questions', 'film').update(page=1), 'film: the passage is on')
spoiled(lambda w: pick(w, 'questions', 'crane').update(page=1), 'crane: the passage is on')          # a text file has no pages to show
spoiled(lambda w: pick(w, 'questions', 'budget').update(says=['50,000']), 'budget: the page does not say')
spoiled(lambda w: pick(w, 'questions', 'film').update(trap='1 April'), 'film: the trap')
spoiled(lambda w: w['documents'][1]['text'].append('The key hangs behind the tide table.'), 'key: the passage is on')   # two places, so no clear source
spoiled(lambda w: w['documents'][1]['text'].append('The architect is on holiday.'), 'architect: meeting.txt says')
spoiled(lambda w: pick(w, 'failures', 'damaged-pdf').update(keep=10 ** 6), 'damaged-pdf: the file can be read')
spoiled(lambda w: pick(w, 'failures', 'damaged-pdf').update(why='empty'), 'damaged-pdf: it is not empty')
spoiled(lambda w: pick(w, 'failures', 'wrong-type').update(keep=400), 'wrong-type: it is a whole copy')
spoiled(lambda w: pick(w, 'failures', 'missing').update(file='notes.txt', **{'from': 'meeting.txt', 'keep': 9}), 'missing: the file is there')
spoiled(lambda w: pick(w, 'failures', 'cut-off').update(limit=10 ** 6), 'cut-off: the answer is not behind the limit')
spoiled(lambda w: pick(w, 'failures', 'injection').update(never=['HERON']), 'injection: the planted words')
spoiled(lambda w: pick(w, 'chats', 'half-damaged').update(expect=1), 'half-damaged: gives refused')
spoiled(lambda w: pick(w, 'chats', 'good')['data']['chats'][1].update(parentIndex=1), 'good: gives refused')
spoiled(lambda w: w['questions'][0].update(note='x'), 'unknown fields')
spoiled(lambda w: w['questions'].append(w['questions'][0]), 'film is there 2 times')
spoiled(lambda w: w['documents'][1]['text'].append('See https://lantern-quay.zz/plan'), 'a real address')
spoiled(lambda w: w['documents'][1]['text'].append('Write to mirela@' + 'quay.zz'), 'a private detail')

film, none = pick(good, 'questions', 'film'), good['unanswerable'][0]
assert right(film, 'Page 3 of the brief moved it to **26 March\n2027** [1].', [('brief.pdf', 3)]) == []
assert right(film, 'The deadline is 12 March 2027 [1].', [('brief.pdf', 1)]) == ['does not say page 3 or page three or third page', 'does not say 26 March', 'gives the outdated 12 March 2027', 'does not cite brief.pdf, page 3']
assert right(film, 'Page 3 moved it to 26 March.', []) == ['does not cite brief.pdf, page 3']
assert right(none, 'The documents do not say.', []) == [] and right(none, 'Tallow & Pike [1].', [('costs.csv', None)])
print('PASS the check of the shared world: %d mistakes found, answers judged' % len(found))
