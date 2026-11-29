declare const __IMAGE_BASE__: string;
export const IMAGE_BASE = __IMAGE_BASE__;
export function imageUrl(src: string): string {
  return src.startsWith('images/') ? `${IMAGE_BASE}/${src.slice(7).split('/').map(encodeURIComponent).join('/')}` : src;
}
