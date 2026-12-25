import { Icon, type IconName } from "./Icon";
import { useEffect, useState } from "react";
import {
  compatibleModels,
  emptyLabels,
  isAiIssue,
  BUILTIN_HARNESS,
  pickerHarness,
  routerMode,
  setHarness,
  setModel,
  setRouterMode,
  setRunner,
} from "../lib/ai";
import type { Defaults, FieldSpec, Issue, Model, ModelEdge, ModelNode, NodeTypes } from "../types";
import { HarnessSelect, IssueLines, ModelSelect } from "./AiPicker";
import { fieldWord, isAdvancedField } from "../lib/fieldWords";
import { fieldLabel, harnessTitle, nodeKindWord } from "../lib/words";
import {
  JsonField,
  ListField,
  MapField,
  NumberField,
  SelectField,
  TextField,
  WorkspaceField,
} from "./fields";
import { AnswerFields } from "./AnswerFields";
import { Instructions } from "./Instructions";
import { TryStepDialog, type TryStepProps } from "./TryStep";
import { ActionOptions, ActionPicker } from "./ActionOptions";
import { withForAction } from "../lib/actions";
import { nodeTitle } from "../lib/titles";
import { outName, valuesFor, withInput, type ValueGroup } from "../lib/values";

function FieldEditor({
  spec,
  value,
  types,
  onChange,
  stepId,
  values,
}: {
  spec: FieldSpec;
  value: unknown;
  types: NodeTypes;
  onChange: (v: unknown, uses?: string) => void;
  stepId: string;
  values: ValueGroup[];
}) {
  if (spec.name === "output_schema") return <AnswerFields value={value} onChange={onChange} />;
  const options = spec.source ? types[spec.source] : (spec.options ?? []);
  switch (spec.kind) {
    case "select":
    case "enum":
      return <SelectField value={value} options={options} onChange={onChange} />;
    case "list":
      return <ListField value={value} suggest={spec.suggest} onChange={onChange} />;
    case "map":
      return value === undefined || (typeof value === "object" && !Array.isArray(value)) ? (
        <MapField value={value} keys={spec.keys} onChange={onChange} />
      ) : (
        <JsonField value={value} onChange={onChange} />
      );
    case "prompt":
      return <Instructions value={value} onChange={onChange} stepId={stepId} values={values} />;
    case "workspace":
      return <WorkspaceField value={value} options={types.workspaces} onChange={onChange} />;
    case "int":
      return <NumberField value={value} integer min={spec.min} onChange={onChange} />;
    case "number":
      return <NumberField value={value} min={spec.min} onChange={onChange} />;
    case "string":
    case "duration":
      return typeof value === "object" && value !== null ? (
        <JsonField value={value} onChange={onChange} />
      ) : (
        <TextField value={value} onChange={onChange} />
      );
    default:
      return <JsonField value={value} onChange={onChange} />;
  }
}

// Fields with their own controls at the top of the panel (not in the generic field list).
const CUSTOM_FIELDS: Record<string, string[]> = {
  agent: ["harness", "agent", "model", "runner"],
  chat: ["harness", "agent", "model"],
  router: ["mode", "switch", "prompt", "model"],
};

