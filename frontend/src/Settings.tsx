import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { PARAMETERS, TAX_RATES, isEditable } from "./data";

export const RECOMMENDED_SETTINGS = Object.fromEntries(TAX_RATES.map((value, index) => ["tax" + index, value]));

interface Props {
  applied: Record<string, number>;
  onApply: (settings: Record<string, number>) => void;
  onClose: () => void;
}

export function Settings({ applied, onApply, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState(() => Object.fromEntries(Object.entries(applied).map(([key, value]) => [key, String(value)])));
  const [status, setStatus] = useState("");

  useEffect(() => {
    const element = dialog.current!;
    if (!element.open) element.showModal();
  }, []);

  function restore(keys: string[], scope: string) {
    setDraft(current => ({
      ...current,
      ...Object.fromEntries(keys.map(key => [key, String(RECOMMENDED_SETTINGS[key])])),
    }));
    setStatus(scope + "推荐值已填入，应用后生效。");
  }

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const rates = TAX_RATES.map((_, index) => Number(draft["tax" + index]));
    const invalidIndex = rates.findIndex((rate, index) => index > 0 && rate <= rates[index - 1]);
    if (invalidIndex !== -1) {
      setStatus("五档边际税率必须严格递增。");
      const input = event.currentTarget.querySelector<HTMLInputElement>("#tax" + invalidIndex);
      const group = input?.closest("details");
      if (group) group.open = true;
      input?.focus();
      return;
    }
    onApply(Object.fromEntries(rates.map((value, index) => ["tax" + index, value])));
    dialog.current?.close();
  }

  return (
    <dialog id="settings" ref={dialog} aria-labelledby="settings-title" onClose={onClose}>
      <form id="settings-form" onSubmit={apply} onInvalid={event => {
        if (event.target instanceof HTMLInputElement) {
          const group = event.target.closest("details");
          if (group) group.open = true;
        }
      }}>
        <header className="drawer-header">
          <div><h2 id="settings-title">专业设置</h2><p>模型参数与政策假设</p></div>
          <button className="button close" id="close-settings" type="button" aria-label="关闭专业设置" onClick={() => dialog.current?.close()}>×</button>
        </header>
        <div className="drawer-body">
          <p className="drawer-note">可编辑项用于记录课堂配置。图表结果仍由教学演示情景提供。</p>
          <div id="settings-groups">
            {PARAMETERS.map(category => {
              const keys = category.items.filter(isEditable).map(item => item.key);
              return (
                <details key={category.title}>
                  <summary>{category.title}</summary>
                  {category.items.map(item => (
                    <div className="parameter" key={item.key}>
                      {isEditable(item) ? (
                        <>
                          <label htmlFor={item.key}>{item.label}</label>
                          <div className="number-field">
                            <input id={item.key} type="number" min={item.min} max={item.max} step="any" required
                              aria-describedby={item.key + "-basis"} value={draft[item.key]}
                              onChange={event => setDraft({ ...draft, [item.key]: event.target.value })} />
                            {item.unit}
                          </div>
                          <p id={item.key + "-basis"}>推荐值 {item.value}{item.unit} · 可编辑。 {item.basis}</p>
                        </>
                      ) : <><strong>{item.label}</strong><output>{item.value}</output><p>只读 · {item.basis}</p></>}
                    </div>
                  ))}
                  {keys.length > 0 && <button className="button reset-group" type="button" onClick={() => restore(keys, "本组")}>恢复本组推荐值</button>}
                </details>
              );
            })}
          </div>
          <p id="settings-status" className="settings-status" role="status">{status}</p>
        </div>
        <footer className="drawer-footer">
          <button id="restore-all" className="button" type="button" onClick={() => restore(Object.keys(RECOMMENDED_SETTINGS), "全部")}>恢复全部推荐值</button>
          <button className="play" type="submit">应用设置</button>
        </footer>
      </form>
    </dialog>
  );
}
