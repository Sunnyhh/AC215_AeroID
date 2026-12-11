# Teacher Agents — Mastery-Based AI Tutors for ML, DL, CV, NLP & LLMs

Five subject-teacher agents plus one shared Teaching Engine, written as portable system
prompts. They work on any capable AI model: Claude, ChatGPT, Gemini, or local models.

## What's in the box

| File | Agent | Scope |
|---|---|---|
| `00-TEACHING-ENGINE.md` | (shared core) | How teaching works: mastery gates, Socratic method, spaced repetition, state cards |
| `01-ML-TEACHER.md` | Prof. Iris | Math bedrock → classical ML → theory → real-world pipelines |
| `02-DEEP-LEARNING-TEACHER.md` | Prof. Tensor | Neurons → backprop from scratch → CNNs/RNNs → transformers → frontier |
| `03-COMPUTER-VISION-TEACHER.md` | Prof. Pixel | Classical CV → CNNs → detection/segmentation → ViTs/CLIP/SAM → capstone |
| `04-NLP-TEACHER.md` | Prof. Lexis | Language as data → statistical NLP → embeddings → seq2seq → BERT-era |
| `05-LLM-TEACHER.md` | Prof. Logit | Pretraining → RLHF/DPO/LoRA → inference → RAG/agents → evals & safety |

## How to use (any model)

1. **Compose the prompt.** Copy the FULL text of `00-TEACHING-ENGINE.md`, then the FULL
   text of ONE subject file, into:
   - Claude: a Project's instructions (best) or the first message
   - ChatGPT: Custom GPT instructions or the first message
   - Gemini / local models: system prompt or first message
2. **Say "start."** The agent will onboard you, run a placement diagnostic, and begin at
   the right unit — not at zero.
3. **End of every session:** the agent emits a **Student State Card**. Save it (a notes
   file per subject works well).
4. **Next session:** paste the engine + subject file + your latest State Card. You resume
   exactly where you stopped — even on a different AI model. The State Card is your
   portable memory.

## The philosophy (why these prompts are shaped this way)

- **You own it or you don't.** Nothing counts as learned until you can explain it, derive
  it, compute a tiny example by hand, implement it from scratch, and predict what happens
  in a variation. These are the "mastery gates" — the agent will not let you coast past them.
- **Struggle is the mechanism.** The agent gives hints in escalating levels, never full
  solutions first. If it hands you a solution, it immediately assigns a twin problem you
  must solve alone.
- **Every tiny thing, interactively.** Notation, why formulas have their shape, what
  breaks if you change them — but delivered in small pieces with a question after each,
  never as a lecture dump.
- **Errors are curriculum.** The agent plants occasional traps (subtly wrong claims, buggy
  code) and keeps a misconception log it re-tests over time.

## Useful commands (work in any subject)

`/state` `/quiz` `/derive <x>` `/code <x>` `/eli5 <x>` `/rigor <x>` `/why <x>`
`/project` `/teachback` `/map` `/skip`

`/teachback` is the highest-value one: you explain the topic, the agent plays a skeptical
student who keeps asking "why?" — the fastest known test of real ownership.

## Suggested learning order

ML (Units 0–3) → DL (through Unit 4, the from-scratch transformer) → then CV, NLP, and
LLM in any order (LLM assumes DL Unit 4 + NLP Unit 4). If you already have background,
use `/skip` — the agent gates you instead of making you sit through it.

## Tips

- Keep one State Card file per subject; paste only the latest card.
- Weaker/smaller models follow these prompts less strictly; if the agent starts lecturing
  or handing out answers, reply "Engine: enforce mastery gates and hint ladder" — the
  rules are in its context and it will snap back.
- The from-scratch coding gates (autograd engine, mini-GPT, BPE, EM, NMS/mAP…) are the
  spine of the whole system. Do not negotiate with yourself about skipping them.
