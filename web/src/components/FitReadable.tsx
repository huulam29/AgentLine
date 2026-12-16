// Opens the canvas on the graph at a size whose labels can be read (lib/viewport.ts). Runs
// once per `fitKey` (a pipeline or run), after React Flow measured the nodes, so later edits,
// polls and the user's own panning are left alone. The Controls' fit button still fits all.
import { useNodesInitialized, useReactFlow, useStore } from "@xyflow/react";
import { useEffect, useRef } from "react";
import { readableViewport } from "../lib/viewport";

export function FitReadable({ fitKey }: { fitKey: string }) {
  const flow = useReactFlow();
  const ready = useNodesInitialized();
  const width = useStore((s) => s.width);
  const height = useStore((s) => s.height);
  const done = useRef<string | null>(null);
  useEffect(() => {
    if (!fitKey || !ready || width <= 0 || height <= 0 || done.current === fitKey) return;
    const nodes = flow.getNodes();
    if (!nodes.length) return;
    done.current = fitKey;
    void flow.setViewport(readableViewport(flow.getNodesBounds(nodes), { width, height }));
  }, [ready, width, height, fitKey, flow]);
  return null;
}
