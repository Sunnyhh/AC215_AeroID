import { useEffect, useRef, useState } from 'react';
import {
  findExactUniqueMatch,
  searchClasses,
  type IndexedClass,
} from '../../lib/taxonomySearch';

interface TaxonomyComboboxProps {
  classes: IndexedClass[];
  otherValue: string;
  selectedVariant: string | null;
  displayText: string;
  otherText: string;
  disabled?: boolean;
  onSelect: (variant: string | null, label: string) => void;
  onOtherTextChange: (text: string) => void;
}

interface OptionItem {
  variant: string;
  label: string;
  aliases: string[];
}

export function TaxonomyCombobox({
  classes,
  otherValue,
  selectedVariant,
  displayText,
  otherText,
  disabled = false,
  onSelect,
  onOtherTextChange,
}: TaxonomyComboboxProps) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const [invalid, setInvalid] = useState(false);
  const listRef = useRef<HTMLDivElement | null>(null);
  const otherInputRef = useRef<HTMLInputElement | null>(null);

  const matches: OptionItem[] = [
    ...searchClasses(classes, displayText).map((c) => ({
      variant: c.variant,
      label: c.label,
      aliases: c.aliases,
    })),
    { variant: otherValue, label: 'Other / not listed', aliases: [] },
  ];

  useEffect(() => {
    if (!open || !listRef.current) return;
    const activeEl = listRef.current.children[activeIndex] as HTMLElement | undefined;
    activeEl?.scrollIntoView({ block: 'nearest' });
  }, [activeIndex, open]);

  const choose = (item: OptionItem) => {
    setInvalid(false);
    setOpen(false);
    onSelect(item.variant, item.label);
    if (item.variant === otherValue) {
      requestAnimationFrame(() => otherInputRef.current?.focus());
    }
  };

  const handleBlur = () => {
    setOpen(false);
    if (selectedVariant || !displayText.trim()) return;
    const exact = findExactUniqueMatch(classes, displayText);
    if (exact) {
      setInvalid(false);
      onSelect(exact.variant, exact.label);
    } else {
      setInvalid(true);
    }
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(0);
        return;
      }
      setActiveIndex((prev) =>
        (prev + (event.key === 'ArrowDown' ? 1 : matches.length - 1)) % matches.length,
      );
    } else if (event.key === 'Enter' && open) {
      event.preventDefault();
      const target = matches[activeIndex];
      if (target) choose(target);
    } else if (event.key === 'Escape') {
      setOpen(false);
    }
  };

  return (
    <div className="relative">
      <input
        type="text"
        value={displayText}
        disabled={disabled}
        autoComplete="off"
        aria-label="Aircraft type"
        placeholder="Search aircraft type (e.g. A333 or 737-800)"
        onFocus={() => {
          setOpen(true);
          setActiveIndex(0);
        }}
        onChange={(e) => {
          setInvalid(false);
          onSelect(null, e.target.value);
          setOpen(true);
          setActiveIndex(0);
        }}
        onKeyDown={handleKeyDown}
        onBlur={handleBlur}
        className={`h-10 w-full rounded-md border bg-surface px-3 text-[15px] text-ink placeholder:text-ink-muted focus:outline-none disabled:bg-subtle disabled:text-ink-muted ${
          invalid ? 'border-red-500' : 'border-rule-strong focus:border-accent'
        }`}
      />

      {open && !disabled && (
        <div
          ref={listRef}
          role="listbox"
          className="absolute left-0 right-0 top-11 z-20 max-h-60 overflow-auto rounded-md border border-rule-strong bg-surface py-1 shadow-lg"
        >
          {matches.map((item, idx) => (
            <div
              key={item.variant}
              role="option"
              aria-selected={idx === activeIndex}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(item);
              }}
              onMouseEnter={() => setActiveIndex(idx)}
              className={`flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm ${
                idx === activeIndex ? 'bg-subtle font-medium text-ink' : 'text-ink-secondary hover:bg-canvas'
              }`}
            >
              <span className="truncate">{item.label}</span>
              {item.aliases.length > 0 && (
                <span className="shrink-0 font-mono text-[13px] text-ink-muted">
                  {item.aliases.slice(0, 3).join(', ')}
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      {selectedVariant === otherValue && (
        <input
          ref={otherInputRef}
          type="text"
          value={otherText}
          disabled={disabled}
          maxLength={80}
          aria-label="Aircraft type not in the list"
          placeholder="Which aircraft? (e.g. A320neo)"
          onChange={(e) => onOtherTextChange(e.target.value)}
          className="mt-2 h-10 w-full rounded-md border border-rule-strong bg-surface px-3 text-[15px] text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none disabled:bg-subtle"
        />
      )}
    </div>
  );
}
