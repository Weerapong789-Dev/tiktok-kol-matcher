import { SEGMENTS } from "./FourRsBar";

export function FourRsLegend() {
  return (
    <div className="four-rs-legend">
      <span className="four-rs-legend-title">The 4 Rs:</span>
      {SEGMENTS.map(({ key, label }) => (
        <span key={key} className="four-rs-legend-item">
          <span className={`four-rs-legend-dot four-rs-${key}`} />
          {label}
        </span>
      ))}
    </div>
  );
}
