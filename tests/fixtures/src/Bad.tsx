import { useEffect, useState } from 'react';

export function Panel({ open }: { open: boolean }) {
  if (open) {
    const [h, setH] = useState(0);
    useEffect(() => { setTimeout(() => setH(1), 0); }, []);
    return h;
  }
  return null;
}
