import { useEffect, useRef, useState } from "react";

import {
  Calendar,
  Film,
  IndianRupee,
  MoreVertical,
  Pencil,
  Trash2,
} from "lucide-react";

import {
  formatScheduleDateRange,
  formatScheduleInr,
  getScheduleStatusMeta,
} from "../../utils/scheduleUtils";

export default function ScheduleCard({
  schedule,
  isReadOnly = false,
  onView,
  onEdit,
  onDelete,
}) {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const menuRef = useRef(null);

  const statusMeta = getScheduleStatusMeta(schedule.status);

  const isCompleted = schedule.status === "COMPLETED";
  const canEdit = !isReadOnly && !isCompleted;
  const canDelete = !isReadOnly && schedule.status === "PLANNED";

  useEffect(() => {
    if (!isMenuOpen) return undefined;

    const handleOutside = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) {
        setIsMenuOpen(false);
      }
    };

    const handleEsc = (event) => {
      if (event.key === "Escape") {
        setIsMenuOpen(false);
      }
    };

    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleEsc);

    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleEsc);
    };
  }, [isMenuOpen]);

  const shootingDaysCount = Number(schedule.shooting_days_count || 0);
  const extensionDaysCount = Number(schedule.extension_days_count || 0);

  const daysLabel =
    extensionDaysCount > 0
      ? `${shootingDaysCount} Shooting Days (+${extensionDaysCount} ext)`
      : `${shootingDaysCount} Shooting ${
          shootingDaysCount === 1 ? "Day" : "Days"
        }`;

  return (
    <article className="group relative flex flex-col justify-between rounded-2xl border border-slate-200/90 border-t-4 border-t-blue-600 bg-card p-5 text-card-foreground shadow-xs transition-all hover:border-blue-500/40 hover:shadow-md dark:border-slate-800 dark:border-t-blue-500">
      <div>
        {/* Title & Status */}

        <div className="flex items-start justify-between gap-3">
          <h3
            className="line-clamp-2 text-base font-semibold tracking-tight text-foreground"
            title={schedule.name}
          >
            {schedule.name}
          </h3>

          <span
            className={`inline-flex shrink-0 items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${statusMeta.badgeClass}`}
          >
            {statusMeta.label}
          </span>
        </div>

        {/* Metadata Rows */}

        <div className="mt-4 space-y-2.5 text-sm">
          <div className="flex items-center gap-2.5 text-muted-foreground">
            <Calendar
              size={15}
              className="shrink-0 text-blue-600 dark:text-blue-400"
            />

            <span className="truncate">
              {formatScheduleDateRange(
                schedule.date_range_start,
                schedule.date_range_end
              )}
            </span>
          </div>

          <div className="flex items-center gap-2.5 text-muted-foreground">
            <Film
              size={15}
              className="shrink-0 text-blue-600 dark:text-blue-400"
            />

            <span>{daysLabel}</span>
          </div>

          <div className="flex items-start gap-2.5 pt-1">
            <IndianRupee
              size={16}
              className="mt-0.5 shrink-0 text-blue-600 dark:text-blue-400"
            />

            <div>
              <p className="text-lg font-bold leading-tight tracking-tight tabular-nums text-foreground">
                {formatScheduleInr(schedule.estimated_total)}
              </p>

              <p className="text-xs text-muted-foreground">
                Estimated Total
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Footer Actions */}

      <div className="mt-5 flex items-center justify-between gap-3 border-t border-border/70 pt-4">
        <button
          type="button"
          onClick={() => onView(schedule)}
          className="inline-flex h-9 flex-1 items-center justify-center rounded-xl border border-blue-500/30 bg-blue-500/[0.06] px-4 text-sm font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:border-blue-400/30 dark:text-blue-300 dark:hover:bg-blue-600 dark:hover:text-white"
        >
          View
        </button>

        {(canEdit || canDelete) && (
          <div className="relative" ref={menuRef}>
            <button
              type="button"
              aria-label={`More actions for ${schedule.name}`}
              aria-expanded={isMenuOpen}
              onClick={() => setIsMenuOpen((prev) => !prev)}
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-background text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            >
              <MoreVertical size={16} />
            </button>

            {isMenuOpen && (
              <div className="absolute right-0 bottom-full z-30 mb-2 w-48 rounded-xl border border-border bg-popover p-1.5 text-popover-foreground shadow-lg">
                {canEdit && (
                  <button
                    type="button"
                    onClick={() => {
                      setIsMenuOpen(false);
                      onEdit(schedule);
                    }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition-colors hover:bg-accent"
                  >
                    <Pencil size={14} />
                    <span>Edit Schedule</span>
                  </button>
                )}

                {canDelete && (
                  <button
                    type="button"
                    onClick={() => {
                      setIsMenuOpen(false);
                      onDelete(schedule);
                    }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-destructive transition-colors hover:bg-destructive/10"
                  >
                    <Trash2 size={14} />
                    <span>Delete Schedule</span>
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </article>
  );
}