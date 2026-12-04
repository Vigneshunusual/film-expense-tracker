import re

from django.db import migrations


def _to_code(value, fallback="ITEM", max_length=100):
    """
    Generate an UPPER_SNAKE_CASE code inside the migration without importing
    live app models (Django migrations must stay self-contained).
    """
    cleaned = re.sub(r"[^A-Z0-9]+", "_", (value or "").strip().upper()).strip("_")
    if not cleaned:
        cleaned = fallback.strip().upper() or "ITEM"
    return cleaned[:max_length].rstrip("_") or fallback[:max_length]


BUILT_IN_DEPARTMENT_LIBRARY = [
    {
        "name": "Camera",
        "description": "Camera bodies, lenses, rigs, camera batta, and equipment maintenance.",
        "subcategories": [
            "Camera Hire",
            "Camera Batta",
            "Maintenance",
            "Lens & Accessories Hire",
            "Grip & Dolly",
        ],
    },
    {
        "name": "Lighting",
        "description": "Shoot lights, generator hire, fuel, and lighting crew batta.",
        "subcategories": [
            "Light Hire",
            "Lightman Batta",
            "Generator Hire",
            "Generator Fuel & Electricity",
            "Lighting Consumables",
        ],
    },
    {
        "name": "Transport",
        "description": "Production vehicles, fuel, driver batta, tolls, and parking.",
        "subcategories": [
            "Vehicle Hire",
            "Petrol",
            "Diesel",
            "Driver Batta",
            "Toll & Parking",
        ],
    },
    {
        "name": "Location",
        "description": "Shoot location rent, permissions, local fees, and site security.",
        "subcategories": [
            "Location Rent",
            "Permissions & Local Fees",
            "Security & Crowd Control",
            "Cleaning & Site Prep",
        ],
    },
    {
        "name": "Food",
        "description": "Cast and crew meals, snacks, beverages, and catering setup.",
        "subcategories": [
            "Breakfast",
            "Lunch",
            "Dinner",
            "Tea, Coffee & Snacks",
            "Drinking Water & Ice",
            "Kitchen & Catering Hire",
        ],
    },
    {
        "name": "Costume",
        "description": "Wardrobe purchases, rentals, tailoring, laundry, and costume batta.",
        "subcategories": [
            "Costume Purchase",
            "Costume Rental",
            "Tailoring & Alterations",
            "Laundry & Ironing",
            "Costume Staff Batta",
        ],
    },
    {
        "name": "Art",
        "description": "Set construction, props, dressing materials, and art department labour.",
        "subcategories": [
            "Set Construction Materials",
            "Props Purchase & Rental",
            "Set Dressing & Paint",
            "Carpentry & Art Labour",
            "Art Department Batta",
        ],
    },
    {
        "name": "Sound",
        "description": "Sync sound equipment hire, recordist fees, and audio consumables.",
        "subcategories": [
            "Sync Sound Equipment Hire",
            "Sound Recordist & Boom Fees",
            "Sound Batteries & Consumables",
            "Sound Crew Batta",
        ],
    },
    {
        "name": "Artist",
        "description": "Lead artists, supporting cast, junior artists, and cast travel/stay.",
        "subcategories": [
            "Lead Artist Remuneration",
            "Supporting Artist Fees",
            "Junior Artist & Extras",
            "Artist Conveyance & Stay",
        ],
    },
    {
        "name": "Direction",
        "description": "Director, associate/assistant directors, script materials, and batta.",
        "subcategories": [
            "Director Fees",
            "Associate & Assistant Directors",
            "Script & Continuity Materials",
            "Direction Crew Batta",
        ],
    },
    {
        "name": "Production",
        "description": "Production management team, unit staff, comms, and shoot supplies.",
        "subcategories": [
            "Production Manager & Executives",
            "Production Boys & Unit Staff",
            "Walkie-Talkie & Comms",
            "Unit Stationery & Petty Supplies",
        ],
    },
    {
        "name": "DOP",
        "description": "Director of Photography, camera operators, focus pullers, and batta.",
        "subcategories": [
            "DOP Remuneration",
            "Operative Cameraman",
            "Focus Puller & Camera Assistants",
            "DOP Crew Batta",
        ],
    },
    {
        "name": "Hair & Makeup",
        "description": "Makeup artists, hairstylists, cosmetics, prosthetics, and batta.",
        "subcategories": [
            "Makeup Artist Fees",
            "Hairstylist Fees",
            "Cosmetics & Prosthetics",
            "Makeup Crew Batta",
        ],
    },
    {
        "name": "Special Equipment",
        "description": "Cranes, jibs, steadicam, drones, track & trolley, and SFX rigs.",
        "subcategories": [
            "Jimmy Jib & Crane",
            "Steadicam & Gimbal",
            "Drone Unit",
            "Track & Trolley",
            "Rain / Smoke / SFX Rig",
        ],
    },
    {
        "name": "Photoflood",
        "description": "Photoflood lamps, special tubes, ballasts, and crew batta.",
        "subcategories": [
            "Photoflood Lamps & Tubes",
            "Special Bulbs & Ballasts",
            "Photoflood Crew Batta",
        ],
    },
    {
        "name": "Caravan Unit",
        "description": "Vanity vans, caravan generator fuel, and attendant batta.",
        "subcategories": [
            "Vanity Van Hire",
            "Caravan Generator & Diesel",
            "Caravan Attendant Batta",
        ],
    },
    {
        "name": "DIT",
        "description": "Digital imaging technician cart, backup storage drives, and batta.",
        "subcategories": [
            "DIT Equipment & Cart",
            "Hard Drives & SSD Backup",
            "DIT Operator Fees & Batta",
        ],
    },
    {
        "name": "Assistant Department",
        "description": "Unit assistants, spot boys, helpers, and daily batta.",
        "subcategories": [
            "Unit Assistants",
            "Spot Boys & Helpers",
            "Helper Batta",
        ],
    },
    {
        "name": "Others",
        "description": "Insurance, medical aid, travel tickets, lodging, and misc expenses.",
        "subcategories": [
            "Insurance & Medical Aid",
            "Travel & Air/Train Tickets",
            "Accommodation & Lodging",
            "Miscellaneous Shoot Expenses",
        ],
    },
]