export function NodePanel({
  node,
  model,
  types,
  defaults,
  issues,
  current,
  onFields,
  onRename,
  onDelete,
}: {
  node: ModelNode;
  model: Model;
  types: NodeTypes;
  defaults?: Defaults | null;
  issues: Issue[];
  /** the pipeline with its unsaved edits, for trying the step */
  current: TryStepProps["current"];
  onFields: (fields: Record<string, unknown>) => void;
  onRename: (id: string) => void;
  onDelete: () => void;
}) {
  const [id, setId] = useState(node.id);
  useEffect(() => setId(node.id), [node.id]);
  const [name, setName] = useState(nodeTitle(node));
  useEffect(() => setName(nodeTitle(node)), [node]);
  const [trying, setTrying] = useState(false);
  const values = valuesFor(model, node.id, types.action_info);
  const schema = types.types[node.type ?? ""];
  const custom = new Set(["title", ...(CUSTOM_FIELDS[node.type ?? ""] ?? [])]);
  const allSpecs = schema?.fields ?? [];
  const specs = allSpecs.filter((s) => !custom.has(s.name));
  const hasForm = node.type === "action" && !!types.action_info?.[String(node.fields.uses ?? "")]?.params;
  const shown = specs.filter((s) => s.required || node.fields[s.name] !== undefined || (hasForm && s.name === "with"));
  const addable = specs.filter((s) => !shown.includes(s));
  const known = new Set(["type", ...allSpecs.map((s) => s.name)]);
  const unknown = Object.keys(node.fields).filter((k) => !known.has(k));
  const set = (name: string, v: unknown, uses?: string) => {
    const next = { ...node.fields };
    if (v === undefined) delete next[name];
    else next[name] = v;
    onFields(uses ? withInput(next, uses) : next);
  };
  const params = (node.type === "action" && types.action_info?.[String(node.fields.uses ?? "")]?.params) || null;
  const pickAction = (uses: string) => {
    const reads = Array.isArray(node.fields.in) ? node.fields.in[0] : undefined;
    const options = withForAction(types.action_info, String(node.fields.uses ?? ""), uses, node.fields.with, typeof reads === "string" ? reads : undefined);
    const next: Record<string, unknown> = { ...node.fields, uses, with: options };
    if (!options) delete next.with;
    onFields(next);
  };
  const advancedSet = (sp: FieldSpec) => isAdvancedField(sp.name, sp.required);
  const basic = shown.filter((sp) => !advancedSet(sp));
  const advanced = shown.filter(advancedSet);
  const addableBasic = addable.filter((sp) => !advancedSet(sp));
  const addableAdvanced = addable.filter(advancedSet);
  const add = (spec: FieldSpec) =>
    set(spec.name, spec.kind === "list" ? [] : spec.kind === "map" ? {} : spec.kind === "int" ? 1 : "");
  const aiIssues = CUSTOM_FIELDS[node.type ?? ""] ? issues.filter(isAiIssue) : [];
  const issuesFor = (name: string | null) =>
    issues.filter((i) =>
      name === null
        ? (!i.field || !known.has(i.field)) && !aiIssues.includes(i)
        : i.field === name && !aiIssues.includes(i),
    );
  const advancedOpen = advanced.some((sp) => issuesFor(sp.name).length > 0) || unknown.length > 0;
  // a div, not a <label>: a click anywhere in a label (its help text) would "click" its first
  // control, which is the remove button
  const fieldRow = (sp: FieldSpec) => {
    const w = fieldWord(sp.name, node.type ?? undefined);
    // these two have their own controls, so the file format's hint would mislead
    const help = params && (sp.name === "with" || sp.name === "uses") ? undefined : sp.name === "prompt" || sp.name === "output_schema" ? w.help : (sp.help ?? w.help);
    return (
      <div className="field" role="group" aria-label={w.label} key={sp.name}>
        <span className="field-name">
          {w.label}
          {sp.required && <span className="req">*</span>}
          {advancedSet(sp) && <code className="field-key">{sp.name}</code>}
          {!sp.required && !(params && sp.name === "with") && (
            <button
              type="button"
              className="link"
              title="remove this setting"
              onClick={(e) => {
                e.preventDefault();
                set(sp.name, undefined);
              }}
            >
              remove
            </button>
          )}
        </span>
        {node.type === "action" && sp.name === "uses" ? (
          <ActionPicker value={node.fields.uses} types={types} onPick={pickAction} />
        ) : params && sp.name === "with" ? (
          <ActionOptions params={params} value={node.fields.with} values={values} onChange={(v, uses) => set("with", v, uses)} />
        ) : (
        <FieldEditor spec={sp} value={node.fields[sp.name]} types={types} stepId={node.id} values={values} onChange={(v, uses) => set(sp.name, v, uses)} />
        )}
        {sp.name === "prompt" && node.type === "agent" && (
          <button type="button" className="try-open" onClick={() => setTrying(true)}>
            Try this step
          </button>
        )}
        {help && <span className="help">{help}</span>}
        {issuesFor(sp.name).map((i, k) => (
          <span className="issue" key={k}>
            {i.message}
            {i.hint && <em> ({i.hint})</em>}
          </span>
        ))}
      </div>
    );
  };
  return (
    <div className="panel">
      <div className="panel-head">
        <h3>
          <span className={`tag tag-${node.type}`}>
            <Icon name={(node.type ?? "circleDashed") as IconName} />
            {node.type ? nodeKindWord(node.type) : "?"}
          </span>
          <input
            className="id-input"
            value={name}
            maxLength={120}
            aria-label="Name of this step"
            onChange={(e) => setName(e.target.value)}
            onBlur={() => {
              const t = name.trim().replace(/\s+/g, " ");
              setName(t || fieldLabel(node.id));
              if (t !== nodeTitle(node)) set("title", !t || t === fieldLabel(node.id) ? undefined : t);
            }}
            onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
          />
        </h3>
        <button type="button" className="danger" onClick={onDelete}>
          Delete
        </button>
      </div>
      {issuesFor(null).map((i, k) => (
        <p className="issue" key={k}>
          {i.message}
          {i.hint && <em> ({i.hint})</em>}
        </p>
      ))}
      {!schema && <p className="muted">Unknown type: edit it in the YAML tab.</p>}
      {(node.type === "agent" || node.type === "chat") && (
        <HarnessFields
          lowLevel={node.type === "agent"}
          fields={node.fields}
          types={types}
          defaults={defaults}
          aiIssues={aiIssues}
          runnerIssues={issuesFor("runner")}
          onFields={onFields}
        />
      )}
      {node.type === "router" && (
        <RouterFields
          fields={node.fields}
          types={types}
          defaults={defaults}
          aiIssues={aiIssues}
          issuesFor={issuesFor}
          stepId={node.id}
          values={values}
          onFields={onFields}
        />
      )}
      {basic.map((sp) => fieldRow(sp))}
      {trying && (
        <TryStepDialog
          title={nodeTitle(node)}
          current={current}
          nameOf={(name) => {
            if (name === "payload") return "The run's input";
            if (name === "item") return "One item of the list";
            const from = model.nodes.find((n) => outName(n) === name);
            return from ? `What ${nodeTitle(from)} made` : fieldLabel(name);
          }}
          onClose={() => setTrying(false)}
        >
          <Instructions value={node.fields.prompt} onChange={(v, uses) => set("prompt", v, uses)} values={values} />
        </TryStepDialog>
      )}
      {addableBasic.length > 0 && <AddField specs={addableBasic} nodeType={node.type} onAdd={add} />}
        <details className="advanced" open={advancedOpen}>
          <summary>Advanced</summary>
          <p className="help">Fine-tuning most steps don't need. Each field shows its name in the pipeline file.</p>
          <label className="field">
            <span className="field-name">Name in the pipeline file</span>
            <input
              className="mono"
              value={id}
              onChange={(e) => setId(e.target.value)}
              onBlur={() => id !== node.id && (/^[A-Za-z_][\w-]*$/.test(id) ? onRename(id) : setId(node.id))}
              onKeyDown={(e) => e.key === "Enter" && (e.target as HTMLInputElement).blur()}
            />
            <span className="help">Letters, digits, _ and -. Earlier runs keep the old name.</span>
          </label>
          {advanced.map((sp) => fieldRow(sp))}
          {unknown.map((k) => (
            <div className="field" role="group" aria-label={k} key={k}>
              <span className="field-name">
                {k} <span className="muted">(not a {node.type} field)</span>
                <button type="button" className="link" onClick={() => set(k, undefined)}>
                  remove
                </button>
              </span>
              <JsonField value={node.fields[k]} onChange={(v) => set(k, v)} />
            </div>
          ))}
          {addableAdvanced.length > 0 && <AddField specs={addableAdvanced} nodeType={node.type} onAdd={add} />}
        </details>
    </div>
  );
}

