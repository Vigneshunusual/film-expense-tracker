export default function ProductionStatCard({
  title,
  value,
  description,
  icon: Icon,
  accent,
}) {
  return (
    <div className="production-stat-card">
      <div className={`production-stat-icon ${accent || ""}`}>
        {Icon && <Icon size={21} />}
      </div>

      <div className="production-stat-content">
        <p className="production-stat-title">{title}</p>
        <h2>{value}</h2>
        <span>{description}</span>
      </div>
    </div>
  );
}