"""Fill a tenant with a small, fictional manufacturing workforce so screens have data.

Names are fixed lists combined deterministically, so every run builds the same people and
a second run changes nothing.
"""

from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Tenant
from apps.org.models import CostCentre, Designation, Grade, LegalEntity, OrgUnit, Plant
from apps.people.models import Employment, Person
from apps.shifts import services as shift_services
from apps.shifts.models import RotationPattern, Shift
from common.tenancy import tenant_context

FIRST = ["Aarav", "Diya", "Kiran", "Meera", "Rohan", "Sana", "Tarun", "Uma", "Vikram", "Zoya"]
LAST = ["Nair", "Reddy", "Iyer", "Khan", "Patel", "Das", "Rao", "Gill", "Menon", "Shah"]
PLANTS = [("HYD", "Hyderabad Plant", "Telangana"), ("PUN", "Pune Plant", "Maharashtra")]
DEPARTMENTS = [
    ("PRD", "Production"),
    ("QLT", "Quality"),
    ("MNT", "Maintenance"),
    ("STR", "Stores"),
    ("HR", "Human Resources"),
]
DESIGNATIONS = [
    "Machine Operator",
    "Quality Inspector",
    "Maintenance Technician",
    "Store Keeper",
    "Shift In-charge",
    "HR Executive",
]


class Command(BaseCommand):
    help = "Add demo plants, departments and about 40 people to a tenant (safe to re-run)."

    def add_arguments(self, parser):
        parser.add_argument("tenant", help="Tenant code")

    def handle(self, *args, tenant, **options):
        company = Tenant.objects.filter(code=tenant.lower()).first()
        if company is None:
            raise CommandError(f"No tenant '{tenant}'.")
        with tenant_context(company.id):
            shift_services.ensure_default_shifts()
            gs = Shift.objects.get(code="GS")
            swap = RotationPattern.objects.get(name=shift_services.DEFAULT_PATTERN[0])
            entity, _ = LegalEntity.objects.get_or_create(name=f"{company.name} Pvt Ltd")
            grade, _ = Grade.objects.get_or_create(name="G1")
            centre, _ = CostCentre.objects.get_or_create(code="CC01", defaults={"name": "General"})
            designations = [Designation.objects.get_or_create(name=n)[0] for n in DESIGNATIONS]
            plants = [
                Plant.objects.get_or_create(code=c, defaults={"legal_entity": entity, "name": n, "state": s})[0]
                for c, n, s in PLANTS
            ]
            units = {
                (plant.code, code): OrgUnit.objects.get_or_create(
                    code=f"{plant.code}-{code}",
                    defaults={"plant": plant, "kind": OrgUnit.Kind.DEPARTMENT, "name": name},
                )[0]
                for plant in plants
                for code, name in DEPARTMENTS
            }
            created = 0
            for i in range(40):
                plant = plants[i % len(plants)]
                dept_code = DEPARTMENTS[i % len(DEPARTMENTS)][0]
                person, was_new = Person.objects.get_or_create(
                    employee_code=f"EMP-{i + 1:04d}",
                    defaults={
                        "first_name": FIRST[i % len(FIRST)],
                        "last_name": LAST[(i * 3) % len(LAST)],
                        "joined_on": date(2020, 1, 1) + timedelta(days=37 * i),
                    },
                )
                if was_new:
                    Employment.objects.create(
                        person=person,
                        designation=designations[i % len(designations)],
                        grade=grade,
                        plant=plant,
                        org_unit=units[(plant.code, dept_code)],
                        cost_centre=centre,
                        # two thirds swap SS and MS weekly (half start on each), the rest work the general shift
                        **(
                            {"shift": gs}
                            if i % 3 == 2
                            else {"rotation_pattern": swap, "rotation_start": date(2024, 1, 1) + timedelta(weeks=i % 2)}
                        ),
                        valid_from=person.joined_on,
                    )
                    created += 1
        self.stdout.write(self.style.SUCCESS(f"Seeded {created} new people for '{company.code}'."))
