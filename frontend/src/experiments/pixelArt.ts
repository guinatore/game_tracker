/*
Temporary, for the style experiments (style.ts): pixel drawings for PixelArt.vue.
Each drawing is its rows, top to bottom: # a filled pixel, . an empty one.
*/

export const ICONS: Record<string, string[]> = {
  live: ['.##.##.', '#######', '#######', '.#####.', '..###..', '...#...'],
  dashboard: ['......##', '......##', '...##.##', '...##.##', '##.##.##', '##.##.##'],
  timeline: ['#######', '.#####.', '..###..', '...#...', '..#.#..', '.#.#.#.', '#######'],
  apps: ['.#######.', '##.####.#', '#...##.##', '##.######', '###...###', '##.....##'],
  tags: ['...#####', '..######', '.#######', '##.#####', '.#######', '..######', '...#####'],
  settings: ['..#.#..', '.#####.', '###.###', '##...##', '###.###', '.#####.', '..#.#..'],
}

// 5 × 5 capitals: only the letters the title needs.
const GLYPHS: Record<string, string[]> = {
  A: ['.###.', '#...#', '#####', '#...#', '#...#'],
  C: ['.####', '#....', '#....', '#....', '.####'],
  E: ['#####', '#....', '####.', '#....', '#####'],
  G: ['.####', '#....', '#..##', '#...#', '.####'],
  K: ['#...#', '#..#.', '###..', '#..#.', '#...#'],
  M: ['#...#', '##.##', '#.#.#', '#...#', '#...#'],
  R: ['####.', '#...#', '####.', '#..#.', '#...#'],
  T: ['#####', '..#..', '..#..', '..#..', '..#..'],
  ' ': ['..', '..', '..', '..', '..'],
}

/* A text as one drawing: its glyphs side by side, one empty column between them. */
export function pixelText(text: string): string[] {
  const glyphs = [...text.toUpperCase()].map((letter) => GLYPHS[letter])
  return GLYPHS.A.map((_, row) => glyphs.map((glyph) => glyph[row]).join('.'))
}
