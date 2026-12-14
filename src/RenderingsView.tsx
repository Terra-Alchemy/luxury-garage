import {useEffect, useState} from 'react';

type Category = 'all' | 'exterior' | 'interior';

interface Rendering {
  id: string;
  title: string;
  category: 'exterior' | 'interior';
  src: string;
  caption: string;
  featured?: boolean;
}

const RENDERINGS: Rendering[] = [
  {
    id: 'hero-front-elevation',
    title: 'Front Gable Elevation',
    category: 'exterior',
    src: './renderings/hero-front-elevation.jpg',
    caption: 'Symmetrical twilight elevation with warm interior linear pendants, cedar-lined overhang, FJ40 plinth, and lit desert cactus courtyard.',
    featured: true,
  },
  {
    id: 'exterior-1-front-left-hero',
    title: 'Front-Left Three-Quarter Hero',
    category: 'exterior',
    src: './renderings/exterior-1-front-left-hero.jpg',
    caption: 'Standing-seam matte-black facade with glowing clerestories, outdoor dining court, herringbone brick paving, and palo verde planter.',
  },
  {
    id: 'exterior-2-front-right-courtyard',
    title: 'Olive Tree & Courtyard Plinth',
    category: 'exterior',
    src: './renderings/exterior-2-front-right-courtyard.jpg',
    caption: 'Framed through the uplighted multi-trunk olive tree toward the FJ40 on its concrete plinth, outdoor fire pit, and glowing gallery.',
  },
  {
    id: 'exterior-3-courtyard-approach',
    title: 'Low Courtyard Approach',
    category: 'exterior',
    src: './renderings/exterior-3-courtyard-approach.jpg',
    caption: 'Eye-level arrival past the FJ40 flanked by the dining table and linear gas fire-pit lounge, looking straight into the pavilion.',
  },
  {
    id: 'exterior-4-aerial-overview',
    title: 'Elevated Aerial Overview',
    category: 'exterior',
    src: './renderings/exterior-4-aerial-overview.jpg',
    caption: 'Twilight drone view showing the four glowing skylights, warm spill onto the rear motor court, lit entry bollards, and Sonoran desert.',
  },
  {
    id: 'exterior-5-side-bays',
    title: 'Side Elevation & Hydraulic Bays',
    category: 'exterior',
    src: './renderings/exterior-5-side-bays.jpg',
    caption: 'Motor-court perspective with glazed garage bays and three open hydraulic canopy doors illuminating the stacked Porsche collection.',
  },
  {
    id: 'exterior-6-golden-hour-courtyard',
    title: 'Golden Hour Courtyard & Gable',
    category: 'exterior',
    src: './renderings/exterior-6-golden-hour-courtyard.jpg',
    caption: 'Elevated late-afternoon perspective across the herringbone brick courtyard, FJ40 plinth, fire-pit lounge, and open canopy doors against the Sonoran desert.',
  },
  {
    id: 'interior-1-lounge-gallery',
    title: 'Lounge, Library & Car Gallery',
    category: 'interior',
    src: './renderings/interior-1-lounge-gallery.jpg',
    caption: 'Wide interior tying together the cognac leather sectional, oak library bookcase with rolling ladder, terrazzo bar, and 4-post lifts.',
  },
  {
    id: 'interior-2-lifts-tool-wall',
    title: 'Car Lifts & Workshop Wall',
    category: 'interior',
    src: './renderings/interior-2-lifts-tool-wall.jpg',
    caption: 'Looking forward past the elevated classic 911 and illuminated terracotta-and-sage tool wall down the terrazzo aisle to the glass gable.',
  },
  {
    id: 'interior-3-car-gallery',
    title: 'Collector Bays & 4-Post Lifts',
    category: 'interior',
    src: './renderings/interior-3-car-gallery.jpg',
    caption: 'Guards Red 911 GT3 and classic Porsches beneath matte-black hydraulic lifts catching overhead linear LED reflections.',
  },
  {
    id: 'interior-4-library-kitchen',
    title: 'Library, Kitchenette & Bar',
    category: 'interior',
    src: './renderings/interior-4-library-kitchen.jpg',
    caption: 'Oak bookcase with rolling ladder, indoor olive tree, terracotta and sage cabinetry, twin island pendants, and waterfall terrazzo bar.',
  },
  {
    id: 'interior-5-ceiling-pendants',
    title: 'Cedar Slat Ceiling & Linear Pendants',
    category: 'interior',
    src: './renderings/interior-5-ceiling-pendants.jpg',
    caption: 'Upward architectural view of the acoustic cedar slat gable, black steel A-frame trusses, blue-hour skylights, and glowing linear LEDs.',
  },
];

const EXTERIOR_COUNT = RENDERINGS.filter(r => r.category === 'exterior').length;
const INTERIOR_COUNT = RENDERINGS.filter(r => r.category === 'interior').length;