def seed_department_library(apps, schema_editor):
    DepartmentTemplate = apps.get_model("budgets", "DepartmentTemplate")
    DepartmentSubcategoryTemplate = apps.get_model(
        "budgets", "DepartmentSubcategoryTemplate"
    )

    for dept_index, dept_entry in enumerate(BUILT_IN_DEPARTMENT_LIBRARY, start=1):
        dept_name = dept_entry["name"].strip()
        dept_code = _to_code(dept_name, fallback="DEPARTMENT", max_length=100)

        dept_template = DepartmentTemplate.objects.filter(
            code__iexact=dept_code
        ).first()
        if dept_template is None:
            dept_template = DepartmentTemplate.objects.create(
                name=dept_name,
                code=dept_code,
                description=dept_entry.get("description", ""),
                is_active=True,
                sort_order=dept_index * 10,
            )
        else:
            dept_template.name = dept_name
            dept_template.description = dept_entry.get("description", "")
            dept_template.is_active = True
            dept_template.sort_order = dept_index * 10
            dept_template.save(
                update_fields=["name", "description", "is_active", "sort_order"]
            )

        for sub_index, sub_name in enumerate(
            dept_entry.get("subcategories", []), start=1
        ):
            cleaned_sub_name = sub_name.strip()
            # Generate subcategory code from both department and subcategory names.
            sub_code = _to_code(
                f"{dept_code}_{cleaned_sub_name}",
                fallback="SUBCATEGORY",
                max_length=100,
            )

            sub_template = DepartmentSubcategoryTemplate.objects.filter(
                department_template=dept_template,
                code__iexact=sub_code,
            ).first()
            if sub_template is None:
                DepartmentSubcategoryTemplate.objects.create(
                    department_template=dept_template,
                    name=cleaned_sub_name,
                    code=sub_code,
                    is_active=True,
                    sort_order=sub_index * 10,
                )
            else:
                sub_template.name = cleaned_sub_name
                sub_template.is_active = True
                sub_template.sort_order = sub_index * 10
                sub_template.save(
                    update_fields=["name", "is_active", "sort_order"]
                )


def unseed_department_library(apps, schema_editor):
    DepartmentTemplate = apps.get_model("budgets", "DepartmentTemplate")
    DepartmentSubcategoryTemplate = apps.get_model(
        "budgets", "DepartmentSubcategoryTemplate"
    )

    seeded_dept_codes = [
        _to_code(entry["name"], fallback="DEPARTMENT", max_length=100)
        for entry in BUILT_IN_DEPARTMENT_LIBRARY
    ]

    # Remove seeded templates only if not referenced by production budgets.
    DepartmentSubcategoryTemplate.objects.filter(
        department_template__code__in=seeded_dept_codes,
        subcategory_budgets__isnull=True,
    ).delete()
    DepartmentTemplate.objects.filter(
        code__in=seeded_dept_codes,
        department_budgets__isnull=True,
        subcategory_templates__isnull=True,
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("budgets", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(
            seed_department_library,
            reverse_code=unseed_department_library,
        ),
    ]