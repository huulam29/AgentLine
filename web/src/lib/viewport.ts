// Where the canvas opens (phase 56): the whole graph when it fits at a readable size, else
// as wide as it fits but never smaller than READABLE_ZOOM, from the top (scroll for the rest).

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface Size {
  width: number;
  height: number;
}

export interface Viewport {
  x: number;
  y: number;
  zoom: number;
}

/** Below this, a node's 12 px labels shrink under ~10 px and can't be read. */
export const READABLE_ZOOM = 0.8;

export function readableViewport(
  bounds: Rect,
  view: Size,
  { minZoom = READABLE_ZOOM, maxZoom = 1, padding = 32 }: { minZoom?: number; maxZoom?: number; padding?: number } = {},
): Viewport {
  const w = Math.max(1, bounds.width);
  const h = Math.max(1, bounds.height);
  const fitW = (view.width - 2 * padding) / w;
  const fitH = (view.height - 2 * padding) / h;
  let zoom = Math.min(maxZoom, fitW, fitH);
  if (zoom < minZoom) zoom = Math.max(minZoom, Math.min(maxZoom, fitW));
  const cx = (view.width - w * zoom) / 2;
  const cy = (view.height - h * zoom) / 2;
  const x = w * zoom <= view.width - 2 * padding ? cx - bounds.x * zoom : padding - bounds.x * zoom;
  const y = h * zoom <= view.height - 2 * padding ? cy - bounds.y * zoom : padding - bounds.y * zoom;
  return { x, y, zoom };
}
