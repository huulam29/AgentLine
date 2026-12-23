// The run as the graph of its pipeline, colored by status: one click away from the list of steps
// (RunSteps.tsx).
import { Background, BackgroundVariant, Controls, ReactFlow, ReactFlowProvider, applyNodeChanges, type NodeChange } from "@xyflow/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toFlow, type FlowEdge, type FlowNode } from "../lib/graph";
import { runSummary, withRunState, type ColorGroup } from "../lib/runs";
import type { AiSummary, RunDetail } from "../types";
import { GrowingMiniMap, KeepCenterOnResize } from "./Chrome";
import { FitReadable } from "./FitReadable";
import { Icon, groupIcon } from "./Icon";
import { nodeTypes } from "./PipelineNode";

export function RunGraph({
  detail,
  ai,
  selected,
  onSelect,
}: {
  detail: RunDetail;
  ai?: AiSummary | null;
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const graph = useMemo(() => {
    if (!detail.pipeline) return null;
    const g = toFlow({ ...detail.pipeline.model, issues: [] }, ai);
    return { nodes: withRunState(g.nodes, detail), edges: g.edges };
  }, [detail, ai]);
  // React Flow reports node sizes through onNodesChange; keep them (across the 2 s polls) so the
  // minimap, which only draws measured nodes, has something to draw
  const [rfNodes, setRfNodes] = useState<FlowNode[]>([]);
  useEffect(() => {
    setRfNodes((prev) => {
      const measured = new Map(prev.map((n) => [n.id, n.measured]));
      return (graph?.nodes ?? []).map((n) => ({ ...n, measured: measured.get(n.id), selected: n.id === selected }));
    });
  }, [graph, selected]);
  const onNodesChange = useCallback(
    (changes: NodeChange<FlowNode>[]) =>
      setRfNodes((ns) => applyNodeChanges(changes.filter((c) => c.type === "dimensions"), ns)),
    [],
  );
  if (!graph) return null;
  return (
    <div className="run-graph">
      <div className="run-graph-key">
        <RunSummary detail={detail} />
      </div>
      <div className="canvas">
        <ReactFlowProvider>
          <ReactFlow<FlowNode, FlowEdge>
            nodes={rfNodes}
            onNodesChange={onNodesChange}
            edges={graph.edges}
            nodeTypes={nodeTypes}
            nodesConnectable={false}
            nodesDraggable={false}
            elementsSelectable
            onNodeClick={(_, n) => onSelect(n.id)}
            onPaneClick={() => onSelect(null)}
            fitViewOptions={{ padding: 0.15, minZoom: 0.2, maxZoom: 1 }}
            minZoom={0.2}
            preventScrolling={false}
            proOptions={{ hideAttribution: true }}
          >
            <Background variant={BackgroundVariant.Lines} gap={24} color="var(--canvas-grid)" />
            <Controls showInteractive={false} />
            <GrowingMiniMap />
            <KeepCenterOnResize />
            <FitReadable fitKey={detail.run.id} />
          </ReactFlow>
        </ReactFlowProvider>
      </div>
    </div>
  );
}

function RunSummary({ detail }: { detail: RunDetail }) {
  const s = runSummary(detail);
  const parts: [ColorGroup, number, string][] = [
    ["run", s.nodes.run, "running"],
    ["pass", s.nodes.pass, "done"],
    ["attn", s.nodes.attn, "need you"],
    ["fail", s.nodes.fail, "failed"],
    ["wait", s.nodes.wait, "to do"],
    ["skip", s.nodes.skip, "skipped"],
    ["stop", s.nodes.stop, "rejected"],
  ];
  return (
    <span className="run-summary" aria-label="Steps by status">
      {parts
        .filter(([, n]) => n > 0)
        .map(([g, n, label]) => (
          <span key={g} className={`st st-${g} pill`} title={`${n} step${n === 1 ? "" : "s"} ${label}`}>
            <Icon name={groupIcon(g)} />
            {n} {label}
          </span>
        ))}
      {s.tasksTotal > Object.keys(detail.node_counts ?? {}).length && (
        <span className="st st-wait pill" title="Parts of steps that work on a list">
          {s.tasksRunning} of {s.tasksTotal} parts running
          {s.tasksFailed ? `, ${s.tasksFailed} failed` : ""}
        </span>
      )}
    </span>
  );
}
