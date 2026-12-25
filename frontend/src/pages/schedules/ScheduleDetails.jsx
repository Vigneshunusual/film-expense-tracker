import { useState } from "react";
import {
  Link,
  useNavigate,
  useOutletContext,
  useParams,
} from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Calendar,
  ChevronRight,
  Clapperboard,
  Lock,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";

import ProductionToast from "../../components/productions/shared/ProductionToast";
import AddExtensionDaysModal from "../../components/schedules/AddExtensionDaysModal";
import EditShootingDayModal from "../../components/schedules/EditShootingDayModal";
import ExtensionImpactModal from "../../components/schedules/ExtensionImpactModal";
import ScheduleFormModal from "../../components/schedules/ScheduleFormModal";
import ScheduleRefreshButton from "../../components/schedules/ScheduleRefreshButton";
import ScheduleSummaryTab from "../../components/schedules/ScheduleSummaryTab";
import { useAuth } from "../../context/AuthContext";
import {
  useAddExtensionDays,
  useDeleteShootingDay,
  usePeriodCosts,
  useScheduleDetail,
  useScheduleEstimateSummary,
  useSharedCosts,
  useUpdateSchedule,
  useUpdateShootingDay,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleDate,
  formatScheduleDateWithWeekday,
  formatScheduleInr,
  getScheduleStatusMeta,
  getShootingDayStatusMeta,
} from "../../utils/scheduleUtils";

