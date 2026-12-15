import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { HealthResponse, PredictResponse } from '../api/types';
import { CatalogDrawer } from '../components/drawers/CatalogDrawer';
import { AnswerPanel } from '../components/identify/AnswerPanel';
import { EvidenceCards } from '../components/identify/EvidenceCards';
import { FamilyScaleGuide } from '../components/identify/FamilyScaleGuide';
import { TopBar } from '../components/layout/TopBar';
import { AskPage } from '../components/ask/AskPage';
import { GalleryPage } from '../components/gallery/GalleryPage';
import { HangarPage } from '../components/hangar/HangarPage';
import { PlayPage } from '../components/play/PlayPage';
import { PLAY_ROUNDS, ROUNDS_PER_GAME, newGame } from '../data/playRounds';
import { CARDS, cardForVariant } from '../data/cards';
import { cardEarnedBy } from '../hooks/useHangar';
import { expandAircraftQuery, indexClasses, searchClasses } from '../lib/taxonomySearch';

function makeResponse(overrides: Partial<PredictResponse> = {}): PredictResponse {
  return {
    schema_version: 2,
    request_id: 'req-abc123',
    filename: 'sample.jpg',
    is_stub: false,
    crop_applied: false,
    user_registration: null,
    pipeline: {
      model: 'vit-s16-384-box-strong-e30',
      total_latency_ms: 390,
      low_confidence_threshold: 0.35,
      family_confidence_threshold: 0.5,
      high_confidence_threshold: 0.65,
    },
    vit: {
      status: 'ok',
      latency_ms: 388,
      variant: 'A318',
      family: 'A320',
      manufacturer: 'Airbus',
      label: 'Airbus A318',
      confidence: 0.6,
      family_confidence: 0.74,
      confidence_tier: 'moderate',
      is_low_confidence: false,
      top_k: [
        {
          variant: 'A318',
          family: 'A320',
          manufacturer: 'Airbus',
          label: 'Airbus A318',
          confidence: 0.6,
        },
        {
          variant: 'A319',
          family: 'A320',
          manufacturer: 'Airbus',
          label: 'Airbus A319',
          confidence: 0.08,
        },
        {
          variant: 'A320',
          family: 'A320',
          manufacturer: 'Airbus',
          label: 'Airbus A320',
          confidence: 0.06,
        },
      ],
    },
    ocr: {
      status: 'not_configured',
      latency_ms: 0,
      registration: null,
      recognised: null,
      raw_text: null,
      confidence: null,
      bbox: null,
      candidates: [],
      detail: null,
    },
    registry: {
      status: 'skipped',
      latency_ms: 0,
      is_demo: true,
      registration: null,
      aircraft_type: null,
      mapped_variant: null,
      agreement: null,
      matches_vit: null,
      vit_rank: null,
      operator: null,
      record_date: null,
      source: null,
      source_url: null,
      detail: null,
    },
    router: {
      status: 'not_configured',
      latency_ms: 0,
      decision: null,
      score: null,
      reason: null,
    },
    final: {
      status: 'ok',
      method: 'vit_direct',
      decided_by: 'vit',
      answer_kind: 'family',
      aircraft_type: 'Airbus A320 family',
      variant: 'A318',
      family: 'A320',
      manufacturer: 'Airbus',
      confidence: 0.74,
      confidence_label: 'medium',
      is_uncertain: false,
      has_conflict: false,
      step_sources: { manufacturer: 'photo', family: 'photo', variant: null },
      reasoning: 'Closest visual match is A318; could also be A319 or A320.',
      model_name: null,
      escalated: false,
      input_tokens: null,
      output_tokens: null,
      estimated_cost_usd: null,
      latency_ms: 1,
    },
    ...overrides,
  };
}

