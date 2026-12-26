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
  BarChart3,
  Calendar,
  ChevronDown,
  ChevronLeft,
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
  PanelRightClose,
  PanelRightOpen,
  Plus,
  RefreshCw,
  Save,
  Search,
  Zap,
} from "lucide-react";

import ProductionToast from "../../components/productions/shared/ProductionToast";
import AddDayDepartmentModal from "../../components/schedules/AddDayDepartmentModal";
import DayDepartmentEstimateCard from "../../components/schedules/DayDepartmentEstimateCard";
import PeriodCostsSection from "../../components/schedules/PeriodCostsSection";
import ScheduleRefreshButton from "../../components/schedules/ScheduleRefreshButton";
import ScheduleRevisionsModal from "../../components/schedules/ScheduleRevisionsModal";
import {
  RevisionHistoryTabPanel,
  SharedCostsTabPanel,
} from "../../components/schedules/Screen4TabViews";
import SharedCostsModal from "../../components/schedules/SharedCostsModal";
import { useAuth } from "../../context/AuthContext";
import {
  useAddDayDepartment,
  usePeriodCosts,
  useSaveDayDepartmentEstimate,
  useScheduleDetail,
  useScheduleRevisions,
  useSharedCosts,
  useShootingDayDetail,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleDateWithWeekday,
  formatScheduleInr,
  getShootingDayStatusMeta,
} from "../../utils/scheduleUtils";

