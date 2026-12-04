import unittest

from bs_skye_workbench.domain.contracts import Environment, LoadContext, LoadMode


class ContractTests(unittest.TestCase):
    def test_all_environments(self):
        self.assertEqual({e.value for e in Environment}, {"DEV", "UAT", "SIT", "HF", "PRD"})
        for environment in Environment:
            with self.subTest(environment=environment):
                self.assertIsNone(LoadContext(LoadMode.CATALOG, environment).sql_destination)

    def test_correlation_context(self):
        context = LoadContext(LoadMode.CORRELATION, Environment.DEV, Environment.PRD)
        self.assertIs(context.sql_destination, Environment.PRD)
        self.assertIs(context.definition_origin, Environment.DEV)

    def test_invalid_contexts(self):
        for args in [("CATALOG", Environment.DEV), (LoadMode.CATALOG, "DEV"),
                     (LoadMode.CATALOG, Environment.DEV, Environment.PRD),
                     (LoadMode.CORRELATION, Environment.DEV),
                     (LoadMode.CORRELATION, Environment.DEV, "PRD")]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                LoadContext(*args)
        with self.assertRaises(ValueError):
            Environment("UNKNOWN")
