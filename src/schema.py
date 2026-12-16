from pydantic import BaseModel

class Criterion(BaseModel):
    name: str
    max_marks: float
    awarded_marks: float | None = None   # None = not filled / illegible
    sub_items: list[str] = []

class GradedSheet(BaseModel):
    student_id: str
    student_name: str
    course_code: str
    assignment_title: str
    lecturer_comment: str = ""
    total_max: float
    total_awarded: float | None = None
    weight_percent: float | None = None
    criteria: list[Criterion]

    def validate_totals(self) -> str:
        marks = [c.awarded_marks for c in self.criteria]
        if self.total_awarded is None or any(m is None for m in marks):
            return "PARTIAL"        # only cover-page total available
        if abs(sum(marks) - self.total_awarded) < 0.01:
            return "OK"
        return "MISMATCH"    