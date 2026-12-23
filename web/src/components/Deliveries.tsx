// Where a finished run's result went: "Saved as News.md" with Show in folder, "Sent to ann@…".
import { useEffect, useState } from "react";
import { api } from "../api";
import { useAppInfo } from "../lib/appinfo";
import { deliveries, deliveryLine, type DeliveryLine } from "../lib/result";
import type { RunDetail } from "../types";
import { CopyPath } from "./CopyPath";
import { Icon } from "./Icon";

export function Deliveries({ detail }: { detail: RunDetail }) {
  const made = deliveries(detail);
  const key = made.map((d) => d.hash).join(",");
  const [lines, setLines] = useState<DeliveryLine[]>([]);
  const info = useAppInfo();
  useEffect(() => {
    if (!key) return setLines([]);
    let live = true;
    Promise.all(made.map(async (d) => deliveryLine(d.uses, (await api.artifact(d.hash)).value)))
      .then((xs) => live && setLines(xs))
      .catch(() => {}); // the result itself still shows
    return () => {
      live = false;
    };
  }, [key]);
  if (!lines.length) return null;
  return (
    <ul className="deliveries">
      {lines.map((l, i) => (
        <li key={i}>
          <Icon name="check" /> <span>{l.text}</span>
          {l.path && (
            <CopyPath path={l.path} label="" canReveal={!!info?.can_reveal && l.path.startsWith(info.data_folder)} />
          )}
        </li>
      ))}
    </ul>
  );
}
