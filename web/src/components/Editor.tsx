import { harnessTitle } from "../lib/words";
import {
  Background,
  BackgroundVariant,
  Controls,
  ReactFlow,
  ReactFlowProvider,
  applyNodeChanges,
  useReactFlow,
  type Connection,
  type NodeChange,
} from "@xyflow/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api } from "../api";
import {
  addNode,
  connect,
  forSave,
  indexIssues,
  issueTarget,
  removeEdge,
  removeNode,
  renameNode,
  setFields,
  toFlow,
  updateEdge,
  type FlowEdge,
  type FlowNode,
} from "../lib/graph";
import { compatibleModels, BUILTIN_HARNESS, setDefault } from "../lib/ai";
import { editorLink } from "../lib/assistant";
import {
  type Defaults,
  type Issue,
  type Model,
  type NodeType,
  type NodeTypes,
} from "../types";
import { HarnessSelect, IssueLines, ModelSelect } from "./AiPicker";
import {
  AddNodeButton,
  GrowingMiniMap,
  KeepCenterOnResize,
  PanelHeader,
  SidePanel,
  panels,
  usePanelCollapsed,
} from "./Chrome";
import { JsonField, NumberField, SelectField } from "./fields";
import { formQuestions, setStart, startInput, startNode, startNodes } from "../lib/start";
import { DryRunButton } from "./DryRun";
import { HistoryButton } from "./History";
import { LessonsTab } from "./Review";
import { ExportButton } from "./ImportExport";
import { EdgePanel, NodePanel } from "./Panels";
import { FitReadable } from "./FitReadable";
import { nodeTypes } from "./PipelineNode";
import { startRun } from "./Home";
import { templateTitle } from "../lib/templates";
import { toast } from "../lib/live";
import { pipelineTitle } from "../lib/titles";
import { SetupBadge } from "./Preflight";
import { StepsView } from "./StepsView";
import { duplicateStep, insertStep, isChain, removeStep } from "../lib/steps";
import { EMPTY, rebase, record, redo, sameModel, undo, type Trail } from "../lib/undo";
import { QuestionsDialog } from "./QuestionsEditor";
import { Icon } from "./Icon";
import { StepTextContext, editedFiles, useStepTextStore } from "./StepText";
import { prefs } from "../lib/prefs";
import { StartsRow } from "./ScheduleLine";

const DND_TYPE = "application/x-agentline-node";

type Tab = "steps" | "graph" | "yaml" | "lessons";
/** Steps or Graph, as last chosen; else Steps for a simple line of steps. */
const VIEW_KEY = "agentline.editorView";

type Selection = { kind: "node"; id: string } | { kind: "edge"; index: number } | null;

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function Editor(props: { name: string; types: NodeTypes; onDeleted?: (removed: string) => void }) {
  return (
    <ReactFlowProvider>
      <EditorInner key={props.name} {...props} />
    </ReactFlowProvider>
  );
}

