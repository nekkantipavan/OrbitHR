from django.db import transaction

from .models import RotationPattern, RotationStep, Shift

# Starting data for a new company. They are ordinary rows: rename, recolour, deactivate or add to them.
DEFAULT_SHIFTS = [
    ("SS", "Sun shift", "#e0a100"),
    ("MS", "Moon shift", "#4a4fc4"),
    ("GS", "General shift", "#23857a"),
]
DEFAULT_PATTERN = ("SS and MS swap weekly", ["SS", "MS"])


@transaction.atomic
def ensure_default_shifts() -> None:
    """Creates SS, MS and GS (times left empty) and a weekly SS/MS swap, only if the company has no shifts yet."""
    if Shift.objects.exists():
        return
    by_code = {code: Shift.objects.create(code=code, name=name, colour=colour) for code, name, colour in DEFAULT_SHIFTS}
    name, codes = DEFAULT_PATTERN
    pattern = RotationPattern.objects.create(name=name)
    for position, code in enumerate(codes):
        RotationStep.objects.create(pattern=pattern, position=position, shift=by_code[code])


@transaction.atomic
def set_steps(pattern: RotationPattern, shifts: list[Shift]) -> None:
    pattern.steps.all().delete()
    for position, shift in enumerate(shifts):
        RotationStep.objects.create(pattern=pattern, position=position, shift=shift)
