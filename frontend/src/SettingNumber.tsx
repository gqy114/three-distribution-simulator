import { useState } from "react";

type Props = {
  id: string;
  value: number | undefined;
  unit: string;
  min: number;
  max: number;
  step: number;
  onChange: (value: number) => string | void;
  onEmpty?: () => string | void;
  onRestore?: () => string | void;
  description?: string;
  label: string;
  disabled?: boolean;
  required?: boolean;
  validate?: (value: number) => string | null;
  feedback?: string | null;
  feedbackTone?: "notice" | "warning" | "error";
};

export function SettingNumber({
  id,
  label,
  value,
  unit,
  min,
  max,
  step,
  onChange,
  onEmpty,
  onRestore,
  description,
  disabled,
  required = true,
  validate,
  feedback,
  feedbackTone = "notice",
}: Props) {
  const [invalid, setInvalid] = useState<{ text: string; reason: string } | null>(null);
  const range = min + "～" + max + " " + unit;

  return (
    <>
      <div className="setting-value">
        <div className="number-field">
          <input id={id} type="number" min={min} max={max} step={step || "any"} required={required} disabled={disabled}
            value={invalid?.text ?? value ?? ""} aria-invalid={!!invalid}
            aria-describedby={[description, invalid && id + "-error"].filter(Boolean).join(" ") || undefined}
            onChange={event => {
              const input = event.currentTarget;
              if (!required && input.value === "") {
                const reason = onEmpty?.();
                setInvalid(reason ? { text: "", reason } : null);
                return;
              }
              const customReason = validate?.(input.valueAsNumber);
              const reason = customReason ?? (input.validity.valid
                ? onChange(input.valueAsNumber)
                : "请输入合法数值，范围 " + range + (step > 1 ? "，步长 " + step : "") + "。");
              setInvalid(reason ? { text: input.value, reason } : null);
            }} />
          <span>{unit}</span>
        </div>
        {onRestore && <button type="button" className="button row-reset" aria-label={"恢复" + label + "默认值"} onClick={() => {
          const reason = onRestore();
          setInvalid(reason ? { text: String(value), reason } : null);
        }}>恢复此项默认</button>}
      </div>
      {invalid && <p id={id + "-error"} className="field-error" role="status">{invalid.reason}</p>}
      {!invalid && feedback && <p className="field-feedback" data-tone={feedbackTone} role={feedbackTone === "error" ? "alert" : "status"}>{feedback}</p>}
    </>
  );
}
