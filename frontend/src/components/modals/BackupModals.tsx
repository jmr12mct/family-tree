import { useEffect, useState } from "react";
import type { ErrorDetail } from "../../api/client";

export interface BackupModalsProps {
  isImportOpen: boolean;
  isImporting: boolean;
  importError: string | null;
  importErrorDetails?: ErrorDetail[];
  onCloseImport: () => void;
  onConfirmImport: (graph: unknown) => Promise<void>;
}

const MAX_IMPORT_BYTES = 10 * 1024 * 1024; // 10 MiB

interface ImportPreview {
  fileName: string;
  schemaVersionLabel: string;
  peopleCount: string;
  unionsCount: string;
}

function readFileText(file: File): Promise<string> {
  if (typeof file.text === "function") {
    return file.text();
  }
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(new Error("Could not read file."));
    reader.readAsText(file);
  });
}

export function BackupModals({
  isImportOpen,
  isImporting,
  importError,
  importErrorDetails = [],
  onCloseImport,
  onConfirmImport,
}: BackupModalsProps) {
  const [clientError, setClientError] = useState<string | null>(null);
  const [parsedGraph, setParsedGraph] = useState<unknown>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);

  useEffect(() => {
    if (!isImportOpen) {
      setClientError(null);
      setParsedGraph(null);
      setPreview(null);
    }
  }, [isImportOpen]);

  useEffect(() => {
    if (!isImportOpen) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !isImporting) {
        onCloseImport();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isImportOpen, isImporting, onCloseImport]);

  if (!isImportOpen) {
    return null;
  }

  const handleFileChange = async (
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0] ?? null;
    setClientError(null);
    setParsedGraph(null);
    setPreview(null);

    if (!file) {
      return;
    }

    if (file.size > MAX_IMPORT_BYTES) {
      setClientError("Backup file exceeds the 10 MiB size limit.");
      return;
    }

    let rawText: string;
    try {
      rawText = await readFileText(file);
    } catch {
      setClientError("Unable to read the selected file.");
      return;
    }

    let parsed: unknown;
    try {
      parsed = JSON.parse(rawText) as unknown;
    } catch {
      setClientError("Selected file is not valid JSON.");
      return;
    }

    if (
      typeof parsed !== "object" ||
      parsed === null ||
      Array.isArray(parsed)
    ) {
      setClientError(
        "Backup JSON must be an object representing a family tree.",
      );
      return;
    }

    const record = parsed as Record<string, unknown>;
    const schemaVersionLabel =
      typeof record.schemaVersion === "number" ||
      typeof record.schemaVersion === "string"
        ? String(record.schemaVersion)
        : "Unknown";
    const peopleCount = Array.isArray(record.people)
      ? String(record.people.length)
      : "?";
    const unionsCount = Array.isArray(record.unions)
      ? String(record.unions.length)
      : "?";

    setParsedGraph(parsed);
    setPreview({
      fileName: file.name,
      schemaVersionLabel,
      peopleCount,
      unionsCount,
    });
  };

  const handleConfirm = async () => {
    if (isImporting || parsedGraph === null || clientError !== null) {
      return;
    }
    await onConfirmImport(parsedGraph);
  };

  return (
    <div className="ft-modal-backdrop">
      <div
        className="ft-modal ft-backup-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="import-modal-title"
      >
        <h2 id="import-modal-title">Import Family Tree JSON Backup</h2>
        <p className="ft-modal-subtitle">
          Choose a `.json` backup file (up to 10 MiB). Importing will replace
          your entire Personal Tree in one undoable step.
        </p>

        <div className="ft-field">
          <label htmlFor="import-json-file">Backup JSON File</label>
          <input
            id="import-json-file"
            type="file"
            accept=".json,application/json"
            disabled={isImporting}
            onChange={(event) => void handleFileChange(event)}
          />
        </div>

        {preview ? (
          <div className="ft-import-preview" role="region" aria-label="Import preview">
            <h3>File Preview</h3>
            <ul>
              <li>
                File: <strong>{preview.fileName}</strong>
              </li>
              <li>
                Schema Version: <strong>{preview.schemaVersionLabel}</strong>
              </li>
              <li>
                People: <strong>{preview.peopleCount}</strong>
              </li>
              <li>
                Unions: <strong>{preview.unionsCount}</strong>
              </li>
            </ul>
            <p className="ft-warning-callout">
              Warning: Confirming will replace your entire Personal Tree. You
              can revert with 1-click Undo afterward.
            </p>
          </div>
        ) : null}

        {clientError ? (
          <p className="ft-inline-error" role="alert">
            {clientError}
          </p>
        ) : null}

        {importError ? (
          <div className="ft-inline-error" role="alert">
            <p>{importError}</p>
            {importErrorDetails.length > 0 ? (
              <ul>
                {importErrorDetails.map((detail, idx) => {
                  const locText =
                    detail.loc && detail.loc.length > 0
                      ? `${detail.loc.join(".")}: `
                      : "";
                  return (
                    <li key={`${idx}-${detail.code ?? detail.msg}`}>
                      {locText}
                      {detail.msg}
                    </li>
                  );
                })}
              </ul>
            ) : null}
          </div>
        ) : null}

        <div className="ft-modal-actions">
          <button
            type="button"
            disabled={isImporting}
            onClick={onCloseImport}
          >
            Cancel
          </button>
          <button
            type="button"
            className="ft-danger-button"
            disabled={isImporting || parsedGraph === null || clientError !== null}
            onClick={() => void handleConfirm()}
          >
            {isImporting ? "Importing..." : "Replace entire Personal Tree"}
          </button>
        </div>
      </div>
    </div>
  );
}
