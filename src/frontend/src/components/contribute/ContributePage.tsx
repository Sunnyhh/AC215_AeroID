import { useCallback, useEffect, useRef, useState } from 'react';
import { Upload, X } from 'lucide-react';
import {
  ApiError,
  fetchContributeConfig,
  fetchContributorNames,
  fetchKnownRegistrations,
  uploadContribution,
  validateRegistration,
} from '../../api/client';
import { indexClasses, type IndexedClass } from '../../lib/taxonomySearch';
import { TaxonomyCombobox } from './TaxonomyCombobox';

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
const PASSCODE_KEY = 'aeroid-passcode';
const NAME_KEY = 'aeroid-name';

interface QueueRow {
  id: string;
  file: File;
  previewUrl: string;
  variant: string | null;
  typeText: string;
  otherType: string;
  registration: string;
  regInvalid: boolean;
  noReg: boolean;
  gallery: boolean;
  saved: boolean;
  uploading: boolean;
  note: string;
  noteKind: '' | 'ok' | 'warn' | 'err';
}

function readLocal(key: string): string {
  try {
    return localStorage.getItem(key) || '';
  } catch {
    return '';
  }
}

function clearLocal(): void {
  try {
    localStorage.removeItem(PASSCODE_KEY);
    localStorage.removeItem(NAME_KEY);
  } catch {
    // ignore private mode
  }
}

interface ContributePageProps {
  onGoIdentify: () => void;
}

