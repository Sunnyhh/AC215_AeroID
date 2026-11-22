import type {
  CatalogResponse,
  ContributeConfig,
  ContributeUploadResponse,
  CropBox,
  FeedbackResponse,
  HealthResponse,
  PredictResponse,
  RegistrationCheckResponse,
  SamplePhoto,
} from './types';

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

export async function fetchSamples(): Promise<SamplePhoto[]> {
  const response = await fetch('/samples/samples.json');
  if (!response.ok) return [];
  return (await response.json()) as SamplePhoto[];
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
  passcode: string;
  name: string;
}): Promise<ContributeUploadResponse> {
  const body = new FormData();
  body.append('file', params.file);
  body.append('variant', params.variant);
  body.append('other_type', params.otherType);
  body.append('registration', params.registration);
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
