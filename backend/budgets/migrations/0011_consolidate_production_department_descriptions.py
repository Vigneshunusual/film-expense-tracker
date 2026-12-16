from collections import defaultdict

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models
from django.db.models import F, Q


def forward_consolidate_departments(apps, schema_editor):
    DepartmentTemplate = apps.get_model("budgets", "DepartmentTemplate")
    ProductionCustomDepartment = apps.get_model(
        "budgets", "ProductionCustomDepartment"
    )
    ProductionDepartmentDescription = apps.get_model(
        "budgets", "ProductionDepartmentDescription"
    )
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")

    templates_by_id = {
        tmpl.pk: tmpl for tmpl in DepartmentTemplate.objects.order_by("id")
    }
    active_templates_by_name = {
        (tmpl.name or "").strip().lower(): tmpl
        for tmpl in templates_by_id.values()
        if tmpl.is_active
    }

    existing_custom_rows = list(
        ProductionCustomDepartment.objects.order_by("id")
    )
    existing_customs_by_id = {row.pk: row for row in existing_custom_rows}
    desc_rows = list(ProductionDepartmentDescription.objects.order_by("id"))
    budget_rows = list(DepartmentBudget.objects.order_by("id"))

    errors = []

    # 1. Validate ProductionCustomDepartment rows before applying schema constraints.
    builtin_links_by_prod_tmpl = defaultdict(list)
    custom_names_by_prod = defaultdict(list)
    custom_codes_by_prod = defaultdict(list)
    blank_custom_names = []
    template_collisions = []
    missing_pcd_templates = []

    for row in existing_custom_rows:
        if row.department_template_id is not None:
            if row.department_template_id not in templates_by_id:
                missing_pcd_templates.append(
                    f"custom_dept_id={row.pk}, department_template_id={row.department_template_id}"
                )
            builtin_links_by_prod_tmpl[
                (row.production_id, row.department_template_id)
            ].append(row.pk)
            continue

        norm_name = (row.name or "").strip().lower()
        raw_code = row.code if row.code is not None else ""
        norm_code = raw_code.lower()

        if not norm_name:
            blank_custom_names.append(
                f"production_id={row.production_id}, custom_dept_id={row.pk}"
            )
        else:
            custom_names_by_prod[(row.production_id, norm_name)].append(row.pk)
            if row.is_active:
                colliding_tmpl = active_templates_by_name.get(norm_name)
                if colliding_tmpl is not None:
                    template_collisions.append(
                        f"custom_dept_id={row.pk} "
                        f"(production_id={row.production_id}, name={row.name!r}) "
                        f"collides with active DepartmentTemplate #{colliding_tmpl.pk} "
                        f"(name={colliding_tmpl.name!r})"
                    )

        custom_codes_by_prod[(row.production_id, norm_code)].append(row.pk)

    if missing_pcd_templates:
        errors.append(
            "ProductionCustomDepartment references missing templates: "
            + "; ".join(missing_pcd_templates)
        )
    dup_pcd_builtins = [
        f"production_id={prod_id}, department_template_id={tmpl_id}, ids={ids}"
        for (prod_id, tmpl_id), ids in sorted(builtin_links_by_prod_tmpl.items())
        if len(ids) > 1
    ]
    if dup_pcd_builtins:
        errors.append(
            "duplicate ProductionCustomDepartment built-in links: "
            + "; ".join(dup_pcd_builtins)
        )
    if blank_custom_names:
        errors.append(
            "blank custom department names: " + "; ".join(blank_custom_names)
        )
    dup_custom_names = [
        f"production_id={prod_id}, name={norm_name!r}, custom_dept_ids={ids}"
        for (prod_id, norm_name), ids in sorted(custom_names_by_prod.items())
        if len(ids) > 1
    ]
    if dup_custom_names:
        errors.append(
            "duplicate custom department names: " + "; ".join(dup_custom_names)
        )
    dup_custom_codes = [
        f"production_id={prod_id}, code={norm_code!r}, custom_dept_ids={ids}"
        for (prod_id, norm_code), ids in sorted(custom_codes_by_prod.items())
        if len(ids) > 1
    ]
    if dup_custom_codes:
        errors.append(
            "duplicate custom department codes (including blank codes): "
            + "; ".join(dup_custom_codes)
        )
    if template_collisions:
        errors.append(
            "active custom/template name collisions: "
            + "; ".join(template_collisions)
        )

    # 2. Validate ProductionDepartmentDescription rows.
    desc_by_prod_tmpl = defaultdict(list)
    missing_desc_templates = []
    for desc in desc_rows:
        if desc.department_template_id not in templates_by_id:
            missing_desc_templates.append(
                f"desc_id={desc.pk}, department_template_id={desc.department_template_id}"
            )
        desc_by_prod_tmpl[
            (desc.production_id, desc.department_template_id)
        ].append(desc.pk)

    if missing_desc_templates:
        errors.append(
            "ProductionDepartmentDescription references missing templates: "
            + "; ".join(missing_desc_templates)
        )
    dup_descs = [
        f"production_id={prod_id}, department_template_id={tmpl_id}, desc_ids={ids}"
        for (prod_id, tmpl_id), ids in sorted(desc_by_prod_tmpl.items())
        if len(ids) > 1
    ]
    if dup_descs:
        errors.append(
            "duplicate ProductionDepartmentDescription rows: "
            + "; ".join(dup_descs)
        )

    # 3. Validate DepartmentBudget rows.
    invalid_budget_sources = []
    missing_budget_targets = []
    cross_prod_budgets = []
    builtin_budgets_by_prod_tmpl = defaultdict(list)
    custom_budgets_by_prod_cd = defaultdict(list)

    for row in budget_rows:
        has_tmpl = row.department_template_id is not None
        has_custom = row.custom_department_id is not None
        if has_tmpl == has_custom:
            invalid_budget_sources.append(
                f"department_budget_id={row.pk}, production_id={row.production_id}, "
                f"department_template_id={row.department_template_id}, "
                f"custom_department_id={row.custom_department_id}"
            )
            continue

        if has_tmpl:
            if row.department_template_id not in templates_by_id:
                missing_budget_targets.append(
                    f"department_budget_id={row.pk}, missing department_template_id={row.department_template_id}"
                )
            builtin_budgets_by_prod_tmpl[
                (row.production_id, row.department_template_id)
            ].append(row.pk)
        else:
            cd = existing_customs_by_id.get(row.custom_department_id)
            if cd is None:
                missing_budget_targets.append(
                    f"department_budget_id={row.pk}, missing custom_department_id={row.custom_department_id}"
                )
            elif cd.production_id != row.production_id:
                cross_prod_budgets.append(
                    f"department_budget_id={row.pk} (prod={row.production_id}) -> "
                    f"custom_department_id={cd.pk} (prod={cd.production_id})"
                )
            elif cd.department_template_id is not None:
                invalid_budget_sources.append(
                    f"department_budget_id={row.pk} links to built-in "
                    f"ProductionCustomDepartment #{cd.pk} before consolidation"
                )
            custom_budgets_by_prod_cd[
                (row.production_id, row.custom_department_id)
            ].append(row.pk)

    if invalid_budget_sources:
        errors.append(
            "invalid DepartmentBudget identity links: "
            + "; ".join(invalid_budget_sources)
        )
    if missing_budget_targets:
        errors.append(
            "orphaned DepartmentBudget references: "
            + "; ".join(missing_budget_targets)
        )
    if cross_prod_budgets:
        errors.append(
            "cross-production DepartmentBudget links: "
            + "; ".join(cross_prod_budgets)
        )
    dup_builtin_budgets = [
        f"production_id={prod_id}, department_template_id={tmpl_id}, ids={ids}"
        for (prod_id, tmpl_id), ids in sorted(builtin_budgets_by_prod_tmpl.items())
        if len(ids) > 1
    ]
    if dup_builtin_budgets:
        errors.append(
            "duplicate built-in DepartmentBudget rows: "
            + "; ".join(dup_builtin_budgets)
        )
    dup_custom_budgets = [
        f"production_id={prod_id}, custom_department_id={cd_id}, ids={ids}"
        for (prod_id, cd_id), ids in sorted(custom_budgets_by_prod_cd.items())
        if len(ids) > 1
    ]
    if dup_custom_budgets:
        errors.append(
            "duplicate custom DepartmentBudget rows: "
            + "; ".join(dup_custom_budgets)
        )

    if errors:
        raise RuntimeError(
            "Cannot apply budgets/0011 cleanly: " + " | ".join(errors)
        )

    # 4. Consolidate built-in ProductionDepartmentDescription records into ProductionCustomDepartment.
    builtin_pcd_map = {
        (row.production_id, row.department_template_id): row
        for row in existing_custom_rows
        if row.department_template_id is not None
    }

    for desc in desc_rows:
        cleaned_desc = (desc.description or "").strip()
        key = (desc.production_id, desc.department_template_id)
        tmpl = templates_by_id[desc.department_template_id]
        existing_pcd = builtin_pcd_map.get(key)
        if existing_pcd is None:
            created_pcd = ProductionCustomDepartment.objects.create(
                production_id=desc.production_id,
                department_template_id=desc.department_template_id,
                name="",
                code="",
                description=cleaned_desc,
                is_active=True,
                sort_order=tmpl.sort_order,
            )
            ProductionCustomDepartment.objects.filter(pk=created_pcd.pk).update(
                created_at=desc.created_at,
                updated_at=desc.updated_at,
            )
            builtin_pcd_map[key] = created_pcd
        else:
            updates = {"name": "", "code": ""}
            if cleaned_desc and not (existing_pcd.description or "").strip():
                updates["description"] = cleaned_desc
            ProductionCustomDepartment.objects.filter(pk=existing_pcd.pk).update(
                **updates
            )
            existing_pcd.name = ""
            existing_pcd.code = ""
            if "description" in updates:
                existing_pcd.description = updates["description"]

    # 5. Link every built-in DepartmentBudget row to its production-specific built-in ProductionCustomDepartment.
    for row in budget_rows:
        if row.department_template_id is None:
            continue

        key = (row.production_id, row.department_template_id)
        tmpl = templates_by_id[row.department_template_id]
        pcd = builtin_pcd_map.get(key)
        if pcd is None:
            pcd = ProductionCustomDepartment.objects.create(
                production_id=row.production_id,
                department_template_id=row.department_template_id,
                name="",
                code="",
                description="",
                is_active=True,
                sort_order=tmpl.sort_order,
            )
            ProductionCustomDepartment.objects.filter(pk=pcd.pk).update(
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            builtin_pcd_map[key] = pcd

        DepartmentBudget.objects.filter(pk=row.pk).update(
            custom_department_id=pcd.pk
        )

    # 6. Post-migration sanity verification: zero unlinked or cross-production DepartmentBudget rows.
    remaining_null = list(
        DepartmentBudget.objects.filter(custom_department__isnull=True).values_list(
            "id", flat=True
        )
    )
    if remaining_null:
        raise RuntimeError(
            "Cannot apply budgets/0011 cleanly: DepartmentBudget rows remain "
            f"without custom_department_id: {remaining_null}"
        )

    remaining_cross = list(
        DepartmentBudget.objects.exclude(
            production_id=F("custom_department__production_id")
        ).values_list("id", "production_id", "custom_department__production_id")
    )
    if remaining_cross:
        raise RuntimeError(
            "Cannot apply budgets/0011 cleanly: cross-production DepartmentBudget "
            f"links detected after consolidation: {remaining_cross}"
        )


def reverse_consolidate_departments(apps, schema_editor):
    DepartmentTemplate = apps.get_model("budgets", "DepartmentTemplate")
    ProductionCustomDepartment = apps.get_model(
        "budgets", "ProductionCustomDepartment"
    )
    ProductionDepartmentDescription = apps.get_model(
        "budgets", "ProductionDepartmentDescription"
    )
    DepartmentBudget = apps.get_model("budgets", "DepartmentBudget")

    templates_by_id = {
        tmpl.pk: tmpl for tmpl in DepartmentTemplate.objects.order_by("id")
    }
    budget_rows = list(
        DepartmentBudget.objects.select_related("custom_department").order_by("id")
    )

    # Check if restoring DepartmentBudget.name/code would collide under 0010's global per-production unique constraints.
    errors = []
    restored_names_by_prod = defaultdict(list)
    restored_codes_by_prod = defaultdict(list)

    for row in budget_rows:
        pcd = row.custom_department
        if pcd is None:
            errors.append(f"DepartmentBudget #{row.pk} has NULL custom_department")
            continue
        if pcd.department_template_id is not None:
            tmpl = templates_by_id.get(pcd.department_template_id)
            if tmpl is None:
                errors.append(
                    f"ProductionCustomDepartment #{pcd.pk} references missing template #{pcd.department_template_id}"
                )
                continue
            r_name = (tmpl.name or "").strip()
            r_code = (tmpl.code or "").strip().upper()
        else:
            r_name = (pcd.name or "").strip()
            r_code = pcd.code if pcd.code is not None else ""

        restored_names_by_prod[(row.production_id, r_name.lower())].append(row.pk)
        restored_codes_by_prod[(row.production_id, r_code.lower())].append(row.pk)

    dup_names = [
        f"production_id={prod_id}, name={norm!r}, budget_ids={ids}"
        for (prod_id, norm), ids in sorted(restored_names_by_prod.items())
        if len(ids) > 1
    ]
    if dup_names:
        errors.append("restored DepartmentBudget name conflicts: " + "; ".join(dup_names))

    dup_codes = [
        f"production_id={prod_id}, code={norm!r}, budget_ids={ids}"
        for (prod_id, norm), ids in sorted(restored_codes_by_prod.items())
        if len(ids) > 1
    ]
    if dup_codes:
        errors.append("restored DepartmentBudget code conflicts: " + "; ".join(dup_codes))

    if errors:
        raise RuntimeError(
            "Cannot reverse budgets/0011 safely: " + " | ".join(errors)
        )

    # 1. Restore non-empty built-in ProductionDepartmentDescription rows.
    for pcd in ProductionCustomDepartment.objects.filter(
        department_template__isnull=False
    ).order_by("id"):
        cleaned = (pcd.description or "").strip()
        if not cleaned:
            continue
        desc_obj, created = ProductionDepartmentDescription.objects.get_or_create(
            production_id=pcd.production_id,
            department_template_id=pcd.department_template_id,
            defaults={"description": cleaned},
        )
        if not created:
            ProductionDepartmentDescription.objects.filter(pk=desc_obj.pk).update(
                description=cleaned
            )
        ProductionDepartmentDescription.objects.filter(pk=desc_obj.pk).update(
            created_at=pcd.created_at,
            updated_at=pcd.updated_at,
        )

    # 2. Restore DepartmentBudget template/name/code fields.
    for row in budget_rows:
        pcd = row.custom_department
        if pcd.department_template_id is not None:
            tmpl = templates_by_id[pcd.department_template_id]
            DepartmentBudget.objects.filter(pk=row.pk).update(
                department_template_id=pcd.department_template_id,
                custom_department_id=None,
                name=(tmpl.name or "").strip(),
                code=(tmpl.code or "").strip().upper(),
            )
        else:
            DepartmentBudget.objects.filter(pk=row.pk).update(
                department_template_id=None,
                name=(pcd.name or "").strip(),
                code=pcd.code if pcd.code is not None else "",
            )

    # 3. Remove built-in ProductionCustomDepartment link rows once unreferenced.
    ProductionCustomDepartment.objects.filter(
        department_template__isnull=False
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        (
            "budgets",
            "0010_productiondepartmentdescription_and_remove_departmentbudget_description",
        ),
    ]

    operations = [
        # Step 1: Drop legacy constraints before schema & data transformation.
        migrations.RemoveConstraint(
            model_name="productioncustomdepartment",
            name="unique_prod_custom_dept_name_ci",
        ),
        migrations.RemoveConstraint(
            model_name="productioncustomdepartment",
            name="unique_prod_custom_dept_code_ci",
        ),
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="dept_budget_single_source",
        ),
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="unique_dept_budget_template_per_prod",
        ),
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="unique_dept_budget_custom_per_prod",
        ),
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="unique_dept_budget_name_ci",
        ),
        migrations.RemoveConstraint(
            model_name="departmentbudget",
            name="unique_dept_budget_code_ci",
        ),
        # Step 2: Allow ProductionCustomDepartment to also represent built-in template overrides.
        migrations.AddField(
            model_name="productioncustomdepartment",
            name="department_template",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="production_custom_departments",
                to="budgets.departmenttemplate",
            ),
        ),
        migrations.AlterField(
            model_name="productioncustomdepartment",
            name="name",
            field=models.CharField(blank=True, default="", max_length=150),
        ),
        migrations.AlterField(
            model_name="productioncustomdepartment",
            name="code",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        # Step 3: Preserve defaults on DepartmentBudget name/code before removal so reverse stays safe with existing rows.
        migrations.AlterField(
            model_name="departmentbudget",
            name="name",
            field=models.CharField(default="", max_length=150),
        ),
        migrations.AlterField(
            model_name="departmentbudget",
            name="code",
            field=models.CharField(blank=True, default="", max_length=100),
        ),
        # Step 4: Validate and migrate all records cleanly without losing data or DepartmentBudget PKs.
        migrations.RunSQL(
            sql="SET CONSTRAINTS ALL IMMEDIATE;",
            reverse_sql="SET CONSTRAINTS ALL IMMEDIATE;",
        ),
        migrations.RunPython(
            forward_consolidate_departments,
            reverse_consolidate_departments,
        ),
        migrations.RunSQL(
            sql="SET CONSTRAINTS ALL IMMEDIATE;",
            reverse_sql="SET CONSTRAINTS ALL IMMEDIATE;",
        ),
        # Step 5: Enforce final three-model constraints and drop duplicated/obsolete schema pieces.
        migrations.AlterModelOptions(
            name="productioncustomdepartment",
            options={"ordering": ["sort_order", "name", "id"]},
        ),
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.UniqueConstraint(
                fields=("production", "department_template"),
                condition=Q(department_template__isnull=False),
                name="unique_prod_dept_template_per_prod",
            ),
        ),
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.UniqueConstraint(
                models.F("production"),
                django.db.models.functions.text.Lower(
                    django.db.models.functions.text.Trim("name")
                ),
                condition=Q(department_template__isnull=True),
                name="unique_prod_custom_dept_name_ci",
            ),
        ),
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.UniqueConstraint(
                models.F("production"),
                django.db.models.functions.text.Lower("code"),
                condition=Q(department_template__isnull=True),
                name="unique_prod_custom_dept_code_ci",
            ),
        ),
        migrations.AddConstraint(
            model_name="productioncustomdepartment",
            constraint=models.CheckConstraint(
                condition=(
                    Q(
                        department_template__isnull=False,
                        name="",
                        code="",
                    )
                    | Q(
                        department_template__isnull=True,
                        name__regex=r"\S",
                    )
                ),
                name="prod_custom_dept_valid_identity",
            ),
        ),
        migrations.AlterField(
            model_name="departmentbudget",
            name="custom_department",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="department_budgets",
                to="budgets.productioncustomdepartment",
            ),
        ),
        migrations.RemoveField(
            model_name="departmentbudget",
            name="department_template",
        ),
        migrations.RemoveField(
            model_name="departmentbudget",
            name="name",
        ),
        migrations.RemoveField(
            model_name="departmentbudget",
            name="code",
        ),
        migrations.AlterModelOptions(
            name="departmentbudget",
            options={"ordering": ["sort_order", "id"]},
        ),
        migrations.AddConstraint(
            model_name="departmentbudget",
            constraint=models.UniqueConstraint(
                fields=("production", "custom_department"),
                name="unique_dept_budget_custom_per_prod",
            ),
        ),
        migrations.DeleteModel(
            name="ProductionDepartmentDescription",
        ),
    ]
