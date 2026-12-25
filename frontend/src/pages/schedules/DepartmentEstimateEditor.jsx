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
  ChevronLeft,
  ChevronRight,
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
}) {
  const navigate = useNavigate();
  const productionId = selectedProduction.id;

  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";

  const canEditByRole = userRole === "OWNER" || userRole === "MANAGER";

  const [activeTab, setActiveTab] = useState("department_estimates");
  const [searchQuery, setSearchQuery] = useState("");
  const [showDeptSearch, setShowDeptSearch] = useState(false);

  const [loadedEstimates, setLoadedEstimates] = useState({});
  const [selectedDeptId, setSelectedDeptId] = useState(null);
  const [editingNotes, setEditingNotes] = useState(null);

  const [isAddDeptOpen, setIsAddDeptOpen] = useState(false);
  const [isSharedCostsOpen, setIsSharedCostsOpen] = useState(false);
  const [isRevisionsOpen, setIsRevisionsOpen] = useState(false);
  const [isPeriodCreateOpen, setIsPeriodCreateOpen] = useState(false);
  const [periodDefaultDept, setPeriodDefaultDept] = useState(null);
  const [addItemSignal, setAddItemSignal] = useState(0);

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
    if (filteredDepartments.length === 0) return null;
    const found = filteredDepartments.find(
      (dept) => Number(dept.id) === Number(selectedDeptId)
    );
    return found || filteredDepartments[0];
  }, [filteredDepartments, selectedDeptId]);

  const activeNotesEstimate = activeDepartment
    ? loadedEstimates[activeDepartment.id]
    : null;

  const hasNotesChanges =
    editingNotes !== null &&
    editingNotes.trim() !== (activeNotesEstimate?.notes || "").trim();

  // Summary figures (strictly avoiding shared-cost double counting)
  const daySharedAllocTotal = useMemo(() => {
    if (activeNotesEstimate) {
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
    }
    return 0;
  }, [activeNotesEstimate, loadedEstimates, dayId]);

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
    <div className="mx-auto max-w-[1440px] space-y-5">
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
                  navigate(`/schedule/${scheduleId}/days/${prevDay.id}/estimates`)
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
                  navigate(`/schedule/${scheduleId}/days/${nextDay.id}/estimates`)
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
        <div
          className="flex flex-wrap items-center gap-6"
          role="tablist"
        >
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
      {/* TAB 1: DEPARTMENT ESTIMATES 3-COLUMN WORKSPACE */}
      {/* ==================================================== */}
      {activeTab === "department_estimates" && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* LEFT RAIL: Departments (N) */}
          <aside className="lg:col-span-3">
            <div className="rounded-2xl border border-slate-200/90 bg-card p-4 shadow-xs dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-foreground">
                  Departments ({departments.length})
                </h2>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setShowDeptSearch((prev) => !prev)}
                    aria-label="Toggle department search"
                    className={`flex h-8 w-8 items-center justify-center rounded-lg border transition-colors ${
                      showDeptSearch || searchQuery
                        ? "border-blue-600 bg-blue-500/10 text-blue-600 dark:text-blue-400"
                        : "border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground"
                    }`}
                  >
                    <Search size={14} />
                  </button>

                  {!isReadOnly && (
                    <button
                      type="button"
                      onClick={() => setIsAddDeptOpen(true)}
                      aria-label="Add department to shooting day"
                      title="Add department to Day"
                      className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white shadow-xs transition-colors hover:bg-blue-700"
                    >
                      <Plus size={15} />
                    </button>
                  )}
                </div>
              </div>

              {(showDeptSearch || searchQuery) && (
                <div className="mt-3">
                  <input
                    type="search"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder="Filter dept, subcat, item..."
                    aria-label="Search departments, subcategories and items"
                    className="h-9 w-full rounded-xl border border-input bg-background px-3 text-xs text-foreground outline-none focus:border-blue-600"
                  />
                </div>
              )}

              <div className="mt-3 space-y-2">
                {departments.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-border p-4 text-center text-xs text-muted-foreground">
                    No departments added yet.
                  </p>
                ) : filteredDepartments.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border p-4 text-center">
                    <p className="text-xs font-medium text-foreground">
                      No matching departments, subcategories, or items
                    </p>
                    <button
                      type="button"
                      onClick={() => setSearchQuery("")}
                      className="mt-2 text-xs font-semibold text-blue-600 hover:underline dark:text-blue-400"
                    >
                      Clear Search
                    </button>
                  </div>
                ) : (
                  filteredDepartments.map((dept) => {
                    const isSelected =
                      activeDepartment &&
                      Number(dept.id) === Number(activeDepartment.id);
                    return (
                      <button
                        key={dept.id}
                        type="button"
                        onClick={() => {
                          setSelectedDeptId(dept.id);
                          setEditingNotes(null);
                        }}
                        className={`flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-left transition-colors ${
                          isSelected
                            ? "border-blue-600 bg-blue-500/12 text-foreground shadow-xs"
                            : "border-border bg-background/70 text-foreground hover:bg-accent"
                        }`}
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <Layers
                            size={14}
                            className={
                              isSelected
                                ? "shrink-0 text-blue-600 dark:text-blue-400"
                                : "shrink-0 text-muted-foreground"
                            }
                          />
                          <span className="truncate text-xs font-semibold">
                            {dept.name}
                          </span>
                        </span>

                        <span className="shrink-0 text-xs font-bold tabular-nums text-foreground">
                          {formatScheduleInr(dept.estimated_total)}
                        </span>
                      </button>
                    );
                  })
                )}
              </div>
            </div>
          </aside>

          {/* CENTER WORKSPACE */}
          <main className="space-y-5 lg:col-span-6">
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
            ) : !activeDepartment ? (
              <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center shadow-xs">
                <Search size={22} className="mx-auto text-muted-foreground" />
                <h2 className="mt-3 text-base font-semibold text-foreground">
                  No matching departments, subcategories, or items
                </h2>
                <p className="mt-1 text-xs text-muted-foreground">
                  No estimates matched &ldquo;{searchQuery.trim()}&rdquo;.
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
              <DayDepartmentEstimateCard
                key={activeDepartment.id}
                departmentSummary={activeDepartment}
                productionId={productionId}
                scheduleId={scheduleId}
                dayId={dayId}
                dayNumber={day.day_number}
                scheduleDays={scheduleDays}
                searchQuery={searchQuery}
                isReadOnly={isReadOnly}
                externalAddItemSignal={addItemSignal}
                onOpenSharedCosts={() => setIsSharedCostsOpen(true)}
                onOpenAddProductionEstimate={(deptSummary) => {
                  setPeriodDefaultDept(deptSummary);
                  setIsPeriodCreateOpen(true);
                }}
                onNotify={(msg) => setToast(msg)}
                onEstimateLoaded={handleEstimateLoaded}
              />
            )}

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
          <aside className="space-y-4 lg:col-span-3">
            {/* Schedule Summary */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-4 shadow-xs dark:border-slate-800">
              <h2 className="text-sm font-semibold text-foreground">
                {day.schedule_name} Summary
              </h2>

              <div className="mt-3 space-y-2.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Calendar size={13} />
                    <span>
                      Shooting Day Estimates ({scheduleDays.length} Day
                      {scheduleDays.length === 1 ? "" : "s"})
                    </span>
                  </span>
                  <span className="font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(shootingDaysTotalNum)}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Layers size={13} />
                    <span>Production Period / One-time</span>
                  </span>
                  <span className="font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(periodCostsTotalNum)}
                  </span>
                </div>

                <div
                  className="flex items-center justify-between gap-2"
                  title="Informational package total; already included via Shooting Day allocations"
                >
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Link2 size={13} />
                    <span>Shared Costs (Package)</span>
                  </span>
                  <span className="font-medium tabular-nums text-muted-foreground">
                    {formatScheduleInr(sharedPackageTotal)}
                  </span>
                </div>
              </div>

              <div className="mt-3.5 flex items-center justify-between rounded-xl border border-blue-500/25 bg-blue-500/[0.08] px-3.5 py-2.5">
                <span className="text-xs font-semibold text-foreground">
                  Schedule Total
                </span>
                <span className="text-base font-bold tabular-nums text-blue-700 dark:text-blue-300">
                  {formatScheduleInr(scheduleOverallTotal)}
                </span>
              </div>
            </section>

            {/* Day Summary */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-4 shadow-xs dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-foreground">
                  Day {day.day_number} Summary
                </h2>
                <span
                  className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${dayStatusMeta.badgeClass}`}
                >
                  {dayStatusMeta.label}
                </span>
              </div>

              <div className="mt-3 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">
                    Day {day.day_number} Estimates (Items)
                  </span>
                  <span className="font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(dayDirectItemsTotal)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">
                    Shared Cost Allocations
                  </span>
                  <span className="font-semibold tabular-nums text-foreground">
                    {formatScheduleInr(daySharedAllocTotal)}
                  </span>
                </div>
              </div>

              <div className="mt-3.5 flex items-center justify-between rounded-xl border border-blue-500/25 bg-blue-500/[0.08] px-3.5 py-2.5">
                <span className="text-xs font-semibold text-foreground">
                  Day {day.day_number} Total
                </span>
                <span className="text-base font-bold tabular-nums text-blue-700 dark:text-blue-300">
                  {formatScheduleInr(dayTotalNum)}
                </span>
              </div>
            </section>

            {/* Quick Actions */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-4 shadow-xs dark:border-slate-800">
              <div className="flex items-center gap-2">
                <Zap
                  size={15}
                  className="text-blue-600 dark:text-blue-400"
                />
                <h2 className="text-sm font-semibold text-foreground">
                  Quick Actions
                </h2>
              </div>

              <div className="mt-3 space-y-2">
                {!isReadOnly && (
                  <>
                    <button
                      type="button"
                      onClick={() => {
                        if (!activeDepartment) {
                          setIsAddDeptOpen(true);
                        } else {
                          setAddItemSignal((s) => s + 1);
                        }
                      }}
                      className="flex w-full items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-accent"
                    >
                      <Plus
                        size={14}
                        className="text-blue-600 dark:text-blue-400"
                      />
                      <span>Add Estimate Item</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setPeriodDefaultDept(activeDepartment);
                        setIsPeriodCreateOpen(true);
                      }}
                      className="flex w-full items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-accent"
                    >
                      <Layers
                        size={14}
                        className="text-blue-600 dark:text-blue-400"
                      />
                      <span>Add Production Estimate</span>
                    </button>
                  </>
                )}

                <button
                  type="button"
                  onClick={() => setIsSharedCostsOpen(true)}
                  className="flex w-full items-center justify-between rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-accent"
                >
                  <span className="inline-flex items-center gap-2">
                    <Link2
                      size={14}
                      className="text-blue-600 dark:text-blue-400"
                    />
                    <span>Manage Shared Costs</span>
                  </span>
                  {sharedCosts.length > 0 && (
                    <span className="rounded-full bg-blue-600 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                      {sharedCosts.length}
                    </span>
                  )}
                </button>

                <button
                  type="button"
                  onClick={() => setIsRevisionsOpen(true)}
                  className="flex w-full items-center justify-between rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-accent"
                >
                  <span className="inline-flex items-center gap-2">
                    <History
                      size={14}
                      className="text-blue-600 dark:text-blue-400"
                    />
                    <span>View Revision History</span>
                  </span>
                  <span className="rounded-full bg-slate-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-foreground">
                    {allRevisions.length}
                  </span>
                </button>

                <button
                  type="button"
                  onClick={() => navigate(`/schedule/${scheduleId}`)}
                  className="flex w-full items-center gap-2 rounded-xl border border-border bg-background px-3 py-2 text-xs font-medium text-foreground transition-colors hover:bg-accent"
                >
                  <BarChart3
                    size={14}
                    className="text-blue-600 dark:text-blue-400"
                  />
                  <span>View Schedule Summary</span>
                </button>
              </div>
            </section>

            {/* Department Notes */}
            <section className="rounded-2xl border border-slate-200/90 bg-card p-4 shadow-xs dark:border-slate-800">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FileText
                    size={15}
                    className="text-blue-600 dark:text-blue-400"
                  />
                  <h2 className="text-sm font-semibold text-foreground">
                    Department Notes
                  </h2>
                </div>
                {activeNotesEstimate && (
                  <span className="truncate text-[11px] font-medium text-muted-foreground">
                    {activeNotesEstimate.name}
                  </span>
                )}
              </div>

              {!activeNotesEstimate ? (
                <p className="mt-2.5 text-xs text-muted-foreground">
                  Select a department to view or edit its notes.
                </p>
              ) : editingNotes !== null ? (
                <div className="mt-2.5 space-y-2">
                  <textarea
                    rows={3}
                    disabled={isReadOnly || saveNotesMutation.isPending}
                    value={editingNotes}
                    onChange={(event) => setEditingNotes(event.target.value)}
                    aria-label="Department notes"
                    className="w-full rounded-xl border border-input bg-background p-2.5 text-xs text-foreground outline-none focus:border-blue-600 disabled:opacity-60"
                  />

                  <div className="flex justify-end gap-2">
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
                <div className="mt-2.5">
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
    />
  );
}
