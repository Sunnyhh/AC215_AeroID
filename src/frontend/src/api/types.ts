export type StageStatus =
  | 'ok'
  | 'no_match'
  | 'skipped'
  | 'not_configured'
  | 'stub'
  | 'error';

export type ConfidenceTier = 'high' | 'moderate' | 'low';
export type ConfidenceLabel = 'high' | 'medium' | 'low';
export type AgreementKind = 'variant' | 'family' | 'none' | 'not_in_model';
export type RouterDecision = 'accept_vit' | 'accept_registry' | 'escalate_llm' | 'abstain';
export type AnswerKind = 'variant' | 'family' | 'uncertain' | 'conflict';
export type SynthesisMethod =
  | 'vit_direct'
  | 'registry_verified'
  | 'registry_override'
  | 'conflict'
  | 'llm_synthesis'
  | 'abstain'
  | 'stub';
export type DecidedBy = 'vit' | 'registry' | 'llm' | 'stub';
export type StepSource = 'photo' | 'registry' | 'both';

export interface StepSources {
  manufacturer: StepSource | null;
  family: StepSource | null;
  variant: StepSource | null;
}

export interface CropBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface AttentionMap {
  grid_size: number;
  values: number[];
}

export interface VitCandidate {
  variant: string;
  family: string;
  manufacturer: string;
  label: string;
  confidence: number;
}

export interface VitResult {
  status: StageStatus;
  latency_ms: number;
  variant: string;
  family: string;
  manufacturer: string;
  label: string;
  confidence: number;
  family_confidence: number;
  confidence_tier: ConfidenceTier;
  is_low_confidence: boolean;
  top_k: VitCandidate[];
  model_view_box?: CropBox | null;
  attention_map?: AttentionMap | null;
}

export interface OcrCandidate {
  text: string;
  normalized: string | null;
  recognised: boolean;
  confidence: number | null;
  bbox: CropBox | null;
}

export interface OcrResult {
  status: StageStatus;
  latency_ms: number;
  registration: string | null;
  recognised: boolean | null;
  raw_text: string | null;
  confidence: number | null;
  bbox: CropBox | null;
  candidates: OcrCandidate[];
  detail: string | null;
}

export interface RegistryResult {
  status: StageStatus;
  latency_ms: number;
  is_demo?: boolean;
  registration: string | null;
  aircraft_type: string | null;
  mapped_variant: string | null;
  agreement: AgreementKind | null;
  matches_vit: boolean | null;
  vit_rank: number | null;
  operator: string | null;
  record_date: string | null;
  source: string | null;
  source_url: string | null;
  detail: string | null;
}

export interface RouterResult {
  status: StageStatus;
  latency_ms: number;
  decision: RouterDecision | null;
  score: number | null;
  reason: string | null;
}

export interface FinalResult {
  status: StageStatus;
  method: SynthesisMethod;
  decided_by: DecidedBy;
  answer_kind: AnswerKind;
  aircraft_type: string;
  variant: string | null;
  family: string | null;
  manufacturer: string | null;
  confidence: number | null;
  confidence_label: ConfidenceLabel;
  is_uncertain: boolean;
  has_conflict?: boolean;
  step_sources?: StepSources;
  reasoning: string;
  model_name: string | null;
  escalated: boolean;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_cost_usd: number | null;
  latency_ms: number;
}

export interface PipelineMeta {
  model: string;
  total_latency_ms: number;
  low_confidence_threshold: number;
  family_confidence_threshold: number;
  high_confidence_threshold: number;
}

export interface PredictResponse {
  schema_version: 2;
  request_id: string;
  filename: string;
  is_stub: boolean;
  crop_applied: boolean;
  user_registration?: string | null;
  pipeline: PipelineMeta;
  vit: VitResult;
  ocr: OcrResult;
  registry: RegistryResult;
  router: RouterResult;
  final: FinalResult;
}

export interface HealthStages {
  vit: StageStatus;
  ocr: StageStatus;
  registry: StageStatus;
  router: StageStatus;
  synthesis: StageStatus;
}

export interface HealthResponse {
  status: 'ok';
  model: string;
  is_stub: boolean;
  img_size: number | null;
  num_classes: number;
  low_confidence_threshold: number;
  family_confidence_threshold: number;
  high_confidence_threshold: number;
  stages: HealthStages;
  /** The LLM that gives the final answer, when one is switched on. */
  llm_model?: string | null;
}

export interface CatalogEntry {
  variant: string;
  label: string;
  family: string;
  manufacturer: string;
  fgvc_variant: string | null;
  in_model: boolean;
  aliases: string[];
}

export interface CatalogResponse {
  model: string;
  total_classes: number;
  supported_count: number;
  upcoming_count: number;
  manufacturers: string[];
  classes: CatalogEntry[];
}

export interface ContributeClass {
  variant: string;
  label: string;
  family: string;
  manufacturer: string;
  fgvc_variant: string | null;
  aliases: string[];
}

export interface ContributeConfig {
  max_upload_mb: number;
  other: string;
  classes: ContributeClass[];
}

export interface RegistrationCheckResponse {
  registration: string;
  recognised: boolean;
}

export interface ContributeUploadResponse {
  image_id: string;
  duplicate: boolean;
  registration: string | null;
  variant: string;
  warnings: string[];
}

export interface AskMessage {
  role: 'user' | 'assistant';
  text: string;
}

/** A photo in the public Gallery. */
export interface GalleryItem {
  image_id: string;
  aircraft: string;
  registration: string | null;
  added_at: string;
}

export interface FeedbackResponse {
  status: 'recorded';
  request_id: string;
  verdict: 'correct' | 'wrong';
}

export interface HistoryItem {
  id: string;
  timestamp: string;
  filename: string;
  cropBox: CropBox | null;
  thumbnailDataUrl: string;
  response: PredictResponse;
}
