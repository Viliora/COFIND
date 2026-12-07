import React from 'react';
import { RATING_META } from '../constants/shopVoteMeta';

function formatCount(n) {
  const num = Number(n) || 0;
  if (num >= 1000) return `${(num / 1000).toFixed(num % 1000 === 0 ? 0 : 1)}k`;
  return String(num);
}

export function VoteBarGroup({
  title,
  titleEmoji,
  items,
  counts,
  maxCount,
  selectedKey,
  onSelect,
  isSubmitting,
  readOnly = false,
}) {
  return (
    <div className="flex-1 min-w-[220px] rounded-xl border border-gray-200 dark:border-zinc-700 bg-white dark:bg-zinc-800 p-4">
      {(title || titleEmoji) && (
        <div className="flex items-center gap-2 mb-3 text-sm font-semibold text-gray-700 dark:text-gray-200">
          {titleEmoji ? <span>{titleEmoji}</span> : null}
          {title ? <span className="uppercase tracking-wide">{title}</span> : null}
        </div>
      )}
      <div className="flex justify-between gap-2">
        {items.map((item) => {
          const count = counts?.[item.key] || 0;
          const pct = maxCount > 0 ? Math.max((count / maxCount) * 100, count > 0 ? 6 : 0) : 0;
          const isSelected = selectedKey === item.key;
          const emojiClass = isSelected
            ? 'grayscale-0 opacity-100 scale-110'
            : readOnly && count > 0
              ? 'grayscale-0 opacity-90'
              : 'grayscale opacity-60';
          const inner = (
            <>
              <span className={`text-2xl leading-none transition-all duration-300 ${emojiClass}`}>
                {item.emoji}
              </span>
              <span className="text-xs text-gray-600 dark:text-gray-300">{item.label}</span>
              <div className="w-full h-1.5 rounded-full bg-gray-200 dark:bg-zinc-600 overflow-hidden">
                <div
                  className={`h-full rounded-full ${item.barColor} transition-all duration-500`}
                  style={{ width: `${pct}%` }}
                />
              </div>
              <span className={`text-xs font-semibold ${item.textColor}`}>{formatCount(count)}</span>
            </>
          );
          if (readOnly) {
            return (
              <div
                key={item.key}
                className="flex flex-col items-center gap-1.5 flex-1 rounded-lg py-1"
                title={`${formatCount(count)} ulasan`}
              >
                {inner}
              </div>
            );
          }
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => onSelect?.(item.key)}
              disabled={isSubmitting}
              title={isSelected ? `Batalkan vote "${item.label}"` : `Vote "${item.label}"`}
              className="flex flex-col items-center gap-1.5 flex-1 cursor-pointer rounded-lg py-1 transition-colors hover:bg-gray-50 dark:hover:bg-zinc-700/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-amber-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {inner}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/**
 * Ringkasan rating coffee shop (love/like/ok/dislike/hate).
 * Rating dan ulasan satu kesatuan: memberi atau mengubah rating dilakukan lewat
 * ShopVoteModal (rating wajib, ulasan opsional). Emoji ditampilkan hitam-putih/grey,
 * kecuali opsi yang telah dipilih user (myVote) yang ditampilkan berwarna.
 */
const ShopVotesSummary = ({
  summary,
  myVote,
  onSelectRating,
  isSubmitting,
  readOnly = false,
}) => {
  const ratingCounts = summary?.rating_counts || {};
  const maxRating = Math.max(1, ...RATING_META.map((r) => ratingCounts[r.key] || 0));

  return (
    <div className="flex flex-col gap-4">
      <VoteBarGroup
        items={RATING_META}
        counts={ratingCounts}
        maxCount={maxRating}
        selectedKey={readOnly ? null : myVote?.rating}
        onSelect={onSelectRating}
        isSubmitting={isSubmitting}
        readOnly={readOnly}
      />
    </div>
  );
};

export default ShopVotesSummary;
