import { useCallback } from "react";
import { apiClient, type ApiClient, type LanguagePack } from "./api/client";
import { TreeCanvas } from "./components/canvas";
import { InspectorPanel } from "./components/inspector";
import { NoteImportModal } from "./components/ingestion";
import { RelationshipFinderModal } from "./components/kinship";
import {
  BackupModals,
  DeleteImpactModal,
  MergeDuplicateModal,
} from "./components/modals";
import { SearchAutocomplete } from "./components/search";
import { TopBar, WarningsBar } from "./components/toolbar";
import { DemoBanner, getDemoKinshipBetween } from "./demo";
import { useWorkspace } from "./state/useWorkspace";
import { findPersonInGraph } from "./state/workspaceHelpers";
import "./App.css";

export interface AppProps {
  client?: ApiClient;
}

export default function App({ client = apiClient }: AppProps = {}) {
  const workspace = useWorkspace(client);
  const people = workspace.graph.people ?? [];

  const anchorPersonName =
    findPersonInGraph(workspace.graph, workspace.anchorPersonId)?.displayName ??
    null;

  const handleFindRelationship = useCallback(
    (egoId: string, targetId: string, pack: LanguagePack) => {
      if (workspace.isDemoMode) {
        return Promise.resolve(
          getDemoKinshipBetween(
            workspace.demoPresetId,
            egoId,
            targetId,
            pack,
          ),
        );
      }
      return client.getKinshipBetween(egoId, targetId, pack);
    },
    [client, workspace.isDemoMode, workspace.demoPresetId],
  );

  const showInitialConnectionBanner =
    !workspace.isDemoMode &&
    !workspace.isLoading &&
    workspace.snapshotId === null &&
    workspace.errorMessage !== null;

  return (
    <div className="ft-app-shell">
      <TopBar
        isDemoMode={workspace.isDemoMode}
        canUndo={workspace.canUndo}
        isMutating={workspace.isMutating}
        isAiWarmingUp={workspace.isAiWarmingUp}
        personCount={people.length}
        warningCount={workspace.warnings.length}
        searchSlot={
          <SearchAutocomplete
            people={people}
            onSelectPerson={workspace.focusEntity}
            disabled={workspace.isLoading && !workspace.isDemoMode && people.length === 0}
          />
        }
        languagePack={workspace.languagePack}
        anchorPersonName={anchorPersonName}
        onChangeLanguagePack={workspace.setLanguagePack}
        onOpenRelationshipFinder={workspace.openRelationshipFinder}
        onOpenNoteImport={workspace.openNoteImportModal}
        onClearAnchor={workspace.clearAnchor}
        onUndo={workspace.undoGraph}
        onAddPerson={workspace.startCreatePerson}
        onExportJson={workspace.exportPersonalJson}
        onOpenImport={workspace.openImportModal}
        onToggleDemoMode={workspace.toggleDemoMode}
      />

      {workspace.isDemoMode ? (
        <DemoBanner
          activePreset={workspace.demoPresetId}
          onSelectPreset={workspace.selectDemoPreset}
          onDownloadSampleJson={workspace.downloadDemoSampleJson}
          onExitDemo={workspace.exitDemoMode}
        />
      ) : (
        <WarningsBar
          warnings={workspace.warnings}
          onFocusEntity={workspace.focusEntity}
        />
      )}

      {showInitialConnectionBanner ? (
        <div className="ft-connection-banner" role="alert">
          <span>{workspace.errorMessage}</span>
          <div className="ft-banner-actions">
            <button
              type="button"
              onClick={() => void workspace.refreshPersonalGraph()}
            >
              Retry Connection
            </button>
            <button
              type="button"
              onClick={() => workspace.enterDemoMode()}
            >
              Try Demo Family
            </button>
          </div>
        </div>
      ) : null}

      {workspace.noticeMessage ? (
        <div className="ft-notice-banner" role="status">
          <span>{workspace.noticeMessage}</span>
          <button type="button" onClick={workspace.dismissNotice}>
            Dismiss
          </button>
        </div>
      ) : null}

      <main className="ft-workspace-main">
        <section className="ft-canvas-pane" aria-label="Family Tree Canvas">
          {workspace.isInspectorCollapsed ? (
            <button
              type="button"
              className="ft-inspector-expand-btn"
              aria-label="Show Inspector"
              aria-expanded="false"
              data-testid="inspector-expand-btn"
              onClick={workspace.expandInspector}
            >
              Show Inspector
            </button>
          ) : null}
          {workspace.isLoading && !workspace.isDemoMode ? (
            <div className="ft-canvas-loading" role="status">
              Loading your personal family tree...
            </div>
          ) : (
            <TreeCanvas
              graph={workspace.graph}
              selectedPersonId={workspace.selectedPersonId}
              selectedUnionId={workspace.selectedUnionId}
              anchorPersonId={workspace.anchorPersonId}
              kinshipLabelsByPersonId={workspace.kinshipLabelsByPersonId}
              highlightedEntityIds={workspace.highlightedEntityIds}
              focusRequest={workspace.focusRequest}
              isDemoMode={workspace.isDemoMode}
              onSelectPerson={workspace.selectPerson}
              onSelectUnion={workspace.selectUnion}
              onClearSelection={workspace.clearSelection}
              onAddFirstPerson={workspace.startCreatePerson}
              onTryDemoFamily={() => workspace.enterDemoMode()}
            />
          )}
        </section>

        {!workspace.isInspectorCollapsed ? (
          <InspectorPanel
            graph={workspace.graph}
            selectedPersonId={workspace.selectedPersonId}
            selectedUnionId={workspace.selectedUnionId}
            anchorPersonId={workspace.anchorPersonId}
            isCreatingPerson={workspace.isCreatingPerson}
            isDemoMode={workspace.isDemoMode}
            isMutating={workspace.isMutating}
            errorMessage={workspace.errorMessage}
            onDismissError={workspace.dismissError}
            onCancelCreatePerson={workspace.cancelCreatePerson}
            onCollapse={workspace.collapseInspector}
            onSetAnchorPerson={workspace.setAnchorPerson}
            onSelectPerson={workspace.selectPerson}
            onSelectUnion={workspace.selectUnion}
            onCreatePerson={workspace.createPerson}
            onUpdatePerson={workspace.updatePerson}
            onUpdateUnion={workspace.updateUnion}
            onAddSpouse={workspace.addSpouse}
            onAddChild={workspace.addChild}
            onAddParents={workspace.addParents}
            onAddSibling={workspace.addSibling}
            onOpenMergeModal={workspace.openMergeModal}
            onRequestDeletePerson={(personId) =>
              void workspace.requestDeletePerson(personId)
            }
            onRequestDeleteUnion={(unionId) =>
              void workspace.requestDeleteUnion(unionId)
            }
            onExitDemoMode={workspace.exitDemoMode}
          />
        ) : null}
      </main>

      <MergeDuplicateModal
        isOpen={workspace.isMergeModalOpen}
        sourcePerson={workspace.mergeSourcePerson}
        graph={workspace.graph}
        isSubmitting={workspace.isMutating}
        errorMessage={workspace.mergeError}
        onClose={workspace.closeMergeModal}
        onConfirmMerge={workspace.confirmMerge}
      />

      <DeleteImpactModal
        target={workspace.deleteTarget}
        isDeleting={workspace.isMutating}
        onCancel={workspace.cancelDelete}
        onConfirmDelete={workspace.confirmDelete}
      />

      <BackupModals
        isImportOpen={workspace.isImportOpen}
        isImporting={workspace.isMutating}
        importError={workspace.importError}
        importErrorDetails={workspace.importErrorDetails}
        onCloseImport={workspace.closeImportModal}
        onConfirmImport={workspace.importPersonalJson}
      />

      <RelationshipFinderModal
        isOpen={workspace.isRelationshipFinderOpen}
        graph={workspace.graph}
        languagePack={workspace.languagePack}
        initialEgoId={workspace.anchorPersonId ?? workspace.selectedPersonId ?? ""}
        isDemoMode={workspace.isDemoMode}
        onChangeLanguagePack={workspace.setLanguagePack}
        onFindRelationship={handleFindRelationship}
        onClose={workspace.closeRelationshipFinder}
      />

      <NoteImportModal
        isOpen={workspace.isNoteImportOpen}
        isDemoMode={workspace.isDemoMode}
        graph={workspace.graph}
        defaultAnchorPersonId={workspace.anchorPersonId ?? workspace.selectedPersonId ?? null}
        isApplying={workspace.isMutating}
        client={client}
        onApplyProposal={workspace.applyIngestion}
        onClose={workspace.closeNoteImportModal}
      />
    </div>
  );
}
