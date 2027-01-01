"""The person's own shop tab, as the app has it: whether a browser is joined, whether a tab is shared right now, the orders that DENBOX began, and what a message about buying gets of all that (ordering.py).
Shared by all systems. Nothing listens and nothing is written into the folder of a browser before the person has allowed that browser in Preferences, Privacy; taking it back removes both."""
import pathlib, runpy, threading, time, traceback

P = pathlib.Path
_of = lambda name: runpy.run_path(str(P(__file__).resolve().with_name(name)))
T, O, C = _of('tabshare.py'), _of('ordering.py'), _of('checkout.py')
Refused = T['Refused']
MISSING = 'No browser is set up for this yet. Press “Set up”, allow Chrome or Edge there, and add the extension once. Then share the tab here.'
FAR = 'Go to the tab of the shop in your browser, press the DENBOX button beside the address bar, and press “Share this tab” there. DENBOX hears from the extension only while its window is open. If there is no such button, press “Set up”.'   # whether the extension is not there or only not open cannot be told apart from here


class Desk:
    """folder: "shared-tab" in the app's data (not "tab": that name is the link to the part that came with the app, package/launcher.zsh). program, extension: these parts as they came with the app. browsers(): {id: (name, where)}. join(where, program), joined(where, program), part(where): writes, looks for and takes
    back the file (or the entry) that lets this browser start the small program. listener(folder): what waits for that program. told(view): something changed, from any thread. reveal(path): shows a folder.
    adapters: joined providers of payments; empty, and tests bring their own."""
    def __init__(self, folder, program, extension, browsers, listener=T['Unix'], join=T['install'], joined=T['installed'], part=T['remove'], told=lambda v: None, grounded=lambda: False, reveal=lambda p: None, clock=time.time, local=False, adapter=None, tabs=None, ledger=None):
        self.ledger = ledger   # ledger.py, the one of the app: what became of every order
        self.folder, self.program, self.extension, self.browsers, self.join, self.joined, self.part, self.says, self.reveal, self.clock, self.local, self.adapter = P(folder), program, extension, browsers, join, joined, part, told, reveal, clock, local, adapter
        self.at, self.lock, self.why = None, threading.RLock(), ''; self.tabs = tabs or T['Tabs'](T['Door'](listener(self.folder), self.folder), clock=clock, told=self.changed, local=local, grounded=grounded); self.listens = False; self.orders_ = None; self.tabs.may = self.may

    # ---- the browsers
    def _program(self): return self.at[0] if self.at else self.folder / P(self.program).name / 'Contents/MacOS' / P(self.program).stem if str(self.program).endswith('.app') else self.folder / P(self.program).name

    def on(self): return [k for k, (_, where) in self.browsers().items() if self.joined(where, self._program()) != 'no']

    def may(self, browser):
        """Whether a tab of this browser can be shared now. '': the extension did not say which one it is."""
        on = self.on(); return browser in on if browser else bool(on)

    def begin(self):
        """At the start of the app: only if a browser was allowed before. The parts are brought up to date, and DENBOX listens."""
        with self.lock:
            had = self.on()
            if not had: return False
            try:
                self.at = T['place'](self.folder, self.program, self.extension)
                for k, (_, where) in self.browsers().items():
                    if k in had and self.joined(where, self._program()) == 'old': self.join(where, self._program())
                if not self.listens: self.tabs.open(); self.listens = True
                self.why = ''
            except Exception as e:
                if type(e).__name__ != 'Refused' and not isinstance(e, OSError): raise
                self.why = str(e) if type(e).__name__ == 'Refused' else 'The parts for the browser could not be written. Is the disk full?'; traceback.print_exc()
            return self.listens

    def allow(self, browser):
        """The person has pressed the button for this browser."""
        with self.lock:
            if browser not in (all_ := self.browsers()): raise Refused('That browser is not on this computer.')
            try: self.at = T['place'](self.folder, self.program, self.extension); self.join(all_[browser][1], self._program())
            except OSError: raise Refused('The parts for %s could not be written. Is the disk full?' % all_[browser][0])
            self.begin()
            if self.why: raise Refused(self.why)
        return self.view()

    def forbid(self, browser):
        """The person takes it back. The shared tab ends first, whatever happens to the entry in the browser's folder, and it is looked at whether it all came true before anybody says so."""
        with self.lock:
            all_ = self.browsers(); self.tabs.taken(browser)
            try:
                if browser in all_: self.part(all_[browser][1])
            except OSError: traceback.print_exc()
            left = browser in self.on(); self.tabs.taken(browser)   # one that came in between
            if not self.on() and self.listens: self.tabs.close(); self.listens = False
        self.changed()
        if left: raise Refused('The tab of %s is not shared any more, but its entry for DENBOX could not be removed, so it could share one again. The entry is in %s.' % all_[browser])
        return self.view()

    def view(self):
        """For Preferences and for the line above the message box."""
        v = self.tabs.view(); on = self.on()
        return dict(browsers=[dict(id=k, name=name, on=k in on) for k, (name, _) in self.browsers().items()], folder=str(self.folder / 'extension') if on else '', why=self.why, joined=bool(v['joined']), now=self.now(v))

    def now(self, v=None):
        v = v or self.tabs.view(); return dict(state=v['state'], site=v['site'], why=v['why'] if v['state'] == 'suspended' else '', until=time.strftime('%H:%M', time.localtime(v['until'])) if v['state'] in ('on', 'suspended') else '')

    def changed(self):
        try: self.says(self.now())
        except Exception: traceback.print_exc()

    def ready(self): return '' if self.listens and self.tabs.view()['joined'] else FAR if self.on() else MISSING

    # ---- a message about buying
    def orders(self):
        self.orders_ = self.orders_ or C['Orders'](self.folder / 'orders.json', self.ledger); self.folder.mkdir(mode=0o700, parents=True, exist_ok=True); return self.orders_

    def buyer(self, buy, step, gate, stop, browse, visit):
        """What Turn.buyer wants: makes the part of one message that buys, with this desk's tab and orders."""
        def make(t):
            shop = O['Shop'](t, self.tabs, C, self.orders(), step, gate, stop, browse, visit, self.adapter, self.ready, self.clock, self.local); return buy(t, shop, shop)
        return make

    def halt(self):
        """Stop was pressed: the tab is no longer shared, whatever is going on there."""
        return self.tabs.stop()

    def close(self):
        with self.lock:
            if self.listens: self.tabs.close(); self.listens = False
            else: self.tabs.stop(why='app')
