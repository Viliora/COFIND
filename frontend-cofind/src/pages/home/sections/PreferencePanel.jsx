import React from 'react';
import PreferencePillPicker from '../../../components/PreferencePillPicker';
import LazyFadeIn from '../../../components/ui/LazyFadeIn';
import { MAX_SEARCH_KEYWORD_CHARS } from '../catalog';

/** Banner "analisis terakhir" + tombol membuka lagi modal rekomendasi tersimpan. */
function LastRecommendationBanner({ flow }) {
  return (
    <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-panel border border-cofind-rule bg-cofind-surface px-4 py-3">
      <p className="text-xs sm:text-sm text-cofind-ink">
        {flow.hasPendingPillChanges ? (
          <>
            Konteks di bawah berbeda dari analisis terakhir — hasil{' '}
            {flow.llmRecommendations.length} rekomendasi sebelumnya masih bisa dibuka
            tanpa analisis ulang.
          </>
        ) : (
          <>
            Analisis terakhir: {flow.llmRecommendations.length} rekomendasi dengan bukti
            ulasan relevan untuk konteks yang Anda konfirmasi.
          </>
        )}
      </p>
      <button
        type="button"
        onClick={flow.openSavedRecommendationModal}
        disabled={flow.pillRecommendLoading}
        className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-cofind-primary px-4 py-2 text-xs sm:text-sm font-semibold text-white shadow-sm hover:bg-cofind-primary-hover disabled:cursor-not-allowed disabled:opacity-60 transition-colors"
        title="Buka modal rekomendasi yang pernah Anda buat"
      >
        <span aria-hidden>✨</span>
        Lihat rekomendasi terakhir
      </button>
    </div>
  );
}

/** Kolom kata kunci bebas. Untuk tamu, kolom hanya membuka modal login. */
function FreeTextKeywordInput({ flow, user, authLoading }) {
  const isGuest = !user && !authLoading;
  const { searchKeyword } = flow;
  return (
    <div className="mt-3">
      <label
        htmlFor="free-text-keyword-input"
        className="block text-xs sm:text-sm font-medium text-gray-700 dark:text-gray-300 mb-1.5"
      >
        Tidak ada pill yang cocok? Isi kata kunci:
      </label>
      <div className="flex items-center gap-2 max-w-sm">
        <input
          id="free-text-keyword-input"
          type="text"
          value={searchKeyword}
          readOnly={!user}
          onChange={(e) => flow.handleSearchKeywordChange(e.target.value)}
          onFocus={(e) => {
            if (isGuest) {
              e.target.blur();
              flow.openLoginModalForFreeText();
            }
          }}
          onClick={() => {
            if (isGuest) {
              flow.openLoginModalForFreeText();
            }
          }}
          disabled={
            authLoading
            || flow.pillRecommendLoading
            || (Boolean(user)
              && (flow.selectedPills.length > 0 || flow.selectedAttributes.length > 0))
          }
          maxLength={MAX_SEARCH_KEYWORD_CHARS}
          placeholder={isGuest ? 'Login untuk mencari dengan kata kunci…' : 'mis. wfc ruangan nyaman'}
          title={isGuest ? 'Login untuk menggunakan pencarian kata kunci' : undefined}
          className={`w-full rounded-full border border-gray-300 bg-white px-4 py-2 text-sm text-gray-900 placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-cofind-secondary disabled:opacity-50 disabled:cursor-not-allowed dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100 ${isGuest ? 'cursor-pointer' : ''}`}
        />
        <span className="shrink-0 text-xs text-gray-400 tabular-nums">
          {searchKeyword.length}/{MAX_SEARCH_KEYWORD_CHARS}
        </span>
      </div>
      <p className="mt-1.5 text-xs text-gray-500 dark:text-gray-400">
        {isGuest
          ? 'Ketuk kolom di atas untuk masuk — setelah login Anda bisa mengetik kata kunci (maks. 100 karakter).'
          : searchKeyword.trim()
            ? 'Mode kata kunci aktif — pill preferensi dinonaktifkan. Hapus teks untuk kembali pilih pill.'
            : 'Huruf, angka, spasi, dan koma. Contoh: wifi kencang, tenang buat kerja'}
      </p>
    </div>
  );
}

/** Pesan di bawah tombol OK: error, ringkasan analisis terakhir, atau ajakan menekan OK. */
function RecommendationStatusLines({ flow }) {
  const idle = !flow.pillRecommendLoading && !flow.showRecommendationModal;
  return (
    <div className="mt-3 space-y-2">
      {!!flow.pillRecommendError && !flow.pillRecommendLoading && (
        <p className="text-sm text-red-600 dark:text-red-300">
          {flow.pillRecommendError}
        </p>
      )}
      {idle && flow.showLastAnalysisStatusLine && (
        <p className="text-sm text-emerald-700 dark:text-emerald-300">
          {`Analisis terakhir: ${flow.llmRecommendations.length} rekomendasi dengan bukti ulasan relevan.`}
        </p>
      )}
      {idle
        && flow.hasConfirmedRecommendation
        && !flow.hasViewableLastRecommendation
        && !flow.pillRecommendError && (
        <p className="text-sm text-gray-600 dark:text-gray-300">
          Belum ada hasil rekomendasi untuk konteks ini. Tekan OK untuk memulai analisis.
        </p>
      )}
    </div>
  );
}

/**
 * Panel "Sesuaikan preferensi anda": pill aktivitas/fasilitas atau kata kunci, tombol OK,
 * dan status rekomendasi. `flow` = hasil useRecommendationFlow.
 */
export default function PreferencePanel({ flow, user, authLoading, userLocation }) {
  return (
    <LazyFadeIn className="mb-6 sm:mb-8">
    <div>
      <div className="mb-3">
        <h3 className="text-sm sm:text-base font-semibold text-gray-700 dark:text-gray-300 mb-2">
          Sesuaikan preferensi anda:
        </h3>
        {flow.showLastRecommendationBanner && <LastRecommendationBanner flow={flow} />}
        <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
          Tab Aktivitas dan Fasilitas — pilih salah satu atau keduanya, atau isi kata kunci di bawah.
        </p>
      </div>
      <PreferencePillPicker
        selectedActivities={flow.selectedPills}
        selectedFacilities={flow.selectedAttributes}
        onActivitiesChange={flow.onActivitiesChange}
        onFacilitiesChange={flow.onFacilitiesChange}
        disabled={
          authLoading
          || flow.pillRecommendLoading
          || flow.searchKeyword.trim().length > 0
        }
      />

      <FreeTextKeywordInput flow={flow} user={user} authLoading={authLoading} />

      {flow.isPillPreferenceAvailable && flow.hasRecommendableInput && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={flow.handleConfirmPills}
            disabled={flow.pillRecommendLoading || flow.locationChoiceSubmitting}
            className="rounded-full px-4 py-2 text-sm font-medium bg-cofind-primary text-cofind-on-primary shadow-cofind-sm transition-colors duration-200 hover:bg-cofind-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
            title="Konfirmasi konteks dan lihat rekomendasi"
          >
            {flow.pillRecommendLoading ? 'Menganalisis...' : 'OK'}
          </button>
          {userLocation ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500 bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 dark:border-emerald-800/60 dark:bg-emerald-950/30 dark:text-emerald-300">
              <span aria-hidden>📍</span>
              Lokasi aktif untuk jarak rekomendasi
            </span>
          ) : null}
        </div>
      )}

      {flow.showRecommendationStatusSection && <RecommendationStatusLines flow={flow} />}
    </div>
    </LazyFadeIn>
  );
}
