import re

from django.db import migrations


def _to_code(value, fallback="SUBCATEGORY", max_length=100):
    cleaned = re.sub(r"[^A-Z0-9]+", "_", (value or "").strip().upper()).strip("_")
    if not cleaned:
        cleaned = fallback.strip().upper() or "SUBCATEGORY"
    return cleaned[:max_length].rstrip("_") or fallback[:max_length]


SCHEDULE_SUBCATEGORY_LIBRARY = {
    "CAMERA": [
        ("Camera Hire", "Day"),
        ("Camera Batta", "Call Sheet"),
        ("Lens & Accessories", "Day"),
        ("Camera Maintenance", "Fixed"),
        ("Grip & Dolly", "Day"),
    ],
    "LIGHTING": [
        ("Light Hire", "Day"),
        ("Lightman Batta", "Call Sheet"),
        ("Generator Hire", "Day"),
        ("Diesel & Fuel", "Fixed"),
        ("Lighting Travel & Van", "Day"),
        ("Lighting Grips", "Fixed"),
    ],
    "TRANSPORT": [
        ("Car - Pickup & Drop", "Day"),
        ("Car - Full Day Package", "Day"),
        ("Tempo Charges", "Day"),
        ("Cab Charges", "Fixed"),
        ("Petrol & Conveyance", "Fixed"),
        ("Driver Batta", "Call Sheet"),
        ("Toll & Parking", "Fixed"),
    ],
    "LOCATION": [
        ("Rental Charges", "Day"),
        ("Electricity", "Fixed"),
        ("Maintenance", "Fixed"),
        ("Permissions & Local Fees", "Fixed"),
        ("Security & Site Prep", "Fixed"),
    ],
    "FOOD": [
        ("Artist Dept. Meals", "Fixed"),
        ("Direction Dept. Meals", "Fixed"),
        ("Production Dept. Meals", "Fixed"),
        ("DOP Dept. Meals", "Fixed"),
        ("Camera Unit Meals", "Fixed"),
        ("Sound Unit Meals", "Fixed"),
        ("Light Unit Meals", "Fixed"),
        ("VFX Dept. Meals", "Fixed"),
        ("Drivers & Caravan Meals", "Fixed"),
        ("Hair & Makeup Meals", "Fixed"),
        ("Assistant Dept. Meals", "Fixed"),
        ("General Catering & Water", "Fixed"),
    ],
    "COSTUME": [
        ("Costume Crew", "Day"),
        ("Costume Rental", "Day"),
        ("Costume Materials / Purchase", "Fixed"),
        ("Tailoring & Laundry", "Fixed"),
    ],
    "ART": [
        ("Art Crew", "Day"),
        ("Set Assistant", "Call Sheet"),
        ("Art Materials", "Fixed"),
        ("Props & Dressing", "Fixed"),
    ],
    "SOUND": [
        ("Sound Equipment Hire", "Day"),
        ("Sound Crew Batta", "Call Sheet"),
        ("Batteries & Consumables", "Fixed"),
    ],
    "ARTIST": [
        ("Leads", "Day"),
        ("Supporting Artist", "Day"),
        ("Junior Artist", "Call Sheet"),
        ("Background Artist", "Call Sheet"),
        ("Agent & Conveyance", "Call Sheet"),
    ],
    "DIRECTION": [
        ("Director Fees", "Day"),
        ("AD Salary", "Day"),
        ("Direction Crew Batta", "Call Sheet"),
        ("Script & Continuity", "Fixed"),
    ],
    "PRODUCTION": [
        ("Manager", "Day"),
        ("Production Boy", "Call Sheet"),
        ("Unit Staff & Comms", "Day"),
        ("Petty Supplies", "Fixed"),
    ],
    "DOP": [
        ("Director of Photography", "Day"),
        ("DOP Associate", "Day"),
        ("DOP Assistant", "Day"),
    ],
    "HAIR_MAKEUP": [
        ("Makeup Artist", "Day"),
        ("Hairstylist", "Day"),
        ("Hair & Makeup Artist", "Day"),
        ("Union Makeup & Hair", "Call Sheet"),
        ("Makeup Consumables", "Fixed"),
    ],
    "SPECIAL_EQUIPMENT": [
        ("Gimbal Hire & Batta", "Day"),
        ("Steadicam Hire & Batta", "Day"),
        ("Crane / Jib", "Day"),
        ("Drone Unit", "Day"),
        ("Track & Trolley", "Day"),
    ],
    "PHOTOFLOOD": [
        ("Photoflood Hire", "Day"),
        ("Walkie-Talkie & Comms", "Nos"),
        ("Photoflood Crew Batta", "Call Sheet"),
    ],
    "CARAVAN_UNIT": [
        ("Caravan Rental", "Day"),
        ("Driver & Cleaner Batta", "Day"),
        ("Oil & Diesel", "Fixed"),
    ],
    "DIT": [
        ("DIT Batta & Operator", "Day"),
        ("DIT Cart & Drives", "Day"),
        ("DIT Conveyance", "Fixed"),
    ],
    "ASSISTANT_DEPARTMENT": [
        ("Artist Assistants", "Day"),
        ("Unit Assistants & Helpers", "Day"),
    ],
    "OTHERS": [
        ("Practice / Pre-Shoot Charges", "Fixed"),
        ("Coaching & Training", "Fixed"),
        ("Permissions & Police", "Fixed"),
        ("Miscellaneous Expenses", "Fixed"),
    ],
}


def seed_schedule_subcategories(apps, schema_editor):
    DepartmentTemplate = apps.get_model("budgets", "DepartmentTemplate")
    ScheduleSubcategoryTemplate = apps.get_model(
        "schedules", "ScheduleSubcategoryTemplate"
    )

    templates_by_code = {
        tmpl.code.strip().upper(): tmpl
        for tmpl in DepartmentTemplate.objects.all()
        if tmpl.code
    }

    for dept_code, subcats in SCHEDULE_SUBCATEGORY_LIBRARY.items():
        dept_tmpl = templates_by_code.get(dept_code)
        if dept_tmpl is None:
            continue

        for idx, (sub_name, default_unit) in enumerate(subcats, start=1):
            cleaned_name = sub_name.strip()
            sub_code = _to_code(cleaned_name, fallback="SUBCATEGORY", max_length=100)
            existing = ScheduleSubcategoryTemplate.objects.filter(
                department_template=dept_tmpl,
                code__iexact=sub_code,
            ).first()
            if existing is None:
                ScheduleSubcategoryTemplate.objects.create(
                    department_template=dept_tmpl,
                    name=cleaned_name,
                    code=sub_code,
                    default_unit=default_unit,
                    is_active=True,
                    sort_order=idx * 10,
                )
            else:
                existing.name = cleaned_name
                existing.default_unit = default_unit
                existing.is_active = True
                existing.sort_order = idx * 10
                existing.save(
                    update_fields=["name", "default_unit", "is_active", "sort_order"]
                )


def unseed_schedule_subcategories(apps, schema_editor):
    ScheduleSubcategoryTemplate = apps.get_model(
        "schedules", "ScheduleSubcategoryTemplate"
    )
    ScheduleSubcategoryTemplate.objects.filter(
        schedule_subcategories__isnull=True,
        schedule_shared_costs__isnull=True,
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0002_seed_department_library"),
        ("schedules", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            seed_schedule_subcategories,
            reverse_code=unseed_schedule_subcategories,
        ),
    ]
