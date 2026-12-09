import React from 'react';
import AdminModal from '../../../components/admin/AdminModal';
import CoordinatePickerMap from '../../../components/admin/CoordinatePickerMap';
import { OPENING_TIME_OPTIONS, WEEKDAYS, formatOpeningHoursDisplay } from '../../../utils/adminCoffeeShop';
import { FORM_CONTROL } from '../styles';
import { FieldLabel, ModalActions } from '../ui';

const SCHEDULE_SELECT =
  'flex-1 rounded-lg border border-stone-300/80 bg-white px-3 py-2 text-sm text-stone-800 focus:outline-none focus:ring-2 focus:ring-amber-500';

/** Jam operasional: tombol 24 jam, rentang hari, dan rentang jam. */
function OpeningHoursField({ form, setForm, bindField }) {
  // Memilih jam manual otomatis mematikan mode 24 jam.
  const bindTime = (key) => (event) => setForm((prev) => ({
    ...prev,
    [key]: event.target.value,
    opening_hours_24h: false,
  }));

  return (
    <div className="rounded-xl border border-stone-300/70 bg-stone-50 px-3 py-3 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => setForm((prev) => ({
            ...prev,
            opening_hours_24h: !prev.opening_hours_24h,
          }))}
          aria-pressed={form.opening_hours_24h}
          className={`cursor-pointer rounded-control border px-3 py-1.5 text-xs font-semibold transition-colors duration-200 ${
            form.opening_hours_24h
              ? 'border-cofind-primary bg-cofind-primary text-cofind-on-primary shadow-cofind-sm'
              : 'border-stone-300/80 bg-white text-stone-700 hover:border-amber-400 hover:bg-amber-50/60'
          }`}
        >
          24 jam
        </button>
        <span className="text-xs text-stone-500">
          {form.opening_hours_24h
            ? 'Buka sepanjang hari pada rentang hari yang dipilih'
            : 'Atau pilih rentang hari dan jam manual di bawah'}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <select
          value={form.opening_day_from}
          onChange={bindField('opening_day_from')}
          aria-label="Hari buka"
          className={`min-w-[7rem] ${SCHEDULE_SELECT}`}
        >
          {WEEKDAYS.map((day) => (
            <option key={`from-${day}`} value={day}>{day}</option>
          ))}
        </select>
        <span className="text-xs text-stone-500 shrink-0">sampai</span>
        <select
          value={form.opening_day_to}
          onChange={bindField('opening_day_to')}
          aria-label="Hari tutup"
          className={`min-w-[7rem] ${SCHEDULE_SELECT}`}
        >
          {WEEKDAYS.map((day) => (
            <option key={`to-${day}`} value={day}>{day}</option>
          ))}
        </select>
      </div>
      <div className={`flex flex-wrap items-center gap-2 ${form.opening_hours_24h ? 'opacity-50 pointer-events-none' : ''}`}>
        <select
          value={form.opening_time_from}
          onChange={bindTime('opening_time_from')}
          aria-label="Jam buka"
          disabled={form.opening_hours_24h}
          className={`min-w-[6.5rem] ${SCHEDULE_SELECT} disabled:cursor-not-allowed`}
        >
          {OPENING_TIME_OPTIONS.map((time) => (
            <option key={`open-${time}`} value={time}>{time}</option>
          ))}
        </select>
        <span className="text-xs text-stone-500 shrink-0">sampai</span>
        <select
          value={form.opening_time_to}
          onChange={bindTime('opening_time_to')}
          aria-label="Jam tutup"
          disabled={form.opening_hours_24h}
          className={`min-w-[6.5rem] ${SCHEDULE_SELECT} disabled:cursor-not-allowed`}
        >
          {OPENING_TIME_OPTIONS.map((time) => (
            <option key={`close-${time}`} value={time}>{time}</option>
          ))}
        </select>
      </div>
      <p className="text-xs text-stone-500">
        Preview: {formatOpeningHoursDisplay(form)}
      </p>
    </div>
  );
}

