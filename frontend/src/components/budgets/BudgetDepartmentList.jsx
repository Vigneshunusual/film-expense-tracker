import DepartmentAllocationRow from "./DepartmentAllocationRow";

export default function BudgetDepartmentList({
  allocatedRows,
  unallocatedRows,
  inactivePreservedRows = [],
  searchQuery,
  filterMode,
  isAllocationEditable,
  isSaving,
  registerInputRef,
  onAmountChange,
  onAmountBlur,
}) {
  if (
    allocatedRows.length === 0 &&
    unallocatedRows.length === 0 &&
    inactivePreservedRows.length === 0
  ) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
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

  return (
    <div className="flex flex-col">
      {allocatedRows.length > 0 && (
        <div
          key="__section_allocated__"
          className="flex items-center justify-between rounded-t-xl border border-border bg-muted/40 px-4 py-2.5 sm:px-5"
        >
           <span className="text-xs font-semibold tracking-tight text-foreground">
            Departments with allocations
          </span>
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-emerald-500/15 px-2 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
            {allocatedRows.length}
          </span>
        </div>
      )}

      {allocatedRows.map((row, idx) => (
        <DepartmentAllocationRow
          key={row.key}
          item={row.dept}
          draftValue={row.draftValue}
          shorthandNote={row.shorthandNote}
          error={row.error}
          isDirty={row.isDirty}
          isEditable={isAllocationEditable && row.isIdentityActive !== false}
          isSaving={isSaving}
          effectivePaise={row.effectivePaise}
          roundTop={false}
          roundBottom={idx === allocatedRows.length - 1}
          hasTopBorder={false}
          sectionMarginBottom={
            idx === allocatedRows.length - 1 &&
            (unallocatedRows.length > 0 || inactivePreservedRows.length > 0)
          }
          registerInputRef={(el) => registerInputRef(row.key, el)}
          onAmountChange={(event) =>
            onAmountChange(row.key, row.effectivePaise, event)
          }
          onAmountBlur={() => onAmountBlur(row.key)}
        />
      ))}

      {unallocatedRows.length > 0 && (
        <div
          key="__section_other__"
          className="flex items-center justify-between rounded-t-xl border border-border bg-muted/40 px-4 py-2.5 sm:px-5"
        >
          <span className="text-xs font-semibold tracking-tight text-foreground">
            Departments without allocations
          </span>
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-muted px-2 text-xs font-medium text-muted-foreground">
            {unallocatedRows.length}
          </span>
        </div>
      )}

      {unallocatedRows.map((row, idx) => (
        <DepartmentAllocationRow
          key={row.key}
          item={row.dept}
          draftValue={row.draftValue}
          shorthandNote={row.shorthandNote}
          error={row.error}
          isDirty={row.isDirty}
          isEditable={isAllocationEditable && row.isIdentityActive !== false}
          isSaving={isSaving}
          effectivePaise={row.effectivePaise}
          roundTop={false}
          roundBottom={idx === unallocatedRows.length - 1}
          hasTopBorder={false}
          sectionMarginBottom={
            idx === unallocatedRows.length - 1 &&
            inactivePreservedRows.length > 0
          }
          registerInputRef={(el) => registerInputRef(row.key, el)}
          onAmountChange={(event) =>
            onAmountChange(row.key, row.effectivePaise, event)
          }
          onAmountBlur={() => onAmountBlur(row.key)}
        />
      ))}

      {inactivePreservedRows.length > 0 && (
        <div
          key="__section_inactive_preserved__"
          className="flex items-center justify-between rounded-t-xl border border-border bg-muted/40 px-4 py-2.5 sm:px-5"
        >
          <span className="text-xs font-semibold tracking-tight text-foreground">
            Inactive departments (preserved allocations)
          </span>
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-muted px-2 text-xs font-medium text-muted-foreground">
            {inactivePreservedRows.length}
          </span>
        </div>
      )}

      {inactivePreservedRows.map((row, idx) => (
        <DepartmentAllocationRow
          key={row.key}
          item={row.dept}
          draftValue={row.draftValue}
          shorthandNote={row.shorthandNote}
          error={null}
          isDirty={false}
          isEditable={false}
          isSaving={isSaving}
          effectivePaise={row.effectivePaise}
          roundTop={false}
          roundBottom={idx === inactivePreservedRows.length - 1}
          hasTopBorder={false}
          sectionMarginBottom={false}
          registerInputRef={() => {}}
          onAmountChange={() => {}}
          onAmountBlur={() => {}}
        />
      ))}
    </div>
  );
}