import { useCallback, useEffect, useRef } from 'react';
import { adminSectionElementId } from '../../config/adminNav';

const HIGHLIGHT = ['outline', 'outline-2', 'outline-offset-2', 'outline-cofind-secondary/50'];

/**
 * Navigasi dari pencarian fitur: pindah tab, lalu gulir ke bagian yang dipilih dan
 * sorot sebentar. Bagian dicari ulang beberapa kali karena tab baru belum tentu
 * selesai dirender (mis. dashboard masih memuat).
 */
export function useSectionScroll(activeSection, setActiveSection, dashboardLoading) {
  const adminScrollSectionRef = useRef(null);

  const handleAdminSearchNavigate = useCallback(({ tabId, sectionId }) => {
    if (!tabId) return;
    setActiveSection(tabId);
    adminScrollSectionRef.current = sectionId || null;
  }, [setActiveSection]);

  useEffect(() => {
    const sectionId = adminScrollSectionRef.current;
    if (!sectionId) return undefined;

    let cancelled = false;
    let attempts = 0;

    const tryScroll = () => {
      if (cancelled) return;
      const el = document.getElementById(adminSectionElementId(sectionId));
      if (el) {
        adminScrollSectionRef.current = null;
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        el.classList.add(...HIGHLIGHT);
        window.setTimeout(() => {
          el.classList.remove(...HIGHLIGHT);
        }, 2200);
        return;
      }
      attempts += 1;
      if (attempts < 12) {
        window.setTimeout(tryScroll, 100);
      } else {
        adminScrollSectionRef.current = null;
      }
    };

    window.setTimeout(tryScroll, 50);
    return () => {
      cancelled = true;
    };
  }, [activeSection, dashboardLoading]);

  return handleAdminSearchNavigate;
}
