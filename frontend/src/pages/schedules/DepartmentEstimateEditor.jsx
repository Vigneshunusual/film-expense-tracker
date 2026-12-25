import { useCallback, useMemo, useState } from "react";
import {
  Link,
  useNavigate,
  useOutletContext,
  useParams,
} from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Calendar,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Clapperboard,
  FileText,
  History,
  Info,
  Layers,
  Link2,
  Loader2,
  Lock,
  Plus,
  RefreshCw,
  Save,
  Search,
  Zap,
} from "lucide-react";

import ProductionToast from "../../components/productions/shared/ProductionToast";
import AddDayDepartmentModal from "../../components/schedules/AddDayDepartmentModal";
import DayDepartmentEstimateCard from "../../components/schedules/DayDepartmentEstimateCard";
import ScheduleRefreshButton from "../../components/schedules/ScheduleRefreshButton";
import ScheduleRevisionsModal from "../../components/schedules/ScheduleRevisionsModal";
import SharedCostsModal from "../../components/schedules/SharedCostsModal";
import { useAuth } from "../../context/AuthContext";
import {
  useAddDayDepartment,
  useSaveDayDepartmentEstimate,
  useScheduleDetail,
  useScheduleRevisions,
  useShootingDayDetail,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleDateWithWeekday,
  formatScheduleInr,
  getShootingDayStatusMeta,
} from "../../utils/scheduleUtils";

// ============================================================
// Department Estimate Editor Content
// ============================================================

