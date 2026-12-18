import { useCallback, useMemo, useState } from "react";

import { formatInrFromPaise } from "../../utils/budgetUtils";
import DepartmentAllocationRow from "./DepartmentAllocationRow";

function sumRowPaise(rows) {
  return rows.reduce(
    (sum, row) =>
      sum + (typeof row.effectivePaise === "bigint" ? row.effectivePaise : 0n),
    0n
  );
}

function getEffectiveSortPaise(row, frozenPaiseMap) {
  if (frozenPaiseMap && row.key in frozenPaiseMap) {
    return frozenPaiseMap[row.key];
  }
  return row.effectivePaise ?? 0n;
}

function sortDepartmentRows(rows, sortMode, frozenPaiseMap = null) {
  if (sortMode === "name") {
    return [...rows].sort((a, b) =>
      a.dept.name.localeCompare(b.dept.name, undefined, { sensitivity: "base" })
    );
  }

  if (sortMode === "highest" || sortMode === "lowest") {
    return [...rows].sort((a, b) => {
      const paiseA = getEffectiveSortPaise(a, frozenPaiseMap);
      const paiseB = getEffectiveSortPaise(b, frozenPaiseMap);

      if (paiseA !== paiseB) {
        if (sortMode === "highest") {
          return paiseB > paiseA ? 1 : -1;
        }
        return paiseA > paiseB ? 1 : -1;
      }

      return a.originalIndex - b.originalIndex;
    });
  }

  return rows;
}

