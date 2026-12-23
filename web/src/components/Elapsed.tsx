// How long something has been going, ticking by itself: only this text renders every second.
import { useEffect, useState } from "react";
import { clock } from "../lib/runPage";

export function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);
  // no live region: a screen reader would read out every second
  return <span className="elapsed">{clock(now / 1000 - since)}</span>;
}
