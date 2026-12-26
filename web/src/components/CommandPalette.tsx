import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

interface Command { id: string; label: string; run: () => void }

export function CommandPalette({ open, onClose, onSignOut }: { open: boolean; onClose: () => void; onSignOut: () => void }) {
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  const commands = useMemo<Command[]>(() => {
    const q = query.trim();
    const list: Command[] = [{ id: "employees", label: "Go to Employees", run: () => navigate("/employees") }];
    if (q) list.unshift({ id: "search", label: `Find employee “${q}”`, run: () => navigate(`/employees?q=${encodeURIComponent(q)}`) });
    list.push({ id: "signout", label: "Sign out", run: onSignOut });
    return q ? list.filter((c) => c.id === "search" || c.label.toLowerCase().includes(q.toLowerCase())) : list;
  }, [query, navigate, onSignOut]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActive(0);
      input.current?.focus();
    }
  }, [open]);

  if (!open) return null;

  const choose = (command: Command | undefined) => {
    if (!command) return;
    onClose();
    command.run();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-ink/40 px-4 pt-[18vh]" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-label="Command palette"
        className="w-full max-w-lg overflow-hidden rounded-panel border border-line bg-surface shadow-xl"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <input
          ref={input}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setActive(0);
          }}
          onKeyDown={(e) => {
            if (e.key === "Escape") onClose();
            else if (e.key === "ArrowDown") (e.preventDefault(), setActive((i) => Math.min(i + 1, commands.length - 1)));
            else if (e.key === "ArrowUp") (e.preventDefault(), setActive((i) => Math.max(i - 1, 0)));
            else if (e.key === "Enter") choose(commands[active]);
          }}
          placeholder="Search employees or jump to a page"
          aria-label="Command"
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-list"
          className="w-full border-b border-line px-4 py-3 text-base outline-none"
        />
        <ul id="palette-list" role="listbox" className="max-h-72 overflow-auto p-1">
          {commands.map((c, i) => (
            <li
              key={c.id}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onClick={() => choose(c)}
              className={`cursor-pointer rounded-control px-3 py-2 text-sm ${i === active ? "bg-paper" : ""}`}
            >
              {c.label}
            </li>
          ))}
          {commands.length === 0 && <li className="px-3 py-2 text-sm text-ink-soft">Nothing matches.</li>}
        </ul>
      </div>
    </div>
  );
}
