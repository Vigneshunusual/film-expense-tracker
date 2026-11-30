import {
  FolderKanban,
  Clapperboard,
  CalendarClock,
  CheckCircle2,
} from "lucide-react";

import ProductionStatCard from "./ProductionStatCard";

export default function ProductionStats({ stats }) {
  const cards = [
    {
      title: "Total Productions",
      value: stats.total,
      description: "All productions",
      icon: FolderKanban,
      accent: "blue",
    },
    {
      title: "Active Productions",
      value: stats.active,
      description: "Currently in progress",
      icon: Clapperboard,
      accent: "green",
    },
    {
      title: "Planned Productions",
      value: stats.planned,
      description: "Waiting to start",
      icon: CalendarClock,
      accent: "orange",
    },
    {
      title: "Completed Productions",
      value: stats.completed,
      description: "Successfully completed",
      icon: CheckCircle2,
      accent: "purple",
    },
  ];

  return (
    <div className="production-stats-grid">
      {cards.map((card) => (
        <ProductionStatCard key={card.title} {...card} />
      ))}
    </div>
  );
}