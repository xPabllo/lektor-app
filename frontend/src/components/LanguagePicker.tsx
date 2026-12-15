import { Languages, Globe, ChevronDown } from "lucide-react";
import { languages } from "../api/client";

const labels: Record<string, string> = {
  nllb: "NLLB · lokalnie",
  deepl: "DeepL · online",
  openai: "OpenAI · online",
};

interface Props {
  providers: string[];
  provider: string;
  target: string;
  disabled: boolean;
  setTarget: (target: string) => void;
  setProvider: (provider: string) => void;
  translate: () => void;
}
export function LanguagePicker({
  providers,
  provider,
  target,
  disabled,
  setProvider,
  setTarget,
  translate,
}: Props) {
  return (
    <div className="translate">
      <div className="fields">
        <label>
          <span>
            <Languages />
            Język docelowy
          </span>
          <div className="select">
            <select
              value={target}
              onChange={(e) => setTarget(e.target.value)}
              disabled={disabled}
            >
              {languages.map(([code, name]) => (
                <option key={code} value={code}>
                  {name}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
        </label>
        <label>
          <span>
            <Globe />
            Dostawca tłumaczenia
          </span>
          <div className="select">
            <select
              value={provider}
              disabled={disabled}
              onChange={(e) => setProvider(e.target.value)}
            >
              {providers.map((p) => (
                <option key={p} value={p}>
                  {labels[p]}
                </option>
              ))}
            </select>
            <ChevronDown />
          </div>
        </label>
      </div>
      <button
        className="primary"
        disabled={!provider || disabled}
        onClick={translate}
      >
        <Languages size={18} />
        Tłumacz
      </button>
    </div>
  );
}
