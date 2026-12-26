import { useEffect, useMemo, useRef, useState } from "react";
import {
  Calendar,
  ChevronDown,
  ChevronRight,
  Copy,
  Layers,
  Link2,
  Pencil,
  Plus,
  Save,
  Tag,
  Trash2,
} from "lucide-react";

import {
  useAddDayDepartmentSubcategory,
  useAddSubcategoryCustomField,
  useCreateEstimateItem,
  useDayDepartmentEstimate,
  useDeleteDayDepartmentSubcategory,
  useDeleteEstimateItem,
  useDeleteSubcategoryCustomField,
  useRemoveDayDepartment,
  useSaveDayDepartmentEstimate,
  useUpdateEstimateItem,
  useUpdateSubcategoryCustomField,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  buildBattaComponentsPayload,
  computeEstimateItemPreview,
  detectSubcategoryLayout,
  extractBattaAllowances,
  formatScheduleInr,
  getCalculationModeLabel,
} from "../../utils/scheduleUtils";
import AddDaySubcategoryModal from "./AddDaySubcategoryModal";
import EstimateItemModal from "./EstimateItemModal";
import RepeatEstimateItemModal from "./RepeatEstimateItemModal";
import ScheduleDeleteConfirmModal from "./ScheduleDeleteConfirmModal";
import SubcategoryCustomFieldModal from "./SubcategoryCustomFieldModal";

function cleanCustomValuesForPayload(customFields = [], rawMap = {}) {
  const result = {};
  for (const field of customFields) {
    if (!field?.key) continue;
    const raw = rawMap?.[field.key];
    if (raw === undefined || raw === null || String(raw).trim() === "") {
      continue;
    }
    if (field.effect === "ADDITIVE" || field.effect === "DEDUCTION") {
      const parsed = Number(raw);
      if (Number.isFinite(parsed) && parsed > 0) {
        result[field.key] = parsed.toFixed(2);
      }
    } else {
      result[field.key] = String(raw).trim();
    }
  }
  return result;
}

