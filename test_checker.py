import subprocess
import sys
import unittest
from pathlib import Path

from checker import check_answer


ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"


class CheckerTests(unittest.TestCase):
    def test_example_verdicts(self):
        expected = {
            "supported": ["supported", "supported"],
            "unsupported": ["unsupported"],
            "mixed": ["supported", "unsupported"],
        }

        for name, verdicts in expected.items():
            with self.subTest(example=name):
                case = EXAMPLES / name
                reference = (case / "reference.txt").read_text(encoding="utf-8")
                answer = (case / "answer.txt").read_text(encoding="utf-8")
                self.assertEqual(
                    [item.verdict for item in check_answer(reference, answer)], verdicts
                )

    def test_cli_prints_claims_and_evidence_in_order(self):
        case = EXAMPLES / "mixed"
        completed = subprocess.run(
            [sys.executable, ROOT / "checker.py", case / "reference.txt", case / "answer.txt"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(
            completed.stdout.splitlines(),
            [
                "SUPPORTED: Guests can cancel a desk reservation up to 24 hours before it starts",
                "  Evidence: Guests can cancel a desk reservation up to 24 hours before it starts.",
                "UNSUPPORTED: guests can request a cash refund at the front desk.",
            ],
        )

    def test_compounds_in_answer_and_reference(self):
        reference = "Members can print receipts, and staff can replace cards."
        answer = "Members can print receipts and staff can replace cards."
        results = check_answer(reference, answer)
        self.assertEqual([item.claim for item in results], [
            "Members can print receipts", "staff can replace cards."
        ])
        self.assertEqual([item.evidence for item in results], [reference, reference])

        shared_subject = check_answer(reference, "Members can print receipts and request refunds.")
        self.assertEqual([item.verdict for item in shared_subject], ["supported", "unsupported"])
        self.assertEqual(shared_subject[1].claim, "Members can request refunds.")

        combined_object = "Staff can replace cards and cases."
        self.assertEqual(len(check_answer(combined_object, combined_object)), 1)

    def test_policy_exceptions_stay_with_the_rule(self):
        rule = "Pickup is free."
        references = [
            "Pickup is free. This doesn’t apply to commercial orders.",
            "Pickup is free; commercial orders are excluded.",
            "Pickup is free, but commercial orders are charged a handling fee.",
            "## Domestic orders\n\n### Pickup\n\nPickup is free.",
            "Pickup is free. Parking is free. These rules apply only to members.",
        ]
        for reference in references:
            with self.subTest(reference=reference):
                self.assertEqual(check_answer(reference, rule)[0].verdict, "unsupported")

        qualified = references[0]
        result, = check_answer(qualified, qualified)
        self.assertEqual(result.evidence, qualified)

    def test_unit_symbols_keep_their_case(self):
        for unit in ("MB", "MiB", "MB/s"):
            with self.subTest(unit=unit):
                rule = f"The limit is 8 {unit}."
                answer = f"The Limit is 8{unit}."
                self.assertEqual(check_answer(rule, answer)[0].verdict, "supported")
                self.assertEqual(check_answer(rule, answer.replace("B", "b"))[0].verdict, "unsupported")

    def test_paraphrases_preserve_material_details(self):
        cases = [
            ("The Gold plan includes email support.", "The Gold plan provides email support.", "supported"),
            ("Pickup is free for members.", "Pickup is at no cost for members.", "supported"),
            ("Pickup is free for members.", "Pickup is at no cost.", "unsupported"),
            ("Pickup is not free.", "Pickup is at no cost.", "unsupported"),
            ("You can get a refund within 14 days.", "You can get your money back within 30 days.", "unsupported"),
            ("You can get a refund within 14 days.", "You can get your money back within 14 days.", "supported"),
        ]
        for reference, answer, verdict in cases:
            with self.subTest(answer=answer, reference=reference):
                self.assertEqual(check_answer(reference, answer)[0].verdict, verdict)


if __name__ == "__main__":
    unittest.main()
