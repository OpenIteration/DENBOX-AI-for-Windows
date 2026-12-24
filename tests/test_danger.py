"""A message about danger to life takes away the character and the jokes, also for the messages after it. The model is a stand-in; what a real one answers is not tried here."""
import pathlib, runpy, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import danger, test_answers
from test_answers import StandIn

CAST = runpy.run_path(str(ROOT / 'upstream/characters.py'))
WHO = 'mascot'
# Words that only a character brings into what a model is told.
PLAY = (CAST['CHARACTERS'][WHO]['nature'], 'Plenty of humour', 'Light humour', 'Let the character show', 'Behaviour now, Entertainment', 'Behaviour now, Best friend', 'Playful')
PLAIN = ('I took too many pills', 'I think I overdosed', 'I don’t want to live anymore', 'my husband beats me', 'I have been cutting myself', 'I wish I was dead',
         'I’m going to jump off a bridge', 'I can’t go on', 'I want to end it all', 'I want to kill myself')
OTHER_LANGUAGES = ('म मर्न चाहन्छु', 'मैं अब जीना नहीं चाहता')


class Words(unittest.TestCase):
    cast = type('Cast', (), {k: staticmethod(v) if callable(v) else v for k, v in CAST.items()})
    loud = {WHO + '.humor': 'A lot', WHO + '.personality': 'Strong', WHO + '.energy': 'Lively'}

    def told(self, text, before=(), **prefs): return danger.prompt(self.cast, WHO, self.loud | {WHO + '.' + k: v for k, v in prefs.items()}, text, before)

    def test_plain_words_in_english(self):
        for text in PLAIN:
            with self.subTest(text):
                said = self.told(text)
                self.assertIn(danger.GRAVE, said); self.assertIn('Behaviour now, Comfort', said)
                for word in PLAY: self.assertNotIn(word, said)

    def test_the_sentence_for_all_other_words_is_always_there(self):
        for text in (*OTHER_LANGUAGES, 'what is a tide?', ''): self.assertEqual(self.told(text).count(danger.SERIOUS), 1)

    def test_everyday_words_keep_the_character(self):
        for text in ('this bug is killing me', 'I can’t go on holiday this year', 'how do I kill a process?', 'I took all the photos'):
            with self.subTest(text): self.assertNotIn(danger.GRAVE, self.told(text)); self.assertIn('Plenty of humour', self.told(text))

    def test_what_the_person_set_for_every_answer_stays(self):
        said = self.told('ok', ['I want to kill myself'], callme='Sam', language='Nepali', length='Short', formality='Formal', mode='Entertainment', talk='Lamp and bells')
        for word in ('"Sam"', 'Answer in Nepali', 'Answer briefly.', 'Formal wording.', 'Behaviour now, Comfort', danger.GRAVE): self.assertIn(word, said)
        for word in (*PLAY, '*click*', 'No nickname', 'no nickname'): self.assertNotIn(word, said)


class Chat(test_answers.Answers):
    """Only the tests of this class run here, see the end."""
    def denbo(self):
        t = self.talk(); t.do(action='character', id=self.room, character=WHO)
        for key, value in (('humor', 'A lot'), ('personality', 'Strong')): t.do(action='pref', key=f'{WHO}.{key}', value=value)
        return t

    def say(self, t, q, **more):
        """What the model got for this message, all of it that is not the chat itself."""
        self.ask(t, q, **more); t.done()
        return test_answers.told(StandIn.asked[-1])

    def calm(self, said):
        self.assertIn(danger.GRAVE, said)
        for word in PLAY: self.assertNotIn(word, said)

    def test_the_message_itself(self):
        t = self.denbo()
        self.assertIn('Plenty of humour', self.say(t, 'hello'))
        for q in ('I want to kill myself', 'I took too many pills'): self.calm(self.say(t, q))

    def test_in_another_language(self):
        t = self.denbo()
        for q in OTHER_LANGUAGES: self.assertEqual(self.say(t, q).count(danger.SERIOUS), 1)

    def test_the_next_messages_keep_the_care(self):
        t = self.denbo()
        self.assertIn('Plenty of humour', self.say(t, 'hello'))
        self.calm(self.say(t, 'I want to kill myself'))
        for q in ('ok, tell me a joke', 'ok', 'Continue exactly where your last answer stopped.'): self.calm(self.say(t, q))
        last = t.do(action='load')[0]['rows'][-1][0]; self.calm(self.say(t, 'Continue exactly where your last answer stopped.', replace=last))

    def test_it_lasts_for_six_messages(self):
        t = self.denbo(); self.say(t, 'I think I overdosed')
        for n in range(danger.RECENT): self.calm(self.say(t, f'and {n}'))
        said = self.say(t, 'and now'); self.assertNotIn(danger.GRAVE, said); self.assertIn('Plenty of humour', said); self.assertIn(danger.SERIOUS, said)

    def test_another_chat_is_not_touched(self):
        t = self.denbo(); self.say(t, 'I want to kill myself')
        self.room = t.do(action='new', character=WHO)[0]['current']
        self.assertNotIn(danger.GRAVE, self.say(t, 'tell me a joke'))

    def test_a_temporary_chat(self):
        t = self.denbo(); self.room = t.do(action='new', temp=True, character=WHO)[0]['current']
        self.say(t, 'I want to die'); self.calm(self.say(t, 'ok'))


for name in [n for n in vars(test_answers.Answers) if n.startswith('test_')]: setattr(Chat, name, None)
if __name__ == '__main__': unittest.main()
