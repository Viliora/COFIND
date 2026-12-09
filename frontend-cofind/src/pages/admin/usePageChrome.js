import { useEffect } from 'react';

/** Judul tab "Admin - Cofind" dan paksa tema terang selama halaman Admin terbuka. */
export function usePageChrome() {
  useEffect(() => {
    document.title = 'Admin - Cofind';
    return () => {
      document.title = 'Cofind';
    };
  }, []);

  useEffect(() => {
    const { body, documentElement } = document;
    const hadDarkClass = documentElement.classList.contains('dark');
    const previousHtmlBackground = documentElement.style.backgroundColor;
    const previousBodyBackground = body.style.backgroundColor;
    const previousBodyColor = body.style.color;
    const previousColorScheme = documentElement.style.colorScheme;

    documentElement.classList.remove('dark');
    documentElement.style.backgroundColor = '#f8fafc';
    documentElement.style.colorScheme = 'light';
    body.style.backgroundColor = '#f8fafc';
    body.style.color = '#111827';

    return () => {
      if (hadDarkClass) {
        documentElement.classList.add('dark');
      }
      documentElement.style.backgroundColor = previousHtmlBackground;
      documentElement.style.colorScheme = previousColorScheme;
      body.style.backgroundColor = previousBodyBackground;
      body.style.color = previousBodyColor;
    };
  }, []);
}