function ScheduleDetailsContent({
  selectedProduction,
  scheduleId,
  userRole,
  authLoading,
}) {
  const navigate = useNavigate();
  const productionId = selectedProduction.id;

  const canViewByRole =
    userRole === "OWNER" ||
    userRole === "MANAGER" ||
    userRole === "ACCOUNTANT";

  const canEditByRole =
    userRole === "OWNER" || userRole === "MANAGER";

  const [activeTab, setActiveTab] = useState("days");
  const [isEditScheduleOpen, setIsEditScheduleOpen] = useState(false);
  const [isExtensionModalOpen, setIsExtensionModalOpen] = useState(false);
  const [extensionImpactState, setExtensionImpactState] = useState(null);
  const [editingDay, setEditingDay] = useState(null);
  const [deletingDay, setDeletingDay] = useState(null);
  const [toast, setToast] = useState(null);

  const {
    data: schedule,
    isLoading,
    isFetching,
    error: queryError,
    refetch,
  } = useScheduleDetail(productionId, scheduleId);

  const {
    data: estimateSummary,
    isLoading: isSummaryLoading,
    error: summaryError,
    refetch: refetchSummary,
  } = useScheduleEstimateSummary(productionId, scheduleId, {
    enabled: activeTab === "summary" && Boolean(schedule),
  });

  const { data: periodCosts = [] } = usePeriodCosts(
    productionId,
    scheduleId,
    { enabled: Boolean(schedule) }
  );

  const { data: sharedCosts = [] } = useSharedCosts(
    productionId,
    scheduleId,
    { enabled: activeTab === "summary" && Boolean(schedule) }
  );

  const updateScheduleMutation = useUpdateSchedule(productionId);

  const addExtensionMutation = useAddExtensionDays(
    productionId,
    scheduleId
  );

  const updateDayMutation = useUpdateShootingDay(
    productionId,
    scheduleId
  );

  const deleteDayMutation = useDeleteShootingDay(
    productionId,
    scheduleId
  );

  const productionStatus =
    schedule?.production_status || selectedProduction.status || "";

  const isCompletedSchedule = schedule?.status === "COMPLETED";

  const isStatusReadOnly =
    Boolean(schedule?.is_read_only) ||
    productionStatus === "COMPLETED" ||
    productionStatus === "ARCHIVED" ||
    isCompletedSchedule;

  const isReadOnly = authLoading
    ? true
    : !canEditByRole || isStatusReadOnly;

  const days = Array.isArray(schedule?.days) ? schedule.days : [];

  const nextDayNumber =
    days.length > 0
      ? Math.max(
          ...days.map((day) => Number(day.day_number || 0))
        ) + 1
      : 1;

  const handleEditScheduleSubmit = async (payload) => {
    await updateScheduleMutation.mutateAsync({
      scheduleId: Number(scheduleId),
      payload,
    });

    setIsEditScheduleOpen(false);

    setToast({
      type: "success",
      title: "Schedule updated",
      message: `"${payload.name}" was updated successfully.`,
    });
  };

  const handleAddExtensionDays = async (payload) => {
    const created = await addExtensionMutation.mutateAsync(payload);

    setIsExtensionModalOpen(false);

    const addedCount = Array.isArray(created)
      ? created.length
      : payload.count;

    const firstCreatedDayId =
      Array.isArray(created) && created[0]?.id ? created[0].id : null;

    setToast({
      type: "success",
      title: "Extension days added",
      message: `Added ${addedCount} extension shooting ${
        addedCount === 1 ? "day" : "days"
      }.`,
    });

    if (periodCosts.length > 0) {
      setExtensionImpactState({
        triggeredDayId: firstCreatedDayId,
        addedDaysCount: addedCount,
      });
    }
  };

  const handleUpdateShootingDay = async ({ dayId, payload }) => {
    const updated = await updateDayMutation.mutateAsync({
      dayId,
      payload,
    });

    setEditingDay(null);

    setToast({
      type: "success",
      title: `Day ${updated.day_number} updated`,
      message: "Shooting day details saved.",
    });
  };

  const handleDeleteShootingDay = async () => {
    if (!deletingDay || deleteDayMutation.isPending) {
      return;
    }

    const dayNumber = deletingDay.day_number;

    try {
      await deleteDayMutation.mutateAsync(deletingDay.id);

      setDeletingDay(null);

      setToast({
        type: "success",
        title: "Shooting day deleted",
        message: `Day ${dayNumber} was deleted successfully.`,
      });
    } catch (error) {
      setToast({
        type: "error",
        title: "Unable to delete shooting day",
        message: extractApiErrorMessage(
          error,
          "This shooting day cannot be deleted because it may contain estimates or financial history."
        ),
      });
    }
  };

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
            schedule details.
          </p>
        </div>
      </div>
    );
  }

  if (isLoading && !schedule) {
    return (
      <div className="mx-auto max-w-7xl space-y-5">
        <div className="h-28 animate-pulse rounded-2xl border border-border bg-card" />
        <div className="h-80 animate-pulse rounded-2xl border border-border bg-card" />
      </div>
    );
  }

  if (!isLoading && queryError && !schedule) {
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
                Unable to load schedule details
              </h1>

              <p className="mt-1 text-sm text-muted-foreground">
                {extractApiErrorMessage(
                  queryError,
                  "This schedule could not be found in the selected production."
                )}
              </p>

              <div className="mt-4 flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => navigate("/schedule")}
                  className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-background px-3.5 text-sm font-medium text-foreground hover:bg-accent"
                >
                  <ArrowLeft size={15} />
                  <span>Back to Schedules</span>
                </button>

                <button
                  type="button"
                  onClick={() => refetch()}
                  className="inline-flex h-9 items-center rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
                >
                  Try Again
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  if (!schedule) {
    return (
      <div className="mx-auto max-w-4xl py-8">
        <div className="rounded-2xl border border-border bg-card p-6 text-center shadow-xs">
          <AlertCircle
            size={24}
            className="mx-auto text-muted-foreground"
          />

          <h1 className="mt-3 text-base font-semibold text-foreground">
            Schedule Not Found
          </h1>

          <p className="mt-1 text-sm text-muted-foreground">
            The requested schedule could not be found.
          </p>

          <button
            type="button"
            onClick={() => navigate("/schedule")}
            className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white hover:bg-blue-700"
          >
            <ArrowLeft size={15} />
            Back to Schedules
          </button>
        </div>
      </div>
    );
  }

  const scheduleStatusMeta = getScheduleStatusMeta(schedule.status);

  const summaryErrorMessage = summaryError
    ? extractApiErrorMessage(
        summaryError,
        "Unable to load estimate summary."
      )
    : "";

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <nav
        aria-label="Schedule breadcrumb"
        className="flex items-center gap-1.5 text-sm text-muted-foreground"
      >
        <Link
          to="/schedule"
          className="font-medium transition-colors hover:text-blue-600 dark:hover:text-blue-400"
        >
          Schedule
        </Link>

        <ChevronRight size={15} />

        <span className="truncate font-semibold text-foreground">
          {schedule.name}
        </span>
      </nav>

      <header className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800 sm:p-6">
        <div className="space-y-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-bold tracking-tight text-foreground">
                {schedule.name}
              </h1>

              <span
                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${scheduleStatusMeta.badgeClass}`}
              >
                {scheduleStatusMeta.label}
              </span>
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2.5 sm:ml-auto">
              <ScheduleRefreshButton
                onRefresh={refetch}
                isFetching={isFetching}
                surface="background"
                ariaLabel="Refresh schedule details"
                onError={(err) =>
                  setToast({
                    type: "error",
                    title: "Refresh failed",
                    message: extractApiErrorMessage(
                      err,
                      "Unable to refresh schedule details."
                    ),
                  })
                }
              />

              {!isReadOnly && (
                <>
                  <button
                    type="button"
                    onClick={() => setIsEditScheduleOpen(true)}
                    className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-xl border border-slate-200 bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent dark:border-slate-700"
                  >
                    <Pencil
                      size={15}
                      className="text-blue-600 dark:text-blue-400"
                    />
                    <span>Edit Schedule</span>
                  </button>

                  {periodCosts.length > 0 &&
                    days.some((entry) => entry.is_extension) && (
                      <button
                        type="button"
                        onClick={() =>
                          setExtensionImpactState({
                            triggeredDayId: null,
                            addedDaysCount: 1,
                          })
                        }
                        className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-xl border border-slate-200 bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent dark:border-slate-700"
                      >
                        <Calendar
                          size={15}
                          className="text-blue-600 dark:text-blue-400"
                        />
                        <span>Extension Impact</span>
                      </button>
                    )}

                  <button
                    type="button"
                    onClick={() => setIsExtensionModalOpen(true)}
                    className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
                  >
                    <Plus size={16} />
                    <span>Add Extension Days</span>
                  </button>
                </>
              )}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-muted-foreground">
            <span className="font-medium text-foreground/85">
              {schedule.production_name}
            </span>

            <span aria-hidden="true">|</span>

            <span className="inline-flex items-center gap-1.5">
              <Calendar
                size={15}
                className="text-blue-600 dark:text-blue-400"
              />

              <span>
                Start Date:{" "}
                <strong className="font-medium text-foreground">
                  {formatScheduleDate(schedule.start_date, "Not set")}
                </strong>
              </span>
            </span>

            <span aria-hidden="true">|</span>

            <span>
              {schedule.shooting_days_count}{" "}
              {schedule.shooting_days_count === 1 ? "Day" : "Days"}

              {schedule.extension_days_count > 0
                ? ` (+${schedule.extension_days_count} ext)`
                : ""}
            </span>

            <span aria-hidden="true">|</span>

            <span>
              Estimated Total:{" "}
              <strong className="font-bold tabular-nums text-foreground">
                {formatScheduleInr(schedule.estimated_total)}
              </strong>
            </span>
          </div>
        </div>

        {schedule.notes && (
          <p className="mt-3 border-t border-border/70 pt-3 text-sm text-muted-foreground">
            {schedule.notes}
          </p>
        )}
      </header>

      {!authLoading && isReadOnly && (
        <div className="flex items-center gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/[0.08] px-4 py-3 text-sm text-amber-800 dark:text-amber-300">
          <Lock size={16} className="shrink-0" />

          <span>
            {isCompletedSchedule
              ? "This schedule is completed and read-only."
              : isStatusReadOnly
                ? `This schedule is read-only (${
                    schedule.status || productionStatus
                  }).`
                : "You have read-only access to this schedule."}
          </span>
        </div>
      )}

      <div className="border-b border-border">
        <div
          className="flex items-center gap-6"
          role="tablist"
          aria-label="Schedule sections"
        >
          <button
            type="button"
            role="tab"
            id="schedule-days-tab"
            aria-controls="schedule-days-panel"
            aria-selected={activeTab === "days"}
            onClick={() => setActiveTab("days")}
            className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
              activeTab === "days"
                ? "border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Shooting Days ({days.length})
          </button>

          <button
            type="button"
            role="tab"
            id="schedule-summary-tab"
            aria-controls="schedule-summary-panel"
            aria-selected={activeTab === "summary"}
            onClick={() => setActiveTab("summary")}
            className={`border-b-2 pb-3 text-sm font-semibold transition-colors ${
              activeTab === "summary"
                ? "border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400"
                : "border-transparent text-muted-foreground hover:text-foreground"
            }`}
          >
            Summary
          </button>
        </div>
      </div>

      {activeTab === "days" ? (
        <section
          id="schedule-days-panel"
          role="tabpanel"
          aria-labelledby="schedule-days-tab"
          className="overflow-hidden rounded-2xl border border-slate-200/90 bg-card shadow-xs dark:border-slate-800"
        >
          {days.length === 0 ? (
            <div className="px-6 py-14 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                <Calendar size={22} />
              </div>

              <h2 className="mt-4 text-base font-semibold text-foreground">
                No Shooting Days Yet
              </h2>

              <p className="mx-auto mt-1.5 max-w-md text-sm text-muted-foreground">
                There are no shooting days available in this schedule yet.
                Add extension days to continue planning.
              </p>

              {!isReadOnly && (
                <button
                  type="button"
                  onClick={() => setIsExtensionModalOpen(true)}
                  className="mt-5 inline-flex h-10 items-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-blue-700"
                >
                  <Plus size={16} />
                  Add Extension Days
                </button>
              )}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] table-fixed text-left text-sm">
                <colgroup>
                  <col className="w-[18%]" />
                  <col className="w-[22%]" />
                  <col className="w-[18%]" />
                  <col className="w-[20%]" />
                  <col className="w-[22%]" />
                </colgroup>

                <thead className="border-b border-border bg-slate-50/90 text-xs font-semibold uppercase tracking-wide text-muted-foreground dark:bg-slate-900/50">
                  <tr>
                    <th className="px-5 py-3.5 text-left">
                      Day
                    </th>

                    <th className="px-5 py-3.5 text-left">
                      Shooting Date
                    </th>

                    <th className="px-5 py-3.5 text-left">
                      Status
                    </th>

                    <th className="px-5 py-3.5 text-center">
                      Estimated Total
                    </th>

                    <th className="px-5 py-3.5 text-center">
                        <span className="relative left-10 inline-block">
                             Actions
                        </span>
                    </th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-border">
                  {days.map((day) => {
                    const dayStatusMeta = getShootingDayStatusMeta(
                      day.status
                    );

                    const dayEstimate = Number(day.estimated_total || 0);
                    const canDeleteDay =
                      Number.isFinite(dayEstimate) &&
                      dayEstimate === 0;

                    return (
                      <tr
                        key={day.id}
                        className="transition-colors hover:bg-accent/40"
                      >
                        <td className="px-5 py-3.5 text-left">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-foreground">
                              Day {day.day_number}
                            </span>

                            {day.is_extension && (
                              <span className="rounded-full border border-blue-500/25 bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-700 dark:text-blue-300">
                                Extension
                              </span>
                            )}
                          </div>

                          {day.department_count > 0 && (
                            <p className="mt-0.5 text-xs text-muted-foreground">
                              {day.department_count}{" "}
                              {day.department_count === 1
                                ? "department"
                                : "departments"}
                            </p>
                          )}
                        </td>

                        <td className="px-5 py-3.5 text-left text-muted-foreground">
                          {formatScheduleDateWithWeekday(
                            day.shoot_date,
                            "Date not scheduled"
                          )}
                        </td>

                        <td className="px-5 py-3.5 text-left">
                          <span
                            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${dayStatusMeta.badgeClass}`}
                          >
                            {dayStatusMeta.label}
                          </span>
                        </td>

                        <td className="px-5 py-3.5 text-center   font-semibold tabular-nums text-foreground">
                          {formatScheduleInr(day.estimated_total)}
                        </td>

                        <td className="px-5 py-3.5 text-right">
                          <div className="flex items-center justify-end gap-2 whitespace-nowrap">
                            {!isReadOnly && (
                              <button
                                type="button"
                                onClick={() => setEditingDay(day)}
                                aria-label={`Edit Day ${day.day_number}`}
                                title={`Edit Day ${day.day_number}`}
                                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-background text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
                              >
                                <Pencil size={14} />
                              </button>
                            )}

                            <button
                              type="button"
                              onClick={() =>
                                navigate(
                                  `/schedule/${schedule.id}/days/${day.id}`
                                )
                              }
                              className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-blue-500/30 bg-blue-500/[0.06] px-3 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:border-blue-400/30 dark:text-blue-300 dark:hover:bg-blue-600 dark:hover:text-white"
                            >
                              <span>Open</span>
                              <ArrowRight size={13} />
                            </button>

                            {!isReadOnly && (
                              <button
                                type="button"
                                onClick={() => setDeletingDay(day)}
                                disabled={
                                  !canDeleteDay ||
                                  deleteDayMutation.isPending
                                }
                                aria-label={`Delete Day ${day.day_number}`}
                                title={
                                  canDeleteDay
                                    ? `Delete Day ${day.day_number}`
                                    : "Only days with ₹0 estimated total can be deleted"
                                }
                                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-red-200 bg-background text-red-600 transition-colors hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-35 dark:border-red-900/60 dark:text-red-400 dark:hover:bg-red-950/40"
                              >
                                <Trash2 size={14} />
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <section
          id="schedule-summary-panel"
          role="tabpanel"
          aria-labelledby="schedule-summary-tab"
        >
          <ScheduleSummaryTab
            schedule={schedule}
            estimateSummary={estimateSummary}
            sharedCosts={sharedCosts}
            isLoading={isSummaryLoading}
            errorMessage={summaryErrorMessage}
            onRetry={() => refetchSummary()}
          />
        </section>
      )}

      {deletingDay && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 px-4 py-6 backdrop-blur-[2px]"
          role="presentation"
          onMouseDown={(event) => {
            if (
              event.target === event.currentTarget &&
              !deleteDayMutation.isPending
            ) {
              setDeletingDay(null);
            }
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-shooting-day-title"
            aria-describedby="delete-shooting-day-description"
            className="w-full max-w-md rounded-2xl border border-border bg-card p-6 shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-red-500/10 text-red-600 dark:text-red-400">
                  <Trash2 size={20} />
                </div>

                <div>
                  <h2
                    id="delete-shooting-day-title"
                    className="text-lg font-semibold text-foreground"
                  >
                    Delete Day {deletingDay.day_number}?
                  </h2>

                  <p className="mt-0.5 text-xs text-muted-foreground">
                    Permanently remove this shooting day
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setDeletingDay(null)}
                disabled={deleteDayMutation.isPending}
                aria-label="Close confirmation"
                className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground disabled:opacity-50"
              >
                <X size={18} />
              </button>
            </div>

            <p
              id="delete-shooting-day-description"
              className="mt-5 text-sm leading-6 text-muted-foreground"
            >
              Are you sure you want to delete Day{" "}
              {deletingDay.day_number}? This will permanently remove the
              shooting day and automatically renumber the remaining days..
            </p>

            <div className="mt-6 flex justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setDeletingDay(null)}
                disabled={deleteDayMutation.isPending}
                className="inline-flex h-10 items-center justify-center rounded-xl border border-border bg-background px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="button"
                onClick={handleDeleteShootingDay}
                disabled={deleteDayMutation.isPending}
                className="inline-flex h-10 items-center justify-center gap-2 rounded-xl bg-red-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-red-700 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {deleteDayMutation.isPending ? (
                  <>
                    <RefreshCw size={14} className="animate-spin" />
                    Deleting...
                  </>
                ) : (
                  <>
                    <Trash2 size={14} />
                    Delete Day
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}

      <ScheduleFormModal
        isOpen={isEditScheduleOpen}
        schedule={schedule}
        productionName={
          schedule.production_name || selectedProduction.name
        }
        isSubmitting={updateScheduleMutation.isPending}
        onSubmit={handleEditScheduleSubmit}
        onClose={() => {
          if (!updateScheduleMutation.isPending) {
            setIsEditScheduleOpen(false);
          }
        }}
      />

      <AddExtensionDaysModal
        isOpen={isExtensionModalOpen}
        scheduleName={schedule.name}
        existingDays={days}
        nextDayNumber={nextDayNumber}
        isSubmitting={addExtensionMutation.isPending}
        onSubmit={handleAddExtensionDays}
        onClose={() => {
          if (!addExtensionMutation.isPending) {
            setIsExtensionModalOpen(false);
          }
        }}
      />

      <EditShootingDayModal
        isOpen={Boolean(editingDay)}
        day={editingDay}
        isSubmitting={updateDayMutation.isPending}
        onSubmit={handleUpdateShootingDay}
        onClose={() => {
          if (!updateDayMutation.isPending) {
            setEditingDay(null);
          }
        }}
      />

      <ExtensionImpactModal
        isOpen={Boolean(extensionImpactState)}
        productionId={productionId}
        scheduleId={scheduleId}
        scheduleName={schedule.name}
        scheduleDays={days}
        periodCosts={periodCosts}
        defaultTriggeredDayId={extensionImpactState?.triggeredDayId ?? null}
        defaultAddedDaysCount={extensionImpactState?.addedDaysCount ?? 1}
        onNotify={(msg) => setToast(msg)}
        onClose={() => setExtensionImpactState(null)}
      />

      <ProductionToast
        toast={toast}
        onDismiss={() => setToast(null)}
      />
    </div>
  );
}

export default function ScheduleDetails() {
  const { scheduleId } = useParams();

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
            Select a production on the Dashboard first to view schedule details.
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
    <ScheduleDetailsContent
      key={`${selectedProduction.id}-${scheduleId}`}
      selectedProduction={selectedProduction}
      scheduleId={scheduleId}
      userRole={userRole}
      authLoading={authLoading}
    />
  );
}