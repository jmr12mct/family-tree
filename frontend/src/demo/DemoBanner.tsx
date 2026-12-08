import { DEMO_PRESETS, type DemoPresetId } from "./fixtures";
import "./demo.css";

export interface DemoBannerProps {
  activePreset: DemoPresetId;
  onSelectPreset: (preset: DemoPresetId) => void;
  onDownloadSampleJson: () => void;
  onExitDemo: () => void;
}

const PRESET_ORDER: readonly DemoPresetId[] = ["simple", "tamil"];

export function DemoBanner({
  activePreset,
  onSelectPreset,
  onDownloadSampleJson,
  onExitDemo,
}: DemoBannerProps) {
  return (
    <section
      className="demo-banner"
      aria-label="Demo mode banner"
      data-testid="demo-banner"
    >
      <div className="demo-banner-info">
        <span className="demo-badge">DEMO MODE</span>
        <p className="demo-guidance">
          Read-only sample tree in memory. Your personal database is untouched.
          Exit Demo to edit your own family tree.
        </p>
      </div>

      <div className="demo-banner-controls">
        <div
          className="demo-preset-group"
          role="group"
          aria-label="Demo tree presets"
        >
          {PRESET_ORDER.map((presetId) => {
            const preset = DEMO_PRESETS[presetId];
            const isSelected = activePreset === presetId;
            return (
              <button
                key={presetId}
                type="button"
                className="demo-preset-button"
                aria-pressed={isSelected}
                onClick={() => onSelectPreset(presetId)}
              >
                {preset.label}
              </button>
            );
          })}
        </div>

        <button
          type="button"
          className="demo-action-button"
          onClick={onDownloadSampleJson}
        >
          Download Sample JSON
        </button>

        <button
          type="button"
          className="demo-exit-button"
          onClick={onExitDemo}
        >
          Exit Demo
        </button>
      </div>
    </section>
  );
}
