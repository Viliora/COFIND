import React from 'react';
import AdminTable from '../../../components/admin/AdminTable';
import { adminSectionElementId } from '../../../config/adminNav';
import { FilterSelect, SectionHeader, Toolbar } from '../ui';

function reviewColumns({ handleDeleteReview }) {
  return [
    {
      key: 'review',
      label: 'Review',
      render: (row) => (
        <div className="space-y-1">
          <p className="font-semibold text-stone-800">{row.shop_name || row.place_id}</p>
          <p className="text-xs text-stone-500">oleh {row.username || 'Anonim'}</p>
          <p className="text-xs line-clamp-3">{row.text || '(Tanpa teks)'}</p>
        </div>
      ),
    },
    {
      key: 'scores',
      label: 'Rating',
      align: 'center',
      render: (row) => (
        <p className="text-xs">{row.rating}</p>
      ),
    },
    {
      key: 'actions',
      label: 'Aksi',
      render: (row) => (
        <button
          type="button"
          onClick={() => handleDeleteReview(row.id, `dari ${row.username || 'Anonim'} di "${row.shop_name || row.place_id}"`)}
          className="cursor-pointer rounded-control bg-red-600 px-3 py-2 text-xs font-medium text-white transition-colors duration-200 hover:bg-red-700"
        >
          Hapus
        </button>
      ),
    },
  ];
}

/** Tab Reviews: moderasi review user. `moderation` = hasil useReviewsAdmin. */
export default function ReviewsSection({ moderation }) {
  const { reviews } = moderation;
  return (
    <div
      id={adminSectionElementId('reviews-moderasi')}
      className="scroll-mt-28 space-y-6"
    >
      <SectionHeader title="Reviews" description="Moderasi review user, cek skor, foto, dan engagement." />
      <Toolbar
        search={moderation.reviewsSearch}
        onSearchChange={moderation.setReviewsSearch}
        filters={
          <FilterSelect
            label="Coffee shop"
            value={moderation.shopFilter}
            onChange={(event) => moderation.setShopFilter(event.target.value)}
          >
            <option value="">Semua coffee shop</option>
            {moderation.shopOptions.map((shop) => (
              <option key={shop.place_id} value={shop.place_id}>
                {shop.name}
              </option>
            ))}
          </FilterSelect>
        }
      />
      <AdminTable
        columns={reviewColumns(moderation)}
        rows={reviews.items}
        loading={reviews.loading}
        error={reviews.error}
        pagination={reviews.pagination}
        onPageChange={(p) => reviews.load(p, moderation.reviewsSearch, moderation.shopFilter)}
        emptyMessage="Belum ada review yang cocok."
      />
    </div>
  );
}