function DepartmentEstimateEditorContent({
  selectedProduction,
  scheduleId,
  dayId,
  userRole,
  authLoading,
}) {
  const navigate = useNavigate();
  const productionId = selectedProduction.id;

  // ----------------------------------------------------------
  // Role permissions
  // ----------------------------------------------------------

  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";

  const canEditByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER";

  // ----------------------------------------------------------
  // Local state
  // ----------------------------------------------------------

  const [searchQuery, setSearchQuery] = useState("");
  const [expandedMap, setExpandedMap] = useState({});
  const [searchCollapseOverrides, setSearchCollapseOverrides] = useState({
    query: "",
    map: {},
  });
  const [expandAllSignal, setExpandAllSignal] = useState({
    mode: null,
    seq: 0,
  });

  const [loadedEstimates, setLoadedEstimates] = useState({});
  const [selectedDeptIdForNotes, setSelectedDeptIdForNotes] =
    useState(null);
  const [editingNotes, setEditingNotes] = useState(null);

  const [isAddDeptOpen, setIsAddDeptOpen] = useState(false);
  const [isSharedCostsOpen, setIsSharedCostsOpen] = useState(false);
  const [isRevisionsOpen, setIsRevisionsOpen] = useState(false);

  const [toast, setToast] = useState(null);

  // ----------------------------------------------------------
  // Queries
  // ----------------------------------------------------------

  const { data: schedule } = useScheduleDetail(
    productionId,
    scheduleId
  );

  const {
    data: day,
    isLoading,
    isFetching,
    error: queryError,
    refetch,
  } = useShootingDayDetail(
    productionId,
    scheduleId,
    dayId
  );

  const { data: dayRevisions = [] } = useScheduleRevisions(
    productionId,
    scheduleId,
    {
      shootingDayId: dayId,
      enabled: Boolean(day),
    }
  );

  // ----------------------------------------------------------
  // Mutations
  // ----------------------------------------------------------

  const addDeptMutation = useAddDayDepartment(
    productionId,
    scheduleId,
    dayId
  );

  const saveNotesMutation = useSaveDayDepartmentEstimate(
    productionId,
    scheduleId,
    dayId
  );

  // ----------------------------------------------------------
  // Read-only protection
  // ----------------------------------------------------------

  const isCompletedSchedule =
    day?.schedule_status === "COMPLETED";

  const isStatusReadOnly =
    Boolean(day?.is_read_only) ||
    day?.production_status === "COMPLETED" ||
    day?.production_status === "ARCHIVED" ||
    isCompletedSchedule;

  const isReadOnly =
    authLoading ||
    !canEditByRole ||
    isStatusReadOnly;

  // ----------------------------------------------------------
  // Department data
  // ----------------------------------------------------------

  const departments = useMemo(
    () =>
      Array.isArray(day?.departments)
        ? day.departments
        : [],
    [day]
  );

  const activeNotesDeptId =
    selectedDeptIdForNotes ||
    departments[0]?.id ||
    null;

  const activeNotesEstimate = activeNotesDeptId
    ? loadedEstimates[activeNotesDeptId]
    : null;

  const hasNotesChanges =
    editingNotes !== null &&
    editingNotes.trim() !== (activeNotesEstimate?.notes || "").trim();

  // ----------------------------------------------------------
  // Estimate loading callback
  // ----------------------------------------------------------

  const handleEstimateLoaded = useCallback(
    (deptId, estData) => {
      setLoadedEstimates((prev) => ({
        ...prev,
        [deptId]: estData,
      }));
    },
    []
  );

  // ----------------------------------------------------------
  // Department search filtering
  // ----------------------------------------------------------

  const normalizedQuery = searchQuery.trim().toLowerCase();

  const filteredDepartments = useMemo(() => {
    if (!normalizedQuery) return departments;

    return departments.filter((department) => {
      if ((department.name || "").toLowerCase().includes(normalizedQuery)) {
        return true;
      }

      const est = loadedEstimates[department.id];
      if (!est) return false;

      return (est.subcategories || []).some((subcategory) => {
        if ((subcategory.name || "").toLowerCase().includes(normalizedQuery)) {
          return true;
        }

        return (subcategory.items || []).some(
          (item) =>
            (item.item_name || "").toLowerCase().includes(normalizedQuery) ||
            (item.group_label || "").toLowerCase().includes(normalizedQuery) ||
            (item.unit || "").toLowerCase().includes(normalizedQuery)
        );
      });
    });
  }, [departments, loadedEstimates, normalizedQuery]);

  // ----------------------------------------------------------
  // Department expansion
  // ----------------------------------------------------------

  const activeSearchOverrides =
    searchCollapseOverrides.query === normalizedQuery
      ? searchCollapseOverrides.map
      : {};

  const isDeptExpanded = (deptId, idx) => {
    if (normalizedQuery) {
      if (Object.hasOwn(activeSearchOverrides, deptId)) {
        return activeSearchOverrides[deptId];
      }

      return true;
    }

    if (Object.hasOwn(expandedMap, deptId)) {
      return expandedMap[deptId];
    }

    return idx === 0;
  };

  const handleExpandAll = () => {
    const next = {};

    departments.forEach((department) => {
      next[department.id] = true;
    });

    if (normalizedQuery) {
      setSearchCollapseOverrides({ query: normalizedQuery, map: next });
    } else {
      setExpandedMap(next);
    }

    setExpandAllSignal((prev) => ({
      mode: "expand",
      seq: prev.seq + 1,
    }));
  };

  const handleCollapseAll = () => {
    const next = {};

    departments.forEach((department) => {
      next[department.id] = false;
    });

    if (normalizedQuery) {
      setSearchCollapseOverrides({ query: normalizedQuery, map: next });
    } else {
      setExpandedMap(next);
    }

    setExpandAllSignal((prev) => ({
      mode: "collapse",
      seq: prev.seq + 1,
    }));
  };

  // ----------------------------------------------------------
  // Add department
  // ----------------------------------------------------------

  const handleAddDepartment = async (payload) => {
    if (isReadOnly || addDeptMutation.isPending) {
      return;
    }

    try {
      const created = await addDeptMutation.mutateAsync(payload);

      if (!created?.id) {
        throw new Error(
          "The department was added, but its response was incomplete. Refresh the page to verify."
        );
      }

      setIsAddDeptOpen(false);

      setExpandedMap((prev) => ({
        ...prev,
        [created.id]: true,
      }));

      setSelectedDeptIdForNotes(created.id);

      setToast({
        type: "success",
        title: "Department added",
        message: `Added "${created.name}" to Day ${day?.day_number}.`,
      });
    } catch (err) {
      setToast({
        type: "error",
        title: "Unable to add department",
        message: extractApiErrorMessage(
          err,
          "Unable to add this department to the shooting day."
        ),
      });
    }
  };

  // ----------------------------------------------------------
  // Save department notes
  //
  // The estimate endpoint uses PUT full replacement.
  // Therefore, preserve all existing subcategories, items,
  // calculation fields and components when changing notes.
  // ----------------------------------------------------------

  const handleSaveDepartmentNotes = async () => {
    if (
      isReadOnly ||
      !activeNotesEstimate ||
      editingNotes === null ||
      !hasNotesChanges ||
      saveNotesMutation.isPending
    ) {
      return;
    }

    const subcategoriesPayload = (
      activeNotesEstimate.subcategories || []
    ).map((sub, subIdx) => ({
      id: sub.id,
      subcategory_template_id:
        sub.subcategory_template_id ?? null,
      custom_subcategory_id:
        sub.custom_subcategory_id ?? null,
      name: sub.name,
      sort_order:
        sub.sort_order ?? (subIdx + 1) * 10,

      items: (sub.items || []).map((item, itemIdx) => ({
        id: item.id,
        group_label: item.group_label || "",
        item_name: item.item_name,
        calculation_mode: item.calculation_mode,
        base_mode: item.base_mode ?? null,

        quantity:
          item.quantity != null
            ? String(Number(item.quantity).toFixed(2))
            : null,

        unit: item.unit || "",

        rate:
          item.rate != null
            ? String(Number(item.rate).toFixed(2))
            : null,

        fixed_amount:
          item.fixed_amount != null
            ? String(Number(item.fixed_amount).toFixed(2))
            : null,

        notes: item.notes || "",

        sort_order:
          item.sort_order ?? (itemIdx + 1) * 10,

        components: (item.components || []).map(
          (component, componentIdx) => ({
            component_type: component.component_type,
            label: component.label,
            amount: String(
              Number(component.amount || 0).toFixed(2)
            ),
            sort_order:
              component.sort_order ??
              (componentIdx + 1) * 10,
          })
        ),
      })),
    }));

    try {
      await saveNotesMutation.mutateAsync({
        dayDeptId: activeNotesEstimate.id,

        payload: {
          subcategories: subcategoriesPayload,
          notes: editingNotes.trim(),
          reason: "Updated department notes",
        },
      });

      setEditingNotes(null);

      setToast({
        type: "success",
        title: "Notes saved",
        message: `Updated notes for ${activeNotesEstimate.name}.`,
      });
    } catch (err) {
      setToast({
        type: "error",
        title: "Unable to save notes",
        message: extractApiErrorMessage(
          err,
          "Unable to update department notes."
        ),
      });
    }
  };

  // ----------------------------------------------------------
  // Access restriction
  // ----------------------------------------------------------

  if (!authLoading && !canViewByRole) {
    return (
      <div className="mx-auto max-w-4xl py-10">
        <div className="rounded-2xl border border-destructive/30 bg-card p-8 text-center shadow-xs">
          <AlertCircle
            size={26}
            className="mx-auto text-destructive"
          />

          <h1 className="mt-3 text-lg font-semibold text-foreground">
            Schedule Access Restricted
          </h1>

          <p className="mt-1.5 text-sm text-muted-foreground">
            Only Organization Owners, Managers, and Accountants
            can view department estimates.
          </p>
        </div>
      </div>
    );
  }

  // ----------------------------------------------------------
  // Loading state
  // ----------------------------------------------------------

  if (isLoading && !day) {
    return (
      <div className="mx-auto max-w-7xl space-y-5">
        <div className="h-24 animate-pulse rounded-2xl border border-border bg-card" />
        <div className="h-96 animate-pulse rounded-2xl border border-border bg-card" />
      </div>
    );
  }

  // ----------------------------------------------------------
  // Query error state
  // ----------------------------------------------------------

  if (!isLoading && queryError && !day) {
    return (
      <div className="mx-auto max-w-4xl py-8">
        <div className="rounded-2xl border border-destructive/30 bg-card p-6 shadow-xs">
          <div className="flex items-start gap-3">
            <AlertCircle
              size={20}
              className="mt-0.5 shrink-0 text-destructive"
            />

            <div>
              <h1 className="text-base font-semibold text-destructive">
                Unable to load Department Estimate Editor
              </h1>

              <p className="mt-1 text-sm text-muted-foreground">
                {extractApiErrorMessage(
                  queryError,
                  "Shooting day not found in this schedule."
                )}
              </p>

              <button
                type="button"
                onClick={() =>
                  navigate(`/schedule/${scheduleId}/days/${dayId}`)
                }
                className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-background px-3.5 text-sm font-medium text-foreground hover:bg-accent"
              >
                <ArrowLeft size={15} />
                <span>Back to Day Overview</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // ----------------------------------------------------------
  // Safe data fallback
  // ----------------------------------------------------------

  if (!day) {
    return (
      <div className="mx-auto max-w-4xl py-8">
        <div className="rounded-2xl border border-border bg-card p-6 text-center shadow-xs">
          <AlertCircle
            size={22}
            className="mx-auto text-muted-foreground"
          />

          <h1 className="mt-3 text-base font-semibold text-foreground">
            Shooting day unavailable
          </h1>

          <p className="mt-1 text-sm text-muted-foreground">
            The requested shooting day could not be loaded.
          </p>

          <button
            type="button"
            onClick={() => refetch()}
            className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
          >
            <RefreshCw size={14} />
            Retry
          </button>
        </div>
      </div>
    );
  }

  // ----------------------------------------------------------
  // Summary calculations
  // ----------------------------------------------------------

  const dayStatusMeta = getShootingDayStatusMeta(day.status);

  const totalSubcategories = departments.reduce(
    (sum, department) =>
      sum + Number(department.subcategory_count || 0),
    0
  );

  const totalItems = departments.reduce(
    (sum, department) =>
      sum + Number(department.item_count || 0),
    0
  );

  const overviewRoute =
    `/schedule/${scheduleId}/days/${dayId}`;

  // ==========================================================
  // Main page
  // ==========================================================

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      {/* ---------------------------------------------------- */}
      {/* Breadcrumb */}
      {/* ---------------------------------------------------- */}

      <nav
        aria-label="Estimate editor breadcrumb"
        className="flex flex-wrap items-center gap-1.5 text-sm text-muted-foreground"
      >
        <Link
          to="/schedule"
          className="font-medium transition-colors hover:text-blue-600 dark:hover:text-blue-400"
        >
          Schedule
        </Link>

        <ChevronRight size={15} />

        <Link
          to={`/schedule/${scheduleId}`}
          className="font-medium transition-colors hover:text-blue-600 dark:hover:text-blue-400"
        >
          {day.schedule_name}
        </Link>

        <ChevronRight size={15} />

        <Link
          to={overviewRoute}
          className="font-medium transition-colors hover:text-blue-600 dark:hover:text-blue-400"
        >
          Day {day.day_number}
        </Link>

        <ChevronRight size={15} />

        <span className="font-semibold text-foreground">
          Department Estimate Editor
        </span>
      </nav>

      {/* ---------------------------------------------------- */}
      {/* Top Header */}
      {/* ---------------------------------------------------- */}

      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <button
            type="button"
            onClick={() => navigate(overviewRoute)}
            aria-label="Back to Shooting Day Overview"
            className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-border bg-card text-foreground transition-colors hover:bg-accent"
          >
            <ArrowLeft size={16} />
          </button>

          <div>
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Department Estimate Editor
            </h1>

            <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <span>
                {day.schedule_name} • Day {day.day_number} (
                {formatScheduleDateWithWeekday(
                  day.shoot_date,
                  "Date not scheduled"
                )}
                )
              </span>

              <span
                className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${dayStatusMeta.badgeClass}`}
              >
                {dayStatusMeta.label}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <ScheduleRefreshButton
            onRefresh={refetch}
            isFetching={isFetching}
            ariaLabel="Refresh estimates"
            onError={(err) =>
              setToast({
                type: "error",
                title: "Refresh failed",
                message: extractApiErrorMessage(
                  err,
                  "Unable to refresh estimates."
                ),
              })
            }
          />
        </div>
      </header>

      {/* ---------------------------------------------------- */}
      {/* Navigation Tabs */}
      {/* ---------------------------------------------------- */}

      <div className="border-b border-border">
        <div className="flex items-center gap-6" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected="false"
            onClick={() => navigate(overviewRoute)}
            className="inline-flex items-center gap-2 border-b-2 border-transparent pb-3 text-sm font-semibold text-muted-foreground transition-colors hover:text-foreground"
          >
            <Info size={16} />
            <span>Shooting Information</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected="true"
            className="inline-flex items-center gap-2 border-b-2 border-blue-600 pb-3 text-sm font-semibold text-blue-600 dark:border-blue-400 dark:text-blue-400"
          >
            <Layers size={16} />
            <span>Department Estimates</span>
          </button>
        </div>
      </div>

      {/* ---------------------------------------------------- */}
      {/* Read-Only Banner */}
      {/* ---------------------------------------------------- */}

      {!authLoading && isReadOnly && (
        <div className="flex items-center gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/[0.08] px-4 py-3 text-sm text-amber-800 dark:text-amber-300">
          <Lock size={16} className="shrink-0" />

          <span>
            Estimates are read-only for this shooting day or
            your user role.
          </span>
        </div>
      )}

      {/* ==================================================== */}
      {/* Main Workspace + Right Sidebar */}
      {/* ==================================================== */}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* -------------------------------------------------- */}
        {/* Main Area */}
        {/* -------------------------------------------------- */}

        <div className="space-y-4 lg:col-span-8">
          {/* Toolbar */}

          <div className="flex flex-col gap-3 rounded-2xl border border-slate-200/90 bg-card p-3.5 shadow-xs dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-1 flex-wrap items-center gap-2.5">
              {!isReadOnly && (
                <button
                  type="button"
                  onClick={() => setIsAddDeptOpen(true)}
                  className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
                >
                  <Plus size={15} />
                  <span>Add Department</span>
                </button>
              )}

              <div className="relative flex-1 sm:max-w-xs">
                <Search
                  size={15}
                  className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
                />

                <input
                  type="search"
                  value={searchQuery}
                  onChange={(event) =>
                    setSearchQuery(event.target.value)
                  }
                  placeholder="Search department, subcategory or item..."
                  aria-label="Search departments, subcategories and items"
                  className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-9 text-sm text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
                />
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handleExpandAll}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent"
              >
                <ChevronDown size={14} />
                <span>Expand All</span>
              </button>

              <button
                type="button"
                onClick={handleCollapseAll}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent"
              >
                <ChevronUp size={14} />
                <span>Collapse All</span>
              </button>
            </div>
          </div>

          {/* Column Guide Header */}

          {departments.length > 0 && (
            <div className="hidden items-center justify-between rounded-xl border border-border bg-slate-50/90 px-4 py-2 text-xs font-semibold text-muted-foreground dark:bg-slate-900/50 md:flex">
              <span className="flex-1 pl-6">
                # • Item / Description
              </span>

              <div className="flex items-center gap-6 pr-24">
                <span className="w-16">Unit</span>
                <span className="w-16 text-right">Quantity</span>
                <span className="w-24 text-right">Rate (₹)</span>
                <span className="w-24 text-right">Amount (₹)</span>
              </div>
            </div>
          )}

          {/* Department Hierarchy */}

          {departments.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center shadow-xs">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400">
                <Layers size={22} />
              </div>

              <h2 className="mt-4 text-base font-semibold text-foreground">
                No departments added to Day {day.day_number}
              </h2>

              <p className="mt-1.5 text-sm text-muted-foreground">
                Add a built-in or custom department to start
                building daily cost estimates.
              </p>

              {!isReadOnly && (
                <button
                  type="button"
                  onClick={() => setIsAddDeptOpen(true)}
                  className="mt-5 inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  <Plus size={15} />
                  <span>Add Department</span>
                </button>
              )}
            </div>
          ) : filteredDepartments.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center shadow-xs">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400">
                <Search size={20} />
              </div>

              <h2 className="mt-4 text-base font-semibold text-foreground">
                No matching departments, subcategories, or items
              </h2>

              <p className="mt-1.5 text-sm text-muted-foreground">
                No estimates on Day {day.day_number} matched &ldquo;{searchQuery.trim()}&rdquo;.
              </p>

              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="mt-4 inline-flex h-9 items-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent"
              >
                Clear Search
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {filteredDepartments.map((dept, idx) => (
                <DayDepartmentEstimateCard
                  key={dept.id}
                  indexNumber={idx + 1}
                  departmentSummary={dept}
                  productionId={productionId}
                  scheduleId={scheduleId}
                  dayId={dayId}
                  isExpanded={isDeptExpanded(dept.id, idx)}
                  expandAllSignal={expandAllSignal}
                  searchQuery={searchQuery}
                  isReadOnly={isReadOnly}
                  onToggleExpand={(id) => {
                    const nextVal = !isDeptExpanded(id, idx);
                    if (normalizedQuery) {
                      setSearchCollapseOverrides({
                        query: normalizedQuery,
                        map: {
                          ...activeSearchOverrides,
                          [id]: nextVal,
                        },
                      });
                    } else {
                      setExpandedMap((prev) => ({
                        ...prev,
                        [id]: nextVal,
                      }));
                    }
                  }}
                  onSelectForNotes={(id) => {
                    setSelectedDeptIdForNotes(id);
                    setEditingNotes(null);
                  }}
                  onOpenSharedCosts={() =>
                    setIsSharedCostsOpen(true)
                  }
                  onNotify={(msg) => setToast(msg)}
                  onEstimateLoaded={handleEstimateLoaded}
                />
              ))}
            </div>
          )}

          {/* Bottom Day Estimated Total Bar */}

          <div className="flex items-center justify-between rounded-2xl border border-blue-500/25 bg-blue-500/[0.06] px-5 py-4 shadow-xs">
            <span className="text-base font-bold text-blue-700 dark:text-blue-300">
              Day {day.day_number} — Estimated Total
            </span>

            <span className="text-xl font-bold tracking-tight tabular-nums text-blue-700 dark:text-blue-300">
              {formatScheduleInr(day.daily_estimated_total)}
            </span>
          </div>
        </div>

        {/* -------------------------------------------------- */}
        {/* Right Sidebar */}
        {/* -------------------------------------------------- */}

        <aside className="space-y-4 lg:col-span-4">
          {/* Day Summary Card */}

          <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/12 text-emerald-600 dark:text-emerald-400">
                <Calendar size={16} />
              </div>

              <h2 className="text-base font-semibold text-foreground">
                Day {day.day_number} Summary
              </h2>
            </div>

            <div className="mt-4 space-y-2.5 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">
                  Total Departments
                </span>

                <span className="font-semibold tabular-nums text-foreground">
                  {departments.length}
                </span>
              </div>

              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">
                  Total Subcategories
                </span>

                <span className="font-semibold tabular-nums text-foreground">
                  {totalSubcategories}
                </span>
              </div>

              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">
                  Total Items
                </span>

                <span className="font-semibold tabular-nums text-foreground">
                  {totalItems}
                </span>
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between rounded-xl border border-blue-500/20 bg-blue-500/[0.06] px-4 py-3">
              <span className="text-sm font-semibold text-foreground">
                Estimated Total
              </span>

              <span className="text-lg font-bold tabular-nums text-blue-700 dark:text-blue-300">
                {formatScheduleInr(day.daily_estimated_total)}
              </span>
            </div>
          </section>

          {/* Quick Actions Card */}

          <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
            <div className="flex items-center gap-2">
              <Zap
                size={16}
                className="text-blue-600 dark:text-blue-400"
              />

              <h2 className="text-base font-semibold text-foreground">
                Quick Actions
              </h2>
            </div>

            <div className="mt-3.5 space-y-2.5">
              <button
                type="button"
                onClick={() => setIsSharedCostsOpen(true)}
                className="flex w-full items-center justify-between rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm font-medium text-foreground transition-colors hover:bg-accent"
              >
                <span className="inline-flex items-center gap-2">
                  <Link2
                    size={15}
                    className="text-blue-600 dark:text-blue-400"
                  />

                  <span>Add / Manage Shared Costs</span>
                </span>

                {Number(schedule?.shared_costs_count || 0) > 0 && (
                  <span className="rounded-full bg-blue-600 px-2 py-0.5 text-xs font-semibold text-white">
                    {schedule.shared_costs_count}
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={() => setIsRevisionsOpen(true)}
                className="flex w-full items-center justify-between rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm font-medium text-foreground transition-colors hover:bg-accent"
              >
                <span className="inline-flex items-center gap-2">
                  <History
                    size={15}
                    className="text-blue-600 dark:text-blue-400"
                  />

                  <span>View Revision History</span>
                </span>

                <span className="rounded-full bg-slate-500/15 px-2 py-0.5 text-xs font-semibold text-foreground">
                  {dayRevisions.length}
                </span>
              </button>
            </div>
          </section>

          {/* Department Notes Card */}

          <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FileText
                  size={16}
                  className="text-blue-600 dark:text-blue-400"
                />

                <h2 className="text-base font-semibold text-foreground">
                  Notes
                </h2>
              </div>

              {activeNotesEstimate && (
                <span className="truncate text-xs font-medium text-muted-foreground">
                  {activeNotesEstimate.name}
                </span>
              )}
            </div>

            {!activeNotesEstimate ? (
              <p className="mt-3 text-xs text-muted-foreground">
                Select or expand a department to view or edit
                its notes.
              </p>
            ) : editingNotes !== null ? (
              <div className="mt-3 space-y-2.5">
                <textarea
                  rows={3}
                  disabled={
                    isReadOnly || saveNotesMutation.isPending
                  }
                  value={editingNotes}
                  onChange={(event) =>
                    setEditingNotes(event.target.value)
                  }
                  aria-label="Department notes"
                  className="w-full rounded-xl border border-input bg-background p-3 text-sm text-foreground outline-none focus:border-blue-600 disabled:cursor-not-allowed disabled:opacity-60"
                />

                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    disabled={saveNotesMutation.isPending}
                    onClick={() => setEditingNotes(null)}
                    className="h-8 rounded-lg border border-border px-3 text-xs font-medium disabled:opacity-50"
                  >
                    Cancel
                  </button>

                  <button
                    type="button"
                    disabled={
                      isReadOnly ||
                      saveNotesMutation.isPending ||
                      !hasNotesChanges
                    }
                    onClick={handleSaveDepartmentNotes}
                    className="inline-flex h-8 items-center gap-1 rounded-lg bg-blue-600 px-3 text-xs font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {saveNotesMutation.isPending ? (
                      <Loader2
                        size={12}
                        className="animate-spin"
                      />
                    ) : (
                      <Save size={12} />
                    )}

                    <span>Save</span>
                  </button>
                </div>
              </div>
            ) : (
              <div className="mt-3">
                <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                  {activeNotesEstimate.notes ||
                    "No notes recorded for this department."}
                </p>

                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={() =>
                      setEditingNotes(
                        activeNotesEstimate.notes || ""
                      )
                    }
                    className="mt-2.5 text-xs font-semibold text-blue-600 hover:underline dark:text-blue-400"
                  >
                    Edit Department Notes
                  </button>
                )}
              </div>
            )}
          </section>
        </aside>
      </div>

      {/* ==================================================== */}
      {/* Modals */}
      {/* ==================================================== */}

      <AddDayDepartmentModal
        isOpen={isAddDeptOpen}
        productionId={productionId}
        existingDepartments={departments}
        isSubmitting={addDeptMutation.isPending}
        onAddDepartment={handleAddDepartment}
        onClose={() => {
          if (!addDeptMutation.isPending) {
            setIsAddDeptOpen(false);
          }
        }}
      />

      <SharedCostsModal
        isOpen={isSharedCostsOpen}
        productionId={productionId}
        scheduleId={scheduleId}
        dayId={dayId}
        scheduleDays={schedule?.days || []}
        isReadOnly={isReadOnly}
        onNotify={(message) => {
          if (
            message &&
            typeof message === "object" &&
            message.type
          ) {
            setToast(message);
            return;
          }

          setToast({
            type: "success",
            title: "Shared Cost",
            message: String(message || "Shared costs updated."),
          });
        }}
        onClose={() => setIsSharedCostsOpen(false)}
      />

      <ScheduleRevisionsModal
        isOpen={isRevisionsOpen}
        productionId={productionId}
        scheduleId={scheduleId}
        shootingDayId={dayId}
        title={`Revision History — Day ${day.day_number}`}
        onClose={() => setIsRevisionsOpen(false)}
      />

      <ProductionToast
        toast={toast}
        onDismiss={() => setToast(null)}
      />
    </div>
  );
}

// ============================================================
// Department Estimate Editor Page
// ============================================================

export default function DepartmentEstimateEditor() {
  const { scheduleId, dayId } = useParams();

  const { selectedProduction } = useOutletContext() || {};

  const { organization, loading: authLoading } = useAuth();

  const userRole = organization?.role || "";

  if (!selectedProduction) {
    return (
      <div className="mx-auto max-w-4xl py-10">
        <div className="rounded-2xl border border-border bg-card p-8 text-center text-card-foreground shadow-xs">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-muted text-muted-foreground">
            <Clapperboard size={22} />
          </div>

          <h1 className="mt-4 text-lg font-semibold text-foreground">
            No Production Selected
          </h1>

          <p className="mt-1.5 text-sm text-muted-foreground">
            Select a production on the Dashboard first to edit
            estimates.
          </p>

          <Link
            to="/productions"
            className="mt-5 inline-flex h-9 items-center justify-center rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-blue-700"
          >
            Go to Productions
          </Link>
        </div>
      </div>
    );
  }

  return (
    <DepartmentEstimateEditorContent
      key={`${selectedProduction.id}-${scheduleId}-${dayId}`}
      selectedProduction={selectedProduction}
      scheduleId={scheduleId}
      dayId={dayId}
      userRole={userRole}
      authLoading={authLoading}
    />
  );
}