import { googleMapsDirectionsUrl } from '../../utils/mapDirections';

function textLine(tag, text, style) {
  const el = document.createElement(tag);
  el.textContent = text;
  el.style.cssText = style;
  return el;
}

/**
 * Isi InfoWindow dibangun dengan DOM + textContent (bukan string HTML),
 * sehingga nama/alamat toko dari database tidak bisa menyisipkan markup.
 */
export function buildInfoContent({
  title,
  lines = [],
  userLocation = null,
  destination = null,
  rating = null,
  onRouteClick = null,
}) {
  const root = document.createElement('div');
  root.style.cssText = 'color:#0f172a;padding:4px;font-family:system-ui,sans-serif;min-width:150px;max-width:230px;';

  root.appendChild(textLine('div', title || 'Coffee shop', 'font-size:13px;font-weight:700;'));
  if (rating) {
    root.appendChild(textLine('div', rating, 'font-size:11px;margin-top:2px;color:#475569;'));
  }
  lines.filter(Boolean).forEach((line) => {
    root.appendChild(textLine('div', line.text, line.style || 'font-size:11px;margin-top:3px;color:#475569;'));
  });

  const href = googleMapsDirectionsUrl(userLocation, destination);
  if (href) {
    const link = document.createElement('a');
    link.href = href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = 'Rute ➡';
    if (onRouteClick) link.addEventListener('click', onRouteClick);
    link.style.cssText =
      'display:flex;margin-top:8px;align-items:center;justify-content:center;border-radius:8px;background:#2563eb;color:#fff;font-size:12px;font-weight:600;padding:6px 10px;text-decoration:none;';
    root.appendChild(link);
  }
  return root;
}
