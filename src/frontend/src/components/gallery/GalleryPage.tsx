import { useEffect, useState } from 'react';
import { fetchGallery, galleryPhotoUrl } from '../../api/client';
import type { GalleryItem } from '../../api/types';

interface GalleryPageProps {
  onGoContribute: () => void;
}

function matches(item: GalleryItem, query: string): boolean {
  const plain = (text: string) => text.toLowerCase().replace(/[^a-z0-9]/g, '');
  return plain(`${item.aircraft} ${item.registration ?? ''}`).includes(plain(query));
}

/** The team's own photos, each with its aircraft type and registration. */
export function GalleryPage({ onGoContribute }: GalleryPageProps) {
  const [items, setItems] = useState<GalleryItem[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState('');

  useEffect(() => {
    let active = true;
    fetchGallery()
      .then((loaded) => active && setItems(loaded))
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, []);

  const shown = items?.filter((item) => matches(item, query)) ?? [];

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-8 px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="space-y-2">
          <h1 className="font-display text-6xl font-bold uppercase leading-none">Gallery</h1>
          <p className="text-lg text-ink-muted">Photos taken by the team, labelled by type and registration.</p>
        </div>
        {items && items.length > 0 && (
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search the gallery"
            placeholder="Type or registration"
            className="h-12 w-full rounded-[10px] border border-rule-strong bg-surface px-4 focus:border-accent focus:outline-none sm:w-72"
          />
        )}
      </div>

      {failed ? (
        <p role="alert" className="text-red-700">
          Could not load the gallery. Check the connection and reload the page.
        </p>
      ) : !items ? (
        <p role="status" className="text-ink-muted">
          Loading photos…
        </p>
      ) : items.length === 0 ? (
        <div className="flex flex-col items-start gap-4 rounded-[20px] border-2 border-dashed border-rule-strong p-8">
          <p className="font-display text-4xl font-bold uppercase leading-none">No photos yet</p>
          <p className="text-ink-muted">
            Photos appear here when a contributor uploads them and ticks “Show in the public Gallery”.
          </p>
          <button
            type="button"
            onClick={onGoContribute}
            className="inline-flex min-h-12 items-center rounded-[10px] bg-signal px-6 text-[17px] font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            Contribute photos
          </button>
        </div>
      ) : shown.length === 0 ? (
        <p className="text-ink-muted">No photos match “{query}”.</p>
      ) : (
        <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {shown.map((item) => (
            <li key={item.image_id} className="overflow-hidden rounded-[14px] border border-rule bg-surface">
              <a href={galleryPhotoUrl(item.image_id)} target="_blank" rel="noreferrer">
                <img
                  src={galleryPhotoUrl(item.image_id)}
                  alt={item.aircraft}
                  loading="lazy"
                  className="aspect-[3/2] w-full bg-subtle object-cover"
                />
              </a>
              <div className="flex items-baseline justify-between gap-3 p-4">
                <h2 className="font-semibold">{item.aircraft}</h2>
                {item.registration && <p className="font-mono text-sm text-ink-muted">{item.registration}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