/** "+ Add a setting…": the fields a node doesn't set yet, by their plain names. */
function AddField({ specs, nodeType, onAdd }: { specs: FieldSpec[]; nodeType?: string | null; onAdd: (spec: FieldSpec) => void }) {
  return (
    <select
      className="add-field"
      value=""
      aria-label="Add a setting"
      onChange={(e) => {
        const spec = specs.find((x) => x.name === e.target.value);
        if (spec) onAdd(spec);
      }}
    >
      <option value="">+ Add a setting…</option>
      {specs.map((x) => (
        <option key={x.name} value={x.name}>
          {fieldWord(x.name, nodeType ?? undefined).label}
        </option>
      ))}
    </select>
  );
}

function HarnessFields({
  fields,
  types,
  defaults,
  aiIssues,
  runnerIssues,
  onFields,
  lowLevel,
}: {
  fields: Record<string, unknown>;
  types: NodeTypes;
  defaults?: Defaults | null;
  aiIssues: Issue[];
  runnerIssues: Issue[];
  lowLevel: boolean; // agent nodes: the Advanced low-level runner
  onFields: (fields: Record<string, unknown>) => void;
}) {
  const runner = typeof fields.runner === "string" && fields.runner ? fields.runner : undefined;
  const harness = typeof fields.harness === "string" && fields.harness ? fields.harness : undefined;
  const model = typeof fields.model === "string" && fields.model ? fields.model : undefined;
  const labels = emptyLabels(fields, defaults, types.ai);
  const listFor = pickerHarness(fields, defaults);
  return (
    <div className="ai-group">
      <label className="field">
        <span className="field-name">AI tool</span>
        <HarnessSelect
          value={harness}
          ai={types.ai}
          emptyLabel={labels.harness}
          onChange={(a) => onFields(setHarness(fields, a))}
        />
        {runner && (
          <span className="help">
            Uses the low-level runner <code>{runner}</code> (Advanced). Picking an AI tool removes it.
          </span>
        )}
      </label>
      <label className="field">
        <span className="field-name">Model</span>
        <ModelSelect
          value={model}
          options={compatibleModels(types.ai, listFor)}
          emptyLabel={labels.model}
          onChange={(m) => onFields(setModel(fields, m))}
        />
        <span className="help">
          {harness || defaults?.harness
            ? `models that ${harnessTitle(listFor)} can use; or provider:model-id`
            : "no AI tool: a model alone makes this a direct call to the model"}
        </span>
      </label>
      <IssueLines issues={aiIssues} />
      {lowLevel && (
      <details className="advanced" open={!!runner || runnerIssues.length > 0}>
        <summary>Advanced</summary>
        <label className="field">
          <span className="field-name">
            Low-level runner <code className="field-key">runner</code>
          </span>
          <SelectField
            value={runner}
            options={types.runners}
            onChange={(r) => onFields(setRunner(fields, r as string | undefined))}
          />
          <span className="help">
            a low-level runner instead of an AI tool; picking one removes the AI tool
          </span>
          <IssueLines issues={runnerIssues} />
        </label>
      </details>
      )}
    </div>
  );
}

