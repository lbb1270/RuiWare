from __future__ import annotations

import unittest

from cad_compiler.errors import CompilerError
from cad_compiler.interfaces import resolve_interfaces


class InterfaceTests(unittest.TestCase):
    def test_frame_requires_orthogonal_normal_and_x_direction(self) -> None:
        document = {
            "interfaces": [{
                "id": "badFrame",
                "type": "frame",
                "origin": [0, 0, 0],
                "normal": [1, 0, 0],
                "xDirection": [1, 0, 0],
            }]
        }
        with self.assertRaises(CompilerError) as raised:
            resolve_interfaces(document, {})
        self.assertEqual(raised.exception.code, "INVALID_INTERFACE_FRAME")


if __name__ == "__main__":
    unittest.main()