describe('taxonomySearch', () => {
  it('expands Boeing and Airbus customer/engine codes to base classes', () => {
    expect(expandAircraftQuery('a330343')).toContain('a330300');
    expect(expandAircraftQuery('7378as')).toContain('737800');
    expect(expandAircraftQuery('a320214')).toContain('a320');
  });

  it('finds aircraft by ICAO alias and stripped subcode', () => {
    const indexed = indexClasses([
      {
        variant: '737-800',
        label: 'Boeing 737-800',
        family: 'Boeing 737',
        manufacturer: 'Boeing',
        fgvc_variant: '737-800',
        aliases: ['B738'],
      },
      {
        variant: 'A330-300',
        label: 'Airbus A330-300',
        family: 'A330',
        manufacturer: 'Airbus',
        fgvc_variant: 'A330-300',
        aliases: ['A333'],
      },
    ]);
    expect(searchClasses(indexed, 'B738')[0]?.variant).toBe('737-800');
    expect(searchClasses(indexed, 'A330-343')[0]?.variant).toBe('A330-300');
  });
});

describe('AnswerPanel & FamilyScaleGuide', () => {
  it('renders a single candidate list, Seek depth meter with photo source, and opens aircraft profile', () => {
    const onOpenType = vi.fn();
    render(
      <AnswerPanel
        result={makeResponse()}
        catalogClasses={[]}
        onOpenAircraftType={onOpenType}
        onOpenCatalog={() => {}}
        onOpenDetails={() => {}}
      />,
    );
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Airbus A320 family');
    const meter = screen.getByLabelText(/Identification depth/i);
    expect(meter).toHaveTextContent('Airbus');
    expect(meter).toHaveTextContent('A320');
    expect(meter).toHaveTextContent('Variant');
    expect(screen.getByText(/Matched from photo/i)).toBeInTheDocument();
    // Single list with Confirm buttons (no duplicate "This is it" list in right column)
    expect(screen.queryByText('This is it')).not.toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Confirm' })).toHaveLength(3);
    fireEvent.click(screen.getByText(/About the Airbus A320 family/i));
    expect(onOpenType).toHaveBeenCalledWith({ variant: null, family: 'A320' });
  });

  it('deduplicates family and variant in depth meter when identical (e.g. Airbus / A380)', () => {
    const a380 = makeResponse({
      final: {
        ...makeResponse().final,
        answer_kind: 'variant',
        aircraft_type: 'Airbus A380',
        variant: 'A380',
        family: 'A380',
        manufacturer: 'Airbus',
        step_sources: { manufacturer: 'photo', family: 'photo', variant: 'photo' },
      },
    });
    render(
      <AnswerPanel
        result={a380}
        catalogClasses={[]}
        onOpenAircraftType={() => {}}
        onOpenCatalog={() => {}}
        onOpenDetails={() => {}}
      />,
    );
    const items = screen.getByLabelText(/Identification depth/i).querySelectorAll('li');
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent('Airbus');
    expect(items[1]).toHaveTextContent('A380');
  });

  it('discloses demo data, marks source, and allows confirming the overridden 787-8 headline', () => {
    const overridden = makeResponse({
      user_registration: 'PH-TFK',
      registry: {
        status: 'stub',
        latency_ms: 1,
        is_demo: true,
        registration: 'PH-TFK',
        aircraft_type: 'Boeing 787-8',
        mapped_variant: '787-8',
        agreement: 'not_in_model',
        matches_vit: false,
        vit_rank: null,
        operator: 'ArkeFly / TUI fly Netherlands',
        record_date: null,
        source: 'demo_sample_records',
        source_url: null,
        detail: null,
      },
      final: {
        status: 'ok',
        method: 'registry_override',
        decided_by: 'registry',
        answer_kind: 'variant',
        aircraft_type: 'Boeing 787-8',
        variant: '787-8',
        family: 'Boeing 787',
        manufacturer: 'Boeing',
        confidence: null,
        confidence_label: 'medium',
        is_uncertain: false,
        has_conflict: false,
        step_sources: { manufacturer: 'registry', family: 'registry', variant: 'registry' },
        reasoning: 'Demo record for PH-TFK lists Boeing 787-8.',
        model_name: null,
        escalated: false,
        input_tokens: null,
        output_tokens: null,
        estimated_cost_usd: null,
        latency_ms: 1,
      },
    });
    render(
      <AnswerPanel
        result={overridden}
        catalogClasses={[]}
        onOpenAircraftType={() => {}}
        onOpenCatalog={() => {}}
        onOpenDetails={() => {}}
      />,
    );
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Boeing 787-8');
    // The registration is named in the short evidence line; its card is tested with EvidenceCards.
    expect(screen.getByText(/PH-TFK read from the photo/)).toBeInTheDocument();
    expect(screen.getByText('Demo data')).toBeInTheDocument();
    expect(screen.getByText(/Matched from demo data/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm Boeing 787-8' })).toBeInTheDocument();
  });

  it('surfaces an explicit conflict comparison when registration disagrees with photo', () => {
    const conflict = makeResponse({
      user_registration: 'G-EUPT',
      registry: {
        status: 'stub',
        latency_ms: 1,
        is_demo: true,
        registration: 'G-EUPT',
        aircraft_type: 'Airbus A319-131',
        mapped_variant: 'A319',
        agreement: 'none',
        matches_vit: false,
        vit_rank: null,
        operator: 'British Airways',
        record_date: null,
        source: 'demo_sample_records',
        source_url: null,
        detail: null,
      },
      final: {
        status: 'ok',
        method: 'conflict',
        decided_by: 'vit',
        answer_kind: 'conflict',
        aircraft_type: 'Photo and registration disagree',
        variant: null,
        family: null,
        manufacturer: null,
        confidence: null,
        confidence_label: 'low',
        is_uncertain: true,
        has_conflict: true,
        step_sources: { manufacturer: null, family: null, variant: null },
        reasoning: 'Demo record for G-EUPT lists Airbus A319, but the photo looks closest to Boeing 777-200.',
        model_name: null,
        escalated: false,
        input_tokens: null,
        output_tokens: null,
        estimated_cost_usd: null,
        latency_ms: 1,
      },
    });
    render(
      <AnswerPanel
        result={conflict}
        catalogClasses={[]}
        onOpenAircraftType={() => {}}
        onOpenCatalog={() => {}}
        onOpenDetails={() => {}}
      />,
    );
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      'Photo and registration disagree',
    );
    expect(screen.getByRole('status')).toHaveTextContent('Airbus A319-131');
    expect(screen.getByRole('status')).toHaveTextContent('British Airways');
  });

  it('renders to-scale fuselage comparison with source citation in FamilyScaleGuide', () => {
    render(
      <FamilyScaleGuide
        family="A320"
        candidateVariants={['A318', 'A319', 'A320']}
        onOpenAircraftType={() => {}}
      />,
    );
    expect(screen.getByText(/Airbus A320 family — to scale/i)).toBeInTheDocument();
    expect(screen.getByText('37.6 m')).toBeInTheDocument();
    expect(screen.getByText(/Airport Planning Manuals/i)).toBeInTheDocument();
  });

  it('closes drawers when Escape is pressed', () => {
    const onClose = vi.fn();
    render(
      <CatalogDrawer
        open
        catalog={null}
        loading={false}
        onClose={onClose}
        onGoContribute={() => {}}
      />,
    );
    fireEvent.keyDown(window, { key: 'Escape' });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe('TopBar', () => {
  it('links to every page and marks the current one', () => {
    const onNavigate = vi.fn();
    render(
      <TopBar
        route="hangar"
        onNavigate={onNavigate}
        health={null}
        healthError={false}
        historyCount={0}
        onOpenCatalog={() => {}}
        onOpenHistory={() => {}}
        onOpenDetails={() => {}}
      />,
    );
    for (const label of ['Identify', 'Hangar', 'Play', 'Gallery', 'Ask', 'Contribute']) {
      expect(screen.getByRole('button', { name: label })).toBeInTheDocument();
    }
    expect(screen.getByRole('button', { name: 'Hangar' })).toHaveAttribute('aria-current', 'page');
    fireEvent.click(screen.getByRole('button', { name: 'Play' }));
    expect(onNavigate).toHaveBeenCalledWith('play');
  });
});

describe('EvidenceCards', () => {
  it('shows each step as working until its result arrives', () => {
    const response = makeResponse();
    const { rerender } = render(<EvidenceCards health={null} progress={{}} final={null} loading />);
    expect(screen.getByText('Looking at the airframe…')).toBeInTheDocument();
    expect(screen.getByText('Reading the registration…')).toBeInTheDocument();
    expect(screen.getByText('Waiting for a registration…')).toBeInTheDocument();
    expect(screen.getByText('Deciding…')).toBeInTheDocument();

    // The classifier reports first: its card fills in while the others keep working.
    rerender(<EvidenceCards health={null} progress={{ vit: response.vit }} final={null} loading />);
    expect(screen.getByText(response.vit.label)).toBeInTheDocument();
    expect(screen.queryByText('Looking at the airframe…')).not.toBeInTheDocument();
    expect(screen.getByText('Reading the registration…')).toBeInTheDocument();
  });

  it('shows the registration, the registry record and who gave the verdict', () => {
    const response = makeResponse();
    render(
      <EvidenceCards
        health={null}
        loading={false}
        progress={{
          vit: response.vit,
          ocr: { ...response.ocr, status: 'ok', registration: 'B-1737', detail: 'Read from the photo and found in the registry.' },
          registry: { ...response.registry, status: 'ok', registration: 'B-1737', aircraft_type: '737-800', agreement: 'variant' },
        }}
        final={{ ...response.final, aircraft_type: 'Boeing 737-800', decided_by: 'registry', model_name: 'gemini-3.5-flash-lite' }}
      />,
    );
    expect(screen.getByText('B-1737')).toBeInTheDocument();
    expect(screen.getByText('737-800')).toBeInTheDocument();
    expect(screen.getByText('Matches the photo')).toBeInTheDocument();
    expect(screen.getByText(/the LLM checked it against the photo/)).toBeInTheDocument();
    expect(screen.getByText('gemini-3.5-flash-lite')).toBeInTheDocument();
  });

  it('says so when no registration could be read', () => {
    const response = makeResponse();
    render(
      <EvidenceCards
        health={null}
        loading={false}
        progress={{
          vit: response.vit,
          ocr: { ...response.ocr, status: 'no_match', registration: null },
          registry: { ...response.registry, status: 'skipped', aircraft_type: null },
        }}
        final={response.final}
      />,
    );
    expect(screen.getByText('None readable')).toBeInTheDocument();
    expect(screen.getByText('Not looked up')).toBeInTheDocument();
  });
});

describe('Hangar', () => {
  const confident = (variant: string, overrides: Partial<PredictResponse['final']> = {}) => {
    const response = makeResponse();
    return {
      ...response,
      is_stub: false,
      final: {
        ...response.final,
        answer_kind: 'variant' as const,
        variant,
        is_uncertain: false,
        has_conflict: false,
        decided_by: 'registry' as const,
        confidence_label: 'high' as const,
        ...overrides,
      },
    };
  };

  it('every card has artwork, facts and at least one variant that unlocks it', () => {
    expect(new Set(CARDS.map((card) => card.id)).size).toBe(CARDS.length);
    for (const card of CARDS) {
      expect(card.art).toBeTruthy();
      expect(card.unlockedBy.length).toBeGreaterThan(0);
      expect(card.intro.length).toBeGreaterThan(20);
      expect(card.spot.length).toBeGreaterThan(20);
    }
  });

  it('close relatives earn the card that shares their look', () => {
    expect(cardForVariant('767-300ER')?.id).toBe('767-300');
    expect(cardForVariant('747-8F')?.id).toBe('747-8');
    expect(cardForVariant('737 MAX 8')?.id).toBe('737-MAX-8');
    expect(cardForVariant('Fokker 70')).toBeNull();
  });

  it('only an answer the app stands behind earns a card', () => {
    expect(cardEarnedBy(confident('737-800'))?.id).toBe('737-800');
    expect(cardEarnedBy(confident('737-800', { decided_by: 'llm', confidence_label: 'medium' }))?.id).toBe('737-800');
    expect(cardEarnedBy(confident('737-800', { decided_by: 'llm', confidence_label: 'low' }))).toBeNull();
    expect(cardEarnedBy(confident('737-800', { answer_kind: 'family' }))).toBeNull();
    expect(cardEarnedBy(confident('737-800', { has_conflict: true }))).toBeNull();
    expect(cardEarnedBy({ ...confident('737-800'), is_stub: true })).toBeNull();
  });

  it('starts empty, with every card still to find', () => {
    const onGoIdentify = vi.fn();
    render(<HangarPage collection={{}} onGoIdentify={onGoIdentify} onClear={() => {}} />);
    expect(screen.getByText(`0 of ${CARDS.length} collected`)).toBeInTheDocument();
    expect(screen.getByText('No cards yet')).toBeInTheDocument();
    expect(screen.getByText('Airbus A380')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /unlock your first card/ }));
    expect(onGoIdentify).toHaveBeenCalled();
  });

  it('shows a collected card, flips it to the facts, and switches between cards', () => {
    render(
      <HangarPage
        collection={{
          A380: { unlockedAt: '2026-11-20T10:00:00.000Z', variant: 'A380', registration: 'A6-EOK' },
          '737-800': { unlockedAt: '2026-11-22T10:00:00.000Z', variant: '737-800', registration: 'B-1737' },
        }}
        onGoIdentify={() => {}}
        onClear={() => {}}
      />,
    );
    expect(screen.getByText(`2 of ${CARDS.length} collected`)).toBeInTheDocument();
    // The newest card is featured first: its registration is on the front.
    expect(screen.getByText('B-1737')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Flip card' }));
    expect(screen.getByRole('button', { name: 'Show the front' })).toBeInTheDocument();
    expect(screen.getByText(/flattened undersides/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Show the Airbus A380 card' }));
    expect(screen.getByText('A6-EOK')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Flip card' })).toBeInTheDocument();
  });
});

describe('Play', () => {
  /** The round on screen, found by its photo. */
  const currentRound = () => {
    const src = screen.getByAltText('The aircraft to identify').getAttribute('src');
    return PLAY_ROUNDS.find((round) => round.src === src)!;
  };

  it('every round has four different choices, a free photo and a recorded AeroID answer', () => {
    expect(new Set(PLAY_ROUNDS.map((round) => round.photo)).size).toBe(PLAY_ROUNDS.length);
    for (const round of PLAY_ROUNDS) {
      expect(new Set([round.answer, ...round.others]).size).toBe(4);
      expect(round.license).toBe('CC0');
      expect(round.source).toMatch(/^https:\/\/commons\.wikimedia\.org\//);
      expect(round.aeroid.answer).toBeTruthy();
    }
  });

  it('deals different photos, each with the right answer among its choices', () => {
    const game = newGame();
    expect(new Set(game.map((round) => round.photo)).size).toBe(ROUNDS_PER_GAME);
    for (const round of game) expect(round.choices).toContain(round.answer);
  });

  it('keeps AeroID\'s answer hidden until the visitor has picked, and then locks the choices', () => {
    render(<PlayPage onGoIdentify={() => {}} />);
    const round = currentRound();
    expect(screen.queryByText('Final answer')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: round.others[0] }));
    expect(screen.getByRole('status')).toHaveTextContent('Wrong');
    expect(screen.getByRole('status')).toHaveTextContent(round.aeroid.answer);
    expect(screen.getByRole('button', { name: round.answer })).toBeDisabled();
  });

  it('plays a whole game, scores both sides and starts again', () => {
    const onGoIdentify = vi.fn();
    render(<PlayPage onGoIdentify={onGoIdentify} />);
    let aeroid = 0;
    for (let i = 0; i < ROUNDS_PER_GAME; i += 1) {
      const round = currentRound();
      if (round.aeroid.correct) aeroid += 1;
      fireEvent.click(screen.getByRole('button', { name: round.answer }));
      fireEvent.click(screen.getByRole('button', { name: /Next photo|See the result/ }));
    }
    expect(screen.getByLabelText(`Score: you ${ROUNDS_PER_GAME}, AeroID ${aeroid}`)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      aeroid < ROUNDS_PER_GAME ? 'You beat the model' : "It's a draw",
    );
    fireEvent.click(screen.getByRole('button', { name: 'Identify your own photo' }));
    expect(onGoIdentify).toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Play again' }));
    expect(screen.getByLabelText('Score: you 0, AeroID 0')).toBeInTheDocument();
  });

  it('plays with other photos when it is given them', () => {
    const local = PLAY_ROUNDS.slice(0, 5).map((round) => ({ ...round, src: `/api/play/photos/${round.photo}` }));
    render(<PlayPage pool={local} onGoIdentify={() => {}} />);
    expect(screen.getByAltText('The aircraft to identify')).toHaveAttribute('src', expect.stringMatching(/^\/api\//));
  });

  it('draws the airport skyline as decoration only', () => {
    render(<PlayPage onGoIdentify={() => {}} />);
    expect(screen.getByTestId('airport-skyline')).toHaveAttribute('aria-hidden', 'true');
  });
});

describe('Gallery', () => {
  const serve = (body: unknown, status = 200) =>
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status })));
  afterEach(() => vi.unstubAllGlobals());

  it('starts empty and points to Contribute', async () => {
    serve([]);
    const onGoContribute = vi.fn();
    render(<GalleryPage onGoContribute={onGoContribute} />);
    expect(await screen.findByText('No photos yet')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Contribute photos' }));
    expect(onGoContribute).toHaveBeenCalled();
  });

  it('shows labelled photos and finds them by type or registration', async () => {
    serve([
      { image_id: 'f00000001', aircraft: 'Airbus A319', registration: 'G-EUPT', added_at: '2026-12-01' },
      { image_id: 'f00000002', aircraft: 'Boeing 787-9', registration: null, added_at: '2026-11-30' },
    ]);
    render(<GalleryPage onGoContribute={() => {}} />);
    expect(await screen.findByAltText('Airbus A319')).toHaveAttribute('src', '/api/gallery/photos/f00000001');
    fireEvent.change(screen.getByLabelText('Search the gallery'), { target: { value: 'geupt' } });
    expect(screen.queryByAltText('Boeing 787-9')).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Search the gallery'), { target: { value: 'zzz' } });
    expect(screen.getByText(/No photos match/)).toBeInTheDocument();
  });

  it('says so when the gallery cannot be loaded', async () => {
    serve({ detail: 'broken' }, 500);
    render(<GalleryPage onGoContribute={() => {}} />);
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Could not load the gallery'));
  });
});

describe('Ask', () => {
  afterEach(() => vi.unstubAllGlobals());
  const reply = (body: unknown, status = 200) => {
    const fetchMock = vi.fn<typeof fetch>(async () => new Response(JSON.stringify(body), { status }));
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  };

  it('answers a question and sends the latest identification along', async () => {
    const fetchMock = reply({ answer: 'The registry listed it.' });
    render(<AskPage health={null} latest={makeResponse()} />);
    fireEvent.click(screen.getByRole('button', { name: /Why did you answer/ }));
    expect(await screen.findByText('The registry listed it.')).toBeInTheDocument();
    const sent = JSON.parse(String(fetchMock.mock.calls[0][1]?.body));
    expect(sent.evidence.answer).toBe('Airbus A320 family');
    expect(sent.messages).toHaveLength(1);
  });

  it('keeps the question when the answer fails', async () => {
    reply({ detail: 'Please try again.' }, 502);
    render(<AskPage health={null} latest={null} />);
    fireEvent.change(screen.getByLabelText('Your question'), { target: { value: 'A350 or 787?' } });
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Please try again.');
    expect(screen.getByLabelText('Your question')).toHaveValue('A350 or 787?');
  });

  it('says so when the language model is off', () => {
    render(<AskPage health={{ llm_model: null } as HealthResponse} latest={null} />);
    expect(screen.getByRole('note')).toHaveTextContent('not switched on');
    expect(screen.getByLabelText('Your question')).toBeDisabled();
  });
});
