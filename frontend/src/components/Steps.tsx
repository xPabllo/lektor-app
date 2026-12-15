import { Check } from "lucide-react";
const steps = [
  "Wgraj audio",
  "Transkrypcja",
  "Tłumaczenie",
  "Lektor",
  "Pobierz",
  "YouTube",
];
export function Steps({
  step,
  until,
  go,
  disabled,
}: {
  step: number;
  until: number;
  go: (n: number) => void;
  disabled: boolean;
}) {
  return (
    <nav aria-label="Etapy projektu">
      <ol className="steps">
        {steps.map((label, i) => (
          <li
            key={label}
            className={step === i ? "active" : i < until ? "passed" : ""}
          >
            <button
              onClick={() => go(i)}
              aria-current={step === i ? "step" : undefined}
              aria-label={label}
              disabled={disabled || i > until}
            >
              <span data-step={i + 1}>
                {i < until && i !== step ? (
                  <Check size={17} strokeWidth={2.5} />
                ) : (
                  i + 1
                )}
              </span>
              <strong>{label}</strong>
            </button>
          </li>
        ))}
      </ol>
    </nav>
  );
}
