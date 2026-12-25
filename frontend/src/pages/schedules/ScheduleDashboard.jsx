import { useMemo, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";

import {
  AlertCircle,
  CalendarDays,
  Clapperboard,
  Lock,
  Plus,
  Search,
} from "lucide-react";

import ConfirmDialog from "../../components/productions/shared/ConfirmDialog";
import ProductionToast from "../../components/productions/shared/ProductionToast";
import ScheduleCard from "../../components/schedules/ScheduleCard";
import ScheduleFormModal from "../../components/schedules/ScheduleFormModal";
import ScheduleRefreshButton from "../../components/schedules/ScheduleRefreshButton";
import ScheduleSummaryCards from "../../components/schedules/ScheduleSummaryCards";

import { useAuth } from "../../context/AuthContext";

import {
  useCreateSchedule,
  useDeleteSchedule,
  useScheduleList,
} from "../../hooks/schedules/useSchedules";

import { extractApiErrorMessage } from "../../utils/productionUtils";

const STATUS_FILTER_OPTIONS = [
  { key: "ALL", label: "All" },
  { key: "ACTIVE", label: "Active" },
  { key: "PLANNED", label: "Planned" },
];

function ScheduleDashboardContent({
  selectedProduction,
  userRole,
  authLoading,
}) {
  const navigate = useNavigate();
  const productionId = selectedProduction.id;

  // Role permissions

  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";

  const canEditByRole =
    userRole === "OWNER" || userRole === "MANAGER";

  // Local state

  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");

  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

  const [confirmState, setConfirmState] = useState(null);
  const [toast, setToast] = useState(null);

  // Schedule query

  const {
    data,
    isLoading,
    isFetching,
    error: queryError,
    refetch,
  } = useScheduleList(productionId);

  // Schedule mutations

  const createMutation = useCreateSchedule(productionId);
  const deleteMutation = useDeleteSchedule(productionId);

  // Schedule data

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

  // Search and filters

  const filteredSchedules = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();

    return schedules.filter((item) => {
      if (
        statusFilter !== "ALL" &&
        item.status !== statusFilter
      ) {
        return false;
      }

      if (!query) return true;

      return `${item.name} ${item.notes || ""} ${item.status}`
        .toLowerCase()
        .includes(query);
    });
  }, [schedules, searchQuery, statusFilter]);

  // Create schedule

  const handleOpenCreate = () => {
    setIsCreateModalOpen(true);
  };

  const handleCreateSchedule = async (payload) => {
    await createMutation.mutateAsync(payload);

    setIsCreateModalOpen(false);

    setToast({
      type: "success",
      title: "Schedule created",
      message: `"${payload.name}" was created with ${payload.planned_days_count} shooting days.`,
    });
  };

  // Delete schedule

  const handleConfirmDelete = async () => {
    if (!confirmState) return;

    const schedule = confirmState.schedule;

    // Frontend protection.
    // Backend also validates this independently.

    if (!schedule.can_delete) {
      return;
    }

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

  // Access restriction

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

  // Dashboard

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
          <ScheduleRefreshButton
            onRefresh={refetch}
            isFetching={isFetching}
            ariaLabel="Refresh schedules"
            onError={(err) =>
              setToast({
                type: "error",
                title: "Refresh failed",
                message: extractApiErrorMessage(
                  err,
                  "Unable to refresh schedules."
                ),
              })
            }
          />

          {!isReadOnly && (
            <button
              type="button"
              onClick={handleOpenCreate}
              className="inline-flex h-10 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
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
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {[1, 2, 3].map((idx) => (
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

          {/* Search and Status Filter */}

          <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-xs lg:flex-row lg:items-center lg:justify-between">
            <div className="relative flex-1 lg:max-w-sm">
              <Search
                size={16}
                className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-muted-foreground"
              />

              <input
                type="search"
                value={searchQuery}
                onChange={(event) =>
                  setSearchQuery(event.target.value)
                }
                placeholder="Search schedules by name or notes..."
                className="h-9 w-full rounded-xl border border-input bg-background pr-3.5 pl-9 text-sm text-foreground outline-none transition-colors focus:border-blue-600 focus:ring-2 focus:ring-blue-600/20"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {STATUS_FILTER_OPTIONS.map((option) => {
                const active = statusFilter === option.key;

                return (
                  <button
                    key={option.key}
                    type="button"
                    onClick={() => setStatusFilter(option.key)}
                    className={`inline-flex h-8 items-center rounded-lg px-3 text-xs font-medium transition-colors ${
                      active
                        ? "bg-blue-600 text-white"
                        : "border border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground"
                    }`}
                  >
                    {option.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Empty State / Schedule Cards */}

          {filteredSchedules.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-card p-10 text-center shadow-xs">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400">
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
                  className="mt-5 inline-flex h-9 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-blue-700"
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
                  onView={(item) =>
                    navigate(`/schedule/${item.id}`)
                  }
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

      {/* Create Schedule Modal */}

      <ScheduleFormModal
        isOpen={isCreateModalOpen}
        schedule={null}
        productionName={productionName}
        isSubmitting={createMutation.isPending}
        onSubmit={handleCreateSchedule}
        onClose={() => {
          if (!createMutation.isPending) {
            setIsCreateModalOpen(false);
          }
        }}
      />

      {/* Delete Confirmation */}

      <ConfirmDialog
        isOpen={Boolean(confirmState)}
        title="Delete Schedule?"
        description={
          confirmState?.schedule?.can_delete
            ? `Do you want to delete "${confirmState.schedule.name}" permanently? `
            : ` "${confirmState?.schedule?.name}" cannot be deleted because it contains estimate items, shared costs, revision history, or its status does not allow deletion.`
        }
        confirmLabel="Delete Schedule"
        variant="danger"
        isProcessing={deleteMutation.isPending}
        isConfirmDisabled={
          !confirmState?.schedule?.can_delete
        }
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
            Select or create a production first to manage its schedules.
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
    <ScheduleDashboardContent
      key={selectedProduction.id}
      selectedProduction={selectedProduction}
      userRole={userRole}
      authLoading={authLoading}
    />
  );
}