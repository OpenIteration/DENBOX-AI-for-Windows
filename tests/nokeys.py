"""For the tests: the password store of Windows is never touched. Importing this puts an empty one in its place; a test can put in its own Keys()."""
import pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'service'))
import servers, vault


class Keys(dict):
    """Speaks as vault.Vault does."""
    full = False
    def put(self, account, text):
        if self.full: raise vault.Trouble('Windows did not keep the password.')
        self[account] = text
    def drop(self, account): self.pop(account, None)


NONE = Keys()
servers.keys = lambda: NONE
