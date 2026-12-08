import type { ReactNode } from "react";

export interface TopBarProps {
  isDemoMode: boolean;
  canUndo: boolean;
  isMutating: boolean;
  personCount: number;
  warningCount: number;
  searchSlot?: ReactNode;
  onUndo: () => Promise<void>;
  onAddPerson: () => void;
  onExportJson: () => Promise<void>;
  onOpenImport: () => void;
  onToggleDemoMode: () => void;
}

export function TopBar({
  isDemoMode,
  canUndo,
  isMutating,
  personCount,
  warningCount,
  searchSlot,
  onUndo,
  onAddPerson,
  onExportJson,
  onOpenImport,
  onToggleDemoMode,
}: TopBarProps) {
  const mutatingOrDemo = isDemoMode || isMutating;

  return (
    <header className="ft-top-bar" aria-label="Workspace Toolbar">
      <div className="ft-top-bar-brand">
        <h1>FamilyTree</h1>
        <span className="ft-top-bar-meta">
          {personCount} {personCount === 1 ? "person" : "people"}
          {warningCount > 0 ? ` · ${warningCount} warning${warningCount === 1 ? "" : "s"}` : ""}
        </span>
      </div>

      {searchSlot ? <div className="ft-top-bar-search">{searchSlot}</div> : null}

      <div className="ft-top-bar-actions">
        <button
          type="button"
          disabled={!canUndo || mutatingOrDemo}
          onClick={() => void onUndo()}
        >
          Undo
        </button>
        <button
          type="button"
          disabled={mutatingOrDemo}
          onClick={onAddPerson}
        >
          + Add Person
        </button>
        <button
          type="button"
          disabled={mutatingOrDemo}
          onClick={() => void onExportJson()}
        >
          Export JSON
        </button>
        <button
          type="button"
          disabled={mutatingOrDemo}
          onClick={onOpenImport}
        >
          Import JSON
        </button>
        <button
          type="button"
          aria-pressed={isDemoMode}
          onClick={onToggleDemoMode}
        >
          {isDemoMode ? "Exit Demo" : "Demo Mode"}
        </button>
      </div>
    </header>
  );
}
