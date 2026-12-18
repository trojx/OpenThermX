"""Regression checks for split BOM rows, package mismatches and geometry drift."""

import copy
import unittest
from unittest.mock import patch

import verify_assembly as check


class AssemblyRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = check.read_bom(check.ROOT / "checks/native/BOM-pcb-with-device.tsv")
        cls.old_docs = check.documents(check.BASELINE / "嘉立创EDA/OTGateway-V5.epro2")
        cls.new_docs = check.documents(check.PACKAGE)

    def reject_bom(self, mutate):
        rows = copy.deepcopy(self.rows)
        mutate(rows)
        with patch.object(check, "read_bom", return_value=rows), self.assertRaises(AssertionError):
            check.verify_exports()

    def test_reject_original_custom_package_name(self):
        def mutate(rows):
            row = next(r for r in rows if r["Supplier Part"] == "C15850")
            row["Footprint"] = "V5_C8"
        self.reject_bom(mutate)

    def test_reject_split_supplier_code(self):
        def mutate(rows):
            row = next(r for r in rows if r["Supplier Part"] == "C109227")
            duplicate = dict(row)
            row.update(Designator="U1", Quantity="1")
            duplicate.update(Designator="U2", Quantity="1")
            rows.append(duplicate)
        self.reject_bom(mutate)

    def test_reject_missing_reference(self):
        def mutate(rows):
            row = next(r for r in rows if r["Supplier Part"] == "C15850")
            row.update(Designator="C8", Quantity="1")
        self.reject_bom(mutate)

    def test_reject_wrong_quantity(self):
        self.reject_bom(lambda rows: rows[0].update(Quantity="2"))

    def test_reject_pad_resize(self):
        docs = copy.deepcopy(self.new_docs)
        footprint = next(d for d in docs.values() if d["head"]["docType"] == "FOOTPRINT")
        pad = next(body for (kind, _), (_, body) in footprint["records"].items() if kind == "PAD")
        pad["defaultPad"]["width"] += 1
        with patch.object(check, "documents", side_effect=[self.old_docs, docs]), self.assertRaises(AssertionError):
            check.verify_change_boundary()

    def test_reject_device_binding_change(self):
        docs = copy.deepcopy(self.new_docs)
        device = next(d for d in docs.values() if d["head"]["docType"] == "DEVICE")
        device["records"]["META", "META"][1]["attributes"]["Symbol"] = "wrong-symbol"
        with patch.object(check, "documents", side_effect=[self.old_docs, docs]), self.assertRaises(AssertionError):
            check.verify_change_boundary()


if __name__ == "__main__":
    unittest.main()
