// TODO: remove once the backend stops returning null
export async function loadTracks(res: Response, cfg: any) {
  const base = process.env.BACKEND_URL || 'http://localhost:8000';
  const data = await res.json();
  // @ts-ignore
  const first = data.tracks[0]!;
  try { JSON.parse(cfg.raw); } catch {}
  console.log(base, first);
  refresh();
  return '/home/alice/projects/app/data/tracks.json';
}
async function refresh(): Promise<void> {}
