import unittest

import craftcode_api
from pycraftide_lib import MinecraftAPI
from pycraftide_lib.simple import add_one


class TestSimple(unittest.TestCase):

    def test_add_one(self):
        self.assertEqual(add_one(5), 6)

    def test_legacy_compat_imports(self):
        self.assertTrue(hasattr(craftcode_api, "MinecraftAPI"))
        self.assertTrue(hasattr(MinecraftAPI, "__call__"))


if __name__ == '__main__':
    unittest.main()
