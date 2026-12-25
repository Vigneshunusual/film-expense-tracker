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
  Clock,
  Film,
  History,
  Info,
  Layers,
  Lock,
  MapPin,
  Pencil,
  Users,
  Video,
} from "lucide-react";

import ProductionToast from "../../components/productions/shared/ProductionToast";
import EditShootingDayModal from "../../components/schedules/EditShootingDayModal";
import ScheduleRefreshButton from "../../components/schedules/ScheduleRefreshButton";
import ScheduleRevisionsModal from "../../components/schedules/ScheduleRevisionsModal";
import {
  ArtistsEditorModal,
  CallSheetEditorModal,
  EquipmentEditorModal,
  LocationsEditorModal,
  ScenesEditorModal,
} from "../../components/schedules/ShootingInfoModals";
import { useAuth } from "../../context/AuthContext";
import {
  useScheduleDetail,
  useShootingDayDetail,
  useUpdateShootingDay,
  useUpdateShootingDayInfo,
} from "../../hooks/schedules/useSchedules";
import { extractApiErrorMessage } from "../../utils/productionUtils";
import {
  formatScheduleDateWithWeekday,
  formatScheduleInr,
  getShootingDayStatusMeta,
} from "../../utils/scheduleUtils";

function ShootingDayOverviewContent({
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

  const canEditByRole =
    userRole === "OWNER" || userRole === "MANAGER";

  const [activeEditor, setActiveEditor] = useState(null);
  const [infoVersion, setInfoVersion] = useState(0);
  const [isEditDayOpen, setIsEditDayOpen] = useState(false);
  const [isRevisionsOpen, setIsRevisionsOpen] = useState(false);
  const [toast, setToast] = useState(null);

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
  } = useShootingDayDetail(productionId, scheduleId, dayId);

  const updateDayMutation = useUpdateShootingDay(
    productionId,
    scheduleId
  );

  const updateInfoMutation = useUpdateShootingDayInfo(
    productionId,
    scheduleId,
    dayId
  );

  // Corrected: use nullish coalescing for the schedule day count.
  const totalScheduleDays =
    schedule?.shooting_days_count ?? "—";

  const isCompletedSchedule =
    day?.schedule_status === "COMPLETED";

  const isStatusReadOnly =
    Boolean(day?.is_read_only) ||
    day?.production_status === "COMPLETED" ||
    day?.production_status === "ARCHIVED" ||
    isCompletedSchedule;

  const isReadOnly = authLoading
    ? true
    : !canEditByRole || isStatusReadOnly;

  const estimateRoute =
    `/schedule/${scheduleId}/days/${dayId}/estimate`;

  const handleSaveShootingInfo = async (payload, label) => {
    await updateInfoMutation.mutateAsync(payload);

    setInfoVersion((v) => v + 1);
    setActiveEditor(null);

    setToast({
      type: "success",
      title: `${label} saved`,
      message: `Updated ${label.toLowerCase()} for Day ${day?.day_number}.`,
    });
  };

  const handleEditDaySubmit = async ({
    dayId: targetDayId,
    payload,
  }) => {
    await updateDayMutation.mutateAsync({
      dayId: targetDayId,
      payload,
    });

    setIsEditDayOpen(false);

    setToast({
      type: "success",
      title: `Day ${day?.day_number} updated`,
      message: "Shooting day details saved.",
    });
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
            shooting day details.
          </p>
        </div>
      </div>
    );
  }

  if (isLoading && !day) {
    return (
      <div className="mx-auto max-w-7xl space-y-5">
        <div className="h-28 animate-pulse rounded-2xl border border-border bg-card" />

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="h-80 animate-pulse rounded-2xl border border-border bg-card lg:col-span-2" />

          <div className="h-80 animate-pulse rounded-2xl border border-border bg-card" />
        </div>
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
              <h1 className="text-base font-semibold text-destructive">
                Unable to load shooting day
              </h1>

              <p className="mt-1 text-sm text-muted-foreground">
                {extractApiErrorMessage(
                  queryError,
                  "Shooting day not found in this schedule."
                )}
              </p>

              <div className="mt-4 flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() =>
                    navigate(`/schedule/${scheduleId}`)
                  }
                  className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-border bg-background px-3.5 text-sm font-medium text-foreground hover:bg-accent"
                >
                  <ArrowLeft size={15} />
                  <span>Back to Schedule</span>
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

  const dayStatusMeta = getShootingDayStatusMeta(day.status);

  const info = day.shooting_info || {};
  const callSheet = info.call_sheet || {};

  const scenes = Array.isArray(info.scenes)
    ? info.scenes
    : [];

  const artists = Array.isArray(info.artists)
    ? info.artists
    : [];

  const locations = Array.isArray(info.locations)
    ? info.locations
    : [];

  const equipment = Array.isArray(info.equipment_requirements)
    ? info.equipment_requirements
    : [];

  const departments = Array.isArray(day.departments)
    ? day.departments
    : [];

  const totalSubcategories = departments.reduce(
    (sum, d) => sum + Number(d.subcategory_count || 0),
    0
  );

  const totalItems = departments.reduce(
    (sum, d) => sum + Number(d.item_count || 0),
    0
  );

  const primaryLocation =
    locations[0]?.location_name || "Not set";

  const shootingInfoCards = [
    {
      key: "call_sheet",
      title: "Call Sheet",
      description:
        "Create and manage the call sheet for this shooting day.",
      icon: Calendar,
      pill:
        callSheet.call_time_label ||
        "Click to set call time & notes",
    },
    {
      key: "scenes",
      title: `Scenes (${scenes.length})`,
      description:
        "Add and manage scenes planned for this day.",
      icon: Film,
      pill:
        scenes.length > 0
          ? scenes
              .slice(0, 5)
              .map((s) => s.scene_number)
              .join(", ")
          : "No scenes added yet",
    },
    {
      key: "artists",
      title: `Artists (${artists.length})`,
      description:
        "Manage artist call times, requirements and notes.",
      icon: Users,
      pill:
        artists.length > 0
          ? artists
              .slice(0, 3)
              .map((a) => a.artist_name)
              .join(", ")
          : "No artists assigned yet",
    },
    {
      key: "locations",
      title: `Locations (${locations.length})`,
      description:
        "View and manage shooting locations and details.",
      icon: MapPin,
      pill:
        locations.length > 0
          ? locations
              .map((l) => l.location_name)
              .join(" • ")
          : "No locations added yet",
    },
    {
      key: "equipment",
      title: `Equipment Requirements (${equipment.length})`,
      description:
        "Manage equipment, quantity and special requirements.",
      icon: Video,
      pill:
        equipment.length > 0
          ? equipment
              .slice(0, 3)
              .map((e) => e.equipment_name)
              .join(", ")
          : "No equipment listed yet",
    },
  ];

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Breadcrumb */}
      <nav
        aria-label="Shooting day breadcrumb"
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

        <span className="font-semibold text-foreground">
          Day {day.day_number}
        </span>
      </nav>

      {/* Page Header */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <button
            type="button"
            onClick={() => navigate(`/schedule/${scheduleId}`)}
            aria-label="Back to schedule details"
            className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-border bg-card text-foreground transition-colors hover:bg-accent"
          >
            <ArrowLeft size={16} />
          </button>

          <div>
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Shooting Day Overview
            </h1>

            <p className="mt-0.5 text-sm text-muted-foreground">
              Manage call sheet, scenes, artists, locations, equipment and
              department estimates for this shooting day.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <ScheduleRefreshButton
            onRefresh={refetch}
            isFetching={isFetching}
            ariaLabel="Refresh shooting day"
            onError={(err) =>
              setToast({
                type: "error",
                title: "Refresh failed",
                message: extractApiErrorMessage(
                  err,
                  "Unable to refresh shooting day."
                ),
              })
            }
          />

          <button
            type="button"
            onClick={() => setIsRevisionsOpen(true)}
            className="inline-flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-card px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent dark:border-slate-700"
          >
            <History
              size={15}
              className="text-blue-600 dark:text-blue-400"
            />
            <span>View Revisions</span>
          </button>

          {!isReadOnly && (
            <button
              type="button"
              onClick={() => setIsEditDayOpen(true)}
              className="inline-flex h-10 items-center gap-2 rounded-xl border border-slate-200 bg-card px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent dark:border-slate-700"
            >
              <Pencil
                size={15}
                className="text-blue-600 dark:text-blue-400"
              />
              <span>Edit Day</span>
            </button>
          )}
        </div>
      </header>

      {/* Day Summary Strip Card */}
      <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5 lg:items-center">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <Calendar size={20} />
            </div>

            <div className="min-w-0">
              <p className="truncate font-bold text-foreground">
                {day.schedule_name} – Day {day.day_number}
              </p>

              <div className="mt-1 flex flex-wrap items-center gap-2">
                <span className="text-xs text-muted-foreground">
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

          <div className="flex items-center gap-2.5 lg:border-l lg:border-border lg:pl-4">
            <Calendar
              size={16}
              className="shrink-0 text-muted-foreground"
            />

            <div>
              <p className="text-xs text-muted-foreground">
                Day
              </p>

              <p className="text-sm font-semibold text-foreground">
                {day.day_number} of {totalScheduleDays}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 lg:border-l lg:border-border lg:pl-4">
            <Clock
              size={16}
              className="shrink-0 text-muted-foreground"
            />

            <div>
              <p className="text-xs text-muted-foreground">
                Call Time
              </p>

              <p className="truncate text-sm font-semibold text-foreground">
                {callSheet.call_time_label || "Not set"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 lg:border-l lg:border-border lg:pl-4">
            <MapPin
              size={16}
              className="shrink-0 text-muted-foreground"
            />

            <div className="min-w-0">
              <p className="text-xs text-muted-foreground">
                Primary Location
              </p>

              <p className="truncate text-sm font-semibold text-foreground">
                {primaryLocation}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 lg:border-l lg:border-border lg:pl-4">
            <Layers
              size={16}
              className="shrink-0 text-blue-600 dark:text-blue-400"
            />

            <div>
              <p className="text-xs text-muted-foreground">
                Day Total (Estimated)
              </p>

              <p className="text-lg font-bold tracking-tight tabular-nums text-foreground">
                {formatScheduleInr(day.daily_estimated_total)}
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Read-Only Banner */}
      {!authLoading && isReadOnly && (
        <div className="flex items-center gap-3 rounded-2xl border border-amber-500/30 bg-amber-500/[0.08] px-4 py-3 text-sm text-amber-800 dark:text-amber-300">
          <Lock size={16} className="shrink-0" />

          <span>
            This shooting day is in read-only mode. You can inspect shooting
            information and estimates, but edits are disabled.
          </span>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="border-b border-border">
        <div className="flex items-center gap-6" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected="true"
            className="inline-flex items-center gap-2 border-b-2 border-blue-600 pb-3 text-sm font-semibold text-blue-600 dark:border-blue-400 dark:text-blue-400"
          >
            <Info size={16} />
            <span>Shooting Information</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected="false"
            onClick={() => navigate(estimateRoute)}
            className="inline-flex items-center gap-2 border-b-2 border-transparent pb-3 text-sm font-semibold text-muted-foreground transition-colors hover:text-foreground"
          >
            <Layers size={16} />
            <span>Department Estimates</span>
          </button>
        </div>
      </div>

      {/* Main Split Content */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left: 5 Shooting Information Cards */}
        <section className="rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800 lg:col-span-2">
          <div className="mb-4 flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
              <Clapperboard size={18} />
            </div>

            <div>
              <h2 className="text-base font-semibold text-foreground">
                Shooting Information
              </h2>

              <p className="text-xs text-muted-foreground">
                Manage all shooting day details, from call sheet to equipment
                requirements.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {shootingInfoCards.map((card) => {
              const Icon = card.icon;

              return (
                <button
                  key={card.key}
                  type="button"
                  onClick={() => setActiveEditor(card.key)}
                  className="group flex flex-col justify-between rounded-2xl border border-slate-200/90 bg-background p-4 text-left transition-all hover:border-blue-500/45 hover:shadow-sm dark:border-slate-800"
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
                        <Icon size={17} />
                      </div>

                      <ChevronRight
                        size={16}
                        className="text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-blue-600 dark:group-hover:text-blue-400"
                      />
                    </div>

                    <h3 className="mt-3 text-sm font-semibold text-foreground">
                      {card.title}
                    </h3>

                    <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                      {card.description}
                    </p>
                  </div>

                  <div className="mt-3 rounded-lg bg-slate-500/8 px-2.5 py-1.5 text-xs font-medium text-blue-700 dark:bg-slate-800/70 dark:text-blue-300">
                    <span className="line-clamp-1">
                      {card.pill}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        {/* Right: Department Estimates Summary Card */}
        <aside className="flex flex-col justify-between rounded-2xl border border-slate-200/90 bg-card p-5 shadow-xs dark:border-slate-800">
          <div>
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-500/12 text-blue-600 dark:text-blue-400">
                <Layers size={18} />
              </div>

              <h2 className="text-base font-semibold text-foreground">
                Department Estimates
              </h2>
            </div>

            <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
              Manage department-wise estimates, subcategories and item-level
              costs for this shooting day.
            </p>

            <div className="mt-5 space-y-2.5 text-sm">
              <div className="flex items-center justify-between py-1">
                <span className="text-muted-foreground">
                  Total Departments
                </span>

                <span className="font-semibold tabular-nums text-foreground">
                  {departments.length}
                </span>
              </div>

              <div className="flex items-center justify-between py-1">
                <span className="text-muted-foreground">
                  Total Subcategories
                </span>

                <span className="font-semibold tabular-nums text-foreground">
                  {totalSubcategories}
                </span>
              </div>

              <div className="flex items-center justify-between py-1">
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

              <span className="text-lg font-bold tracking-tight tabular-nums text-blue-700 dark:text-blue-300">
                {formatScheduleInr(day.daily_estimated_total)}
              </span>
            </div>

            {departments.length > 0 && (
              <div className="mt-4 space-y-1.5 border-t border-border/70 pt-3 text-xs">
                {departments.slice(0, 4).map((dept) => (
                  <div
                    key={dept.id}
                    className="flex items-center justify-between text-muted-foreground"
                  >
                    <span className="truncate">
                      {dept.name}
                    </span>

                    <span className="font-medium tabular-nums text-foreground">
                      {formatScheduleInr(dept.estimated_total)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => navigate(estimateRoute)}
            className="mt-6 inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
          >
            <span>Open Department Estimates</span>
            <ArrowRight size={15} />
          </button>
        </aside>
      </div>

      {/* Shooting Information Modals */}
      <CallSheetEditorModal
        isOpen={activeEditor === "call_sheet"}
        dayNumber={day.day_number}
        initialCallSheet={callSheet}
        isReadOnly={isReadOnly}
        isSubmitting={updateInfoMutation.isPending}
        onSave={(payload) =>
          handleSaveShootingInfo(payload, "Call Sheet")
        }
        onClose={() => {
          if (!updateInfoMutation.isPending) {
            setActiveEditor(null);
          }
        }}
      />

      <ScenesEditorModal
        isOpen={activeEditor === "scenes"}
        dayNumber={day.day_number}
        initialScenes={scenes}
        locations={locations}
        version={infoVersion}
        isReadOnly={isReadOnly}
        isSubmitting={updateInfoMutation.isPending}
        onSave={(payload) =>
          handleSaveShootingInfo(payload, "Scenes")
        }
        onClose={() => {
          if (!updateInfoMutation.isPending) {
            setActiveEditor(null);
          }
        }}
      />

      <ArtistsEditorModal
        isOpen={activeEditor === "artists"}
        dayNumber={day.day_number}
        initialArtists={artists}
        version={infoVersion}
        isReadOnly={isReadOnly}
        isSubmitting={updateInfoMutation.isPending}
        onSave={(payload) =>
          handleSaveShootingInfo(payload, "Artists")
        }
        onClose={() => {
          if (!updateInfoMutation.isPending) {
            setActiveEditor(null);
          }
        }}
      />

      <LocationsEditorModal
        isOpen={activeEditor === "locations"}
        dayNumber={day.day_number}
        initialLocations={locations}
        version={infoVersion}
        isReadOnly={isReadOnly}
        isSubmitting={updateInfoMutation.isPending}
        onSave={(payload) =>
          handleSaveShootingInfo(payload, "Locations")
        }
        onClose={() => {
          if (!updateInfoMutation.isPending) {
            setActiveEditor(null);
          }
        }}
      />

      <EquipmentEditorModal
        isOpen={activeEditor === "equipment"}
        dayNumber={day.day_number}
        initialEquipment={equipment}
        version={infoVersion}
        isReadOnly={isReadOnly}
        isSubmitting={updateInfoMutation.isPending}
        onSave={(payload) =>
          handleSaveShootingInfo(
            payload,
            "Equipment Requirements"
          )
        }
        onClose={() => {
          if (!updateInfoMutation.isPending) {
            setActiveEditor(null);
          }
        }}
      />

      {/* Quick Edit Day Modal */}
      <EditShootingDayModal
        isOpen={isEditDayOpen}
        day={day}
        isSubmitting={updateDayMutation.isPending}
        onSubmit={handleEditDaySubmit}
        onClose={() => {
          if (!updateDayMutation.isPending) {
            setIsEditDayOpen(false);
          }
        }}
      />

      {/* Revision History Modal */}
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

export default function ShootingDayOverview() {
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
            Select a production on the Dashboard first to view shooting days.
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
    <ShootingDayOverviewContent
      key={`${selectedProduction.id}-${scheduleId}-${dayId}`}
      selectedProduction={selectedProduction}
      scheduleId={scheduleId}
      dayId={dayId}
      userRole={userRole}
      authLoading={authLoading}
    />
  );
}