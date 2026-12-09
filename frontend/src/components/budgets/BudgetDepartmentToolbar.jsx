import { Plus, Search, Wallet, X } from "lucide-react";

const FILTER_OPTIONS = [
  { key: "all", label: "All" },
  { key: "allocated", label: "Allocated" },
  { key: "not_allocated", label: "Not Allocated" },
];

export default function BudgetDepartmentToolbar({
  searchQuery,
  onSearchChange,
  filterMode,
  onFilterChange,
  totalDeptCount,
  allocatedCount,
  unallocatedCount,
  isReadOnly,
  isSaving,
  onOpenCustomModal,
}) {
  return (
    <div className="space-y-4">
      {/* Section Title + Count Pill */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Wallet size={18} className="text-muted-foreground" />
          <h2 className="text-base font-semibold tracking-tight">
            Department Allocations
          </h2>
        </div>

        <span className="inline-flex items-center rounded-full border border-border bg-muted/60 px-2.5 py-0.5 text-xs font-medium text-muted-foreground">
          {totalDeptCount} departments
        </span>
      </div>

      {/* Toolbar: Search Left + Custom Department Right */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1">
          <Search
            size={16}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
          />
          <input
            type="text"
            value={searchQuery}
            onChange={(event) => onSearchChange(event.target.value)}
            placeholder="Search departments..."
            aria-label="Search departments"
            className="h-10 w-full rounded-xl border border-input bg-background pl-9 pr-9 text-sm outline-none transition-colors focus:border-ring focus:ring-2 focus:ring-ring/20"
          />
          {searchQuery && (
            <button
              type="button"
              aria-label="Clear department search"
              onClick={() => onSearchChange("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
            >
              <X size={14} />
            </button>
          )}
        </div>

        {!isReadOnly && (
          <button
            type="button"
            disabled={isSaving}
            onClick={onOpenCustomModal}
            className="inline-flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-xl border border-border bg-card px-4 text-sm font-medium transition-colors hover:bg-accent disabled:opacity-50"
          >
            <Plus size={16} />
            Custom Department
          </button>
        )}
      </div>

      {/* Filter Pills Below Toolbar */}
      <div className="flex flex-wrap items-center gap-2">
        {FILTER_OPTIONS.map((option) => {
          const count =
            option.key === "all"
              ? totalDeptCount
              : option.key === "allocated"
              ? allocatedCount
              : unallocatedCount;
          const isActive = filterMode === option.key;

          return (
            <button
              key={option.key}
              type="button"
              aria-pressed={isActive}
              onClick={() => onFilterChange(option.key)}
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                isActive
                  ? "border-primary/30 bg-primary/10 text-primary"
                  : "border-border bg-muted/50 text-muted-foreground hover:bg-accent hover:text-foreground"
              }`}
            >
              <span>{option.label}</span>
              <span className="tabular-nums opacity-75">{count}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}