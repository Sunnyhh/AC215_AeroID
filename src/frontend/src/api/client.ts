import type {
  AskMessage,
  CatalogResponse,
  ContributeConfig,
  ContributeUploadResponse,
  CropBox,
  FeedbackResponse,
  GalleryItem,
  HealthResponse,
  PredictResponse,
  RegistrationCheckResponse,
} from './types';
import type { PlayRound, StoredRound } from '../data/playRounds';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '/api';

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function parseJson<T>(response: Response): Promise<T> {
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload === 'object' && 'detail' in payload && typeof payload.detail === 'string'
        ? payload.detail
        : `Request failed (HTTP ${response.status})`;
    throw new ApiError(response.status, detail);
  }
  return payload as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${API_BASE}/health`);
  return parseJson<HealthResponse>(response);
}

/** The next answer in a conversation. `about` is the identification it may refer to. */
export async function askAeroId(messages: AskMessage[], about: PredictResponse | null): Promise<string> {
  const response = await fetch(`${API_BASE}/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      messages: messages.slice(-11), // an odd number, so it still starts with the visitor
      evidence: about && {
        answer: about.final.aircraft_type,
        reason: about.final.reasoning.slice(0, 600),
        guesses: about.vit.top_k.slice(0, 5).map(({ label, confidence }) => ({ label, confidence })),
        registration: about.ocr.registration,
        registry_type: about.registry.aircraft_type,
      },
    }),
  });
  return (await parseJson<{ answer: string }>(response)).answer;
}

export async function fetchGallery(): Promise<GalleryItem[]> {
  return parseJson<GalleryItem[]>(await fetch(`${API_BASE}/gallery`));
}

export function galleryPhotoUrl(imageId: string): string {
  return `${API_BASE}/gallery/photos/${imageId}`;
}

/** Dataset photos for the Play game, when this machine has them (see aeroid_app/play.py). */
export async function fetchPlayRounds(): Promise<PlayRound[]> {
  const stored = await parseJson<StoredRound[]>(await fetch(`${API_BASE}/play/rounds`));
  return stored.map((round) => ({
    ...round,
    src: `${API_BASE}/play/photos/${round.photo}`,
    credit: `FGVC-Aircraft dataset, ${round.license}`,
  }));
}

export async function fetchCatalog(): Promise<CatalogResponse> {
  const response = await fetch(`${API_BASE}/catalog`);
  return parseJson<CatalogResponse>(response);
}

/** Send original image bytes plus optional crop coordinates and optional tail registration. */
export async function predictAircraft(
  file: Blob,
  filename: string,
  options: { topK?: number; cropBox?: CropBox | null; registration?: string | null } = {},
): Promise<PredictResponse> {
  const body = new FormData();
  body.append('file', file, filename);
  if (options.cropBox) {
    body.append('crop_x', String(options.cropBox.x));
    body.append('crop_y', String(options.cropBox.y));
    body.append('crop_w', String(options.cropBox.width));
    body.append('crop_h', String(options.cropBox.height));
  }
  if (options.registration && options.registration.trim()) {
    body.append('registration', options.registration.trim());
  }
  const topK = options.topK ?? 5;
  const response = await fetch(`${API_BASE}/predict?top_k=${topK}`, {
    method: 'POST',
    body,
  });
  return parseJson<PredictResponse>(response);
}

/** The stages the backend reports one by one before the final answer. */
export type StageName = 'vit' | 'ocr' | 'registry';

/**
 * Identify a photo and hear about each stage as it finishes.
 *
 * The backend answers with one JSON object per line: first the stages ("vit", "ocr",
 * "registry") as each completes, then "final" with the complete response. `onStage` is
 * called for every stage line; the promise resolves with the final response.
 */
export async function predictAircraftStream(
  file: Blob,
  filename: string,
  onStage: (stage: StageName, data: unknown) => void,
  topK = 5,
): Promise<PredictResponse> {
  const body = new FormData();
  body.append('file', file, filename);
  const response = await fetch(`${API_BASE}/predict/stream?top_k=${topK}`, { method: 'POST', body });
  if (!response.ok || !response.body) {
    return parseJson<PredictResponse>(response); // a rejected upload: throws ApiError with the reason
  }

  let final: PredictResponse | null = null;
  const handleLine = (line: string) => {
    if (!line.trim()) return;
    const event = JSON.parse(line) as { stage: string; data?: unknown; status?: number; detail?: string };
    if (event.stage === 'final') {
      final = event.data as PredictResponse;
    } else if (event.stage === 'error') {
      throw new ApiError(event.status ?? 500, event.detail ?? 'Something went wrong. Please try again.');
    } else if (event.stage === 'vit' || event.stage === 'ocr' || event.stage === 'registry') {
      onStage(event.stage, event.data);
    }
  };

  // Lines can arrive split across network chunks, so text is buffered up to each newline.
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value ?? new Uint8Array(), { stream: !done });
    let newline = buffer.indexOf('\n');
    while (newline >= 0) {
      handleLine(buffer.slice(0, newline));
      buffer = buffer.slice(newline + 1);
      newline = buffer.indexOf('\n');
    }
    if (done) break;
  }
  handleLine(buffer);
  if (!final) throw new ApiError(502, 'The answer was cut off. Please try again.');
  return final;
}

export async function submitFeedback(params: {
  requestId: string;
  verdict: 'correct' | 'wrong';
  predictedType?: string;
  correctVariant?: string;
  note?: string;
}): Promise<FeedbackResponse> {
  const response = await fetch(`${API_BASE}/feedback`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      request_id: params.requestId,
      verdict: params.verdict,
      predicted_type: params.predictedType,
      correct_variant: params.correctVariant,
      note: params.note,
    }),
  });
  return parseJson<FeedbackResponse>(response);
}

export async function fetchContributeConfig(): Promise<ContributeConfig> {
  const response = await fetch(`${API_BASE}/contribute/config`);
  return parseJson<ContributeConfig>(response);
}

export async function fetchContributorNames(passcode: string): Promise<string[]> {
  const response = await fetch(`${API_BASE}/contribute/names`, {
    headers: { 'X-Contribute-Passcode': passcode },
  });
  const data = await parseJson<{ names: string[] }>(response);
  return data.names;
}

export async function fetchKnownRegistrations(passcode: string): Promise<Record<string, string>> {
  const response = await fetch(`${API_BASE}/contribute/registrations`, {
    headers: { 'X-Contribute-Passcode': passcode },
  });
  return parseJson<Record<string, string>>(response);
}

export async function validateRegistration(value: string): Promise<RegistrationCheckResponse> {
  const response = await fetch(
    `${API_BASE}/contribute/registration?value=${encodeURIComponent(value)}`,
  );
  return parseJson<RegistrationCheckResponse>(response);
}

export async function uploadContribution(params: {
  file: File;
  variant: string;
  otherType: string;
  registration: string;
  gallery: boolean;
  passcode: string;
  name: string;
}): Promise<ContributeUploadResponse> {
  const body = new FormData();
  body.append('file', params.file);
  body.append('variant', params.variant);
  body.append('other_type', params.otherType);
  body.append('registration', params.registration);
  body.append('gallery', String(params.gallery));
  const response = await fetch(`${API_BASE}/contribute`, {
    method: 'POST',
    body,
    headers: {
      'X-Contribute-Passcode': params.passcode,
      'X-Contribute-Name': params.name,
    },
  });
  return parseJson<ContributeUploadResponse>(response);
}