function DepartmentEstimateEditorContent({
  selectedProduction,
  scheduleId,
  dayId,
  userRole,
  authLoading,
  activeTab,
  setActiveTab,
}) {
  const navigate = useNavigate();
  const productionId = selectedProduction.id;

  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";

  const canEditByRole = userRole === "OWNER" || userRole === "MANAGER";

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
  const [selectedDeptId, setSelectedDeptId] = useState(null);
  const [editingNotes, setEditingNotes] = useState(null);

  const [isAddDeptOpen, setIsAddDeptOpen] = useState(false);
  const [isSharedCostsOpen, setIsSharedCostsOpen] = useState(false);
  const [isRevisionsOpen, setIsRevisionsOpen] = useState(false);
  const [isPeriodCreateOpen, setIsPeriodCreateOpen] = useState(false);
  const [periodDefaultDept, setPeriodDefaultDept] = useState(null);
  const [externalAddItemDeptId, setExternalAddItemDeptId] = useState(null);
  const [isSummaryCollapsed, setIsSummaryCollapsed] = useState(false);

  const [toast, setToast] = useState(null);

  const { data: schedule } = useScheduleDetail(productionId, scheduleId);

  const {
    data: day,
    isLoading,
    isFetching,
    error: queryError,
    refetch,
  } = useShootingDayDetail(productionId, scheduleId, dayId);

  const { data: periodCosts = [] } = usePeriodCosts(productionId, scheduleId);
  const { data: sharedCosts = [] } = useSharedCosts(productionId, scheduleId);
  const { data: allRevisions = [] } = useScheduleRevisions(
    productionId,
    scheduleId,
    { enabled: Boolean(day) }
  );

  const addDeptMutation = useAddDayDepartment(productionId, scheduleId, dayId);
  const saveNotesMutation = useSaveDayDepartmentEstimate(
    productionId,
    scheduleId,
    dayId
  );

  const isCompletedSchedule = day?.schedule_status === "COMPLETED";
  const isStatusReadOnly =
    Boolean(day?.is_read_only) ||
    day?.production_status === "COMPLETED" ||
    day?.production_status === "ARCHIVED" ||
    isCompletedSchedule;

  const isReadOnly = authLoading || !canEditByRole || isStatusReadOnly;

  const scheduleDays = useMemo(
    () => (Array.isArray(schedule?.days) ? schedule.days : []),
    [schedule]
  );

  const currentDayIndex = useMemo(
    () =>
      scheduleDays.findIndex((entry) => Number(entry.id) === Number(dayId)),
    [scheduleDays, dayId]
  );

  const prevDay =
    currentDayIndex > 0 ? scheduleDays[currentDayIndex - 1] : null;
  const nextDay =
    currentDayIndex >= 0 && currentDayIndex < scheduleDays.length - 1
      ? scheduleDays[currentDayIndex + 1]
      : null;

  const departments = useMemo(
    () => (Array.isArray(day?.departments) ? day.departments : []),
    [day]
  );

  const handleEstimateLoaded = useCallback((deptId, estData) => {
    setLoadedEstimates((prev) => ({
      ...prev,
      [deptId]: estData,
    }));
  }, []);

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

  const activeDepartment = useMemo(() => {
    if (departments.length === 0) return null;
    const found = departments.find(
      (dept) => Number(dept.id) === Number(selectedDeptId)
    );
    return found || filteredDepartments[0] || departments[0];
  }, [departments, filteredDepartments, selectedDeptId]);

  const activeNotesEstimate = activeDepartment
    ? loadedEstimates[activeDepartment.id]
    : null;

  const hasNotesChanges =
    editingNotes !== null &&
    editingNotes.trim() !== (activeNotesEstimate?.notes || "").trim();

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

  const daySharedAllocTotal = useMemo(() => {
    return Object.values(loadedEstimates).reduce((sum, est) => {
      if (!est || Number(est.shooting_day_id) !== Number(dayId)) return sum;
      const sharedItemsSum = (est.subcategories || [])
        .flatMap((s) => s.items || [])
        .filter((item) => item.is_shared_allocation)
        .reduce(
          (itemSum, item) => itemSum + Number(item.estimated_amount || 0),
          0
        );
      return sum + sharedItemsSum;
    }, 0);
  }, [loadedEstimates, dayId]);

  const dayTotalNum = Number(day?.daily_estimated_total || 0);
  const dayDirectItemsTotal = Math.max(0, dayTotalNum - daySharedAllocTotal);

  const periodCostsTotalNum = useMemo(() => {
    if (periodCosts.length > 0) {
      return periodCosts.reduce(
        (sum, pc) => sum + Number(pc.estimated_amount || 0),
        0
      );
    }
    return Number(schedule?.period_costs_total || 0);
  }, [periodCosts, schedule]);

  const shootingDaysTotalNum = Number(
    schedule?.shooting_days_estimated_total ?? 0
  );

  const scheduleOverallTotal =
    schedule?.estimated_total != null
      ? Number(schedule.estimated_total)
      : shootingDaysTotalNum + periodCostsTotalNum;

  const sharedPackageTotal = useMemo(
    () =>
      sharedCosts.reduce(
        (sum, sc) => sum + Number(sc.total_amount || 0),
        0
      ),
    [sharedCosts]
  );

  const handleAddDepartment = async (payload) => {
    if (isReadOnly || addDeptMutation.isPending) return;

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
      setSelectedDeptId(created.id);
      setEditingNotes(null);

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
      subcategory_template_id: sub.subcategory_template_id ?? null,
      custom_subcategory_id: sub.custom_subcategory_id ?? null,
      name: sub.name,
      sort_order: sub.sort_order ?? (subIdx + 1) * 10,
      items: (sub.items || []).map((item, itemIdx) => ({
        id: item.id,
        group_label: item.group_label || "",
        item_name: item.item_name,
        calculation_mode: item.calculation_mode,
        base_mode: item.base_mode ?? null,
        quantity:
          item.quantity != null ? String(Number(item.quantity).toFixed(2)) : null,
        unit: item.unit || "",
        rate: item.rate != null ? String(Number(item.rate).toFixed(2)) : null,
        fixed_amount:
          item.fixed_amount != null
            ? String(Number(item.fixed_amount).toFixed(2))
            : null,
        notes: item.notes || "",
        sort_order: item.sort_order ?? (itemIdx + 1) * 10,
        components: (item.components || []).map((component, componentIdx) => ({
          component_type: component.component_type,
          label: component.label,
          amount: String(Number(component.amount || 0).toFixed(2)),
          sort_order: component.sort_order ?? (componentIdx + 1) * 10,
        })),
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

  if (!authLoading && !canViewByRole) {
    return (
      <div className="mx-auto max-w-4xl py-10">
        <div className="rounded-2xl border border-destructive/30 bg-card p-8 text-center shadow-xs">
          <AlertCircle size={26} className="mx-auto text-destructive" />
          <h1 className="mt-3 text-lg font-semibold text-foreground">
            Schedule Access Restricted
          </h1>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Only Organization Owners, Managers, and Accountants can view department estimates.
          </p>
        </div>
      </div>
    );
  }

  if (isLoading && !day) {
    return (
      <div className="mx-auto max-w-7xl space-y-5">
        <div className="h-24 animate-pulse rounded-2xl border border-border bg-card" />
        <div className="h-96 animate-pulse rounded-2xl border border-border bg-card" />
      </div>
    );
  }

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
              <h1 className="text-base font-semibold text-foreground">
                Unable to Load Department Estimates
              </h1>
              <p className="mt-1 text-sm text-muted-foreground">
                {extractApiErrorMessage(
                  queryError,
                  "This shooting day estimate could not be loaded."
                )}
              </p>
              <div className="mt-4 flex flex-wrap gap-2.5">
                <button
                  type="button"
                  onClick={() => refetch()}
                  className="inline-flex h-9 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  <RefreshCw size={14} />
                  <span>Try Again</span>
                </button>
                <button
                  type="button"
                  onClick={() => navigate(`/schedule/${scheduleId}`)}
                  className="inline-flex h-9 items-center gap-2 rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent"
                >
                  <ArrowLeft size={14} />
                  <span>Back to Schedule</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!day) return null;

  const dayStatusMeta = getShootingDayStatusMeta(day.status);
  const overviewRoute = `/schedule/${scheduleId}/days/${dayId}`;

  return (
    <div className="w-full space-y-4">
      {/* Breadcrumb */}
      <nav
        aria-label="Breadcrumb"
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
          Department Estimates
        </span>
      </nav>

      {/* Top Header + Day Switcher */}
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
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
                {day.schedule_name} – Day {day.day_number} •{" "}
                {formatScheduleDateWithWeekday(
                  day.shoot_date,
                  "Date not scheduled"
                )}
              </span>
              <span
                className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${dayStatusMeta.badgeClass}`}
              >
                {dayStatusMeta.label}
              </span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            to={overviewRoute}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-card px-3 text-xs font-medium text-foreground transition-colors hover:bg-accent"
          >
            <Info size={14} className="text-blue-600 dark:text-blue-400" />
            <span>Shooting Info</span>
          </Link>

          {scheduleDays.length > 1 && (
            <div className="inline-flex h-9 items-center rounded-xl border border-border bg-card">
              <button
                type="button"
                disabled={!prevDay}
                onClick={() =>
                  prevDay &&
                  navigate(`/schedule/${scheduleId}/days/${prevDay.id}/estimate`)
                }
                aria-label="Previous shooting day"
                className="flex h-full items-center px-2.5 text-muted-foreground hover:text-foreground disabled:opacity-35"
              >
                <ChevronLeft size={15} />
              </button>
              <span className="border-x border-border px-3 text-xs font-semibold text-foreground">
                Day {day.day_number} of {scheduleDays.length}
              </span>
              <button
                type="button"
                disabled={!nextDay}
                onClick={() =>
                  nextDay &&
                  navigate(`/schedule/${scheduleId}/days/${nextDay.id}/estimate`)
                }
                aria-label="Next shooting day"
                className="flex h-full items-center px-2.5 text-muted-foreground hover:text-foreground disabled:opacity-35"
              >
                <ChevronRight size={15} />
              </button>
            </div>
          )}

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

      {/* Top 4 Screen 4 Tabs */}
      <div className="border-b border-border">
        <div className="flex flex-wrap items-center gap-6" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "department_estimates"}
            onClick={() => setActiveTab("department_estimates")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-semibold transition-colors ${
              activeTab === "department_estimates"
                ? "border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <Layers size={15} />
            <span>Department Estimates</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "production_estimates"}
            onClick={() => setActiveTab("production_estimates")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-semibold transition-colors ${
              activeTab === "production_estimates"
                ? "border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <Calendar size={15} />
            <span>Production Estimates</span>
            {periodCosts.length > 0 && (
              <span className="rounded-full bg-slate-500/15 px-2 py-0.5 text-[11px] font-semibold">
                {periodCosts.length}
              </span>
            )}
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "shared_costs"}
            onClick={() => setActiveTab("shared_costs")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-semibold transition-colors ${
              activeTab === "shared_costs"
                ? "border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <Link2 size={15} />
            <span>Shared Costs</span>
            {sharedCosts.length > 0 && (
              <span className="rounded-full bg-slate-500/15 px-2 py-0.5 text-[11px] font-semibold">
                {sharedCosts.length}
              </span>
            )}
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "revision_history"}
            onClick={() => setActiveTab("revision_history")}
            className={`inline-flex items-center gap-2 border-b-2 pb-3 text-sm font-semibold transition-colors ${
              activeTab === "revision_history"
                ? "border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            <History size={15} />
            <span>Revision History</span>
            {allRevisions.length > 0 && (
              <span className="rounded-full bg-slate-500/15 px-2 py-0.5 text-[11px] font-semibold">
                {allRevisions.length}
              </span>
            )}
          </button>
        </div>
      </div>

      {/* Read-Only Banner */}
      {!authLoading && isReadOnly && (
        <div className="flex items-center gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/[0.08] px-4 py-3 text-sm text-amber-800 dark:text-amber-300">
          <Lock size={16} className="shrink-0" />
          <span>
            Estimates are read-only for this shooting day or your user role.
          </span>
        </div>
      )}

      {/* ==================================================== */}
      {/* TAB 1: FULL MAIN SPREADSHEET + COMPACT RIGHT RAIL */}
      {/* ==================================================== */}
      {activeTab === "department_estimates" && (
        <div
          className={`grid grid-cols-1 items-start gap-5 ${
            isSummaryCollapsed
              ? ""
              : "lg:grid-cols-[minmax(0,1fr)_270px] xl:grid-cols-[minmax(0,1fr)_300px]"
          }`}
        >
          {/* MAIN SPREADSHEET WORKSPACE */}
          <main className="min-w-0 space-y-4">
            {/* Spreadsheet Toolbar */}
            <div className="flex flex-col gap-2.5 rounded-2xl border border-slate-200/90 bg-card p-3 shadow-xs dark:border-slate-800 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex flex-1 flex-wrap items-center gap-2.5">
                {!isReadOnly && (
                  <button
                    type="button"
                    onClick={() => setIsAddDeptOpen(true)}
                    className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 sm:text-sm"
                  >
                    <Plus size={15} />
                    <span>Add Department</span>
                  </button>
                )}

                <div className="relative min-w-[200px] flex-1 sm:max-w-sm">
                  <Search
                    size={15}
                    className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted-foreground"
                  />
                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder="Search department, subcategory or item..."
                    aria-label="Search departments, subcategories and items"
                    className="h-9 w-full rounded-xl border border-input bg-background pr-3 pl-9 text-xs text-foreground outline-none focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20 sm:text-sm"
                  />
                </div>
              </div>

              <div className="flex shrink-0 flex-wrap items-center gap-2">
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

                <button
                  type="button"
                  onClick={() => setIsSummaryCollapsed((prev) => !prev)}
                  aria-label={
                    isSummaryCollapsed
                      ? "Show summary panel"
                      : "Collapse summary panel"
                  }
                  className="hidden h-9 items-center gap-1.5 rounded-xl border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent lg:inline-flex"
                >
                  {isSummaryCollapsed ? (
                    <>
                      <PanelRightOpen
                        size={14}
                        className="text-blue-600 dark:text-blue-400"
                      />
                      <span>Show Summary</span>
                    </>
                  ) : (
                    <>
                      <PanelRightClose size={14} />
                      <span>Hide Summary</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Department Hierarchy List */}
            {departments.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center shadow-xs">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400">
                  <Layers size={22} />
                </div>
                <h2 className="mt-4 text-base font-semibold text-foreground">
                  No departments added to Day {day.day_number}
                </h2>
                <p className="mt-1.5 text-sm text-muted-foreground">
                  Add a built-in or custom department to start building daily cost estimates.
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
                <Search size={22} className="mx-auto text-muted-foreground" />
                <h2 className="mt-3 text-base font-semibold text-foreground">
                  No matching departments, subcategories, or items
                </h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  No estimates on Day {day.day_number} matched &ldquo;{searchQuery.trim()}&rdquo;.
                </p>
                <button
                  type="button"
                  onClick={() => setSearchQuery("")}
                  className="mt-4 inline-flex h-9 items-center rounded-xl border border-border bg-background px-4 text-xs font-medium hover:bg-accent"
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
                    dayNumber={day.day_number}
                    scheduleDays={scheduleDays}
                    isExpanded={isDeptExpanded(dept.id, idx)}
                    isSelected={
                      activeDepartment &&
                      Number(dept.id) === Number(activeDepartment.id)
                    }
                    expandAllSignal={expandAllSignal}
                    searchQuery={searchQuery}
                    isReadOnly={isReadOnly}
                    isExternalAddItemOpen={
                      Number(externalAddItemDeptId) === Number(dept.id)
                    }
                    onCloseExternalAddItem={() => setExternalAddItemDeptId(null)}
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
                      setSelectedDeptId(id);
                      setEditingNotes(null);
                    }}
                    onOpenSharedCosts={() => setIsSharedCostsOpen(true)}
                    onOpenAddProductionEstimate={(deptSummary) => {
                      setPeriodDefaultDept(deptSummary);
                      setIsPeriodCreateOpen(true);
                    }}
                    onNotify={(msg) => setToast(msg)}
                    onEstimateLoaded={handleEstimateLoaded}
                  />
                ))}
              </div>
            )}

            {/* Day Estimated Total Bar */}
            <div className="flex items-center justify-between rounded-2xl border border-blue-500/25 bg-blue-500/[0.06] px-5 py-3.5 shadow-xs">
              <span className="text-sm font-bold text-blue-700 dark:text-blue-300 sm:text-base">
                Day {day.day_number} – Estimated Total
              </span>

              <span className="text-lg font-bold tracking-tight tabular-nums text-blue-700 dark:text-blue-300 sm:text-xl">
                {formatScheduleInr(day.daily_estimated_total)}
              </span>
            </div>

            {/* Production Period & One-Time Estimates Panel */}
            <PeriodCostsSection
              productionId={productionId}
              scheduleId={scheduleId}
              dayId={dayId}
              scheduleName={day.schedule_name}
              scheduleDays={scheduleDays}
              periodCostsTotal={schedule?.period_costs_total}
              isReadOnly={isReadOnly}
              defaultDeptSummary={periodDefaultDept || activeDepartment}
              externalCreateOpen={isPeriodCreateOpen}
              onCloseExternalCreate={() => setIsPeriodCreateOpen(false)}
              onNotify={(msg) => setToast(msg)}
            />
          </main>

          {/* RIGHT SUMMARY & QUICK ACTIONS RAIL */}
          {!isSummaryCollapsed && (
          <aside className="space-y-3.5">
            {/* Schedule Summary */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-3.5 shadow-xs dark:border-slate-800">
              <h2 className="truncate text-xs font-semibold text-foreground sm:text-sm">
                {day.schedule_name} Summary
              </h2>

              <div className="mt-2.5 space-y-2 text-[11px] sm:text-xs">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="truncate text-muted-foreground">
                    Days ({scheduleDays.length})
                  </span>
                  <span className="shrink-0 font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(shootingDaysTotalNum)}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-1.5">
                  <span className="truncate text-muted-foreground">
                    Period / One-time
                  </span>
                  <span className="shrink-0 font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(periodCostsTotalNum)}
                  </span>
                </div>

                <div
                  className="flex items-center justify-between gap-1.5"
                  title="Informational package total; already included via Shooting Day allocations"
                >
                  <span className="truncate text-muted-foreground">
                    Shared (Package)
                  </span>
                  <span className="shrink-0 font-medium tabular-nums text-muted-foreground">
                    {formatScheduleInr(sharedPackageTotal)}
                  </span>
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between gap-1.5 rounded-xl border border-blue-500/25 bg-blue-500/[0.08] px-3 py-2">
                <span className="text-xs font-semibold text-foreground">
                  Schedule Total
                </span>
                <span className="text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                  {formatScheduleInr(scheduleOverallTotal)}
                </span>
              </div>
            </section>

            {/* Day Summary */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-3.5 shadow-xs dark:border-slate-800">
              <div className="flex items-center justify-between gap-1.5">
                <h2 className="text-xs font-semibold text-foreground sm:text-sm">
                  Day {day.day_number} Summary
                </h2>
                <span
                  className={`inline-flex items-center rounded-full border px-1.5 py-0.5 text-[10px] font-semibold ${dayStatusMeta.badgeClass}`}
                >
                  {dayStatusMeta.label}
                </span>
              </div>

              <div className="mt-2.5 space-y-1.5 text-[11px] sm:text-xs">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="truncate text-muted-foreground">
                    Direct Items
                  </span>
                  <span className="shrink-0 font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(dayDirectItemsTotal)}
                  </span>
                </div>
                <div className="flex items-center justify-between gap-1.5">
                  <span className="truncate text-muted-foreground">
                    Shared Splits
                  </span>
                  <span className="shrink-0 font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(daySharedAllocTotal)}
                  </span>
                </div>
              </div>

              <div className="mt-3 flex items-center justify-between gap-1.5 rounded-xl border border-blue-500/25 bg-blue-500/[0.08] px-3 py-2">
                <span className="text-xs font-semibold text-foreground">
                  Day {day.day_number} Total
                </span>
                <span className="text-sm font-bold tabular-nums text-blue-700 dark:text-blue-300">
                  {formatScheduleInr(dayTotalNum)}
                </span>
              </div>
            </section>

            {/* Quick Actions */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-3.5 shadow-xs dark:border-slate-800">
              <div className="flex items-center gap-1.5">
                <Zap size={14} className="text-blue-600 dark:text-blue-400" />
                <h2 className="text-xs font-semibold text-foreground sm:text-sm">
                  Quick Actions
                </h2>
              </div>

              <div className="mt-2.5 space-y-1.5">
                {!isReadOnly && (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        if (!activeDepartment) {
                          setIsAddDeptOpen(true);
                        } else {
                          setExpandedMap((prev) => ({
                            ...prev,
                            [activeDepartment.id]: true,
                          }));
                          setExternalAddItemDeptId(activeDepartment.id);
                        }
                      }}
                      className="flex w-full items-center gap-2 rounded-xl border border-border bg-background px-2.5 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-accent"
                    >
                      <Plus
                        size={13}
                        className="shrink-0 text-blue-600 dark:text-blue-400"
                      />
                      <span className="truncate">Add Estimate Item</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setPeriodDefaultDept(activeDepartment);
                        setIsPeriodCreateOpen(true);
                      }}
                      className="flex w-full items-center gap-2 rounded-xl border border-border bg-background px-2.5 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-accent"
                    >
                      <Layers
                        size={13}
                        className="shrink-0 text-blue-600 dark:text-blue-400"
                      />
                      <span className="truncate">Add Period Cost</span>
                    </button>
                  </>
                )}

                <button
                  type="button"
                  onClick={() => setIsSharedCostsOpen(true)}
                  className="flex w-full items-center justify-between gap-1.5 rounded-xl border border-border bg-background px-2.5 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-accent"
                >
                  <span className="inline-flex min-w-0 items-center gap-2">
                    <Link2
                      size={13}
                      className="shrink-0 text-blue-600 dark:text-blue-400"
                    />
                    <span className="truncate">Shared Costs</span>
                  </span>
                  {sharedCosts.length > 0 && (
                    <span className="shrink-0 rounded-full bg-blue-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                      {sharedCosts.length}
                    </span>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setIsRevisionsOpen(true)}
                  className="flex w-full items-center justify-between gap-1.5 rounded-xl border border-border bg-background px-2.5 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-accent"
                >
                  <span className="inline-flex min-w-0 items-center gap-2">
                    <History
                      size={13}
                      className="shrink-0 text-blue-600 dark:text-blue-400"
                    />
                    <span className="truncate">Revisions</span>
                  </span>
                  <span className="shrink-0 rounded-full bg-slate-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-foreground">
                    {allRevisions.length}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => navigate(`/schedule/${scheduleId}`)}
                  className="flex w-full items-center gap-2 rounded-xl border border-border bg-background px-2.5 py-2 text-left text-xs font-medium text-foreground transition-colors hover:bg-accent"
                >
                  <BarChart3
                    size={13}
                    className="shrink-0 text-blue-600 dark:text-blue-400"
                  />
                  <span className="truncate">Schedule Summary</span>
                </button>
              </div>
            </section>

            {/* Department Notes */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-3.5 shadow-xs dark:border-slate-800">
              <div className="flex items-center justify-between gap-1.5">
                <div className="flex items-center gap-1.5">
                  <FileText
                    size={14}
                    className="shrink-0 text-blue-600 dark:text-blue-400"
                  />
                  <h2 className="text-xs font-semibold text-foreground sm:text-sm">
                    Notes
                  </h2>
                </div>
                {activeNotesEstimate && (
                  <span className="truncate text-[11px] font-medium text-muted-foreground">
                    {activeNotesEstimate.name}
                  </span>
                )}
              </div>

              {!activeNotesEstimate ? (
                <p className="mt-2 text-xs text-muted-foreground">
                  Select a department to view or edit notes.
                </p>
              ) : editingNotes !== null ? (
                <div className="mt-2 space-y-2">
                  <textarea
                    rows={3}
                    disabled={isReadOnly || saveNotesMutation.isPending}
                    value={editingNotes}
                    onChange={(event) => setEditingNotes(event.target.value)}
                    aria-label="Department notes"
                    className="w-full rounded-xl border border-input bg-background p-2 text-xs text-foreground outline-none focus:border-blue-600 disabled:opacity-60"
                  />

                  <div className="flex justify-end gap-1.5">
                    <button
                      type="button"
                      disabled={saveNotesMutation.isPending}
                      onClick={() => setEditingNotes(null)}
                      className="h-7 rounded-lg border border-border px-2.5 text-xs font-medium disabled:opacity-50"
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
                      className="inline-flex h-7 items-center gap-1 rounded-lg bg-blue-600 px-2.5 text-xs font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {saveNotesMutation.isPending ? (
                        <Loader2 size={11} className="animate-spin" />
                      ) : (
                        <Save size={11} />
                      )}
                      <span>Save</span>
                    </button>
                  </div>
                </div>
              ) : (
                <div className="mt-2">
                  <p className="whitespace-pre-wrap text-xs text-muted-foreground">
                    {activeNotesEstimate.notes ||
                      "No notes recorded for this department."}
                  </p>

                  {!isReadOnly && (
                    <button
                      type="button"
                      onClick={() =>
                        setEditingNotes(activeNotesEstimate.notes || "")
                      }
                      className="mt-2 text-xs font-semibold text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Edit Department Notes
                    </button>
                  )}
                </div>
              )}
            </section>
          </aside>
          )}
        </div>
      )}

      {/* ==================================================== */}
      {/* TAB 2: PRODUCTION ESTIMATES (FULL VIEW) */}
      {/* ==================================================== */}
      {activeTab === "production_estimates" && (
        <PeriodCostsSection
          productionId={productionId}
          scheduleId={scheduleId}
          dayId={dayId}
          scheduleName={day.schedule_name}
          scheduleDays={scheduleDays}
          periodCostsTotal={schedule?.period_costs_total}
          isReadOnly={isReadOnly}
          expanded
          defaultDeptSummary={activeDepartment}
          onNotify={(msg) => setToast(msg)}
        />
      )}

      {/* ==================================================== */}
      {/* TAB 3: SHARED COSTS TAB */}
      {/* ==================================================== */}
      {activeTab === "shared_costs" && (
        <SharedCostsTabPanel
          productionId={productionId}
          scheduleId={scheduleId}
          isReadOnly={isReadOnly}
          onOpenSharedCostsModal={() => setIsSharedCostsOpen(true)}
        />
      )}

      {/* ==================================================== */}
      {/* TAB 4: REVISION HISTORY TAB */}
      {/* ==================================================== */}
      {activeTab === "revision_history" && (
        <RevisionHistoryTabPanel
          productionId={productionId}
          scheduleId={scheduleId}
          dayId={dayId}
          dayNumber={day.day_number}
        />
      )}

      {/* Modals */}
      <AddDayDepartmentModal
        isOpen={isAddDeptOpen}
        productionId={productionId}
        existingDepartments={departments}
        isSubmitting={addDeptMutation.isPending}
        onAddDepartment={handleAddDepartment}
        onClose={() => {
          if (!addDeptMutation.isPending) setIsAddDeptOpen(false);
        }}
      />

      <SharedCostsModal
        isOpen={isSharedCostsOpen}
        productionId={productionId}
        scheduleId={scheduleId}
        dayId={dayId}
        scheduleDays={scheduleDays}
        isReadOnly={isReadOnly}
        onNotify={(message) => {
          if (message && typeof message === "object" && message.type) {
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

      <ProductionToast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}

export default function DepartmentEstimateEditor() {
  const { scheduleId, dayId } = useParams();
  const { selectedProduction } = useOutletContext() || {};
  const { organization, loading: authLoading } = useAuth();
  const userRole = organization?.role || "";
  const [activeTab, setActiveTab] = useState("department_estimates");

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
            Select a production on the Dashboard first to edit estimates.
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
      activeTab={activeTab}
      setActiveTab={setActiveTab}
    />
  );
}
