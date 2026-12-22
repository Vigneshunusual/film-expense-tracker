import { Calendar, CalendarDays, CheckCircle2, PlayCircle } from "lucide-react";

export default function ScheduleSummaryCards({
  productionName = "Selected Production",
  schedules = [],
}) {
  const totalCount = schedules.length;

  const activeCount = schedules.filter(
    (s) => s.status === "ACTIVE"
  ).length;

  const plannedCount = schedules.filter(
    (s) => s.status === "PLANNED"
  ).length;

  const completedCount = schedules.filter(
    (s) => s.status === "COMPLETED"
  ).length;

  const cards = [
    {
      label: "Total Schedules",
      value: totalCount,
      subtitle: `All schedules for ${productionName}`,
      icon: Calendar,
      cardClass:
        "border-slate-200/80 border-l-4 border-l-blue-600 bg-blue-500/[0.04] dark:border-slate-700/70 dark:border-l-blue-500",
      iconWrapClass:
        "bg-blue-500/15 text-blue-600 dark:text-blue-400",
    },
    {
      label: "Active Schedules",
      value: activeCount,
      subtitle: "Currently in progress",
      icon: PlayCircle,
      cardClass:
        "border-l-4 border-l-emerald-500 border-emerald-500/20 bg-emerald-500/[0.05]",
      iconWrapClass:
        "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
    },
    {
      label: "Planned Schedules",
      value: plannedCount,
      subtitle: "Yet to start",
      icon: CalendarDays,
      cardClass:
        "border-slate-200/80 border-l-4 border-l-sky-500 bg-sky-500/[0.04] dark:border-slate-700/70 dark:border-l-sky-400",
      iconWrapClass:
        "bg-sky-500/15 text-sky-600 dark:text-sky-400",
    },
    {
      label: "Completed Schedules",
      value: completedCount,
      subtitle: "Finished shooting",
      icon: CheckCircle2,
      cardClass:
        "border-l-4 border-l-slate-400 border-border bg-slate-500/[0.04] dark:border-l-slate-500",
      iconWrapClass:
        "bg-slate-500/12 text-slate-600 dark:text-slate-400",
    },
  ];

  return (
    <section
      aria-label="Schedule summary cards"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
    >
      {cards.map((card) => {
        const Icon = card.icon;

        return (
          <div
            key={card.label}
            className={`flex items-center gap-3.5 rounded-2xl border px-5 py-4 shadow-xs ${card.cardClass}`}
          >
            <div
              className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full ${card.iconWrapClass}`}
            >
              <Icon size={20} />
            </div>

            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-foreground/85">
                {card.label}
              </p>

              <p className="mt-0.5 text-2xl font-bold tracking-tight tabular-nums text-foreground">
                {card.value}
              </p>

              <p className="mt-0.5 truncate text-xs text-muted-foreground">
                {card.subtitle}
              </p>
            </div>
          </div>
        );
      })}
    </section>
  );
}