/**
 * The interviewer, and the reserved space she occupies.
 *
 * Spec §3.1 asks for the interviewer on the right, and allows a static image
 * for the first version. Two ways to supply her:
 *
 * * **In the scene art.** The interview screen's background image already
 *   contains the interviewer, so this component renders only the state-driven
 *   glow and keeps the right-hand column reserved. `showPlaceholder={false}`.
 * * **As a separate cut-out.** Drop `desktop/public/character.png` in and it
 *   is picked up automatically. The drawn silhouette is the fallback when
 *   neither is present, so the layout still reads as a visual-novel stage
 *   rather than a form.
 *
 * Either way the right column stays reserved so the focus panel never covers
 * her, and the state class drives the light — that is what makes the stage
 * feel alive without any expression assets.
 */

import { useState, type ReactElement } from 'react';

export type CharacterState = 'idle' | 'speaking' | 'listening' | 'thinking';

interface Props {
  state: CharacterState;
  /**
   * Whether to draw a portrait or silhouette here. False when the background
   * art already contains the interviewer — otherwise two of her would appear.
   */
  showPlaceholder?: boolean;
}

export function CharacterStage({ state, showPlaceholder = true }: Props): ReactElement {
  const [imageAvailable, setImageAvailable] = useState(true);

  return (
    <div className={`stage stage--${state}`}>
      <div className="stage__glow" aria-hidden="true" />
      {!showPlaceholder ? null : imageAvailable ? (
        <img
          className="stage__portrait"
          src="./character.png"
          alt="面试官"
          onError={() => setImageAvailable(false)}
        />
      ) : (
        <div className="stage__placeholder" role="img" aria-label="面试官">
          <svg viewBox="0 0 200 300" className="stage__figure">
            <defs>
              <linearGradient id="figureFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#2f6f7a" />
                <stop offset="100%" stopColor="#16323f" />
              </linearGradient>
            </defs>
            <circle cx="100" cy="72" r="46" fill="url(#figureFill)" />
            <path
              d="M28 300c0-46 32-84 72-84s72 38 72 84z"
              fill="url(#figureFill)"
              opacity="0.92"
            />
            <path d="M56 300c0-40 20-70 44-70s44 30 44 70z" fill="#0d1f2b" opacity="0.5" />
          </svg>
        </div>
      )}
    </div>
  );
}
