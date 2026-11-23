import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { PredictResponse } from '../api/types';
import { CatalogDrawer } from '../components/drawers/CatalogDrawer';
import { AnswerPanel } from '../components/identify/AnswerPanel';
import { EvidenceCards } from '../components/identify/EvidenceCards';
import { FamilyScaleGuide } from '../components/identify/FamilyScaleGuide';
import { TopBar } from '../components/layout/TopBar';
import { ComingSoonPage } from '../components/soon/ComingSoonPage';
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

describe('TopBar & ComingSoonPage', () => {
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

  it('names the planned feature and links back to Identify', () => {
    const onGoIdentify = vi.fn();
    render(<ComingSoonPage route="gallery" onGoIdentify={onGoIdentify} />);
    expect(screen.getByRole('heading', { name: 'Gallery' })).toBeInTheDocument();
    expect(screen.getByText('COMING SOON')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Identify an aircraft' }));
    expect(onGoIdentify).toHaveBeenCalled();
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