export default function BudgetDepartmentList({
  allocatedRows,
  unallocatedRows,
  inactivePreservedRows = [],
  liveTotalAllocatedPaise = 0n,
  sortMode = "highest",
  viewMode = "table",
  searchQuery,
  filterMode,
  isAllocationEditable,
  isSaving,
  registerInputRef,
  onAmountChange,
  onAmountBlur,
}) {
  // Freeze allocated ranking while user types in an allocated input so cards/rows
  // do not jump under the cursor mid-keystroke; re-rank cleanly on blur.
  const [frozenPaiseMap, setFrozenPaiseMap] = useState(null);

  const handleAllocatedFocus = useCallback(() => {
    const snapshot = {};
    for (const row of allocatedRows) {
      snapshot[row.key] = row.effectivePaise ?? 0n;
    }
    setFrozenPaiseMap(snapshot);
  }, [allocatedRows]);

  const handleAllocatedBlur = useCallback(
    (rowKey) => {
      setFrozenPaiseMap(null);
      onAmountBlur(rowKey);
    },
    [onAmountBlur]
  );

  const handleQuickActionChange = useCallback(
    (rowKey, currentEffectivePaise, event) => {
      setFrozenPaiseMap(null);
      onAmountChange(rowKey, currentEffectivePaise, event);
    },
    [onAmountChange]
  );

  const sortedAllocatedRows = useMemo(
    () => sortDepartmentRows(allocatedRows, sortMode, frozenPaiseMap),
    [allocatedRows, sortMode, frozenPaiseMap]
  );

  const sortedUnallocatedRows = useMemo(
    () =>
      sortMode === "name"
        ? sortDepartmentRows(unallocatedRows, "name")
        : unallocatedRows,
    [unallocatedRows, sortMode]
  );

  const sortedInactiveRows = useMemo(
    () => sortDepartmentRows(inactivePreservedRows, sortMode),
    [inactivePreservedRows, sortMode]
  );

  if (
    allocatedRows.length === 0 &&
    unallocatedRows.length === 0 &&
    inactivePreservedRows.length === 0
  ) {
    return (
      <div className="overflow-hidden rounded-b-2xl bg-card p-8 text-center">
        <p className="text-sm font-medium text-foreground">
          No departments match your current search or filter.
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          {searchQuery
            ? "Try clearing the search box or switching filter tabs."
            : filterMode !== "all"
              ? "No departments match this allocation filter."
              : "All departments will appear here."}
        </p>
      </div>
    );
  }

  const hasAllocated = sortedAllocatedRows.length > 0;
  const hasUnallocated = sortedUnallocatedRows.length > 0;
  const hasInactive = sortedInactiveRows.length > 0;

  const allocatedSubtotalPaise = hasAllocated
    ? sumRowPaise(sortedAllocatedRows)
    : 0n;
  const inactiveSubtotalPaise = hasInactive
    ? sumRowPaise(sortedInactiveRows)
    : 0n;

  if (viewMode === "table") {
    const combinedTableRows =
      sortMode === "lowest"
        ? [
            ...sortedUnallocatedRows.map((row) => ({
              row,
              isAllocatedSection: false,
            })),
            ...sortedAllocatedRows.map((row) => ({
              row,
              isAllocatedSection: true,
            })),
            ...sortedInactiveRows.map((row) => ({
              row,
              isAllocatedSection: false,
              isInactiveSection: true,
            })),
          ]
        : [
            ...sortedAllocatedRows.map((row) => ({
              row,
              isAllocatedSection: true,
            })),
            ...sortedUnallocatedRows.map((row) => ({
              row,
              isAllocatedSection: false,
            })),
            ...sortedInactiveRows.map((row) => ({
              row,
              isAllocatedSection: false,
              isInactiveSection: true,
            })),
          ];

    return (
      <div className="flex flex-col overflow-hidden rounded-b-2xl bg-card">
        {/* Table Column Header */}
        <div className="hidden grid-cols-[minmax(180px,1.25fr)_minmax(200px,2.2fr)_110px_148px_220px] items-center gap-3 border-b border-border bg-muted/35 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground sm:px-5 lg:grid">
          <span>Department</span>
          <span>Description</span>
          <span className="text-right">% Share</span>
          <span className="text-center">Quick Add</span>
          <span className="text-right">Allocation (₹)</span>
        </div>

        {combinedTableRows.map(
          ({ row, isAllocatedSection, isInactiveSection }, idx) => (
            <DepartmentAllocationRow
              key={row.key}
              variant="table"
              item={row.dept}
              draftValue={row.draftValue}
              error={row.error}
              isDirty={row.isDirty}
              isEditable={
                !isInactiveSection &&
                isAllocationEditable &&
                row.isIdentityActive !== false
              }
              isSaving={isSaving}
              effectivePaise={row.effectivePaise}
              totalAllocatedPaise={liveTotalAllocatedPaise}
              hasBottomBorder={idx < combinedTableRows.length - 1}
              registerInputRef={
                isInactiveSection
                  ? () => {}
                  : (el) => registerInputRef(row.key, el)
              }
              onInputFocus={
                isAllocatedSection ? handleAllocatedFocus : undefined
              }
              onAmountChange={(event) =>
                isInactiveSection
                  ? undefined
                  : onAmountChange(row.key, row.effectivePaise, event)
              }
              onQuickAction={(event) =>
                isInactiveSection
                  ? undefined
                  : handleQuickActionChange(row.key, row.effectivePaise, event)
              }
              onAmountBlur={() =>
                isInactiveSection
                  ? undefined
                  : isAllocatedSection
                    ? handleAllocatedBlur(row.key)
                    : onAmountBlur(row.key)
              }
            />
          )
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6 overflow-hidden rounded-b-2xl bg-card p-4 sm:p-5">
      {hasAllocated && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Departments with allocations
            </span>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                {formatInrFromPaise(allocatedSubtotalPaise, "₹0")}
              </span>
              <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-emerald-500/15 px-2 text-xs font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                {sortedAllocatedRows.length}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3">
            {sortedAllocatedRows.map((row) => (
              <DepartmentAllocationRow
                key={row.key}
                variant="grid"
                item={row.dept}
                draftValue={row.draftValue}
                error={row.error}
                isDirty={row.isDirty}
                isEditable={
                  isAllocationEditable && row.isIdentityActive !== false
                }
                isSaving={isSaving}
                effectivePaise={row.effectivePaise}
                totalAllocatedPaise={liveTotalAllocatedPaise}
                registerInputRef={(el) => registerInputRef(row.key, el)}
                onInputFocus={handleAllocatedFocus}
                onAmountChange={(event) =>
                  onAmountChange(row.key, row.effectivePaise, event)
                }
                onQuickAction={(event) =>
                  handleQuickActionChange(row.key, row.effectivePaise, event)
                }
                onAmountBlur={() => handleAllocatedBlur(row.key)}
              />
            ))}
          </div>
        </div>
      )}

      {hasUnallocated && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Departments without allocations
            </span>
            <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full border border-border bg-muted px-2 text-xs font-medium tabular-nums text-muted-foreground">
              {sortedUnallocatedRows.length}
            </span>
          </div>

          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3">
            {sortedUnallocatedRows.map((row) => (
              <DepartmentAllocationRow
                key={row.key}
                variant="grid"
                item={row.dept}
                draftValue={row.draftValue}
                error={row.error}
                isDirty={row.isDirty}
                isEditable={
                  isAllocationEditable && row.isIdentityActive !== false
                }
                isSaving={isSaving}
                effectivePaise={row.effectivePaise}
                totalAllocatedPaise={liveTotalAllocatedPaise}
                registerInputRef={(el) => registerInputRef(row.key, el)}
                onAmountChange={(event) =>
                  onAmountChange(row.key, row.effectivePaise, event)
                }
                onQuickAction={(event) =>
                  handleQuickActionChange(row.key, row.effectivePaise, event)
                }
                onAmountBlur={() => onAmountBlur(row.key)}
              />
            ))}
          </div>
        </div>
      )}

      {hasInactive && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Inactive departments (preserved allocations)
            </span>
            <div className="flex items-center gap-2">
              <span className="text-xs font-medium tabular-nums text-muted-foreground">
                {formatInrFromPaise(inactiveSubtotalPaise, "₹0")}
              </span>
              <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full border border-border bg-muted px-2 text-xs font-medium tabular-nums text-muted-foreground">
                {sortedInactiveRows.length}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2 xl:grid-cols-3">
            {sortedInactiveRows.map((row) => (
              <DepartmentAllocationRow
                key={row.key}
                variant="grid"
                item={row.dept}
                draftValue={row.draftValue}
                error={null}
                isDirty={false}
                isEditable={false}
                isSaving={isSaving}
                effectivePaise={row.effectivePaise}
                totalAllocatedPaise={liveTotalAllocatedPaise}
                registerInputRef={() => {}}
                onAmountChange={() => {}}
                onAmountBlur={() => {}}
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}