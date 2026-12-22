import { useMemo, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";

import {
  AlertCircle,
  CalendarDays,
  Clapperboard,
  Lock,
  Plus,
  RefreshCw,
  Search,
} from "lucide-react";

import ConfirmDialog from "../../components/productions/shared/ConfirmDialog";
import ProductionToast from "../../components/productions/shared/ProductionToast";
import ScheduleCard from "../../components/schedules/ScheduleCard";
import ScheduleFormModal from "../../components/schedules/ScheduleFormModal";
import ScheduleSummaryCards from "../../components/schedules/ScheduleSummaryCards";

import { useAuth } from "../../context/AuthContext";

import {
  useCreateSchedule,
  useDeleteSchedule,
  useScheduleList,
  useUpdateSchedule,
} from "../../hooks/schedules/useSchedules";

import { extractApiErrorMessage } from "../../utils/productionUtils";

// =========================================
// STATUS FILTER OPTIONS
// =========================================

const STATUS_FILTER_OPTIONS = [
  { key: "ALL", label: "All" },
  { key: "ACTIVE", label: "Active" },
  { key: "PLANNED", label: "Planned" },
];

// =========================================
// SCHEDULE DASHBOARD CONTENT
// =========================================

function ScheduleDashboardContent({
  selectedProduction,
  userRole,
  authLoading,
}) {
  const navigate = useNavigate();
  const productionId = selectedProduction.id;

  // =========================================
  // ROLE PERMISSIONS
  // =========================================

  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";

  const canEditByRole =
    userRole === "OWNER" || userRole === "MANAGER";

  // =========================================
  // LOCAL STATE
  // =========================================

  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingSchedule, setEditingSchedule] = useState(null);

  const [confirmState, setConfirmState] = useState(null);
  const [toast, setToast] = useState(null);

  // =========================================
  // SCHEDULE QUERIES
  // =========================================

  const {
    data,
    isLoading,
    isFetching,
    error: queryError,
    refetch,
  } = useScheduleList(productionId);

  // =========================================
  // SCHEDULE MUTATIONS
  // =========================================

  const createMutation = useCreateSchedule(productionId);
  const updateMutation = useUpdateSchedule(productionId);
  const deleteMutation = useDeleteSchedule(productionId);

  // =========================================
  // SCHEDULE DATA
  // =========================================

  const schedules = useMemo(
    () => (Array.isArray(data?.schedules) ? data.schedules : []),
    [data]
  );

  const productionName =
    data?.production_name ||
    selectedProduction.name ||
    "Selected Production";

  const productionStatus =
    data?.production_status ||
    selectedProduction.status ||
    "";

  const isStatusReadOnly =
    Boolean(data?.is_read_only) ||
    productionStatus === "COMPLETED" ||
    productionStatus === "ARCHIVED";

  const isReadOnly = authLoading
    ? true
    : !canEditByRole || isStatusReadOnly;

  const loadErrorMessage = queryError
    ? extractApiErrorMessage(
        queryError,
        "Unable to load production schedules."
      )
    : "";

  // =========================================
  // SEARCH & FILTER
  // =========================================

  const filteredSchedules = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();

    return schedules.filter((item) => {
      if (statusFilter !== "ALL" && item.status !== statusFilter) {
        return false;
      }

      if (!q) return true;

      return `${item.name} ${item.notes || ""} ${item.status}`
        .toLowerCase()
        .includes(q);
    });
  }, [schedules, searchQuery, statusFilter]);

  // =========================================
  // OPEN CREATE / EDIT MODAL
  // =========================================

  const handleOpenCreate = () => {
    setEditingSchedule(null);
    setIsFormOpen(true);
  };

  const handleOpenEdit = (schedule) => {
    setEditingSchedule(schedule);
    setIsFormOpen(true);
  };

  // =========================================
  // CREATE / UPDATE SCHEDULE
  // =========================================

  const handleFormSubmit = async (payload) => {
    if (editingSchedule) {
      await updateMutation.mutateAsync({
        scheduleId: editingSchedule.id,
        payload,
      });

      setIsFormOpen(false);
      setEditingSchedule(null);

      setToast({
        type: "success",
        title: "Schedule updated",
        message: `"${payload.name}" was updated successfully.`,
      });
    } else {
      await createMutation.mutateAsync(payload);

      setIsFormOpen(false);

      setToast({
        type: "success",
        title: "Schedule created",
        message: `"${payload.name}" was created with ${payload.planned_days_count} shooting days.`,
      });
    }
  };

  // =========================================
  // DELETE SCHEDULE
  // =========================================

  const handleConfirmDelete = async () => {
    if (!confirmState) return;

    const schedule = confirmState.schedule;

    try {
      await deleteMutation.mutateAsync(schedule.id);

      setConfirmState(null);

      setToast({
        type: "success",
        title: "Schedule deleted",
        message: `"${schedule.name}" was deleted.`,
      });
    } catch (err) {
      setConfirmState(null);

      setToast({
        type: "error",
        title: "Unable to delete schedule",
        message: extractApiErrorMessage(
          err,
          "Unable to delete this schedule."
        ),
      });
    }
  };

  // =========================================
  // ACCESS RESTRICTION
  // =========================================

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
            Only Organization Owners, Managers, and Accountants can view
            production schedules.
          </p>
        </div>
      </div>
    );
  }

  // =========================================
  // DASHBOARD
  // =========================================

  return (
    <div className="mx-auto max-w-7xl space-y-6">

      {/* Page Header */}

      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">
            Schedule Dashboard
          </h1>

          <p className="mt-1 text-sm text-muted-foreground">
            Manage shooting schedules for{" "}
            <span className="font-medium text-foreground">
              {productionName}
            </span>
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => refetch()}
            disabled={isFetching}
            aria-label="Refresh schedules"
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-border bg-card text-foreground shadow-xs transition-colors hover:bg-accent disabled:opacity-50"
          >
            <RefreshCw
              size={15}
              className={isFetching ? "animate-spin" : ""}
            />
          </button>

          {!isReadOnly && (
            <button
              type="button"
              onClick={handleOpenCreate}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-violet-700"
            >
              <Plus size={16} />
              <span>Create Schedule</span>
            </button>
          )}
        </div>
      </header>

      {/* Read-Only Notice */}

      {!authLoading && isReadOnly && (
        <div className="flex items-center gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/[0.08] px-4 py-3 text-sm text-amber-800 dark:text-amber-300">
          <Lock size={16} className="shrink-0" />

          <span>
            {isStatusReadOnly
              ? `This production is ${productionStatus.toLowerCase()}. Schedules are read-only.`
              : "You have read-only access to schedules."}
          </span>
        </div>
      )}

      {/* Loading Skeleton */}

      {isLoading && !data && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {[1, 2, 3, 4].map((idx) => (
              <div
                key={idx}
                className="h-24 animate-pulse rounded-2xl border border-border bg-card"
              />
            ))}
          </div>

          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3">
            {[1, 2, 3].map((idx) => (
              <div
                key={idx}
                className="h-56 animate-pulse rounded-2xl border border-border bg-card"
              />
            ))}
          </div>
        </div>
      )}

      {/* Error State */}

      {!isLoading && loadErrorMessage && (
        <div className="rounded-2xl border border-destructive/30 bg-card p-6 shadow-xs">
          <div className="flex items-start gap-3">
            <AlertCircle
              size={20}
              className="mt-0.5 shrink-0 text-destructive"
            />

            <div>
              <h2 className="text-sm font-semibold text-destructive">
                Failed to load schedules
              </h2>

              <p className="mt-1 text-sm text-muted-foreground">
                {loadErrorMessage}
              </p>

              <button
                type="button"
                onClick={() => refetch()}
                className="mt-3 inline-flex h-8 items-center rounded-lg border border-border bg-background px-3 text-xs font-medium text-foreground hover:bg-accent"
              >
                Try Again
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Loaded Dashboard */}

      {data && (
        <>
          <ScheduleSummaryCards
            productionName={productionName}
            schedules={schedules}
          />

          {/* Search & Status Filter */}

          <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-xs lg:flex-row lg:items-center lg:justify-between">
            <div className="relative flex-1 lg:max-w-sm">
              <Search
                size={16}
                className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted-foreground"
              />

              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search schedules by name or notes..."
                className="h-9 w-full rounded-xl border border-input bg-background pr-3.5 pl-9 text-sm text-foreground outline-none transition-colors focus:border-violet-600 focus:ring-2 focus:ring-violet-600/20"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {STATUS_FILTER_OPTIONS.map((opt) => {
                const active = statusFilter === opt.key;

                return (
                  <button
                    key={opt.key}
                    type="button"
                    onClick={() => setStatusFilter(opt.key)}
                    className={`inline-flex h-8 items-center rounded-lg px-3 text-xs font-medium transition-colors ${
                      active
                        ? "bg-violet-600 text-white"
                        : "border border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground"
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Empty State / Schedule Cards */}

          {filteredSchedules.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center shadow-xs">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-violet-500/10 text-violet-600 dark:text-violet-400">
                <CalendarDays size={22} />
              </div>

              <h2 className="mt-4 text-base font-semibold text-foreground">
                {schedules.length === 0
                  ? "No schedules created yet"
                  : "No matching schedules"}
              </h2>

              <p className="mt-1.5 text-sm text-muted-foreground">
                {schedules.length === 0
                  ? `Create your first shooting schedule to plan days and estimate production costs for ${productionName}.`
                  : "Try adjusting your search query or status filter."}
              </p>

              {schedules.length === 0 && !isReadOnly ? (
                <button
                  type="button"
                  onClick={handleOpenCreate}
                  className="mt-5 inline-flex h-9 items-center gap-2 rounded-xl bg-violet-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-violet-700"
                >
                  <Plus size={15} />
                  <span>Create Schedule</span>
                </button>
              ) : (
                schedules.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      setSearchQuery("");
                      setStatusFilter("ALL");
                    }}
                    className="mt-4 inline-flex h-9 items-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground hover:bg-accent"
                  >
                    Clear Filters
                  </button>
                )
              )}
            </div>
          ) : (
            <section
              aria-label="Production schedules"
              className="grid grid-cols-1 gap-5 md:grid-cols-2 xl:grid-cols-3"
            >
              {filteredSchedules.map((schedule) => (
                <ScheduleCard
                  key={schedule.id}
                  schedule={schedule}
                  isReadOnly={isReadOnly}
                  onView={(item) => navigate(`/schedule/${item.id}`)}
                  onEdit={handleOpenEdit}
                  onDelete={(item) =>
                    setConfirmState({
                      action: "delete",
                      schedule: item,
                    })
                  }
                />
              ))}
            </section>
          )}
        </>
      )}

      {/* Create / Edit Modal */}

      <ScheduleFormModal
        isOpen={isFormOpen}
        schedule={editingSchedule}
        productionName={productionName}
        isSubmitting={
          createMutation.isPending || updateMutation.isPending
        }
        onSubmit={handleFormSubmit}
        onClose={() => {
          if (
            !createMutation.isPending &&
            !updateMutation.isPending
          ) {
            setIsFormOpen(false);
            setEditingSchedule(null);
          }
        }}
      />

      {/* Delete Confirmation */}

      <ConfirmDialog
        isOpen={Boolean(confirmState)}
        title="Delete Schedule?"
        description={
          `Delete "${confirmState?.schedule?.name}" permanently? ` +
          "Only empty Draft or Planned schedules without estimate records or revision history can be deleted."
        }
        confirmLabel="Delete Schedule"
        variant="danger"
        isProcessing={deleteMutation.isPending}
        onConfirm={handleConfirmDelete}
        onCancel={() => {
          if (!deleteMutation.isPending) {
            setConfirmState(null);
          }
        }}
      />

      {/* Toast Notification */}

      <ProductionToast
        toast={toast}
        onDismiss={() => setToast(null)}
      />
    </div>
  );
}

// =========================================
// SCHEDULE DASHBOARD PAGE
// =========================================

export default function ScheduleDashboard() {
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
            Select or create a production first using the top Production
            Switcher to manage its schedules.
          </p>

          <Link
            to="/productions"
            className="mt-5 inline-flex h-9 items-center justify-center rounded-xl bg-violet-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-violet-700"
          >
            Go to Productions
          </Link>
        </div>
      </div>
    );
  }

  return (
    <ScheduleDashboardContent
      key={selectedProduction.id}
      selectedProduction={selectedProduction}
      userRole={userRole}
      authLoading={authLoading}
    />
  );
}