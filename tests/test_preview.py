import unittest
from pathlib import Path
from bs_skye_workbench.preview import Selection

class PreviewContracts(unittest.TestCase):
    def test_selection_and_removal(self):
        a,b=Path("synthetic-a.zip"),Path("synthetic-b.zip")
        allowed={str(a).casefold():a,str(b).casefold():b}
        selected=Selection().add([a,b,a],allowed)
        self.assertEqual(selected.paths,(a,b))
        self.assertEqual(selected.remove([0]).paths,(b,))
        with self.assertRaises(ValueError):
            selected.add([Path("outside.zip")],allowed)

    def test_empty_selection(self):
        self.assertEqual(Selection().remove([1]).paths,())
