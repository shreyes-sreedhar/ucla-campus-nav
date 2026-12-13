import { useState } from "react";
import { ApiError, checkSchedule } from "./api";
import type { ScheduleResponse, Status, Units } from "./types";

const EXAMPLE = `course,building,days,start,end
COM SCI 31,Boelter Hall,MWF,9:00,9:50
MATH 31B,Math Sciences,MWF,10:00,10:50
PHYSICS 1A,Knudsen Hall,MWF,11:00,11:50
HIST 1A,Royce Hall,TR,9:30,10:45
CHEM 14A,Young Hall,TR,10:55,12:15
LIFESCI 7A,Life Sciences Building,TR,12:20,1:35pm`;

const STATUS_TEXT: Record<Status, string> = {
  OK: "OK",
  TIGHT: "Tight",
  LATE: "Late",
  CONFLICT: "Overlap",
};

interface Props {
  accessible: boolean;
  units: Units;
  onShowRoute: (from: string, to: string) => void;
}

export default function SchedulePanel({ accessible, units, onShowRoute }: Props) {
  const [csv, setCsv] = useState(EXAMPLE);
  const [speed, setSpeed] = useState(3.1);
  const [buffer, setBuffer] = useState(2);
  const [result, setResult] = useState<ScheduleResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult(await checkSchedule({ csv, accessible, speed_mph: speed, buffer, units }));
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel" onSubmit={run}>
      <label htmlFor="csv">Classes (CSV: course, building, days, start, end)</label>
      <textarea id="csv" rows={7} value={csv} spellCheck={false} onChange={(e) => setCsv(e.target.value)} />
      <div className="row">
        <label>
          Speed (mph)
          <input type="number" min={0.5} max={10} step={0.1} value={speed}
            onChange={(e) => setSpeed(Number(e.target.value))} />
        </label>
        <label>
          Buffer (min)
          <input type="number" min={0} max={30} step={1} value={buffer}
            onChange={(e) => setBuffer(Number(e.target.value))} />
        </label>
      </div>
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "Checking…" : `Check schedule${accessible ? " (step-free)" : ""}`}
      </button>

      {error && <p className="error" role="alert">{error}</p>}

      {result && (
        <div className="schedule" aria-live="polite">
          {result.days.length === 0 && <p className="muted">No back-to-back classes found.</p>}
          {result.days.map((d) => (
            <section key={d.day}>
              <h3>{d.day}</h3>
              <ul>
                {d.transitions.map((t, i) => (
                  <li key={i}>
                    <button type="button" className="transition"
                      disabled={t.status === "CONFLICT" || t.before.building === t.after.building}
                      onClick={() => onShowRoute(t.before.building, t.after.building)}>
                      <span className={`badge ${t.status.toLowerCase()}`}>{STATUS_TEXT[t.status]}</span>
                      <span className="t-main">
                        {t.before.course} → {t.after.course}
                        <small>
                          {t.status === "CONFLICT"
                            ? `Classes overlap by ${Math.round(-t.gap_min)} min`
                            : t.distance_text
                              ? `${Math.round(t.walk_min)} min walk · ${t.gap_min} min gap · ${t.distance_text.split(" (")[0]}`
                              : `Same building · ${t.gap_min} min gap`}
                          {t.limited && " · stairs near a building"}
                        </small>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          ))}
          <p className="muted">Click a transition to see it on the map.</p>
        </div>
      )}
    </form>
  );
}