export default function DayDepartmentEstimateCard({
  indexNumber,
  departmentSummary,
  productionId,
  scheduleId,
  dayId,
  dayNumber,
  scheduleDays = [],
  isExpanded = false,
  isSelected = false,
  expandAllSignal,
  searchQuery = "",
  isReadOnly = false,
  isCompactColumns = false,
  isExternalAddItemOpen = false,
  onCloseExternalAddItem,
  onToggleExpand,
  onSelectForNotes,
  onOpenSharedCosts,
  onNotify,
  onEstimateLoaded,
}) {
  const dayDeptId = departmentSummary.id;

  const { data: estimate, isLoading } = useDayDepartmentEstimate(
    productionId,
    scheduleId,
    dayId,
    dayDeptId
  );

  const [subCollapseOverrides, setSubCollapseOverrides] = useState({
    seq: 0,
    map: {},
  });
  const [lastActiveSubId, setLastActiveSubId] = useState(null);
  const [inlineDrafts, setInlineDrafts] = useState({});
  const [isAddSubOpen, setIsAddSubOpen] = useState(false);
  const [itemModalState, setItemModalState] = useState(null);
  const [customFieldModalSubId, setCustomFieldModalSubId] = useState(null);
  const [repeatModalState, setRepeatModalState] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState(null);
  const [isAddMenuOpen, setIsAddMenuOpen] = useState(false);

  const addMenuRef = useRef(null);

  const addSubMutation = useAddDayDepartmentSubcategory(
    productionId,
    scheduleId,
    dayId
  );

  const deleteSubMutation = useDeleteDayDepartmentSubcategory(
    productionId,
    scheduleId,
    dayId
  );

  const createItemMutation = useCreateEstimateItem(
    productionId,
    scheduleId,
    dayId
  );

  const updateItemMutation = useUpdateEstimateItem(
    productionId,
    scheduleId,
    dayId
  );

  const deleteItemMutation = useDeleteEstimateItem(
    productionId,
    scheduleId,
    dayId
  );

  const saveBulkMutation = useSaveDayDepartmentEstimate(
    productionId,
    scheduleId,
    dayId
  );

  const removeDeptMutation = useRemoveDayDepartment(
    productionId,
    scheduleId,
    dayId
  );

  const addCustomFieldMutation = useAddSubcategoryCustomField(
    productionId,
    scheduleId,
    dayId
  );

  const updateCustomFieldMutation = useUpdateSubcategoryCustomField(
    productionId,
    scheduleId,
    dayId
  );

  const deleteCustomFieldMutation = useDeleteSubcategoryCustomField(
    productionId,
    scheduleId,
    dayId
  );

  useEffect(() => {
    if (estimate && onEstimateLoaded) {
      onEstimateLoaded(dayDeptId, estimate);
    }
  }, [dayDeptId, estimate, onEstimateLoaded]);

  useEffect(() => {
    const handleOutside = (event) => {
      if (addMenuRef.current && !addMenuRef.current.contains(event.target)) {
        setIsAddMenuOpen(false);
      }
    };
    const handleEsc = (event) => {
      if (event.key === "Escape") {
        setIsAddMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, []);

  const activeExpandSeq = expandAllSignal?.seq || 0;
  const activeSubOverrides =
    subCollapseOverrides.seq === activeExpandSeq
      ? subCollapseOverrides.map
      : {};

  const getIsSubCollapsed = (subId) => {
    if (Object.hasOwn(activeSubOverrides, subId)) {
      return activeSubOverrides[subId];
    }
    return expandAllSignal?.mode === "collapse";
  };

  const toggleSubCollapsed = (subId) => {
    const nextCollapsed = !getIsSubCollapsed(subId);
    if (!nextCollapsed) {
      setLastActiveSubId(subId);
    }
    setSubCollapseOverrides({
      seq: activeExpandSeq,
      map: {
        ...activeSubOverrides,
        [subId]: nextCollapsed,
      },
    });
  };

  const q = searchQuery.trim().toLowerCase();

  const filteredSubcategories = useMemo(() => {
    const subcategories = estimate?.subcategories || [];
    if (!q) return subcategories;

    const departmentMatches = (estimate?.name || "")
      .toLowerCase()
      .includes(q);
    if (departmentMatches) return subcategories;

    return subcategories
      .map((subcategory) => {
        const subcategoryMatches = (subcategory.name || "")
          .toLowerCase()
          .includes(q);

        const matchingItems = (subcategory.items || []).filter(
          (item) =>
            (item.item_name || "").toLowerCase().includes(q) ||
            (item.group_label || "").toLowerCase().includes(q) ||
            (item.unit || "").toLowerCase().includes(q) ||
            Object.values(item.custom_field_values || {}).some((val) =>
              String(val || "").toLowerCase().includes(q)
            )
        );

        if (subcategoryMatches) return subcategory;

        if (matchingItems.length > 0) {
          return {
            ...subcategory,
            items: matchingItems,
          };
        }

        return null;
      })
      .filter(Boolean);
  }, [estimate, q]);

  const firstSubcategory = filteredSubcategories[0] || null;
  const openSubcategories = filteredSubcategories.filter(
    (sub) => !getIsSubCollapsed(sub.id)
  );
  const targetAddSubcategory =
    openSubcategories.find(
      (sub) => String(sub.id) === String(lastActiveSubId)
    ) ||
    openSubcategories[0] ||
    filteredSubcategories.find(
      (sub) => String(sub.id) === String(lastActiveSubId)
    ) ||
    firstSubcategory;
  const allSubcategories = useMemo(
    () => estimate?.subcategories || [],
    [estimate]
  );

  const liveItemModalSubcategory = useMemo(() => {
    const targetId =
      itemModalState?.subcategory?.id ?? targetAddSubcategory?.id ?? null;
    if (!targetId) {
      return itemModalState?.subcategory || targetAddSubcategory || null;
    }
    return (
      allSubcategories.find((s) => Number(s.id) === Number(targetId)) ||
      itemModalState?.subcategory ||
      targetAddSubcategory ||
      null
    );
  }, [allSubcategories, itemModalState, targetAddSubcategory]);

  const liveCustomFieldSubcategory = useMemo(() => {
    if (!customFieldModalSubId) return null;
    return (
      allSubcategories.find(
        (s) => Number(s.id) === Number(customFieldModalSubId)
      ) || null
    );
  }, [allSubcategories, customFieldModalSubId]);

  const hasDirtyInline = Object.keys(inlineDrafts).length > 0;

  const hasActiveItems = estimate
    ? (estimate.subcategories || []).some(
        (sub) => (sub.items || []).length > 0
      )
    : Number(departmentSummary.item_count || 0) > 0;

  const deptTotal =
    estimate?.department_total ??
    departmentSummary.estimated_total ??
    "0.00";

  const isValidNonNegativeNumber = (value) => {
    if (value === "" || value === null || value === undefined) {
      return false;
    }
    const number = Number(value);
    return Number.isFinite(number) && number >= 0;
  };

  const formatPayloadNumber = (value) => Number(value).toFixed(2);

  const createDraftSeed = (sub, item) => {
    const layout = detectSubcategoryLayout(sub);
    const batta = extractBattaAllowances(item.components);
    return {
      layout,
      unit: item.unit || (layout === "BATTA" ? "call sheet" : ""),
      quantity: item.quantity != null ? String(item.quantity) : "1",
      rate: item.rate != null ? String(item.rate) : "0",
      fixed_amount:
        item.fixed_amount != null ? String(item.fixed_amount) : "0",
      conveyance: batta.conveyance,
      extraComponents: batta.extraComponents,
      custom_field_values: { ...(item.custom_field_values || {}) },
    };
  };

  const handleInlineFieldChange = (sub, item, field, value) => {
    if (isReadOnly || item.is_shared_allocation) return;
    setLastActiveSubId(sub.id);

    setInlineDrafts((previous) => {
      const base = previous[item.id] || createDraftSeed(sub, item);
      return {
        ...previous,
        [item.id]: {
          ...base,
          [field]: value,
        },
      };
    });
  };

  const handleInlineCustomFieldChange = (sub, item, fieldKey, value) => {
    if (isReadOnly || item.is_shared_allocation) return;
    setLastActiveSubId(sub.id);

    setInlineDrafts((previous) => {
      const base = previous[item.id] || createDraftSeed(sub, item);
      return {
        ...previous,
        [item.id]: {
          ...base,
          custom_field_values: {
            ...(base.custom_field_values || {}),
            [fieldKey]: value,
          },
        },
      };
    });
  };

  const validateInlineDrafts = () => {
    for (const [itemId, draft] of Object.entries(inlineDrafts)) {
      let matchedSub = null;
      let matchedItem = null;
      for (const sub of estimate?.subcategories || []) {
        const found = (sub.items || []).find(
          (entry) => String(entry.id) === String(itemId)
        );
        if (found) {
          matchedSub = sub;
          matchedItem = found;
          break;
        }
      }

      if (!matchedItem || matchedItem.is_shared_allocation) continue;

      const isBattaItem = draft.layout === "BATTA";
      if (isBattaItem) {
        if (!isValidNonNegativeNumber(draft.quantity)) {
          return `Enter valid Call Sheets for "${matchedItem.item_name}".`;
        }
        if (!isValidNonNegativeNumber(draft.rate)) {
          return `Enter a valid Per Call Sheet rate for "${matchedItem.item_name}".`;
        }
        if (
          draft.conveyance !== "" &&
          !isValidNonNegativeNumber(draft.conveyance)
        ) {
          return `Enter a valid non-negative Conveyance amount for "${matchedItem.item_name}".`;
        }
      } else if (matchedItem.calculation_mode === "FIXED") {
        if (!isValidNonNegativeNumber(draft.fixed_amount)) {
          return `Enter a valid non-negative fixed amount for "${matchedItem.item_name}".`;
        }
      } else {
        if (!String(draft.unit || "").trim()) {
          return `Enter a unit for "${matchedItem.item_name}".`;
        }
        if (!isValidNonNegativeNumber(draft.quantity)) {
          return `Enter a valid non-negative quantity for "${matchedItem.item_name}".`;
        }
        if (!isValidNonNegativeNumber(draft.rate)) {
          return `Enter a valid non-negative rate for "${matchedItem.item_name}".`;
        }
      }

      for (const cf of matchedSub?.custom_fields || []) {
        if (cf.effect === "ADDITIVE" || cf.effect === "DEDUCTION") {
          const val = draft.custom_field_values?.[cf.key];
          if (
            val !== undefined &&
            val !== null &&
            String(val).trim() !== "" &&
            !isValidNonNegativeNumber(val)
          ) {
            return `Enter a valid non-negative value for "${cf.label}" on "${matchedItem.item_name}".`;
          }
        }
      }

      const draftPreview = isBattaItem
        ? computeEstimateItemPreview({
            calculationMode: "MULTI_COMPONENT",
            baseMode: "CALL_SHEET_RATE",
            quantity: draft.quantity,
            rate: draft.rate,
            components: buildBattaComponentsPayload({
              conveyance: draft.conveyance === "" ? 0 : draft.conveyance,
              extraComponents: draft.extraComponents,
            }),
            customFields: matchedSub?.custom_fields || [],
            customFieldValues: draft.custom_field_values || {},
          })
        : computeEstimateItemPreview({
            calculationMode: matchedItem.calculation_mode,
            baseMode: matchedItem.base_mode || "FIXED",
            quantity: draft.quantity,
            rate: draft.rate,
            fixedAmount: draft.fixed_amount,
            components: matchedItem.components || [],
            customFields: matchedSub?.custom_fields || [],
            customFieldValues: draft.custom_field_values || {},
          });

      if (draftPreview.isNegativeTotal) {
        return `${draftPreview.validationError} (${matchedItem.item_name})`;
      }
    }

    return null;
  };

  const handleSaveInlineChanges = async () => {
    if (
      isReadOnly ||
      !estimate ||
      !hasDirtyInline ||
      saveBulkMutation.isPending
    ) {
      return;
    }

    const validationError = validateInlineDrafts();
    if (validationError) {
      onNotify?.({
        type: "error",
        title: "Invalid estimate values",
        message: validationError,
      });
      return;
    }

    const subcategoriesPayload = (estimate.subcategories || []).map(
      (subcategory, subcategoryIndex) => {
        const subCustomFields = Array.isArray(subcategory.custom_fields)
          ? subcategory.custom_fields
          : [];

        return {
          id: subcategory.id,
          subcategory_template_id:
            subcategory.subcategory_template_id ?? null,
          custom_subcategory_id:
            subcategory.custom_subcategory_id ?? null,
          name: subcategory.name,
          sort_order:
            subcategory.sort_order ?? (subcategoryIndex + 1) * 10,

          items: (subcategory.items || []).map((item, itemIndex) => {
            const draft = inlineDrafts[item.id];

            if (!draft || item.is_shared_allocation) {
              return {
                id: item.id,
                group_label: item.group_label || "",
                item_name: item.item_name,
                calculation_mode: item.calculation_mode,
                base_mode: item.base_mode ?? null,
                quantity:
                  item.quantity != null
                    ? formatPayloadNumber(item.quantity)
                    : null,
                unit: item.unit || "",
                rate:
                  item.rate != null ? formatPayloadNumber(item.rate) : null,
                fixed_amount:
                  item.fixed_amount != null
                    ? formatPayloadNumber(item.fixed_amount)
                    : null,
                custom_field_values: item.custom_field_values || {},
                notes: item.notes || "",
                sort_order: item.sort_order ?? (itemIndex + 1) * 10,
                components: (item.components || []).map(
                  (component, componentIndex) => ({
                    component_type: component.component_type,
                    label: component.label,
                    amount: formatPayloadNumber(component.amount || 0),
                    sort_order:
                      component.sort_order ?? (componentIndex + 1) * 10,
                  })
                ),
              };
            }

            const cleanedCustomValues = cleanCustomValuesForPayload(
              subCustomFields,
              draft.custom_field_values
            );

            if (draft.layout === "BATTA") {
              return {
                id: item.id,
                group_label: item.group_label || "",
                item_name: item.item_name,
                calculation_mode: "MULTI_COMPONENT",
                base_mode: "CALL_SHEET_RATE",
                unit: "call sheet",
                quantity: formatPayloadNumber(draft.quantity),
                rate: formatPayloadNumber(draft.rate),
                fixed_amount: null,
                custom_field_values: cleanedCustomValues,
                notes: item.notes || "",
                sort_order: item.sort_order ?? (itemIndex + 1) * 10,
                components: buildBattaComponentsPayload({
                  conveyance: draft.conveyance === "" ? 0 : draft.conveyance,
                  extraComponents: draft.extraComponents,
                }),
              };
            }

            const isFixed = item.calculation_mode === "FIXED";
            const isMulti = item.calculation_mode === "MULTI_COMPONENT";

            return {
              id: item.id,
              group_label: item.group_label || "",
              item_name: item.item_name,
              calculation_mode: item.calculation_mode,
              base_mode: isMulti ? item.base_mode : null,
              unit: isFixed ? "" : draft.unit.trim(),
              quantity: isFixed ? null : formatPayloadNumber(draft.quantity),
              rate: isFixed ? null : formatPayloadNumber(draft.rate),
              fixed_amount: isFixed
                ? formatPayloadNumber(draft.fixed_amount)
                : null,
              custom_field_values: cleanedCustomValues,
              notes: item.notes || "",
              sort_order: item.sort_order ?? (itemIndex + 1) * 10,
              components: isMulti
                ? (item.components || []).map((component, componentIndex) => ({
                    component_type: component.component_type,
                    label: component.label,
                    amount: formatPayloadNumber(component.amount || 0),
                    sort_order:
                      component.sort_order ?? (componentIndex + 1) * 10,
                  }))
                : [],
            };
          }),
        };
      }
    );

    try {
      await saveBulkMutation.mutateAsync({
        dayDeptId,
        payload: {
          subcategories: subcategoriesPayload,
          notes: estimate.notes || "",
          reason: "Inline estimate update",
        },
      });

      setInlineDrafts({});

      onNotify?.({
        type: "success",
        title: "Estimate saved",
        message: `Updated ${estimate.name} line items.`,
      });
    } catch (error) {
      onNotify?.({
        type: "error",
        title: "Save failed",
        message: extractApiErrorMessage(
          error,
          "Unable to save department estimate."
        ),
      });
    }
  };

  const handleAddSubcategory = async (payload) => {
    if (isReadOnly || addSubMutation.isPending) return;

    try {
      const created = await addSubMutation.mutateAsync({
        dayDeptId,
        payload,
      });

      if (created?.id) {
        setLastActiveSubId(created.id);
        setSubCollapseOverrides({
          seq: activeExpandSeq,
          map: {
            ...activeSubOverrides,
            [created.id]: false,
          },
        });
      }

      setIsAddSubOpen(false);

      onNotify?.({
        type: "success",
        title: "Subcategory added",
        message: `Added subcategory under ${departmentSummary.name}.`,
      });
    } catch (error) {
      onNotify?.({
        type: "error",
        title: "Unable to add subcategory",
        message: extractApiErrorMessage(
          error,
          "Unable to add this subcategory."
        ),
      });
    }
  };

  const requestDeleteSubcategory = (subcategory) => {
    if (isReadOnly || deleteSubMutation.isPending) return;
    setDeleteConfirm({ type: "subcategory", subcategory });
  };

  const handleConfirmDeleteSubcategory = async (subcategory) => {
    if (isReadOnly || deleteSubMutation.isPending) return;

    try {
      await deleteSubMutation.mutateAsync({
        dayDeptId,
        subcategoryId: subcategory.id,
      });

      setDeleteConfirm(null);

      onNotify?.({
        type: "success",
        title: "Subcategory removed",
        message: `Removed "${subcategory.name}".`,
      });
    } catch (error) {
      setDeleteConfirm(null);
      onNotify?.({
        type: "error",
        title: "Cannot remove subcategory",
        message: extractApiErrorMessage(
          error,
          "Unable to remove subcategory."
        ),
      });
    }
  };

  const handleItemModalSubmit = async (payload, targetSubcategory = null) => {
    if (isReadOnly) return;

    const resolvedSubcategory =
      itemModalState?.subcategory || targetSubcategory || firstSubcategory;

    if (itemModalState?.item) {
      await updateItemMutation.mutateAsync({
        dayDeptId,
        itemId: itemModalState.item.id,
        payload,
      });

      onNotify?.({
        type: "success",
        title: "Item updated",
        message: `Updated "${payload.item_name}".`,
      });
    } else if (resolvedSubcategory) {
      await createItemMutation.mutateAsync({
        dayDeptId,
        subcategoryId: resolvedSubcategory.id,
        payload,
      });

      onNotify?.({
        type: "success",
        title: "Item added",
        message: `Added "${payload.item_name}".`,
      });
    }

    setItemModalState(null);
  };

  const requestDeleteItem = (subcategory, item) => {
    if (
      isReadOnly ||
      item.is_shared_allocation ||
      deleteItemMutation.isPending
    ) {
      return;
    }
    setDeleteConfirm({ type: "item", subcategory, item });
  };

  const handleConfirmDeleteItem = async (item) => {
    if (
      isReadOnly ||
      item.is_shared_allocation ||
      deleteItemMutation.isPending
    ) {
      return;
    }

    try {
      await deleteItemMutation.mutateAsync({
        dayDeptId,
        itemId: item.id,
      });

      setDeleteConfirm(null);

      onNotify?.({
        type: "success",
        title: "Item deleted",
        message: `Deleted "${item.item_name}".`,
      });
    } catch (error) {
      setDeleteConfirm(null);
      onNotify?.({
        type: "error",
        title: "Cannot delete item",
        message: extractApiErrorMessage(
          error,
          "Unable to delete estimate item."
        ),
      });
    }
  };

  const requestRemoveDept = () => {
    if (isReadOnly || removeDeptMutation.isPending || hasActiveItems) return;
    setDeleteConfirm({ type: "department" });
  };

  const handleConfirmRemoveDept = async () => {
    if (isReadOnly || removeDeptMutation.isPending) return;

    try {
      await removeDeptMutation.mutateAsync(dayDeptId);
      setDeleteConfirm(null);

      onNotify?.({
        type: "success",
        title: "Department removed",
        message: `Removed "${departmentSummary.name}" from this shooting day.`,
      });
    } catch (error) {
      setDeleteConfirm(null);
      onNotify?.({
        type: "error",
        title: "Cannot remove department",
        message: extractApiErrorMessage(
          error,
          "Delete active items before removing this department."
        ),
      });
    }
  };

  const handleConfirmDelete = () => {
    if (!deleteConfirm) return;
    if (deleteConfirm.type === "subcategory") {
      handleConfirmDeleteSubcategory(deleteConfirm.subcategory);
    } else if (deleteConfirm.type === "item") {
      handleConfirmDeleteItem(deleteConfirm.item);
    } else if (deleteConfirm.type === "department") {
      handleConfirmRemoveDept();
    }
  };

  const isDeleting =
    deleteSubMutation.isPending ||
    deleteItemMutation.isPending ||
    removeDeptMutation.isPending;

  const isCustomFieldSaving =
    addCustomFieldMutation.isPending ||
    updateCustomFieldMutation.isPending ||
    deleteCustomFieldMutation.isPending;

  const openSingleDayAddItem = () => {
    setIsAddMenuOpen(false);
    if (targetAddSubcategory) {
      setLastActiveSubId(targetAddSubcategory.id);
      setItemModalState({ subcategory: targetAddSubcategory, item: null });
    } else {
      setIsAddSubOpen(true);
      onNotify?.({
        type: "info",
        title: "Add a subcategory first",
        message: `Create a subcategory under ${departmentSummary.name} before adding line items.`,
      });
    }
  };

  const renderDescriptionCell = (item, compactHint = "") => {
    const isShared = Boolean(item.is_shared_allocation);
    const metaLine = [item.group_label, item.notes, compactHint]
      .filter(Boolean)
      .join(" • ");

    return (
      <td className="w-full min-w-[190px] py-2 pr-3 align-middle">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-medium text-foreground">{item.item_name}</span>
          {item.is_extension_cost && (
            <span className="rounded-full border border-cyan-500/30 bg-cyan-500/12 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-700 dark:text-cyan-300">
              Extension
            </span>
          )}
          {isShared && (
            <button
              type="button"
              onClick={() => onOpenSharedCosts?.()}
              className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-700 hover:underline dark:text-amber-300"
            >
              <Link2 size={10} />
              <span>Shared</span>
            </button>
          )}
        </div>
        {metaLine && (
          <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
            {metaLine}
          </p>
        )}
      </td>
    );
  };

  const renderCustomFieldCell = (sub, item, field, canInline) => {
    const draft = inlineDrafts[item.id];
    const isNumeric = field.effect === "ADDITIVE" || field.effect === "DEDUCTION";
    const rawValue = draft
      ? (draft.custom_field_values?.[field.key] ?? "")
      : (item.custom_field_values?.[field.key] ?? "");

    const cellWidthClass = isNumeric
      ? "w-[118px] min-w-[118px] max-w-[118px]"
      : "w-[136px] min-w-[136px] max-w-[136px]";

    if (canInline) {
      return (
        <td
          key={field.key}
          className={`${cellWidthClass} px-2 py-2 ${isNumeric ? "text-right" : ""}`}
        >
          <input
            type={isNumeric ? "number" : "text"}
            step={isNumeric ? "0.01" : undefined}
            min={isNumeric ? "0" : undefined}
            maxLength={isNumeric ? undefined : 120}
            value={rawValue}
            placeholder={isNumeric ? "0" : "—"}
            onChange={(event) =>
              handleInlineCustomFieldChange(
                sub,
                item,
                field.key,
                event.target.value
              )
            }
            aria-label={`${field.label} for ${item.item_name}`}
            className={`h-8 w-full rounded-lg border border-input bg-background px-2 text-xs text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25 ${
              isNumeric ? "text-right tabular-nums" : ""
            }`}
          />
        </td>
      );
    }

    return (
      <td
        key={field.key}
        className={`${cellWidthClass} px-2 py-2 text-xs text-muted-foreground ${
          isNumeric ? "text-right tabular-nums" : ""
        }`}
      >
        {rawValue !== "" && rawValue !== null && rawValue !== undefined
          ? isNumeric
            ? formatScheduleInr(rawValue)
            : rawValue
          : "—"}
      </td>
    );
  };

  const renderActionsCell = (sub, item) => {
    const isShared = Boolean(item.is_shared_allocation);
    return (
      <td className="w-[124px] min-w-[124px] py-2 pl-4 pr-2 text-center whitespace-nowrap">
        {!isReadOnly && !isShared ? (
          <div className="inline-flex items-center justify-center gap-1.5">
            <button
              type="button"
              onClick={() => {
                setLastActiveSubId(sub.id);
                setRepeatModalState({
                  sourceItem: item,
                  defaultSubcategory: sub,
                });
              }}
              title="Repeat to Other Days"
              aria-label={`Repeat ${item.item_name} to other days`}
              className="flex h-7 w-7 items-center justify-center rounded-lg text-sky-600 hover:bg-sky-500/10 dark:text-sky-400"
            >
              <Copy size={13} />
            </button>

            <button
              type="button"
              onClick={() => {
                setLastActiveSubId(sub.id);
                setItemModalState({
                  subcategory: sub,
                  item,
                });
              }}
              title="Edit item"
              aria-label={`Edit ${item.item_name}`}
              className="flex h-7 w-7 items-center justify-center rounded-lg text-blue-600 hover:bg-blue-500/10 dark:text-blue-400"
            >
              <Pencil size={13} />
            </button>

            <button
              type="button"
              onClick={() => requestDeleteItem(sub, item)}
              title="Delete item"
              aria-label={`Delete ${item.item_name}`}
              className="flex h-7 w-7 items-center justify-center rounded-lg text-destructive hover:bg-destructive/10"
            >
              <Trash2 size={13} />
            </button>
          </div>
        ) : isShared ? (
          <span className="text-[11px] text-muted-foreground">Locked</span>
        ) : null}
      </td>
    );
  };

  const renderCustomHeaderCells = (customFields) =>
    customFields.map((field) => {
      const isInfo = field.effect === "INFO";
      return (
        <th
          key={field.key}
          title={field.label}
          className={`px-2 py-2 whitespace-nowrap ${
            isInfo
              ? "w-[136px] min-w-[136px] max-w-[136px] text-left"
              : "w-[118px] min-w-[118px] max-w-[118px] text-right"
          }`}
        >
          <span className="inline-block max-w-[88px] truncate align-bottom">
            {field.label}
          </span>
          {field.effect === "DEDUCTION" && (
            <span className="ml-1 text-[9px] font-normal text-amber-600 dark:text-amber-400">
              (−₹)
            </span>
          )}
          {field.effect === "ADDITIVE" && (
            <span className="ml-1 text-[9px] font-normal text-blue-600 dark:text-blue-400">
              (+₹)
            </span>
          )}
        </th>
      );
    });

  const renderHireTable = (sub, subIdx, items, layout = "HIRE") => {
    const customFields = Array.isArray(sub.custom_fields)
      ? sub.custom_fields
      : [];
    const showAllCols = !isCompactColumns;

    return (
      <table className="w-full border-collapse text-left text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-border/70 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground sm:text-[11px]">
            <th className="w-[42px] min-w-[42px] py-2 pr-2">#</th>
            <th className="w-full min-w-[190px] py-2 pr-3">
              {layout === "STANDARD" ? "Item / Expense Description" : "Item / Description"}
            </th>
            {showAllCols && (
              <th className="w-[92px] min-w-[92px] px-2 py-2 whitespace-nowrap">
                Unit
              </th>
            )}
            <th className="w-[84px] min-w-[84px] px-2.5 py-2 text-right whitespace-nowrap">
              Qty
            </th>
            <th className="w-[116px] min-w-[116px] px-2.5 py-2 text-right whitespace-nowrap">
              Rate (₹)
            </th>
            {showAllCols && renderCustomHeaderCells(customFields)}
            <th className="w-[124px] min-w-[124px] px-3 py-2 text-right whitespace-nowrap">
              Amount (₹)
            </th>
            <th className="w-[124px] min-w-[124px] py-2 pl-4 pr-2 text-center whitespace-nowrap">
              Actions
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item, itemIdx) => {
            const draft = inlineDrafts[item.id];
            const isShared = Boolean(item.is_shared_allocation);
            const isMulti = item.calculation_mode === "MULTI_COMPONENT";
            const isFixed = item.calculation_mode === "FIXED";
            const canInline = !isReadOnly && !isShared && !isMulti;

            const displayUnit = draft?.unit ?? (item.unit || "");
            const displayQty =
              draft?.quantity ??
              (item.quantity != null ? String(item.quantity) : "");
            const displayRate =
              draft?.rate ?? (item.rate != null ? String(item.rate) : "");
            const displayFixed =
              draft?.fixed_amount ??
              (item.fixed_amount != null ? String(item.fixed_amount) : "0");

            const linePreviewObj = draft
              ? computeEstimateItemPreview({
                  calculationMode: item.calculation_mode,
                  baseMode: item.base_mode || "FIXED",
                  quantity: displayQty,
                  rate: displayRate,
                  fixedAmount: displayFixed,
                  components: item.components || [],
                  customFields,
                  customFieldValues: draft.custom_field_values || {},
                })
              : null;
            const linePreview = linePreviewObj
              ? linePreviewObj.estimatedAmount
              : item.estimated_amount;
            const isLineNegative = Boolean(linePreviewObj?.isNegativeTotal);

            let compactHint = "";
            if (!showAllCols) {
              const unitText =
                item.unit ||
                (isFixed ? "Fixed" : getCalculationModeLabel(item.calculation_mode));
              const customPreview = computeEstimateItemPreview({
                calculationMode: item.calculation_mode,
                baseMode: item.base_mode || "FIXED",
                quantity: displayQty,
                rate: displayRate,
                fixedAmount: displayFixed,
                components: item.components || [],
                customFields,
                customFieldValues:
                  (draft ? draft.custom_field_values : item.custom_field_values) || {},
              });
              const extraParts = [unitText];
              if (customPreview.customFieldsDelta !== 0) {
                const sign = customPreview.customFieldsDelta > 0 ? "+" : "−";
                extraParts.push(
                  `Custom ${sign}${formatScheduleInr(Math.abs(customPreview.customFieldsDelta))}`
                );
              }
              compactHint = extraParts.filter(Boolean).join(" • ");
            }

            return (
              <tr
                key={item.id}
                className="border-b border-border/50 last:border-none hover:bg-muted/20"
              >
                <td className="w-[42px] min-w-[42px] py-2 pr-2 text-xs font-medium text-muted-foreground">
                  {subIdx + 1}.{itemIdx + 1}
                </td>

                {renderDescriptionCell(item, compactHint)}

                {showAllCols && (
                  <td className="w-[92px] min-w-[92px] px-2 py-2">
                    {canInline && !isFixed ? (
                      <input
                        type="text"
                        value={displayUnit}
                        onChange={(event) =>
                          handleInlineFieldChange(
                            sub,
                            item,
                            "unit",
                            event.target.value
                          )
                        }
                        aria-label={`Unit for ${item.item_name}`}
                        className="h-8 w-full rounded-lg border border-input bg-background px-2 text-xs text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25"
                      />
                    ) : (
                      <span className="text-xs text-muted-foreground">
                        {item.unit || getCalculationModeLabel(item.calculation_mode)}
                      </span>
                    )}
                  </td>
                )}

                <td className="w-[84px] min-w-[84px] px-2.5 py-2 text-right">
                  {canInline && !isFixed ? (
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={displayQty}
                      onChange={(event) =>
                        handleInlineFieldChange(
                          sub,
                          item,
                          "quantity",
                          event.target.value
                        )
                      }
                      aria-label={`Quantity for ${item.item_name}`}
                      className="h-8 w-full rounded-lg border border-input bg-background px-2 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25"
                    />
                  ) : (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {item.quantity != null ? item.quantity : "—"}
                    </span>
                  )}
                </td>

                <td className="w-[116px] min-w-[116px] px-2.5 py-2 text-right">
                  {canInline ? (
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={isFixed ? displayFixed : displayRate}
                      onChange={(event) =>
                        handleInlineFieldChange(
                          sub,
                          item,
                          isFixed ? "fixed_amount" : "rate",
                          event.target.value
                        )
                      }
                      aria-label={
                        isFixed
                          ? `Fixed amount for ${item.item_name}`
                          : `Rate for ${item.item_name}`
                      }
                      className="h-8 w-full rounded-lg border border-input bg-background px-2 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25"
                    />
                  ) : (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {item.rate != null
                        ? formatScheduleInr(item.rate)
                        : item.fixed_amount != null
                          ? formatScheduleInr(item.fixed_amount)
                          : "—"}
                    </span>
                  )}
                </td>

                {showAllCols &&
                  customFields.map((field) =>
                    renderCustomFieldCell(sub, item, field, canInline)
                  )}

                <td
                  title={
                    isLineNegative ? linePreviewObj.validationError : undefined
                  }
                  className={`w-[124px] min-w-[124px] px-3 py-2 text-right font-semibold tabular-nums whitespace-nowrap ${
                    isLineNegative ? "text-destructive" : "text-foreground"
                  }`}
                >
                  <div>{formatScheduleInr(linePreview)}</div>
                  {isLineNegative && (
                    <div className="text-[10px] font-medium">
                      Exceeds base
                    </div>
                  )}
                </td>

                {renderActionsCell(sub, item)}
              </tr>
            );
          })}
        </tbody>
      </table>
    );
  };

  const renderBattaTable = (sub, subIdx, items) => {
    const customFields = Array.isArray(sub.custom_fields)
      ? sub.custom_fields
      : [];
    const showAllCols = !isCompactColumns;

    return (
      <table className="w-full border-collapse text-left text-xs sm:text-sm">
        <thead>
          <tr className="border-b border-border/70 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground sm:text-[11px]">
            <th className="w-[42px] min-w-[42px] py-2 pr-2">#</th>
            <th className="w-full min-w-[190px] py-2 pr-3">
              Person / Description
            </th>
            <th className="w-[96px] min-w-[96px] px-2.5 py-2 text-right whitespace-nowrap">
              Call Sheets
            </th>
            <th className="w-[128px] min-w-[128px] px-2.5 py-2 text-right whitespace-nowrap">
              Per Call Sheet (₹)
            </th>
            {showAllCols && (
              <th className="w-[116px] min-w-[116px] px-2.5 py-2 text-right whitespace-nowrap">
                Conveyance (₹)
              </th>
            )}
            {showAllCols && renderCustomHeaderCells(customFields)}
            <th className="w-[124px] min-w-[124px] px-3 py-2 text-right whitespace-nowrap">
              Total (₹)
            </th>
            <th className="w-[124px] min-w-[124px] py-2 pl-4 pr-2 text-center whitespace-nowrap">
              Actions
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item, itemIdx) => {
            const draft = inlineDrafts[item.id];
            const isShared = Boolean(item.is_shared_allocation);
            const isRateBasedBatta =
              item.calculation_mode !== "FIXED" &&
              !(
                item.calculation_mode === "MULTI_COMPONENT" &&
                item.base_mode === "FIXED"
              );

            const canInlineBatta = !isReadOnly && !isShared && isRateBasedBatta;
            const allowances = extractBattaAllowances(item.components);

            const displayCallSheets =
              draft?.quantity ??
              (item.quantity != null ? String(item.quantity) : "1");
            const displayRate =
              draft?.rate ?? (item.rate != null ? String(item.rate) : "0");
            const displayConveyance = draft?.conveyance ?? allowances.conveyance;

            const linePreviewObj = draft
              ? computeEstimateItemPreview({
                  calculationMode: "MULTI_COMPONENT",
                  baseMode: "CALL_SHEET_RATE",
                  quantity: displayCallSheets,
                  rate: displayRate,
                  components: buildBattaComponentsPayload({
                    conveyance: displayConveyance,
                    extraComponents: draft.extraComponents,
                  }),
                  customFields,
                  customFieldValues: draft.custom_field_values || {},
                })
              : null;
            const linePreview = linePreviewObj
              ? linePreviewObj.estimatedAmount
              : item.estimated_amount;
            const isLineNegative = Boolean(linePreviewObj?.isNegativeTotal);

            let compactHint = "";
            if (!showAllCols) {
              const battaCheck = computeEstimateItemPreview({
                calculationMode: "MULTI_COMPONENT",
                baseMode: "CALL_SHEET_RATE",
                quantity: displayCallSheets,
                rate: displayRate,
                components: buildBattaComponentsPayload({
                  conveyance: displayConveyance,
                  extraComponents: draft?.extraComponents ?? allowances.extraComponents,
                }),
                customFields,
                customFieldValues:
                  (draft ? draft.custom_field_values : item.custom_field_values) || {},
              });
              const totalAllowances =
                battaCheck.componentsTotal + battaCheck.customFieldsDelta;
              if (totalAllowances !== 0) {
                const sign = totalAllowances >= 0 ? "+" : "−";
                compactHint = `Allowances ${sign}${formatScheduleInr(
                  Math.abs(totalAllowances)
                )}`;
              }
            }

            return (
              <tr
                key={item.id}
                className="border-b border-border/50 last:border-none hover:bg-muted/20"
              >
                <td className="w-[42px] min-w-[42px] py-2 pr-2 text-xs font-medium text-muted-foreground">
                  {subIdx + 1}.{itemIdx + 1}
                </td>

                {renderDescriptionCell(item, compactHint)}

                <td className="w-[96px] min-w-[96px] px-2.5 py-2 text-right">
                  {canInlineBatta ? (
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={displayCallSheets}
                      onChange={(event) =>
                        handleInlineFieldChange(
                          sub,
                          item,
                          "quantity",
                          event.target.value
                        )
                      }
                      aria-label={`Call Sheets for ${item.item_name}`}
                      className="h-8 w-full rounded-lg border border-input bg-background px-2 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25"
                    />
                  ) : (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {item.quantity != null ? item.quantity : "—"}
                    </span>
                  )}
                </td>

                <td className="w-[128px] min-w-[128px] px-2.5 py-2 text-right">
                  {canInlineBatta ? (
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      value={displayRate}
                      onChange={(event) =>
                        handleInlineFieldChange(
                          sub,
                          item,
                          "rate",
                          event.target.value
                        )
                      }
                      aria-label={`Per Call Sheet for ${item.item_name}`}
                      className="h-8 w-full rounded-lg border border-input bg-background px-2 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25"
                    />
                  ) : (
                    <span className="text-xs tabular-nums text-muted-foreground">
                      {item.rate != null
                        ? formatScheduleInr(item.rate)
                        : item.fixed_amount != null
                          ? formatScheduleInr(item.fixed_amount)
                          : "—"}
                    </span>
                  )}
                </td>

                {showAllCols && (
                  <td className="w-[116px] min-w-[116px] px-2.5 py-2 text-right">
                    {canInlineBatta ? (
                      <input
                        type="number"
                        step="0.01"
                        min="0"
                        value={displayConveyance}
                        onChange={(event) =>
                          handleInlineFieldChange(
                            sub,
                            item,
                            "conveyance",
                            event.target.value
                          )
                        }
                        aria-label={`Conveyance for ${item.item_name}`}
                        className="h-8 w-full rounded-lg border border-input bg-background px-2 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-600/25"
                      />
                    ) : (
                      <span className="text-xs tabular-nums text-muted-foreground">
                        {formatScheduleInr(displayConveyance)}
                      </span>
                    )}
                  </td>
                )}

                {showAllCols &&
                  customFields.map((field) =>
                    renderCustomFieldCell(sub, item, field, canInlineBatta)
                  )}

                <td
                  title={
                    isLineNegative ? linePreviewObj.validationError : undefined
                  }
                  className={`w-[124px] min-w-[124px] px-3 py-2 text-right font-semibold tabular-nums whitespace-nowrap ${
                    isLineNegative ? "text-destructive" : "text-foreground"
                  }`}
                >
                  <div>{formatScheduleInr(linePreview)}</div>
                  {isLineNegative && (
                    <div className="text-[10px] font-medium">
                      Exceeds base
                    </div>
                  )}
                </td>

                {renderActionsCell(sub, item)}
              </tr>
            );
          })}
        </tbody>
      </table>
    );
  };

  return (
    <div
      id={`dept-card-${dayDeptId}`}
      className={`overflow-visible rounded-2xl border bg-card shadow-xs transition-colors ${
        isSelected
          ? "border-blue-500/45 dark:border-blue-500/40"
          : "border-slate-200/90 dark:border-slate-800"
      }`}
    >
      {/* Department Accordion Header Row */}
      <div
        onClick={() => {
          onToggleExpand?.(dayDeptId);
          onSelectForNotes?.(dayDeptId);
        }}
        className="flex cursor-pointer flex-wrap items-center justify-between gap-3 rounded-t-2xl bg-slate-50/90 px-4 py-3 transition-colors hover:bg-slate-100/80 dark:bg-slate-900/50 dark:hover:bg-slate-900/80"
      >
        <div className="flex min-w-0 items-center gap-2.5">
          {isExpanded ? (
            <ChevronDown
              size={16}
              className="shrink-0 text-blue-600 dark:text-blue-400"
            />
          ) : (
            <ChevronRight
              size={16}
              className="shrink-0 text-muted-foreground"
            />
          )}

          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-blue-600 text-xs font-bold text-white">
            {indexNumber}
          </span>

          <Layers
            size={15}
            className="shrink-0 text-blue-600 dark:text-blue-400"
          />

          <span className="truncate text-sm font-semibold text-foreground sm:text-base">
            {departmentSummary.name}
          </span>

          {departmentSummary.is_custom && (
            <span className="rounded-full border border-border bg-background px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
              Custom
            </span>
          )}
        </div>

        <div
          className="flex flex-wrap items-center gap-2"
          onClick={(event) => event.stopPropagation()}
        >
          {hasDirtyInline && !isReadOnly && (
            <button
              type="button"
              disabled={saveBulkMutation.isPending}
              onClick={handleSaveInlineChanges}
              className="inline-flex h-7 items-center gap-1 rounded-lg bg-emerald-600 px-2.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              <Save size={12} />
              <span>
                {saveBulkMutation.isPending ? "Saving..." : "Save Changes"}
              </span>
            </button>
          )}

          {!isReadOnly && (
            <div ref={addMenuRef} className="relative">
              <div className="inline-flex rounded-lg border border-blue-500/35 bg-blue-500/[0.06]">
                <button
                  type="button"
                  onClick={openSingleDayAddItem}
                  className="inline-flex h-7 items-center gap-1 px-2.5 text-[11px] font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:text-blue-300"
                >
                  <Plus size={12} />
                  <span>Add Estimate</span>
                </button>
                <button
                  type="button"
                  onClick={() => setIsAddMenuOpen((prev) => !prev)}
                  aria-label={`More actions for ${departmentSummary.name}`}
                  aria-expanded={isAddMenuOpen}
                  className="inline-flex h-7 items-center justify-center rounded-r-lg border-l border-blue-500/25 px-1.5 text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:text-blue-300"
                >
                  <ChevronDown size={12} />
                </button>
              </div>

              {isAddMenuOpen && (
                <div className="absolute right-0 z-30 mt-1.5 w-72 overflow-hidden rounded-2xl border border-border bg-card p-1.5 shadow-xl">
                  <button
                    type="button"
                    onClick={openSingleDayAddItem}
                    className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left transition-colors hover:bg-accent"
                  >
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-500/12 text-blue-600 dark:text-blue-400">
                      <Calendar size={14} />
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-foreground">
                        Add Estimate
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {targetAddSubcategory
                          ? `To ${targetAddSubcategory.name} (Day ${dayNumber})`
                          : `For current day only (Day ${dayNumber})`}
                      </p>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsAddMenuOpen(false);
                      setRepeatModalState({
                        sourceItem: null,
                        defaultSubcategory: targetAddSubcategory,
                      });
                    }}
                    className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left transition-colors hover:bg-accent"
                  >
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-sky-500/12 text-sky-600 dark:text-sky-400">
                      <Copy size={14} />
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-foreground">
                        Add for Multiple Days
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        Repeat per-day across selected shooting days
                      </p>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsAddMenuOpen(false);
                      onOpenSharedCosts?.();
                    }}
                    className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left transition-colors hover:bg-accent"
                  >
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-500/15 text-slate-700 dark:text-slate-300">
                      <Link2 size={14} />
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-foreground">
                        Split Total Package (Shared Cost)
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        Allocate one lump package across multiple days
                      </p>
                    </div>
                  </button>
                </div>
              )}
            </div>
          )}

          <span className="min-w-[72px] text-right text-sm font-bold tabular-nums text-foreground sm:text-base">
            {formatScheduleInr(deptTotal)}
          </span>

          {!isReadOnly && (
            <button
              type="button"
              onClick={requestRemoveDept}
              disabled={removeDeptMutation.isPending || hasActiveItems}
              aria-label={`Remove ${departmentSummary.name}`}
              title={
                hasActiveItems
                  ? "Delete estimate items or subcategories first before removing this department"
                  : "Remove department from this shooting day"
              }
              className="flex h-7 w-7 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive disabled:cursor-not-allowed disabled:opacity-35 disabled:hover:bg-transparent disabled:hover:text-muted-foreground"
            >
              <Trash2 size={14} />
            </button>
          )}
        </div>
      </div>

      {/* Expanded Subcategories & Spreadsheet Items */}
      {isExpanded && (
        <div className="divide-y divide-border/70 border-t border-border">
          {isLoading && !estimate ? (
            <div className="p-4">
              <div className="h-16 animate-pulse rounded-xl bg-muted/50" />
            </div>
          ) : filteredSubcategories.length === 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-xs text-muted-foreground">
              <span>No subcategories or matching items yet.</span>

              {!isReadOnly && (
                <button
                  type="button"
                  onClick={() => setIsAddSubOpen(true)}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-blue-500/35 bg-blue-500/[0.06] px-3 text-xs font-semibold text-blue-700 hover:bg-blue-600 hover:text-white dark:text-blue-300"
                >
                  <Plus size={13} />
                  <span>Add Subcategory</span>
                </button>
              )}
            </div>
          ) : (
            <>
              {filteredSubcategories.map((sub, subIdx) => {
                const isSubCollapsed = getIsSubCollapsed(sub.id);
                const items = sub.items || [];
                const layout = detectSubcategoryLayout(sub);
                const hasSharedSubItem = items.some(
                  (item) => item.is_shared_allocation
                );

                return (
                  <div
                    key={sub.id}
                    onFocusCapture={() => setLastActiveSubId(sub.id)}
                    className="bg-card"
                  >
                    {/* Subcategory Accordion Row */}
                    <div className="flex flex-wrap items-center justify-between gap-3 bg-blue-500/[0.03] px-5 py-2">
                      <button
                        type="button"
                        onClick={() => toggleSubCollapsed(sub.id)}
                        className="flex min-w-0 items-center gap-2 text-left text-xs font-semibold text-foreground sm:text-sm"
                      >
                        {isSubCollapsed ? (
                          <ChevronRight
                            size={14}
                            className="shrink-0 text-muted-foreground"
                          />
                        ) : (
                          <ChevronDown
                            size={14}
                            className="shrink-0 text-blue-600 dark:text-blue-400"
                          />
                        )}

                        <Tag
                          size={13}
                          className="shrink-0 text-blue-600 dark:text-blue-400"
                        />

                        <span className="truncate">{sub.name}</span>
                        <span className="text-xs font-normal text-muted-foreground">
                          ({items.length})
                        </span>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                            layout === "BATTA"
                              ? "border-sky-500/30 bg-sky-500/10 text-sky-700 dark:text-sky-300"
                              : layout === "HIRE"
                                ? "border-blue-500/30 bg-blue-500/10 text-blue-700 dark:text-blue-300"
                                : "border-slate-400/35 bg-slate-500/10 text-slate-700 dark:text-slate-300"
                          }`}
                        >
                          {layout === "BATTA"
                            ? "Batta"
                            : layout === "HIRE"
                              ? "Hire"
                              : "Standard"}
                        </span>
                      </button>

                      <div className="flex items-center gap-2">
                        <span className="text-xs font-bold tabular-nums text-foreground sm:text-sm">
                          {formatScheduleInr(sub.subtotal)}
                        </span>

                        {!isReadOnly && (
                          <button
                            type="button"
                            onClick={() => requestDeleteSubcategory(sub)}
                            disabled={
                              deleteSubMutation.isPending || hasSharedSubItem
                            }
                            aria-label={`Remove subcategory ${sub.name}`}
                            title={
                              hasSharedSubItem
                                ? "Manage linked shared costs before removing this subcategory"
                                : `Remove subcategory ${sub.name}`
                            }
                            className="flex h-7 w-7 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive disabled:cursor-not-allowed disabled:opacity-35"
                          >
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    </div>

                    {/* Spreadsheet Items Table (Local Scrollable Container) */}
                    {!isSubCollapsed && (
                      <div className="px-4 py-2 sm:px-5">
                        {items.length > 0 && (
                          <div className="overflow-x-auto pb-1">
                            {layout === "BATTA"
                              ? renderBattaTable(sub, subIdx, items)
                              : renderHireTable(sub, subIdx, items, layout)}
                          </div>
                        )}

                        {!isReadOnly && (
                          <div className="flex flex-wrap items-center gap-2 py-2">
                            <button
                              type="button"
                              onClick={() => {
                                setLastActiveSubId(sub.id);
                                setItemModalState({
                                  subcategory: sub,
                                  item: null,
                                });
                              }}
                              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-blue-500/35 bg-blue-500/[0.06] px-3 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:text-blue-300"
                            >
                              <Plus size={13} />
                              <span>
                                {layout === "BATTA" ? "Add Person" : "Add Item"}
                              </span>
                            </button>

                            <button
                              type="button"
                              onClick={() =>
                                setRepeatModalState({
                                  sourceItem: null,
                                  defaultSubcategory: sub,
                                })
                              }
                              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-background px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
                            >
                              <Copy size={12} />
                              <span>Add for Multiple Days</span>
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}

              {!isReadOnly && (
                <div className="rounded-b-2xl bg-muted/20 px-5 py-2.5">
                  <button
                    type="button"
                    onClick={() => setIsAddSubOpen(true)}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-xs font-semibold text-foreground hover:bg-accent"
                  >
                    <Plus
                      size={13}
                      className="text-blue-600 dark:text-blue-400"
                    />
                    <span>Add Subcategory</span>
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* Add Subcategory Modal */}
      <AddDaySubcategoryModal
        isOpen={
          isAddSubOpen ||
          (!isReadOnly && isExternalAddItemOpen && !firstSubcategory)
        }
        productionId={productionId}
        dayDeptEstimate={estimate}
        isSubmitting={addSubMutation.isPending}
        onAddSubcategory={async (payload) => {
          await handleAddSubcategory(payload);
          onCloseExternalAddItem?.();
        }}
        onClose={() => {
          if (!addSubMutation.isPending) {
            setIsAddSubOpen(false);
            onCloseExternalAddItem?.();
          }
        }}
      />

      {/* Add / Edit Single Estimate Item Modal */}
      <EstimateItemModal
        isOpen={
          Boolean(itemModalState) ||
          (!isReadOnly && isExternalAddItemOpen && Boolean(firstSubcategory))
        }
        departmentName={estimate?.name || departmentSummary.name}
        subcategoryName={liveItemModalSubcategory?.name || ""}
        subcategory={liveItemModalSubcategory}
        item={itemModalState?.item || null}
        isSubmitting={
          createItemMutation.isPending || updateItemMutation.isPending
        }
        onOpenCustomFields={(subObj) => {
          if (subObj?.id) setCustomFieldModalSubId(subObj.id);
        }}
        onSubmit={async (payload) => {
          await handleItemModalSubmit(payload, liveItemModalSubcategory);
          onCloseExternalAddItem?.();
        }}
        onClose={() => {
          if (
            !createItemMutation.isPending &&
            !updateItemMutation.isPending
          ) {
            setItemModalState(null);
            onCloseExternalAddItem?.();
          }
        }}
      />

      {/* Subcategory Persistent Custom Fields Modal (+ Add Field) */}
      <SubcategoryCustomFieldModal
        isOpen={Boolean(liveCustomFieldSubcategory)}
        subcategory={liveCustomFieldSubcategory}
        isSaving={isCustomFieldSaving}
        onAddField={async (payload) => {
          await addCustomFieldMutation.mutateAsync({
            dayDeptId,
            subcategoryId: liveCustomFieldSubcategory.id,
            payload,
          });
          onNotify?.({
            type: "success",
            title: "Custom field added",
            message: `Added column "${payload.label}" to ${liveCustomFieldSubcategory.name}.`,
          });
        }}
        onUpdateField={async ({ fieldKey, payload }) => {
          await updateCustomFieldMutation.mutateAsync({
            dayDeptId,
            subcategoryId: liveCustomFieldSubcategory.id,
            fieldKey,
            payload,
          });
          onNotify?.({
            type: "success",
            title: "Custom field updated",
            message: `Updated column in ${liveCustomFieldSubcategory.name}.`,
          });
        }}
        onDeleteField={async ({ fieldKey }) => {
          await deleteCustomFieldMutation.mutateAsync({
            dayDeptId,
            subcategoryId: liveCustomFieldSubcategory.id,
            fieldKey,
          });
          onNotify?.({
            type: "success",
            title: "Custom field removed",
            message: `Removed column from ${liveCustomFieldSubcategory.name}.`,
          });
        }}
        onClose={() => {
          if (!isCustomFieldSaving) setCustomFieldModalSubId(null);
        }}
      />

      {/* Repeat Estimate Item Modal (Workflow A & Workflow B) */}
      <RepeatEstimateItemModal
        isOpen={Boolean(repeatModalState)}
        productionId={productionId}
        scheduleId={scheduleId}
        dayId={dayId}
        scheduleDays={scheduleDays}
        sourceItem={repeatModalState?.sourceItem || null}
        sourceDepartmentName={estimate?.name || departmentSummary.name}
        sourceSubcategoryName={repeatModalState?.defaultSubcategory?.name || ""}
        defaultDeptSummary={departmentSummary}
        defaultSubcategory={repeatModalState?.defaultSubcategory || null}
        onNotify={onNotify}
        onClose={() => setRepeatModalState(null)}
      />

      {/* Delete Confirmation Modal */}
      <ScheduleDeleteConfirmModal
        isOpen={Boolean(deleteConfirm)}
        title={
          deleteConfirm?.type === "subcategory"
            ? `Remove "${deleteConfirm.subcategory.name}"?`
            : deleteConfirm?.type === "item"
              ? `Delete "${deleteConfirm.item.item_name}"?`
              : `Remove "${departmentSummary.name}"?`
        }
        subtitle={
          deleteConfirm?.type === "subcategory"
            ? `${departmentSummary.name} • ${formatScheduleInr(
                deleteConfirm.subcategory.subtotal
              )}`
            : deleteConfirm?.type === "item"
              ? `${deleteConfirm.subcategory.name} • ${formatScheduleInr(
                  deleteConfirm.item.estimated_amount
                )}`
              : `Day department • ${formatScheduleInr(deptTotal)}`
        }
        description={
          deleteConfirm?.type === "subcategory"
            ? (deleteConfirm.subcategory.items?.length || 0) > 0
              ? `Are you sure you want to remove "${deleteConfirm.subcategory.name}"? This will delete ${deleteConfirm.subcategory.items.length} item(s) totaling ${formatScheduleInr(deleteConfirm.subcategory.subtotal)} from this shooting day.`
              : `Are you sure you want to remove empty subcategory "${deleteConfirm.subcategory.name}" from ${departmentSummary.name}?`
            : deleteConfirm?.type === "item"
              ? `Are you sure you want to delete "${deleteConfirm.item.item_name}" (${formatScheduleInr(deleteConfirm.item.estimated_amount)}) from this shooting day?`
              : `Are you sure you want to remove "${departmentSummary.name}" from this shooting day?`
        }
        confirmLabel={
          deleteConfirm?.type === "subcategory"
            ? "Remove Subcategory"
            : deleteConfirm?.type === "item"
              ? "Delete Item"
              : "Remove Department"
        }
        isProcessing={isDeleting}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!isDeleting) setDeleteConfirm(null);
        }}
      />
    </div>
  );
}
