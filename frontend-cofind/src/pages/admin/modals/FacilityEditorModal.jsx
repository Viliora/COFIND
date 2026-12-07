import React from 'react';
import AdminModal from '../../../components/admin/AdminModal';
import FacilityEditor from '../../../components/admin/FacilityEditor';

/** Modal editor fasilitas satu toko. `shops` = hasil useShopsAdmin. */
export default function FacilityEditorModal({ shops }) {
  const editor = shops.facilityEditor;
  return (
    <AdminModal
      isOpen={editor.open}
      title={`Edit Fasilitas${editor.shop?.name ? ` - ${editor.shop.name}` : ''}`}
      onClose={shops.closeFacilityEditor}
      maxWidth="max-w-4xl"
    >
      {editor.loading || !editor.entry ? (
        <div className="py-12 text-center text-sm text-cofind-muted">Memuat data fasilitas...</div>
      ) : (
        <FacilityEditor
          initialEntry={editor.entry}
          submitting={editor.submitting}
          onSubmit={shops.handleSaveFacilityEditor}
          onCancel={shops.closeFacilityEditor}
        />
      )}
    </AdminModal>
  );
}