export default function RenderingsView({active}: {active: boolean}) {
  const [filter, setFilter] = useState<Category>('all');
  const [lightboxId, setLightboxId] = useState<string | null>(null);

  const visible = filter === 'all' ? RENDERINGS : RENDERINGS.filter(r => r.category === filter);
  const lightboxIdx = lightboxId ? visible.findIndex(r => r.id === lightboxId) : -1;
  const current = lightboxIdx >= 0 ? visible[lightboxIdx] : null;

  useEffect(() => {
    if (!active && lightboxId) setLightboxId(null);
  }, [active, lightboxId]);

  useEffect(() => {
    if (!current) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setLightboxId(null);
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        setLightboxId(visible[(lightboxIdx + 1) % visible.length].id);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        setLightboxId(visible[(lightboxIdx - 1 + visible.length) % visible.length].id);
      }
    };
    addEventListener('keydown', onKey);
    return () => removeEventListener('keydown', onKey);
  }, [current, lightboxIdx, visible]);

  const featured = visible.find(r => r.featured);
  const gridItems = featured ? visible.filter(r => r.id !== featured.id) : visible;

  return (
    <div className="rn-wrap">
      <div className="rn-inner">
        <header className="rn-head">
          <div className="rn-head-copy">
            <span className="kicker">Twilight studies · Sonoran Desert</span>
            <h1>Architectural Renderings</h1>
            <p>Photorealistic blue-hour exteriors and warm interior lighting studies derived directly from the 3D model.</p>
          </div>
          <div className="rn-filter" role="tablist" aria-label="Filter renderings">
            <button type="button" role="tab" aria-selected={filter === 'all'} className={filter === 'all' ? 'on' : undefined} onClick={() => setFilter('all')}>
              All <span>{RENDERINGS.length}</span>
            </button>
            <button type="button" role="tab" aria-selected={filter === 'exterior'} className={filter === 'exterior' ? 'on' : undefined} onClick={() => setFilter('exterior')}>
              Exterior <span>{EXTERIOR_COUNT}</span>
            </button>
            <button type="button" role="tab" aria-selected={filter === 'interior'} className={filter === 'interior' ? 'on' : undefined} onClick={() => setFilter('interior')}>
              Interior <span>{INTERIOR_COUNT}</span>
            </button>
          </div>
        </header>

        {featured && (
          <article className="rn-hero">
            <button type="button" className="rn-card-btn" onClick={() => setLightboxId(featured.id)} aria-label={`Open ${featured.title} full screen`}>
              <div className="rn-img-frame rn-hero-frame">
                <img src={featured.src} alt={featured.title} decoding="async" />
                <span className="rn-badge">Hero · {featured.category}</span>
              </div>
              <div className="rn-card-body">
                <div>
                  <h2>{featured.title}</h2>
                  <p>{featured.caption}</p>
                </div>
                <span className="rn-expand" aria-hidden="true">View full screen →</span>
              </div>
            </button>
          </article>
        )}

        <div className="rn-grid">
          {gridItems.map(item => (
            <article key={item.id} className="rn-card">
              <button type="button" className="rn-card-btn" onClick={() => setLightboxId(item.id)} aria-label={`Open ${item.title} full screen`}>
                <div className="rn-img-frame">
                  <img src={item.src} alt={item.title} loading="lazy" decoding="async" />
                  <span className="rn-badge">{item.category}</span>
                </div>
                <div className="rn-card-body">
                  <div>
                    <h2>{item.title}</h2>
                    <p>{item.caption}</p>
                  </div>
                </div>
              </button>
            </article>
          ))}
        </div>
      </div>

      {current && (
        <div className="rn-lightbox" role="dialog" aria-modal="true" aria-label={current.title} onClick={() => setLightboxId(null)}>
          <div className="rn-lb-shell" onClick={e => e.stopPropagation()}>
            <div className="rn-lb-top">
              <div className="rn-lb-meta">
                <span className="rn-lb-count">{lightboxIdx + 1} / {visible.length}</span>
                <span className="rn-lb-cat">{current.category}</span>
              </div>
              <div className="rn-lb-actions">
                <a className="rn-lb-btn" href={current.src} download={`${current.id}.jpg`} title="Download JPEG">
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 3v12m0 0 4-4m-4 4-4-4M4 19h16"/></svg>
                  <span>Download</span>
                </a>
                <button type="button" className="rn-lb-btn rn-lb-close" onClick={() => setLightboxId(null)} aria-label="Close">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>
                </button>
              </div>
            </div>

            <div className="rn-lb-stage">
              <button
                type="button"
                className="rn-lb-nav rn-lb-prev"
                aria-label="Previous rendering"
                onClick={() => setLightboxId(visible[(lightboxIdx - 1 + visible.length) % visible.length].id)}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6"/></svg>
              </button>
              <img src={current.src} alt={current.title} />
              <button
                type="button"
                className="rn-lb-nav rn-lb-next"
                aria-label="Next rendering"
                onClick={() => setLightboxId(visible[(lightboxIdx + 1) % visible.length].id)}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>
              </button>
            </div>

            <div className="rn-lb-caption">
              <strong>{current.title}</strong>
              <p>{current.caption}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
