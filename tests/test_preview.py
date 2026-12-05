import unittest
from pathlib import Path
from bs_skye_workbench.preview import Selection, primary_action, input_ready, REPORT_NAV, CATALOG_NAV, VIEW_HELP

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

    def test_load_navigation(self):
        self.assertEqual(primary_action("loads",(12,),False)[1:3],("items",(12,)))
        self.assertEqual(primary_action("loads",(12,),True)[1:3],("report",(12,)))
        self.assertIsNone(primary_action("loads",None))

    def test_contextual_actions(self):
        self.assertIsNone(primary_action("items",(1,1,"bad.zip","FAILED")))
        self.assertEqual(primary_action("items",(1,1,"good.zip","SUCCEEDED"))[1],"snapshots")
        self.assertEqual(primary_action("snapshots",(1,"History.log",None,None,"History"))[3],{"section":"HISTORY"})
        self.assertEqual(primary_action("snapshots",(1,"Comments.xml",None,None,"Comments"))[3],{"section":"COMMENTS"})
        self.assertEqual(primary_action("scripts",(7,"test.sql","INDETERMINATE"))[1],"blocks")
        self.assertEqual(primary_action("blocks",(8,))[1],"block_detail")
        self.assertEqual(primary_action("block_detail",(8,))[1],"projections")
        self.assertIsNone(primary_action("report",("label","value")))
        self.assertIsNone(primary_action("relations",(1,"relation","uuid",None)))

    def test_preparation_requires_explicit_environments(self):
        self.assertTrue(input_ready("DEV",("a.zip",)))
        self.assertFalse(input_ready("",("a.zip",)))
        self.assertFalse(input_ready("DEV",(),True,"UAT",("a.sql",)))
        self.assertFalse(input_ready("DEV",("a.zip",),True,"",("a.sql",)))
        self.assertTrue(input_ready("DEV",("a.zip",),True,"UAT",("a.sql",)))

    def test_all_consultations_have_context_help(self):
        for _,method in REPORT_NAV+CATALOG_NAV:
            self.assertTrue(VIEW_HELP[method][0])
            self.assertTrue(VIEW_HELP[method][1])
        self.assertNotIn("scripts",dict(CATALOG_NAV).values())
