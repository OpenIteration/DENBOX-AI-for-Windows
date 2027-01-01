"""The test of the Mac app of the whole way to an order, with the window for pages (see test_mac_pages.py). It has a file of its own because it is long: more than 50 orders, each with a shop and two windows, four at a time."""
import pathlib, sys, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import test_mac, test_mac_pages


class Orders(test_mac.Home):
    seconds, window = 840, test_mac_pages.Pages.window
    def test_the_shared_tab_up_to_a_yes(self): said = self.window('test_ordering'); self.assertIn('PASS', said); self.assertGreater(said.count('\nok '), 50)


if __name__ == '__main__': unittest.main()