function EditorInner({ name, types, onDeleted }: { name: string; types: NodeTypes; onDeleted?: (removed: string) => void }) {
  const flow = useReactFlow();
  const [base, setBase] = useState<string | null>(null); // the file on disk
  const [model, setModel] = useState<Model | null>(null);
  const [loadedName, setLoadedName] = useState(""); // the pipeline whose model is shown
  const [modelDirty, setModelDirty] = useState(false);
  const texts = useStepTextStore(name); // instructions kept in files next to the pipeline
  const edited = useMemo(() => editedFiles(texts.files), [texts.files]);
  const dirty = modelDirty || Object.keys(edited.files).length > 0;
  const [issues, setIssues] = useState<Issue[]>([]);
  const [preview, setPreview] = useState<string>("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<Tab>("steps");
  const [yaml, setYaml] = useState<string | null>(null); // unsaved YAML tab edits
  const [selection, setSelection] = useState<Selection>(null);
  const [nodes, setNodes] = useState<FlowNode[]>([]);
  const seq = useRef(0);
  const opened = useRef(false); // the first load picks the tab
  const canvasRef = useRef<HTMLDivElement>(null);
  const reveal = useRef<string | null>(null); // a just-added node to pan to once laid out
  const inspectorCollapsed = usePanelCollapsed("inspector");
  // a selection made while the inspector is collapsed flags its rail instead of opening it
  const [attention, setAttention] = useState(false);
  const selKey = !selection
    ? ""
    : selection.kind === "node"
      ? `n:${selection.id}`
      : `e:${selection.index}`;
  const collapsedRef = useRef(inspectorCollapsed);
  collapsedRef.current = inspectorCollapsed;
  useEffect(() => {
    // only a new selection flags it, not collapsing the panel with one already made
    if (selKey && collapsedRef.current) setAttention(true);
  }, [selKey]);
  useEffect(() => {
    if (!inspectorCollapsed) setAttention(false);
  }, [inspectorCollapsed]);

  // undo and redo: every change of the model or of an instruction file is a step back
  const [trail, setTrail] = useState<Trail>(EMPTY);
  const onDisk = useRef<Model | null>(null); // the model as last read or saved
  const fileTexts = useMemo(() => Object.fromEntries(Object.entries(texts.files).filter(([, f]) => !f.error).map(([p, f]) => [p, f.text])), [texts.files]);
  useEffect(() => {
    if (model) setTrail((t) => record(t, { model, files: fileTexts }, Date.now()));
  }, [model, fileTexts]);
  const [asking, setAsking] = useState(false); // the questions dialog

  const load = useCallback(async () => {
    setError(null);
    setConflict(false);
    try {
      const p = await api.pipeline(name);
      setBase(p.source);
      setPreview(p.source);
      setModel(p.model);
      onDisk.current = p.model;
      setTrail(EMPTY);
      setLoadedName(name);
      if (!opened.current) {
        opened.current = true;
        const last = prefs.get(VIEW_KEY);
        setTab(last === "steps" || last === "graph" ? last : isChain(p.model) ? "steps" : "graph");
      }
      setIssues(p.model.issues);
      setModelDirty(false);
      texts.reset();
      setYaml(null);
      setWarnings([]);
    } catch (e) {
      setError(String((e as Error).message));
    }
  }, [name, texts.reset]);
  useEffect(() => {
    void load();
  }, [load]);
  // the assistant sees what's open (unsaved edits included) and reloads it after writing it
  useEffect(() => {
    if (base === null) return;
    editorLink.publish({ name, source: yaml ?? preview, dirty });
  }, [name, base, yaml, preview, dirty]);
  useEffect(() => () => editorLink.publish(null), [name]);
  useEffect(() => editorLink.onChanged((n) => n === name && void load()), [name, load]);

  // server-side validation of every change (debounced); also gives the YAML preview
  const unsaved = useMemo(() => (dirty && model ? { model, files: edited.files } : null), [dirty, model, edited.files]);
  const pending = useDebounced(unsaved, 400);
  useEffect(() => {
    if (!pending || base === null) return;
    const n = ++seq.current;
    api
      .validate(base, name, forSave(pending.model), pending.files)
      .then((r) => {
        if (n !== seq.current) return;
        setIssues(r.issues);
        setPreview(r.source);
      })
      .catch((e: Error) => n === seq.current && setError(e.message));
  }, [pending, base, name]);
  const pendingYaml = useDebounced(yaml, 400);
  useEffect(() => {
    if (pendingYaml === null) return;
    const n = ++seq.current;
    api
      .validate(pendingYaml, name)
      .then((r) => n === seq.current && setIssues(r.issues))
      .catch((e: Error) => n === seq.current && setError(e.message));
  }, [pendingYaml, name]);

  const edit = (next: Model) => {
    setModel(next);
    setModelDirty(true);
  };

  const go = (to: Trail) => {
    if (to === trail || !to.now || !onDisk.current || yaml !== null) return;
    const next = rebase(to.now.model, onDisk.current);
    setTrail({ ...to, now: { ...to.now, model: next } });
    setModel(next);
    setModelDirty(!sameModel(next, onDisk.current));
    // a file that isn't in the older state was made after it: back to what is on disk
    for (const [path, f] of Object.entries(texts.files)) {
      const text = to.now.files[path] ?? f.base ?? "";
      if (!f.error && text !== f.text) texts.set(path, text);
    }
    if (selection?.kind === "edge" || (selection?.kind === "node" && !next.nodes.some((n) => n.id === selection.id))) setSelection(null);
  };
  const goRef = useRef<(back: boolean) => void>(() => {});
  goRef.current = (back) => go(back ? undo(trail) : redo(trail));
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.altKey || !["z", "y"].includes(e.key.toLowerCase())) return;
      const t = e.target as HTMLElement | null;
      // text boxes undo their own typing; a dialog isn't the editor
      if (t?.closest('input:not([type="checkbox"]):not([type="radio"]), textarea, select, [contenteditable], [role="dialog"]')) return;
      e.preventDefault();
      goRef.current(e.key.toLowerCase() === "z" && !e.shiftKey);
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);

  const duplicate = async (id: string) => {
    if (!model) return;
    const r = duplicateStep(model, id);
    if (!r) return;
    let next = r.model;
    if (r.copyFrom) {
      try {
        const own = texts.files[r.copyFrom]?.text ?? (await api.stepText(name, r.copyFrom)).text ?? "";
        const path = await texts.free(r.id);
        texts.set(path, own);
        next = setFields(next, r.id, { ...next.nodes.find((n) => n.id === r.id)!.fields, prompt: path });
      } catch (e) {
        setError((e as Error).message);
        return;
      }
    }
    edit(next);
    setSelection({ kind: "node", id: r.id });
    panels.set("inspector", false);
  };

  const graph = useMemo(
    () => (model ? toFlow({ ...model, issues }, types.ai) : { nodes: [], edges: [] }),
    [model, issues, types.ai],
  );
  useEffect(() => {
    setNodes(
      graph.nodes.map((n) => ({
        ...n,
        selected: selection?.kind === "node" && selection.id === n.id,
      })),
    );
    // selection is applied on the next graph change; clicks select natively
  }, [graph]);
  const edges: FlowEdge[] = useMemo(
    () =>
      graph.edges.map((e) => ({
        ...e,
        selected: selection?.kind === "edge" && selection.index === e.data?.index,
      })),
    [graph, selection],
  );

  const onNodesChange = useCallback(
    (changes: NodeChange<FlowNode>[]) =>
      setNodes((ns) => applyNodeChanges(changes.filter((c) => c.type !== "remove"), ns)),
    [],
  );

  const focus = (id: string) => {
    const n = nodes.find((x) => x.id === id);
    setSelection({ kind: "node", id });
    if (tab !== "steps") setTab("graph");
    setNodes((ns) => ns.map((x) => ({ ...x, selected: x.id === id })));
    if (n) flow.setCenter(n.position.x + 100, n.position.y + 32, { zoom: 1.2, duration: 300 });
  };

  const show = (t: "steps" | "graph") => {
    prefs.set(VIEW_KEY, t);
    setTab(t);
  };

  const add = (type: NodeType) => {
    if (!model) return;
    const next = addNode(model, type);
    const id = next.nodes[next.nodes.length - 1].id;
    edit(next);
    setSelection({ kind: "node", id });
    reveal.current = id;
  };
  // layout is automatic, so a new node lands where the layout puts it: pan there (keeping the
  // zoom) so it shows up in the middle of the view, selected
  useEffect(() => {
    const id = reveal.current;
    const n = id ? nodes.find((x) => x.id === id) : undefined;
    if (!n) return;
    reveal.current = null;
    setNodes((ns) => ns.map((x) => ({ ...x, selected: x.id === n.id })));
    void flow.setCenter(n.position.x + 100, n.position.y + 32, {
      zoom: flow.getZoom(),
      duration: 250,
    });
  }, [nodes, flow]);

  const save = async (over?: { base: string; files: Record<string, string | null> }) => {
    if (!model || base === null) return;
    setSaving(true);
    setError(null);
    try {
      const r = await api.saveModel(name, forSave(model), over?.base ?? base, edited.files, over?.files ?? edited.base);
      setConflict(false);
      setBase(r.source);
      setPreview(r.source);
      setModel(r.model);
      onDisk.current = r.model;
      // the same pipeline, read back: not a change to undo
      setTrail((t) => (t.now ? { ...t, now: { ...t.now, model: r.model } } : t));
      setIssues(r.issues);
      setWarnings(r.warnings);
      setModelDirty(false);
      texts.saved();
      if (selection?.kind === "node" && !r.model.nodes.some((n) => n.id === selection.id))
        setSelection(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setConflict(true);
      else setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const saveYaml = async (over?: string) => {
    if (yaml === null) return;
    setSaving(true);
    setError(null);
    try {
      const r = await api.saveSource(name, yaml, over ?? base ?? undefined);
      setConflict(false);
      setBase(r.source);
      setPreview(r.source);
      setModel(r.model);
      onDisk.current = r.model;
      setTrail(EMPTY);
      setIssues(r.issues);
      setYaml(null);
      setModelDirty(false);
      setWarnings([]);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) setConflict(true);
      else setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  /** Someone else saved meanwhile (another tab, the Chat, a text editor) and the person wants
   * their own version: save it over the newer one (the history keeps that, where git is installed). */
  const saveMine = async () => {
    try {
      const now = (await api.pipeline(name)).source;
      if (yaml !== null) return void (await saveYaml(now));
      const files: Record<string, string | null> = {};
      for (const path of Object.keys(edited.files)) files[path] = (await api.stepText(name, path)).text;
      await save({ base: now, files });
    } catch (e) {
      setError((e as Error).message);
    }
  };

  if (error && !model)
    return (
      <div className="empty-state">
        <h2>This pipeline can't be opened</h2>
        <p className="muted">{/^no pipeline /.test(error) ? "There is no pipeline with this name. It may have been renamed or deleted." : error}</p>
        <a className="button-link" href="#/pipelines">
          All pipelines
        </a>
      </div>
    );
  if (!model) return <div className="muted pad">Loading…</div>;

  const idx = indexIssues(issues);
  const selectedNode =
    selection?.kind === "node" ? model.nodes.find((n) => n.id === selection.id) : undefined;

  /** The pipeline as it is now, for trying a step: the preview can be a moment behind. */
  const current = async (node: string) => {
    const source = base === null || !dirty ? preview : (await api.validate(base, name, forSave(model), edited.files)).source;
    return { pipeline: name, source, files: edited.files, node };
  };

  return (
    <StepTextContext.Provider value={texts}>
    <div className="editor">
      <div className="toolbar">
        <strong title={`${name}.yaml`}>{model.title || pipelineTitle(model.name ?? name)}</strong>
        <div className="tabs">
          <button className={tab === "steps" ? "on" : ""} aria-pressed={tab === "steps"} onClick={() => show("steps")}>
            Steps
          </button>
          <button className={tab === "graph" ? "on" : ""} aria-pressed={tab === "graph"} onClick={() => show("graph")}>
            Graph
          </button>
          <button className={tab === "yaml" ? "on" : ""} onClick={() => setTab("yaml")}>
            YAML{yaml !== null ? " •" : ""}
          </button>
          <button
            className={tab === "lessons" ? "on" : ""}
            onClick={() => setTab("lessons")}
            title="What run reviews learned about this pipeline, and whether the edits adopted from them helped"
          >
            Lessons
          </button>
        </div>
        <span className="spacer" />
        {issues.length > 0 ? (
          <span className="badge badge-issue">{issues.length === 1 ? "1 issue" : `${issues.length} issues`}</span>
        ) : (
          <span className="badge badge-ok">valid</span>
        )}
        <SetupBadge setup={model.setup} name={name} onPickNode={focus} />
        <EditorMore>
          <DryRunButton name={name} model={model} source={yaml ?? preview} />
          <HistoryButton name={name} current={base ?? ""} onRestored={() => void load()} />
          <ExportButton name={name} />
          <button
            type="button"
            className="danger"
            title="Delete this pipeline; you can restore it from Recently deleted"
            onClick={async () => {
              const unsaved = dirty ? " Unsaved changes are lost." : "";
              if (!window.confirm(`Delete ${pipelineTitle(model.name ?? name)}?${unsaved} You can restore it from Recently deleted, at the end of the Pipelines page.`)) return;
              try {
                const r = await api.deletePipeline(name);
                toast("Deleted. You can restore it under Recently deleted.");
                onDeleted?.(r.removed);
              } catch (e) {
                window.alert(`Couldn't delete ${name}: ${(e as Error).message}`);
              }
            }}
          >
            Delete
          </button>
        </EditorMore>
        {tab !== "yaml" ? (
          <>
            <button type="button" className="icon-btn" disabled={!trail.past.length || yaml !== null} aria-label="Undo" title="Undo the last change" onClick={() => go(undo(trail))}>
              <Icon name="undo" />
            </button>
            <button type="button" className="icon-btn" disabled={!trail.future.length || yaml !== null} aria-label="Redo" title="Redo" onClick={() => go(redo(trail))}>
              <Icon name="redo" />
            </button>
            <button disabled={!dirty || saving} onClick={() => void load()}>
              Discard
            </button>
            <button
              className={dirty ? "primary" : ""}
              disabled={!dirty || saving || yaml !== null}
              onClick={() => void save()}
            >
              {saving ? "Saving…" : dirty ? "Save" : "Saved"}
            </button>
          </>
        ) : (
          <>
            <button disabled={yaml === null || saving} onClick={() => setYaml(null)}>
              Discard
            </button>
            <button
              className="primary"
              disabled={yaml === null || saving}
              onClick={() => void saveYaml()}
            >
              Save YAML
            </button>
          </>
        )}
        <button
          type="button"
          className={dirty || yaml !== null ? "" : "primary"}
          disabled={!model.name || dirty || yaml !== null || saving || issues.length > 0}
          title={issues.length ? "Fix the issues first" : dirty || yaml !== null ? "Save your changes first" : "Start a run of this pipeline"}
          onClick={() => startRun(model.name ?? undefined)}
        >
          Run
        </button>
      </div>
      {conflict && (
        <div className="banner banner-error">
          This pipeline was changed somewhere else while you had it open, so your changes aren&apos;t saved yet.{" "}
          <button type="button" disabled={saving} onClick={() => void saveMine()}>
            Save mine
          </button>{" "}
          <button type="button" disabled={saving} onClick={() => void load()}>
            Drop mine, open the newer one
          </button>{" "}
          <span className="small">Saving yours replaces the newer one.</span>
        </div>
      )}
      {error && <div className="banner banner-error">{error}</div>}
      {warnings.length > 0 && (
        <div className="banner banner-warn">
          Saved, but some comments could not be kept:
          <ul>
            {warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
          <button onClick={() => setWarnings([])}>Dismiss</button>
        </div>
      )}
      {(tab === "graph" || tab === "steps") && yaml !== null && (
        <div className="banner banner-warn">
          The YAML tab has unsaved edits; save or discard them before editing here.
        </div>
      )}
      <div className="editor-body">
        {tab === "graph" || tab === "steps" ? (
          <>
            {tab === "steps" ? (
              <StepsView
                model={model}
                ai={types.ai}
                issues={idx.byNode}
                selected={selectedNode?.id}
                disabled={yaml !== null}
                onSelect={(id) => {
                  setSelection({ kind: "node", id });
                  panels.set("inspector", false);
                }}
                onInsert={(type, after, uses) => {
                  const r = insertStep(model, type, after, uses, types?.action_info);
                  edit(r.model);
                  setSelection({ kind: "node", id: r.id });
                  panels.set("inspector", false);
                }}
                onRemove={(id) => {
                  edit(removeStep(model, id));
                  if (selection?.kind === "node" && selection.id === id) setSelection(null);
                }}
                onChange={edit}
                onPipeline={() => {
                  setSelection(null);
                  panels.set("inspector", false);
                }}
                onGraph={() => show("graph")}
                onDuplicate={(id) => void duplicate(id)}
                onQuestions={startInput(model) === "chat" ? undefined : () => setAsking(true)}
              />
            ) : (
            <div
              className="canvas"
              ref={canvasRef}
              tabIndex={-1}
              aria-label="pipeline graph"
              onDragOver={(e) => {
                if (e.dataTransfer.types.includes(DND_TYPE)) {
                  e.preventDefault();
                  e.dataTransfer.dropEffect = "copy";
                }
              }}
              onDrop={(e) => {
                const t = e.dataTransfer.getData(DND_TYPE) as NodeType;
                if (t && yaml === null) {
                  e.preventDefault();
                  add(t);
                }
              }}
            >
              <AddNodeButton
                onAdd={add}
                disabled={yaml !== null}
                dndType={DND_TYPE}
                canvasRef={canvasRef}
              />
              <ReactFlow<FlowNode, FlowEdge>
                nodes={nodes}
                edges={edges}
                nodeTypes={nodeTypes}
                onNodesChange={onNodesChange}
                onConnect={(c: Connection) =>
                  c.source && c.target && yaml === null && edit(connect(model, c.source, c.target))
                }
                onNodeClick={(_, n) => setSelection({ kind: "node", id: n.id })}
                onNodeDoubleClick={(_, n) => {
                  setSelection({ kind: "node", id: n.id });
                  panels.set("inspector", false);
                }}
                onEdgeClick={(_, e) =>
                  e.data && setSelection({ kind: "edge", index: e.data.index })
                }
                onPaneClick={() => {
                  setSelection(null);
                  canvasRef.current?.focus({ preventScroll: true });
                }}
                onNodesDelete={(ns) => {
                  if (yaml !== null) return;
                  let m = model;
                  for (const n of ns) m = removeNode(m, n.id);
                  edit(m);
                  setSelection(null);
                }}
                onEdgesDelete={(es) => {
                  if (yaml !== null) return;
                  const gone = es
                    .map((e) => e.data?.index)
                    .filter((i): i is number => i !== undefined)
                    .sort((a, b) => b - a);
                  let m = model;
                  for (const i of gone) m = removeEdge(m, i);
                  edit(m);
                  setSelection(null);
                }}
                deleteKeyCode={["Delete", "Backspace"]}
                fitViewOptions={{ padding: 0.15, minZoom: 0.2, maxZoom: 1 }}
                minZoom={0.2}
                panOnScroll
                proOptions={{ hideAttribution: true }}
              >
                <Background variant={BackgroundVariant.Lines} gap={24} color="var(--canvas-grid)" />
                <Controls showInteractive={false} />
                <GrowingMiniMap />
                <KeepCenterOnResize />
                <FitReadable fitKey={loadedName} />
              </ReactFlow>
            </div>
            )}
            <SidePanel
              name="inspector"
              side="right"
              label="Inspector"
              className="side"
              attention={attention}
            >
              <PanelHeader name="inspector" side="right" label="Inspector" />
              {selectedNode ? (
                <NodePanel
                  key={selectedNode.prev_id ?? selectedNode.id}
                  node={selectedNode}
                  model={model}
                  current={() => current(selectedNode.id)}
                  types={types}
                  defaults={model.defaults}
                  issues={idx.byNode.get(selectedNode.id) ?? []}
                  onFields={(f) => edit(setFields(model, selectedNode.id, f))}
                  onRename={(to) => {
                    const next = renameNode(model, selectedNode.id, to);
                    if (next !== model) {
                      edit(next);
                      setSelection({ kind: "node", id: to });
                    }
                  }}
                  onDelete={() => {
                    edit(tab === "steps" ? removeStep(model, selectedNode.id) : removeNode(model, selectedNode.id));
                    setSelection(null);
                  }}
                />
              ) : selection?.kind === "edge" ? (
                <EdgePanel
                  model={model}
                  index={selection.index}
                  issues={idx.byEdge.get(selection.index) ?? []}
                  onChange={(p) => edit(updateEdge(model, selection.index, p))}
                  onDelete={() => {
                    edit(removeEdge(model, selection.index));
                    setSelection(null);
                  }}
                />
              ) : (
                <PipelinePanel
                  model={model}
                  types={types}
                  issues={idx.general}
                  onChange={edit}
                  name={name}
                  unsaved={dirty || yaml !== null}
                  onCanvas={tab === "graph"}
                  onQuestions={() => setAsking(true)}
                  onReload={() => void load()}
                />
              )}
            </SidePanel>
          </>
        ) : tab === "lessons" ? (
          <LessonsTab name={name} onChanged={() => void load()} />
        ) : (
          <div className="yaml-tab">
            {dirty && yaml === null && (
              <p className="help">
                Preview of the file with your unsaved graph edits. Editing here replaces them.
              </p>
            )}
            <textarea
              className="mono yaml"
              spellCheck={false}
              value={yaml ?? preview}
              onChange={(e) => setYaml(e.target.value)}
              aria-label="pipeline YAML"
            />
          </div>
        )}
      </div>
      <IssueList issues={issues} model={model} onFocus={focus} />
      {asking && <QuestionsDialog model={model} onChange={edit} onClose={() => setAsking(false)} />}
    </div>
    </StepTextContext.Provider>
  );
}

/** Dry run, history, export, delete: what isn't needed for every change. The buttons keep their own
 * dialogs, so they stay on the page while the list is closed (styles/steps.css hides them). */
function EditorMore({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLSpanElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    box.current?.querySelector<HTMLElement>(".editor-more-list > button")?.focus();
    const down = (e: PointerEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", down, true);
    return () => document.removeEventListener("pointerdown", down, true);
  }, [open]);
  return (
    <span
      className="editor-more"
      ref={box}
      onKeyDown={(e) => {
        if (e.key !== "Escape" || !open) return;
        e.stopPropagation();
        setOpen(false);
        toggle.current?.focus();
      }}
    >
      <button ref={toggle} type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        More <Icon name="chevronDown" />
      </button>
      <span className={`editor-more-list ${open ? "open" : ""}`} onClick={() => setOpen(false)}>
        {children}
      </span>
    </span>
  );
}

function PipelinePanel({
  model,
  types,
  issues,
  onChange,
  name,
  unsaved,
  onCanvas,
  onReload,
  onQuestions,
}: {
  model: Model;
  types: NodeTypes;
  issues: Issue[];
  onChange: (m: Model) => void;
  /** the file, whether the editor has unsaved changes, and reading the file again */
  name: string;
  unsaved: boolean;
  /** the graph is shown: explain how to draw on it */
  onCanvas: boolean;
  onReload: () => void;
  onQuestions: () => void;
}) {
  const d = model.defaults ?? null;
  const set = (key: keyof Defaults, v: string | number | undefined) =>
    onChange({ ...model, defaults: setDefault(d, key, v) });
  const dIssues = issues.filter((i) => i.path === "defaults" || i.path.startsWith("defaults."));
  const sIssues = issues.filter((i) => i.path === "start" || i.path.startsWith("start."));
  const chat = model.nodes.some((n) => n.type === "chat");
  const questions = formQuestions(model);
  const own = d?.harness ? types.ai?.harnesses.find((a) => a.name === d.harness)?.model : null;
  return (
    <div className="panel">
      <div className="panel-head">
        <h3>Pipeline</h3>
      </div>
      <dl className="kv">
        <dt>Name</dt>
        <dd>
          <input
            type="text"
            aria-label="Name of this pipeline"
            maxLength={120}
            key={model.title ?? model.name}
            defaultValue={model.title || pipelineTitle(model.name)}
            onBlur={(e) => {
              const t = e.target.value.trim().replace(/\s+/g, " ");
              const given = !t || t === templateTitle(model.name ?? "") ? null : t;
              if (given !== (model.title ?? null)) onChange({ ...model, title: given });
              else e.target.value = model.title || pipelineTitle(model.name);
            }}
          />
        </dd>
        <dt>Starts</dt>
        <dd>
          <StartsRow name={name} trigger={model.trigger} unsaved={unsaved} onSaved={onReload} />
        </dd>
        <dt>Budget per run</dt>
        <dd>
          <input
            type="number"
            aria-label="Budget per run (USD)"
            step="any"
            min={0}
            defaultValue={model.budget_usd ?? ""}
            key={String(model.budget_usd)}
            onBlur={(e) => {
              const v = e.target.value === "" ? null : Number(e.target.value);
              if (v !== model.budget_usd) onChange({ ...model, budget_usd: v });
            }}
          />{" "}
          <span className="muted small">USD</span>
        </dd>
      </dl>
      <fieldset className="group" aria-label="Default AI">
        <legend>Default AI</legend>
        <p className="help">
          What AI steps use when they don't pick their own. A step that picks another AI tool uses that
          tool's own default model.
        </p>
        <label className="field">
          <span className="field-name">AI tool</span>
          <HarnessSelect
            value={d?.harness}
            ai={types.ai}
            emptyLabel={`(none: ${harnessTitle(types.ai?.default_harness ?? "claude-code")})`}
            onChange={(a) => set("harness", a)}
          />
        </label>
        <label className="field">
          <span className="field-name">Model</span>
          <ModelSelect
            value={d?.model}
            options={compatibleModels(types.ai, d?.harness ?? BUILTIN_HARNESS)}
            emptyLabel={own ? `(the AI tool's default: ${own})` : "(the AI tool's default)"}
            onChange={(m) => set("model", m)}
          />
          <span className="help">also the model of steps where the AI picks the way on</span>
        </label>
        <IssueLines issues={dIssues} />
      </fieldset>
      {!chat && (
        <fieldset className="group" aria-label="What it asks for">
          <legend>What it asks for</legend>
          {questions.length > 0 ? (
            <ul className="result-list">
              {questions.map((q) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
          ) : (
            <p className="help">No questions yet: whoever starts a run types what it works on.</p>
          )}
          <button type="button" onClick={onQuestions}>
            Edit questions
          </button>
        </fieldset>
      )}
      <details className="advanced" open={sIssues.length > 0 || dIssues.some((i) => i.path === "defaults.max_turns")}>
        <summary>Advanced</summary>
        <dl className="kv">
          <dt>Trigger</dt>
          <dd>
            <code>{JSON.stringify(model.trigger)}</code>
            <span className="help"> Change it in the YAML tab.</span>
          </dd>
          <dt>Name in the file</dt>
          <dd>
            <code>{model.name}</code>
          </dd>
          <dt>Version</dt>
          <dd>{model.version}</dd>
          <dt>Steps</dt>
          <dd>{model.nodes.length}</dd>
          <dt>Links</dt>
          <dd>{model.edges.length}</dd>
        </dl>
        <label className="field">
          <span className="field-name">
            Most AI turns <code className="field-key">max_turns</code>
          </span>
          <NumberField
            value={d?.max_turns}
            integer
            min={1}
            onChange={(v) => set("max_turns", v as number | undefined)}
          />
          <span className="help">Stop an AI step after this many back-and-forth turns.</span>
        </label>
        <StartFields model={model} issues={sIssues} onChange={onChange} />
      </details>
      <p className="help">
        Select a step or a link to edit it. AI tools and models are set up under{" "}
        <a href="#/settings">Settings</a>.
      </p>
      {onCanvas && <p className="help">
        Add steps with the <strong>+</strong> button on the canvas (or press <kbd>A</kbd>). Drag
        from a step's bottom handle to another step to connect. Select and press Delete to remove.
        Layout is automatic. <kbd>\</kbd> hides or shows the side panels.
      </p>}
    </div>
  );
}

/** `start:`: which node takes a run's input, and how (Start run popup, chat apps' /run). */
function StartFields({
  model,
  issues,
  onChange,
}: {
  model: Model;
  /** the ones about `start:` */
  issues: Issue[];
  onChange: (m: Model) => void;
}) {
  const node = startNode(model);
  const input = startInput(model);
  const chat = model.nodes.find((n) => n.type === "chat");
  const questions = formQuestions(model);
  return (
    <fieldset className="group" aria-label="start point">
      <legend>Start point</legend>
      <p className="help">
        The step that gets what a run starts with. A <strong>chat</strong> step always comes
        first: you talk to it, it hands your request on and reports back.
      </p>
      <div className="field" role="group" aria-label="start node">
        <span className="field-name">Step</span>
        <SelectField
          label="Start step"
          value={model.start?.node}
          options={startNodes(model)}
          onChange={(v) => onChange(setStart(model, "node", (v as string | undefined) || undefined))}
        />
        {!model.start?.node && node && <span className="help">(default: {node})</span>}
      </div>
      <div className="field" role="group" aria-label="start input">
        <span className="field-name">Input</span>
        {chat ? (
          <span>chat (the {chat.id} step)</span>
        ) : (
          <SelectField
            label="Input"
            value={model.start?.input}
            options={["json", "text"]}
            onChange={(v) => onChange(setStart(model, "input", (v as "json" | "text" | undefined) || undefined))}
          />
        )}
        <span className="help">
          {input === "json"
            ? "JSON: the Start run popup is pre-filled with a template of the fields the pipeline reads"
            : input === "text"
              ? "text: plain words; an AI step gets them as its ## Input ({{payload.text}})"
              : "chat: a conversation; the first message is {{payload.text}}"}
        </span>
      </div>
      {input === "json" && !questions.length && (
        <div className="field" role="group" aria-label="start template">
          <span className="field-name">Template</span>
          <JsonField
            value={model.start?.template}
            onChange={(v) =>
              onChange(setStart(model, "template", (v as Record<string, unknown> | undefined) ?? undefined))
            }
          />
          <span className="help">empty: built from the {"{{payload.…}}"} fields the pipeline reads</span>
        </div>
      )}
      <IssueLines issues={issues} />
    </fieldset>
  );
}

function IssueList({
  issues,
  model,
  onFocus,
}: {
  issues: Issue[];
  model: Model;
  onFocus: (id: string) => void;
}) {
  if (!issues.length) return null;
  return (
    <div className="issues" aria-label="issues">
      {issues.map((i, k) => {
        const target = issueTarget(i, model);
        return (
          <button
            key={k}
            className="issue-row"
            disabled={!target}
            onClick={() => target && onFocus(target)}
            title={i.hint ?? undefined}
          >
            <span className="loc">{i.line ? `L${i.line}` : ""}</span>
            <code>{i.path}</code> {i.message}
            {i.hint && <em>. {i.hint}</em>}
          </button>
        );
      })}
    </div>
  );
}
