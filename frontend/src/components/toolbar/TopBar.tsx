import type { ReactNode } from "react";
import type { LanguagePack } from "../../api/client";

export interface TopBarProps {
  isDemoMode: boolean;
  canUndo: boolean;
  isMutating: boolean;
  personCount: number;
  warningCount: number;
  searchSlot?: ReactNode;
  languagePack?: LanguagePack;
  anchorPersonName?: string | null;
  onChangeLanguagePack?: (pack: LanguagePack) => void;
  onOpenRelationshipFinder?: () => void;
  onOpenNoteImport?: () => void;
  onClearAnchor?: () => void;
  onUndo: () => Promise<void>;
  onAddPerson: () => void;
  onExportJson: () => Promise<void>;
  onOpenImport: () => void;
  onToggleDemoMode: () => void;
}

const DEMO_OFFLINE_PACK_TITLE =
  "Available in Personal Mode only (Demo Mode is offline)";
const DEMO_OFFLINE_FINDER_TITLE =
  "Relationship Finder is disabled in Demo Mode (read-only offline mode)";
const DEMO_OFFLINE_NOTE_IMPORT_TITLE =
  "AI Note Import is disabled in Demo Mode (read-only offline mode)";

export function TopBar({
  isDemoMode,
  canUndo,
  isMutating,
  personCount,
  warningCount,
  searchSlot,
  languagePack = "en-generic",
  anchorPersonName = null,
  onChangeLanguagePack,
  onOpenRelationshipFinder,
  onOpenNoteImport,
  onClearAnchor,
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
        <div
          className="ft-top-bar-toggle-group"
          role="group"
          aria-label="Kinship language pack"
        >
          <button
            type="button"
            aria-pressed={languagePack === "en-generic"}
            disabled={isDemoMode}
            title={isDemoMode ? DEMO_OFFLINE_PACK_TITLE : undefined}
            onClick={() => onChangeLanguagePack?.("en-generic")}
          >
            English
          </button>
          <button
            type="button"
            aria-pressed={languagePack === "ta-IN"}
            disabled={isDemoMode}
            title={isDemoMode ? DEMO_OFFLINE_PACK_TITLE : undefined}
            onClick={() => onChangeLanguagePack?.("ta-IN")}
          >
            தமிழ் (ta-IN)
          </button>
        </div>

        <button
          type="button"
          disabled={isDemoMode || personCount < 2}
          title={
            isDemoMode
              ? DEMO_OFFLINE_FINDER_TITLE
              : personCount < 2
                ? "Add at least two people to find relationships"
                : undefined
          }
          onClick={() => onOpenRelationshipFinder?.()}
        >
          Relationship Finder
        </button>

        {anchorPersonName && !isDemoMode ? (
          <div className="ft-anchor-pill" data-testid="topbar-anchor-pill">
            <span>Anchor: {anchorPersonName}</span>
            <button
              type="button"
              onClick={() => onClearAnchor?.()}
            >
              Clear Anchor
            </button>
          </div>
        ) : null}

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
          title={isDemoMode ? DEMO_OFFLINE_NOTE_IMPORT_TITLE : undefined}
          onClick={() => onOpenNoteImport?.()}
        >
          Import from Notes (AI)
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