function RouterFields({
  fields,
  types,
  defaults,
  aiIssues,
  issuesFor,
  stepId,
  values,
  onFields,
}: {
  fields: Record<string, unknown>;
  types: NodeTypes;
  defaults?: Defaults | null;
  aiIssues: Issue[];
  issuesFor: (name: string) => Issue[];
  stepId: string;
  values: ValueGroup[];
  onFields: (fields: Record<string, unknown>) => void;
}) {
  const mode = routerMode(fields);
  const model = typeof fields.model === "string" && fields.model ? fields.model : undefined;
  const dModel = defaults?.model;
  return (
    <div className="ai-group">
      <div className="field">
        <span className="field-name">How it chooses</span>
        <div className="seg" role="radiogroup" aria-label="router mode">
          <label>
            <input
              type="radio"
              checked={mode === "switch"}
              onChange={() => onFields(setRouterMode(fields, "switch"))}
            />{" "}
            By a field
          </label>
          <label>
            <input
              type="radio"
              checked={mode === "llm"}
              onChange={() => onFields(setRouterMode(fields, "llm"))}
            />{" "}
            The AI decides
          </label>
        </div>
        <span className="help">
          {mode === "switch"
            ? "follows the way on whose case equals a field of an earlier step's output"
            : "a model reads what to decide and picks one of the ways on"}
        </span>
        <IssueLines issues={issuesFor("mode")} />
      </div>
      {mode === "switch" ? (
        <label className="field">
          <span className="field-name">
            Field to check<span className="req">*</span>
            <code className="field-key">switch</code>
          </span>
          <TextField
            value={fields.switch}
            placeholder="review.state"
            onChange={(v) => onFields({ ...fields, switch: v ?? "" })}
          />
          <span className="help">&lt;artifact&gt;.&lt;field&gt;, e.g. review.state</span>
          <IssueLines issues={issuesFor("switch")} />
        </label>
      ) : (
        <>
          <div className="field" role="group" aria-label="What to decide">
            <span className="field-name">
              What to decide<span className="req">*</span>
            </span>
            <Instructions
              value={fields.prompt}
              stepId={stepId}
              values={values}
              label="What to decide"
              placeholder="Say how to choose, in your own words."
              onChange={(v, uses) => onFields(uses ? withInput({ ...fields, prompt: v ?? "" }, uses) : { ...fields, prompt: v ?? "" })}
            />
            <span className="help">The AI reads this and picks one of the ways on.</span>
            <IssueLines issues={issuesFor("prompt")} />
          </div>
          <label className="field">
            <span className="field-name">Model</span>
            <ModelSelect
              value={model}
              options={compatibleModels(types.ai, BUILTIN_HARNESS)}
              emptyLabel={dModel ? `(pipeline default: ${dModel})` : "(none: set one)"}
              onChange={(m) => onFields(setModel(fields, m))}
            />
            <IssueLines issues={aiIssues} />
          </label>
        </>
      )}
    </div>
  );
}

