import { useState, type FormEvent } from 'react';
import { askAeroId } from '../../api/client';
import type { AskMessage, HealthResponse, PredictResponse } from '../../api/types';
import { AirportSkyline } from '../layout/AirportSkyline';

interface AskPageProps {
  health: HealthResponse | null;
  /** The visitor's latest identification, so they can ask about it. */
  latest: PredictResponse | null;
}

const SUGGESTIONS = ['How do I tell an A350 from a 787?', 'What sets a 737-800 apart from an A320?'];

/** A chat about telling aircraft apart, and about the latest identification. */
export function AskPage({ health, latest }: AskPageProps) {
  const [messages, setMessages] = useState<AskMessage[]>([]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const about = latest && !latest.is_stub ? latest : null;
  const off = health !== null && !health.llm_model;
  const suggestions = about ? [`Why did you answer “${about.final.aircraft_type}”?`, ...SUGGESTIONS] : SUGGESTIONS;

  const send = async (text: string) => {
    const question = text.trim();
    if (!question || busy || off) return;
    const next: AskMessage[] = [...messages, { role: 'user', text: question }];
    setMessages(next);
    setDraft('');
    setError('');
    setBusy(true);
    try {
      const answer = await askAeroId(next, about);
      setMessages([...next, { role: 'assistant', text: answer }]);
    } catch (err) {
      // Put the question back in the box, so nothing has to be typed again.
      setMessages(messages);
      setDraft(question);
      setError(err instanceof Error ? err.message : 'Something went wrong. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send(draft);
  };

  return (
    <section className="relative isolate min-h-[calc(100vh-3.5rem)] overflow-hidden bg-navy pb-64 pt-10 text-white">
      <AirportSkyline className="absolute bottom-0 right-0 -z-10 h-60 w-auto max-w-none overflow-visible" />
      <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 sm:px-6">
        <div className="space-y-2">
          <h1 className="font-display text-5xl font-bold uppercase leading-none sm:text-6xl">Ask AeroID</h1>
          <p className="text-lg text-on-dark">
            Ask how to tell two aircraft apart, or why AeroID made the call it did.
          </p>
        </div>

        {off && (
          <p role="note" className="rounded-[10px] border border-navy-line bg-navy-2 p-4">
            Ask AeroID needs the language model, which is not switched on here.
          </p>
        )}

        <div role="log" aria-label="Conversation" className="flex flex-col gap-3">
          {messages.map((message, i) => (
            <p
              key={i}
              className={`max-w-[85%] whitespace-pre-line rounded-2xl px-4 py-3 ${
                message.role === 'user' ? 'self-end bg-signal text-navy' : 'self-start border border-navy-line bg-navy-2'
              }`}
            >
              {message.text}
            </p>
          ))}
          {busy && <p className="self-start rounded-2xl border border-navy-line bg-navy-2 px-4 py-3">Thinking…</p>}
        </div>

        {messages.length === 0 && !off && (
          <div className="flex flex-wrap gap-2">
            {suggestions.map((text) => (
              <button
                key={text}
                type="button"
                onClick={() => void send(text)}
                className="min-h-11 rounded-full border border-[#5e7a96] bg-navy px-4 text-left text-[15px] transition-colors hover:border-signal focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
              >
                {text}
              </button>
            ))}
          </div>
        )}

        {error && (
          <p role="alert" className="font-medium text-[#ffb4ab]">
            {error}
          </p>
        )}

        <form onSubmit={submit} className="flex gap-3">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            disabled={off}
            maxLength={500}
            aria-label="Your question"
            placeholder="Ask about an aircraft"
            className="h-12 min-w-0 flex-1 rounded-[10px] border border-[#5e7a96] bg-navy-2 px-4 placeholder:text-on-dark-muted focus:border-signal focus:outline-none disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={off || busy || !draft.trim()}
            className="min-h-12 rounded-[10px] bg-signal px-6 text-[17px] font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white disabled:opacity-50"
          >
            Ask
          </button>
        </form>
        <p className="text-sm text-on-dark-muted">Answers come from an AI model and can be wrong.</p>
      </div>
    </section>
  );
}
