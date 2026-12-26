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
  useCreateEstimateItem,
  useDayDepartmentEstimate,
  useDeleteDayDepartmentSubcategory,
  useDeleteEstimateItem,
  useRemoveDayDepartment,
  useSaveDayDepartmentEstimate,
  useUpdateEstimateItem,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleInr,
  getCalculationModeLabel,
} from "../../utils/scheduleUtils";
import AddDaySubcategoryModal from "./AddDaySubcategoryModal";
import EstimateItemModal from "./EstimateItemModal";
import RepeatEstimateItemModal from "./RepeatEstimateItemModal";
import ScheduleDeleteConfirmModal from "./ScheduleDeleteConfirmModal";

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
  isExternalAddItemOpen = false,
  onCloseExternalAddItem,
  onToggleExpand,
  onSelectForNotes,
  onOpenSharedCosts,
  onOpenAddProductionEstimate,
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
  const [inlineDrafts, setInlineDrafts] = useState({});
  const [isAddSubOpen, setIsAddSubOpen] = useState(false);
  const [itemModalState, setItemModalState] = useState(null);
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
    setSubCollapseOverrides({
      seq: activeExpandSeq,
      map: {
        ...activeSubOverrides,
        [subId]: !getIsSubCollapsed(subId),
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
            (item.unit || "").toLowerCase().includes(q)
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

  const handleInlineFieldChange = (item, field, value) => {
    if (isReadOnly || item.is_shared_allocation) return;

    setInlineDrafts((previous) => {
      const base = previous[item.id] || {
        unit: item.unit || "",
        quantity:
          item.quantity != null ? String(item.quantity) : "1",
        rate: item.rate != null ? String(item.rate) : "0",
        fixed_amount:
          item.fixed_amount != null
            ? String(item.fixed_amount)
            : "0",
      };

      return {
        ...previous,
        [item.id]: {
          ...base,
          [field]: value,
        },
      };
    });
  };

  const validateInlineDrafts = () => {
    for (const [itemId, draft] of Object.entries(inlineDrafts)) {
      const item = (estimate?.subcategories || [])
        .flatMap((subcategory) => subcategory.items || [])
        .find((entry) => String(entry.id) === String(itemId));

      if (!item || item.is_shared_allocation) continue;

      if (item.calculation_mode === "FIXED") {
        if (!isValidNonNegativeNumber(draft.fixed_amount)) {
          return `Enter a valid non-negative fixed amount for "${item.item_name}".`;
        }
        continue;
      }

      if (!String(draft.unit || "").trim()) {
        return `Enter a unit for "${item.item_name}".`;
      }
      if (!isValidNonNegativeNumber(draft.quantity)) {
        return `Enter a valid non-negative quantity for "${item.item_name}".`;
      }
      if (!isValidNonNegativeNumber(draft.rate)) {
        return `Enter a valid non-negative rate for "${item.item_name}".`;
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
      (subcategory, subcategoryIndex) => ({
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

          const isFixed = item.calculation_mode === "FIXED";

          return {
            id: item.id,
            group_label: item.group_label || "",
            item_name: item.item_name,
            calculation_mode: item.calculation_mode,
            base_mode: null,
            unit: isFixed ? "" : draft.unit.trim(),
            quantity: isFixed ? null : formatPayloadNumber(draft.quantity),
            rate: isFixed ? null : formatPayloadNumber(draft.rate),
            fixed_amount: isFixed
              ? formatPayloadNumber(draft.fixed_amount)
              : null,
            notes: item.notes || "",
            sort_order: item.sort_order ?? (itemIndex + 1) * 10,
          };
        }),
      })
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

    try {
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
    } catch (error) {
      onNotify?.({
        type: "error",
        title: "Unable to save item",
        message: extractApiErrorMessage(
          error,
          "Unable to save this estimate item."
        ),
      });
    }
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

  const openSingleDayAddItem = () => {
    setIsAddMenuOpen(false);
    if (firstSubcategory) {
      setItemModalState({ subcategory: firstSubcategory, item: null });
    } else {
      setIsAddSubOpen(true);
      onNotify?.({
        type: "info",
        title: "Add a subcategory first",
        message: `Create a subcategory under ${departmentSummary.name} before adding line items.`,
      });
    }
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
                  <span>Add Estimate Item</span>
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
                        Add Estimate Item
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        For current day only (Day {dayNumber})
                      </p>
                    </div>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setIsAddMenuOpen(false);
                      setRepeatModalState({
                        sourceItem: null,
                        defaultSubcategory: firstSubcategory,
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

                  <button
                    type="button"
                    onClick={() => {
                      setIsAddMenuOpen(false);
                      onOpenAddProductionEstimate?.(departmentSummary);
                    }}
                    className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left transition-colors hover:bg-accent"
                  >
                    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-blue-500/12 text-blue-600 dark:text-blue-400">
                      <Layers size={14} />
                    </div>
                    <div>
                      <p className="text-xs font-semibold text-foreground">
                        Add Production Estimate
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        Production period / one-time cost (software, licence, rent)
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
                const hasSharedSubItem = items.some(
                  (item) => item.is_shared_allocation
                );

                return (
                  <div key={sub.id} className="bg-card">
                    {/* Subcategory Accordion Row */}
                    <div className="flex items-center justify-between gap-3 bg-blue-500/[0.03] px-5 py-2">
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
                      </button>

                      <div className="flex items-center gap-2.5">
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

                    {/* Spreadsheet Items Table */}
                    {!isSubCollapsed && (
                      <div className="px-4 py-2 sm:px-6">
                        {items.length > 0 && (
                          <table className="w-full table-fixed border-collapse text-left text-xs sm:text-sm">
                            <colgroup>
                              <col className="w-[6%]" />
                              <col className="w-[32%]" />
                              <col className="w-[12%]" />
                              <col className="w-[11%]" />
                              <col className="w-[14%]" />
                              <col className="w-[14%]" />
                              <col className="w-[11%]" />
                            </colgroup>
                            <thead>
                              <tr className="border-b border-border/70 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground sm:text-[11px]">
                                <th className="py-1.5 pr-2">#</th>
                                <th className="py-1.5 pr-4">Item / Description</th>
                                <th className="px-2 py-1.5">Unit</th>
                                <th className="px-2 py-1.5 text-right">Qty</th>
                                <th className="px-2 py-1.5 text-right">Rate (₹)</th>
                                <th className="px-2 py-1.5 text-right">Amount (₹)</th>
                                <th className="py-1.5 pl-2 text-right">Actions</th>
                              </tr>
                            </thead>
                            <tbody>
                              {items.map((item, itemIdx) => {
                                const draft = inlineDrafts[item.id];
                                const isShared = Boolean(
                                  item.is_shared_allocation
                                );
                                const isMulti =
                                  item.calculation_mode === "MULTI_COMPONENT";
                                const isFixed =
                                  item.calculation_mode === "FIXED";
                                const canInline =
                                  !isReadOnly && !isShared && !isMulti;

                                const displayUnit =
                                  draft?.unit ?? (item.unit || "");
                                const displayQty =
                                  draft?.quantity ??
                                  (item.quantity != null
                                    ? String(item.quantity)
                                    : "");
                                const displayRate =
                                  draft?.rate ??
                                  (item.rate != null ? String(item.rate) : "");
                                const displayFixed =
                                  draft?.fixed_amount ??
                                  (item.fixed_amount != null
                                    ? String(item.fixed_amount)
                                    : "0");

                                const linePreview = draft
                                  ? isFixed
                                    ? Number(displayFixed || 0)
                                    : Number(displayQty || 0) *
                                      Number(displayRate || 0)
                                  : item.estimated_amount;

                                return (
                                  <tr
                                    key={item.id}
                                    className="border-b border-border/50 last:border-none hover:bg-muted/20"
                                  >
                                    <td className="py-2 pr-2 text-xs font-medium text-muted-foreground">
                                      {subIdx + 1}.{itemIdx + 1}
                                    </td>

                                    <td className="py-2 pr-3">
                                      <div className="flex flex-wrap items-center gap-1.5">
                                        <span className="font-medium text-foreground">
                                          {item.item_name}
                                        </span>
                                        <span className="rounded bg-slate-500/10 px-1.5 py-0.5 text-[10px] font-medium text-slate-600 dark:text-slate-300">
                                          {getCalculationModeLabel(
                                            item.calculation_mode
                                          )}
                                        </span>
                                        {item.is_extension_cost && (
                                          <span className="rounded-full border border-cyan-500/30 bg-cyan-500/12 px-1.5 py-0.5 text-[10px] font-semibold text-cyan-700 dark:text-cyan-300">
                                            Extension
                                          </span>
                                        )}
                                        {isShared && (
                                          <button
                                            type="button"
                                            onClick={() =>
                                              onOpenSharedCosts?.()
                                            }
                                            className="inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold text-amber-700 hover:underline dark:text-amber-300"
                                          >
                                            <Link2 size={10} />
                                            <span>Shared</span>
                                          </button>
                                        )}
                                      </div>
                                      {(item.group_label ||
                                        item.notes ||
                                        (isMulti &&
                                          item.components?.length > 0)) && (
                                        <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                                          {[
                                            item.group_label,
                                            isMulti &&
                                            item.components?.length > 0
                                              ? `${item.components.length} component(s)`
                                              : null,
                                            item.notes,
                                          ]
                                            .filter(Boolean)
                                            .join(" • ")}
                                        </p>
                                      )}
                                    </td>

                                    <td className="px-2 py-2">
                                      {canInline && !isFixed ? (
                                        <input
                                          type="text"
                                          value={displayUnit}
                                          onChange={(event) =>
                                            handleInlineFieldChange(
                                              item,
                                              "unit",
                                              event.target.value
                                            )
                                          }
                                          aria-label={`Unit for ${item.item_name}`}
                                          className="h-7 w-full rounded-lg border border-input bg-background px-1.5 text-xs text-foreground outline-none focus:border-blue-600"
                                        />
                                      ) : (
                                        <span className="text-xs text-muted-foreground">
                                          {item.unit || "—"}
                                        </span>
                                      )}
                                    </td>

                                    <td className="px-2 py-2 text-right">
                                      {canInline && !isFixed ? (
                                        <input
                                          type="number"
                                          step="0.01"
                                          min="0"
                                          value={displayQty}
                                          onChange={(event) =>
                                            handleInlineFieldChange(
                                              item,
                                              "quantity",
                                              event.target.value
                                            )
                                          }
                                          aria-label={`Quantity for ${item.item_name}`}
                                          className="h-7 w-full rounded-lg border border-input bg-background px-1.5 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                                        />
                                      ) : (
                                        <span className="text-xs tabular-nums text-muted-foreground">
                                          {item.quantity != null
                                            ? item.quantity
                                            : "—"}
                                        </span>
                                      )}
                                    </td>

                                    <td className="px-2 py-2 text-right">
                                      {canInline ? (
                                        <input
                                          type="number"
                                          step="0.01"
                                          min="0"
                                          value={
                                            isFixed ? displayFixed : displayRate
                                          }
                                          onChange={(event) =>
                                            handleInlineFieldChange(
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
                                          className="h-7 w-full rounded-lg border border-input bg-background px-1.5 text-right text-xs tabular-nums text-foreground outline-none focus:border-blue-600"
                                        />
                                      ) : (
                                        <span className="text-xs tabular-nums text-muted-foreground">
                                          {item.rate != null
                                            ? formatScheduleInr(item.rate)
                                            : item.fixed_amount != null
                                              ? formatScheduleInr(
                                                  item.fixed_amount
                                                )
                                              : "—"}
                                        </span>
                                      )}
                                    </td>

                                    <td className="px-2 py-2 text-right font-semibold tabular-nums text-foreground">
                                      {formatScheduleInr(linePreview)}
                                    </td>

                                    <td className="py-2 pl-2 text-right">
                                      {!isReadOnly && !isShared ? (
                                        <div className="inline-flex items-center gap-0.5">
                                          <button
                                            type="button"
                                            onClick={() =>
                                              setRepeatModalState({
                                                sourceItem: item,
                                                defaultSubcategory: sub,
                                              })
                                            }
                                            title="Repeat to Other Days"
                                            aria-label={`Repeat ${item.item_name} to other days`}
                                            className="flex h-7 w-7 items-center justify-center rounded-lg text-sky-600 hover:bg-sky-500/10 dark:text-sky-400"
                                          >
                                            <Copy size={13} />
                                          </button>

                                          <button
                                            type="button"
                                            onClick={() =>
                                              setItemModalState({
                                                subcategory: sub,
                                                item,
                                              })
                                            }
                                            title="Edit item"
                                            aria-label={`Edit ${item.item_name}`}
                                            className="flex h-7 w-7 items-center justify-center rounded-lg text-blue-600 hover:bg-blue-500/10 dark:text-blue-400"
                                          >
                                            <Pencil size={13} />
                                          </button>

                                          <button
                                            type="button"
                                            onClick={() =>
                                              requestDeleteItem(sub, item)
                                            }
                                            title="Delete item"
                                            aria-label={`Delete ${item.item_name}`}
                                            className="flex h-7 w-7 items-center justify-center rounded-lg text-destructive hover:bg-destructive/10"
                                          >
                                            <Trash2 size={13} />
                                          </button>
                                        </div>
                                      ) : isShared ? (
                                        <span className="text-[11px] text-muted-foreground">
                                          Locked
                                        </span>
                                      ) : null}
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        )}

                        {!isReadOnly && (
                          <div className="flex flex-wrap items-center gap-2 py-2">
                            <button
                              type="button"
                              onClick={() =>
                                setItemModalState({
                                  subcategory: sub,
                                  item: null,
                                })
                              }
                              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-blue-500/35 bg-blue-500/[0.06] px-3 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:text-blue-300"
                            >
                              <Plus size={13} />
                              <span>Add Item</span>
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
        subcategoryName={
          itemModalState?.subcategory?.name || firstSubcategory?.name || ""
        }
        item={itemModalState?.item || null}
        isSubmitting={
          createItemMutation.isPending || updateItemMutation.isPending
        }
        onSubmit={async (payload) => {
          await handleItemModalSubmit(
            payload,
            itemModalState?.subcategory || firstSubcategory
          );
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
