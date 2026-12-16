import unittest
from src.schema import Criterion, GradedSheet

class TotalsTest(unittest.TestCase):
    def sheet(self, total, marks):
        return GradedSheet(student_id="synthetic", student_name="Synthetic", course_code="TST", assignment_title="Test", total_max=10, total_awarded=total, criteria=[Criterion(name="Example", max_marks=10, awarded_marks=marks)])

    def test_correct_total(self):
        self.assertEqual(self.sheet(7, 7).validate_totals(), "OK")

    def test_mismatch(self):
        self.assertEqual(self.sheet(7, 6).validate_totals(), "MISMATCH")

    def test_missing_total_is_not_zero(self):
        self.assertEqual(self.sheet(None, 0).validate_totals(), "PARTIAL")

    def test_missing_criterion(self):
        self.assertEqual(self.sheet(7, None).validate_totals(), "PARTIAL")
