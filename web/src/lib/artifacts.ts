// Artifacts are stored by the hash of their content, so one that was read never changes: the last
// ones are kept, and a run page that polls reads each only once.
import { api } from "../api";
import type { ArtifactValue } from "../types";

const KEEP = 60;

export class ArtifactCache {
  private have = new Map<string, Promise<ArtifactValue>>();

  constructor(
    private read: (hash: string) => Promise<ArtifactValue>,
    private keep = KEEP,
  ) {}

  get(hash: string): Promise<ArtifactValue> {
    const had = this.have.get(hash);
    const p = had ?? this.read(hash);
    this.have.delete(hash);
    this.have.set(hash, p); // the newest last
    if (!had) {
      p.catch(() => this.have.delete(hash)); // a failed read is tried again next time
      if (this.have.size > this.keep) this.have.delete(this.have.keys().next().value!);
    }
    return p;
  }
}

const cache = new ArtifactCache((hash) => api.artifact(hash));

export const loadArtifact = (hash: string): Promise<ArtifactValue> => cache.get(hash);