export function ContributePage({ onGoIdentify }: ContributePageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [classes, setClasses] = useState<IndexedClass[]>([]);
  const [otherKey, setOtherKey] = useState('other');
  const [maxMb, setMaxMb] = useState(30);

  const [passcodeInput, setPasscodeInput] = useState('');
  const [unlockedPasscode, setUnlockedPasscode] = useState('');
  const [availableNames, setAvailableNames] = useState<string[]>([]);
  const [selectedName, setSelectedName] = useState('');
  const [signedInName, setSignedInName] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [authNote, setAuthNote] = useState('');
  const [authBusy, setAuthBusy] = useState(false);

  const [knownRegs, setKnownRegs] = useState<Record<string, string>>({});
  const [rows, setRows] = useState<QueueRow[]>([]);
  const [dragActive, setDragActive] = useState(false);
  const [skippedNote, setSkippedNote] = useState('');
  const [uploadingBatch, setUploadingBatch] = useState(false);
  const [batchProgress, setBatchProgress] = useState('');

  const typeLabelFor = useCallback(
    (stored: string) => classes.find((c) => c.variant === stored)?.label ?? stored,
    [classes],
  );

  const completeSignIn = useCallback(async (passcode: string, name: string, persist: boolean) => {
    setUnlockedPasscode(passcode);
    setSignedInName(name);
    setAuthNote('');
    if (persist) {
      try {
        localStorage.setItem(PASSCODE_KEY, passcode);
        localStorage.setItem(NAME_KEY, name);
      } catch {
        // private window
      }
    } else {
      clearLocal();
    }
    try {
      const known = await fetchKnownRegistrations(passcode);
      setKnownRegs(known);
    } catch {
      // suggestions optional
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const config = await fetchContributeConfig();
        if (!active) return;
        setOtherKey(config.other);
        setMaxMb(config.max_upload_mb);
        setClasses(indexClasses(config.classes));
      } catch {
        if (active) setAuthNote('Could not load contribute configuration from the API.');
      }

      const savedPass = readLocal(PASSCODE_KEY);
      const savedName = readLocal(NAME_KEY);
      if (savedPass && savedName) {
        try {
          const names = await fetchContributorNames(savedPass);
          if (active && names.includes(savedName)) {
            await completeSignIn(savedPass, savedName, true);
          } else {
            clearLocal();
          }
        } catch {
          clearLocal();
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [completeSignIn]);

  const rowsRef = useRef<QueueRow[]>([]);
  rowsRef.current = rows;
  useEffect(() => {
    return () => {
      rowsRef.current.forEach((row) => URL.revokeObjectURL(row.previewUrl));
    };
  }, []);

  const signOut = (message = '') => {
    setUnlockedPasscode('');
    setAvailableNames([]);
    setSelectedName('');
    setSignedInName('');
    setPasscodeInput('');
    setKnownRegs({});
    setAuthNote(message);
    clearLocal();
  };

  const handleAuthSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setAuthNote('');

    if (!unlockedPasscode) {
      if (!passcodeInput.trim()) return;
      setAuthBusy(true);
      try {
        const names = await fetchContributorNames(passcodeInput);
        if (!names.length) {
          setAuthNote('No contributors are configured yet. Ask the team to add your name.');
          return;
        }
        setUnlockedPasscode(passcodeInput);
        setAvailableNames(names);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          setAuthNote('That passcode is not right. Check it and try again.');
        } else {
          setAuthNote('Could not reach the server. Try again.');
        }
      } finally {
        setAuthBusy(false);
      }
      return;
    }

    if (!selectedName) {
      setAuthNote('Choose your name from the list.');
      return;
    }
    await completeSignIn(unlockedPasscode, selectedName, rememberMe);
  };

  const addFiles = (fileList: FileList | File[]) => {
    const skipped: string[] = [];
    const additions: QueueRow[] = [];
    const existing = rowsRef.current;

    for (const file of Array.from(fileList)) {
      const twin = existing.some(
        (r) =>
          r.file.name === file.name &&
          r.file.size === file.size &&
          r.file.lastModified === file.lastModified,
      );
      if (twin) continue;
      if (!ALLOWED_TYPES.has(file.type)) {
        skipped.push(`${file.name} is not a JPEG, PNG, or WebP file`);
      } else if (file.size > maxMb * 1024 * 1024) {
        skipped.push(`${file.name} is larger than ${maxMb} MB`);
      } else {
        additions.push({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file,
          previewUrl: URL.createObjectURL(file),
          variant: null,
          typeText: '',
          otherType: '',
          registration: '',
          regInvalid: false,
          noReg: false,
          gallery: false,
          saved: false,
          uploading: false,
          note: '',
          noteKind: '',
        });
      }
    }

    setSkippedNote(skipped.length ? `Skipped: ${skipped.join('; ')}.` : '');
    if (additions.length) {
      setRows((prev) => [...prev, ...additions]);
    }
  };

  const updateRow = (id: string, patch: Partial<QueueRow>) => {
    setRows((prev) => prev.map((row) => (row.id === id ? { ...row, ...patch } : row)));
  };

  const removeRow = (id: string) => {
    setRows((prev) => {
      const target = prev.find((r) => r.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((r) => r.id !== id);
    });
  };

  const currentTypeString = (row: QueueRow) =>
    row.variant === otherKey ? `other: ${row.otherType.trim()}`.trim() : row.variant || '';

  const checkRegistration = async (row: QueueRow) => {
    const typed = row.registration.trim();
    if (!typed) return;
    try {
      const res = await validateRegistration(typed);
      const known = knownRegs[res.registration];
      const patch: Partial<QueueRow> = {
        registration: res.registration,
        regInvalid: false,
        note: '',
        noteKind: '',
      };

      if (known && !row.variant) {
        if (known.startsWith('other:')) {
          patch.variant = otherKey;
          patch.typeText = 'Other / not listed';
          patch.otherType = known.slice(6).trim();
        } else {
          patch.variant = known;
          patch.typeText = typeLabelFor(known);
        }
        patch.note = `Filled in from an earlier upload of ${res.registration}.`;
        patch.noteKind = 'ok';
      } else if (known && known !== currentTypeString(row)) {
        patch.note = `${res.registration} was saved earlier as ${typeLabelFor(known)}. Check which is right.`;
        patch.noteKind = 'warn';
      } else if (!res.recognised) {
        patch.note = 'Does not match a standard national format. Double-check against the photo.';
        patch.noteKind = 'warn';
      }
      updateRow(row.id, patch);
    } catch (err) {
      if (err instanceof ApiError) {
        updateRow(row.id, { regInvalid: true, note: err.message, noteKind: 'err' });
      }
    }
  };

  const copyFromAbove = (index: number) => {
    const above = rows[index - 1];
    const target = rows[index];
    if (!above || !target) return;
    updateRow(target.id, {
      noReg: above.noReg,
      registration: above.noReg ? '' : above.registration,
      regInvalid: false,
      variant: above.variant,
      typeText: above.typeText,
      otherType: above.otherType,
      note: '',
      noteKind: '',
    });
  };

  const isRowReady = (row: QueueRow) =>
    Boolean(row.variant) &&
    (row.variant !== otherKey || Boolean(row.otherType.trim())) &&
    (row.noReg || Boolean(row.registration.trim())) &&
    !row.regInvalid;

  const openRows = rows.filter((r) => !r.saved);
  const savedRows = rows.filter((r) => r.saved);
  const readyRows = openRows.filter(isRowReady);

  const handleUploadAll = async () => {
    if (!signedInName || !unlockedPasscode) return;
    const todo = rows.filter((r) => !r.saved && isRowReady(r));
    if (!todo.length) return;

    setUploadingBatch(true);
    let done = 0;
    let failed = 0;
    const updatedKnown = { ...knownRegs };

    for (const row of todo) {
      setBatchProgress(`Uploading ${done + failed + 1} of ${todo.length}…`);
      updateRow(row.id, { uploading: true, note: 'Uploading…', noteKind: '' });

      try {
        const res = await uploadContribution({
          file: row.file,
          variant: row.variant!,
          otherType: row.variant === otherKey ? row.otherType.trim() : '',
          registration: row.noReg ? '' : row.registration.trim(),
          gallery: row.gallery,
          passcode: unlockedPasscode,
          name: signedInName,
        });
        done += 1;
        if (res.registration) {
          updatedKnown[res.registration] = currentTypeString(row);
        }
        const summary =
          (res.duplicate
            ? `Already uploaded as ${res.image_id}; label updated.`
            : `Saved as ${res.image_id}.`) +
          (res.warnings.length ? ` ${res.warnings.join(' ')}` : '');
        updateRow(row.id, {
          saved: true,
          uploading: false,
          registration: res.registration ?? '',
          note: summary,
          noteKind: res.warnings.length ? 'warn' : 'ok',
        });
      } catch (err) {
        failed += 1;
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          updateRow(row.id, { uploading: false, note: err.message, noteKind: 'err' });
          signOut('The passcode or contributor list has changed. Please sign in again.');
          break;
        }
        updateRow(row.id, {
          uploading: false,
          note: err instanceof Error ? err.message : 'The server rejected this photo.',
          noteKind: 'err',
        });
      }
    }

    setKnownRegs(updatedKnown);
    setUploadingBatch(false);
    setBatchProgress(failed ? `${done} uploaded · ${failed} failed` : '');
  };

  const clearSavedRows = () => {
    setRows((prev) => {
      prev.filter((r) => r.saved).forEach((r) => URL.revokeObjectURL(r.previewUrl));
      return prev.filter((r) => !r.saved);
    });
  };

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 lg:px-8 lg:py-10">
      <div className="mb-8 flex flex-wrap items-baseline justify-between gap-4 border-b border-rule pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
            Contribute labelled photos
          </h1>
          <p className="mt-1.5 text-[15px] text-ink-secondary">
            Team uploader for expanding the training set with newer aircraft (such as 787 and A350)
            and verified registrations.
          </p>
        </div>
        <button
          type="button"
          onClick={onGoIdentify}
          className="text-sm font-medium text-accent hover:underline"
        >
          Back to Identify
        </button>
      </div>

      {/* Team Sign-In */}
      <section className="mb-8 border-b border-rule pb-8">
        {!signedInName ? (
          <form onSubmit={handleAuthSubmit} className="space-y-4">
            <h2 className="text-base font-semibold text-ink">Contributor sign-in</h2>

            <div className="flex flex-wrap items-end gap-3">
              <label className="min-w-[220px] flex-1 space-y-1.5 text-sm font-medium text-ink-secondary">
                Shared team passcode
                <input
                  type="password"
                  value={passcodeInput}
                  disabled={Boolean(unlockedPasscode) || authBusy}
                  onChange={(e) => setPasscodeInput(e.target.value)}
                  autoComplete="off"
                  spellCheck={false}
                  placeholder="Enter shared passcode"
                  className="mt-1 block h-10 w-full rounded-md border border-rule-strong bg-surface px-3 text-[15px] text-ink focus:border-accent focus:outline-none disabled:bg-subtle"
                />
              </label>

              {unlockedPasscode && (
                <label className="min-w-[220px] flex-1 space-y-1.5 text-sm font-medium text-ink-secondary">
                  Your name
                  <select
                    value={selectedName}
                    onChange={(e) => setSelectedName(e.target.value)}
                    className="mt-1 block h-10 w-full rounded-md border border-rule-strong bg-surface px-3 text-[15px] text-ink focus:border-accent focus:outline-none"
                  >
                    <option value="">Choose your name</option>
                    {availableNames.map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              <button
                type="submit"
                disabled={authBusy}
                className="h-10 rounded-md bg-accent px-5 text-sm font-medium text-white hover:bg-accent-hover disabled:opacity-50"
              >
                {unlockedPasscode ? 'Sign in' : 'Continue'}
              </button>
            </div>

            <label className="inline-flex items-center gap-2 text-sm text-ink-secondary">
              <input
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="rounded border-rule-strong accent-accent"
              />
              Remember me on this device
            </label>

            {authNote && <p className="text-sm font-medium text-red-700">{authNote}</p>}
          </form>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-[15px] font-medium text-ink">Signed in as {signedInName}</p>
              <p className="text-sm text-ink-muted">
                {Object.keys(knownRegs).length} previous registrations available for auto-fill
              </p>
            </div>
            <button
              type="button"
              onClick={() => signOut()}
              className="text-sm font-medium text-ink-secondary hover:text-ink hover:underline"
            >
              Sign out
            </button>
          </div>
        )}
      </section>

      {/* Multi-Photo Dropzone */}
      <section className="mb-8">
        <div
          role="button"
          tabIndex={0}
          onClick={() => {
            if (!signedInName) {
              setAuthNote('Sign in first before selecting photos.');
              return;
            }
            fileInputRef.current?.click();
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              if (signedInName) fileInputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            if (signedInName) setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            if (!signedInName) {
              setAuthNote('Sign in first before dropping photos.');
              return;
            }
            addFiles(e.dataTransfer.files);
          }}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed bg-surface px-6 py-10 text-center transition-colors ${
            !signedInName
              ? 'cursor-not-allowed border-rule opacity-55'
              : dragActive
                ? 'border-accent bg-blue-50/40'
                : 'border-rule-strong hover:border-ink-muted'
          }`}
        >
          <Upload className="h-6 w-6 text-ink-muted" strokeWidth={1.75} />
          <p className="mt-3 text-base font-medium text-ink">
            Drop original aircraft photos here, or click to choose
          </p>
          <p className="mt-1 text-sm text-ink-muted">
            JPEG, PNG, or WebP up to {maxMb} MB each · saved untouched
          </p>
        </div>

        <input
          ref={fileInputRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          multiple
          hidden
          onChange={(e) => {
            if (e.target.files) addFiles(e.target.files);
            e.target.value = '';
          }}
        />

        {skippedNote && <p className="mt-3 text-sm text-red-700">{skippedNote}</p>}
      </section>

      {/* Batch Queue */}
      {rows.length > 0 && (
        <section className="space-y-4">
          <div className="divide-y divide-rule border-y border-rule">
            {rows.map((row, index) => (
              <div
                key={row.id}
                className={`grid grid-cols-[96px_minmax(0,1fr)_28px] gap-4 py-5 sm:grid-cols-[128px_minmax(0,1fr)_32px] ${
                  row.saved ? 'opacity-70' : ''
                }`}
              >
                <img
                  src={row.previewUrl}
                  alt={row.file.name}
                  loading="lazy"
                  className="h-20 w-full rounded-md bg-subtle object-cover sm:h-24"
                />

                <div className="min-w-0 space-y-2.5">
                  <div className="flex items-center justify-between gap-2 text-sm text-ink-muted">
                    <span className="truncate">
                      {row.file.name} · {(row.file.size / 1048576).toFixed(1)} MB
                    </span>
                    {row.saved && <span className="font-medium text-emerald-700">Saved</span>}
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12">
                    <div className="sm:col-span-5">
                      <input
                        type="text"
                        list="aeroid-known-regs"
                        maxLength={12}
                        disabled={row.noReg || row.saved || row.uploading}
                        value={row.registration}
                        aria-label="Registration"
                        placeholder="Registration (e.g. N12345)"
                        onChange={(e) =>
                          updateRow(row.id, { registration: e.target.value, regInvalid: false })
                        }
                        onBlur={() => checkRegistration(row)}
                        className={`h-10 w-full rounded-md border bg-surface px-3 font-mono text-[14px] uppercase text-ink placeholder:font-sans placeholder:normal-case placeholder:text-ink-muted focus:outline-none disabled:bg-subtle disabled:text-ink-muted ${
                          row.regInvalid ? 'border-red-500' : 'border-rule-strong focus:border-accent'
                        }`}
                      />
                    </div>

                    <div className="sm:col-span-7">
                      <TaxonomyCombobox
                        classes={classes}
                        otherValue={otherKey}
                        selectedVariant={row.variant}
                        displayText={row.typeText}
                        otherText={row.otherType}
                        disabled={row.saved || row.uploading}
                        onSelect={(variant, label) =>
                          updateRow(row.id, { variant, typeText: label })
                        }
                        onOtherTextChange={(otherType) => updateRow(row.id, { otherType })}
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-4 text-sm text-ink-secondary">
                    <label className="inline-flex items-center gap-2">
                      <input
                        type="checkbox"
                        disabled={row.saved || row.uploading}
                        checked={row.noReg}
                        onChange={(e) =>
                          updateRow(row.id, {
                            noReg: e.target.checked,
                            registration: e.target.checked ? '' : row.registration,
                            regInvalid: false,
                            note: e.target.checked ? '' : row.note,
                            noteKind: e.target.checked ? '' : row.noteKind,
                          })
                        }
                        className="rounded border-rule-strong accent-accent"
                      />
                      Registration not visible
                    </label>

                    <label className="inline-flex items-center gap-2">
                      <input
                        type="checkbox"
                        disabled={row.saved || row.uploading}
                        checked={row.gallery}
                        onChange={(e) => updateRow(row.id, { gallery: e.target.checked })}
                        className="rounded border-rule-strong accent-accent"
                      />
                      Show in the public Gallery
                    </label>

                    {index > 0 && !row.saved && (
                      <button
                        type="button"
                        onClick={() => copyFromAbove(index)}
                        className="font-medium text-accent hover:underline"
                      >
                        Copy from row above
                      </button>
                    )}
                  </div>

                  {row.note && (
                    <p
                      className={`text-sm ${
                        row.noteKind === 'err'
                          ? 'text-red-700'
                          : row.noteKind === 'warn'
                            ? 'text-amber-700'
                            : row.noteKind === 'ok'
                              ? 'text-emerald-700'
                              : 'text-ink-muted'
                      }`}
                    >
                      {row.note}
                    </p>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => removeRow(row.id)}
                  aria-label="Remove photo"
                  className="flex h-7 w-7 items-center justify-center rounded-md text-ink-muted hover:bg-subtle hover:text-ink"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <div className="text-sm text-ink-secondary">
              {uploadingBatch
                ? batchProgress
                : [
                    readyRows.length ? `${readyRows.length} ready` : '',
                    openRows.length - readyRows.length
                      ? `${openRows.length - readyRows.length} need details`
                      : '',
                    savedRows.length ? `${savedRows.length} saved` : '',
                    batchProgress,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
            </div>

            <div className="flex items-center gap-4">
              {savedRows.length > 0 && !uploadingBatch && (
                <button
                  type="button"
                  onClick={clearSavedRows}
                  className="text-sm font-medium text-ink-secondary hover:text-ink"
                >
                  Clear saved
                </button>
              )}

              <button
                type="button"
                disabled={uploadingBatch || readyRows.length === 0}
                onClick={handleUploadAll}
                className="rounded-md bg-accent px-5 py-2 text-sm font-medium text-white hover:bg-accent-hover disabled:cursor-not-allowed disabled:opacity-50"
              >
                {readyRows.length
                  ? `Upload ${readyRows.length} photo${readyRows.length === 1 ? '' : 's'}`
                  : 'Upload'}
              </button>
            </div>
          </div>
        </section>
      )}

      <datalist id="aeroid-known-regs">
        {Object.keys(knownRegs)
          .sort()
          .map((reg) => (
            <option key={reg} value={reg} />
          ))}
      </datalist>
    </div>
  );
}