/** Modal tambah/edit coffee shop. `shops` = hasil useShopsAdmin. */
export default function ShopFormModal({ shops }) {
  const { form, setForm, modalMode } = shops;
  const isCreate = modalMode === 'create';
  const bindField = (key) => (event) => setForm((prev) => ({ ...prev, [key]: event.target.value }));

  return (
    <AdminModal
      isOpen={shops.modalOpen}
      title={isCreate ? 'Tambah Coffee Shop' : 'Edit Coffee Shop'}
      onClose={shops.closeModal}
      maxWidth="max-w-5xl"
    >
      <form onSubmit={shops.handleSubmit} className="space-y-5">
        <p className="text-xs text-cofind-muted">
          Kolom bertanda <span className="font-semibold text-red-600 dark:text-red-400">*</span> wajib diisi. Kolom lain bersifat opsional.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <FieldLabel hint={isCreate ? '(otomatis)' : undefined}>Place ID</FieldLabel>
            {isCreate ? (
              <div className="w-full rounded-xl border border-dashed border-stone-300/70 bg-stone-100/80 px-4 py-2.5 text-sm text-stone-500">
                Dibuat otomatis saat disimpan
              </div>
            ) : (
              <input
                type="text"
                value={form.place_id}
                disabled
                className={`${FORM_CONTROL} disabled:opacity-60`}
              />
            )}
          </div>
          <div>
            <FieldLabel required>Nama coffee shop</FieldLabel>
            <input
              type="text"
              value={form.name}
              onChange={bindField('name')}
              required
              className={FORM_CONTROL}
            />
          </div>
        </div>

        <div>
          <FieldLabel required>Alamat</FieldLabel>
          <textarea
            rows={3}
            value={form.address}
            onChange={bindField('address')}
            required
            className={FORM_CONTROL}
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <FieldLabel optional>Latitude</FieldLabel>
            <input
              type="number"
              step="0.000001"
              value={form.latitude}
              onChange={bindField('latitude')}
              className={FORM_CONTROL}
            />
          </div>
          <div>
            <FieldLabel optional>Longitude</FieldLabel>
            <input
              type="number"
              step="0.000001"
              value={form.longitude}
              onChange={bindField('longitude')}
              className={FORM_CONTROL}
            />
          </div>
        </div>

        <div>
          <FieldLabel optional className="mb-2">Pilih koordinat di peta</FieldLabel>
          <CoordinatePickerMap
            latitude={form.latitude === '' ? null : Number(form.latitude)}
            longitude={form.longitude === '' ? null : Number(form.longitude)}
            onChange={(lat, lng) => setForm((prev) => ({ ...prev, latitude: lat, longitude: lng }))}
          />
          <p className="mt-2 text-xs text-stone-500">
            Klik pada peta untuk mengisi latitude dan longitude otomatis.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <FieldLabel optional>Telepon</FieldLabel>
            <input
              type="text"
              value={form.phone}
              onChange={bindField('phone')}
              className={FORM_CONTROL}
            />
          </div>
          <div>
            <FieldLabel optional>Website</FieldLabel>
            <input
              type="url"
              value={form.website}
              onChange={bindField('website')}
              className={FORM_CONTROL}
            />
          </div>
          <div>
            <FieldLabel optional>Map embed URL</FieldLabel>
            <input
              type="text"
              value={form.map_embed_url}
              onChange={bindField('map_embed_url')}
              className={FORM_CONTROL}
            />
          </div>
          <div>
            <FieldLabel optional>Jam operasional</FieldLabel>
            <OpeningHoursField form={form} setForm={setForm} bindField={bindField} />
          </div>
        </div>

        <ModalActions
          onCancel={shops.closeModal}
          submitting={shops.submitting}
          submitLabel={isCreate ? 'Tambah coffee shop' : 'Simpan perubahan'}
        />
      </form>
    </AdminModal>
  );
}
