/* The alpha of the series behind a hovered legend entry. */
export const FADED_ALPHA = 0.22

/*
A "#rrggbb" colour made see-through: alpha 0 (invisible) to 1 (opaque), added as
two more hex digits. Every colour of the palettes and of tokens.css is "#rrggbb".
Any other format is returned as is.
*/
export function withAlpha(color: string, alpha: number): string {
  if (!/^#[0-9a-f]{6}$/i.test(color)) return color
  const byte = Math.round(Math.min(1, Math.max(0, alpha)) * 255)
  return color + byte.toString(16).padStart(2, '0')
}