export function EdgePanel({
  model,
  index,
  issues,
  onChange,
  onDelete,
}: {
  model: Model;
  index: number;
  issues: Issue[];
  onChange: (patch: Partial<ModelEdge>) => void;
  onDelete: () => void;
}) {
  const e = model.edges[index];
  if (!e) return null;
  const src = model.nodes.find((n) => n.id === e.src);
  const isRouter = src?.type === "router";
  const exhausted = ["needs-review", "fail", ...model.nodes.map((n) => n.id)];
  return (
    <div className="panel">
      <div className="panel-head">
        <h3>
          <code>{e.src}</code> → <code>{e.dst}</code>
        </h3>
        <button type="button" className="danger" onClick={onDelete}>
          Delete
        </button>
      </div>
      {issues.map((i, k) => (
        <p className="issue" key={k}>
          {i.message}
          {i.hint && <em> ({i.hint})</em>}
        </p>
      ))}
      {isRouter ? (
        <label className="field">
          <span className="field-name">
            Case<span className="req">*</span>
            <code className="field-key">when</code>
          </span>
          <TextField
            value={e.when}
            placeholder="case label, or default"
            onChange={(v) => onChange({ when: (v as string) ?? null })}
          />
          <span className="help">
            followed when the router's <code>{String(src?.fields.switch ?? "switch")}</code>{" "}
            equals this
          </span>
        </label>
      ) : (
        e.when && (
          <p className="issue">
            'when' is only for router edges.{" "}
            <button type="button" className="link" onClick={() => onChange({ when: null })}>
              remove
            </button>
          </p>
        )
      )}
      <label className="field">
        <span className="field-name">
          Loop at most <code className="field-key">max_loops</code>
        </span>
        <NumberField
          value={e.max_loops ?? undefined}
          integer
          min={1}
          onChange={(v) => onChange({ max_loops: (v as number | undefined) ?? null })}
        />
        <span className="help">times, on the link that goes back to an earlier step</span>
      </label>
      <label className="field">
        <span className="field-name">
          When the loops run out <code className="field-key">on_exhausted</code>
        </span>
        <SelectField
          value={e.on_exhausted ?? ""}
          options={exhausted}
          onChange={(v) => onChange({ on_exhausted: (v as string | undefined) ?? null })}
        />
        <span className="help">where the run goes then (default: it waits for you)</span>
      </label>
    </div>
  );
}
