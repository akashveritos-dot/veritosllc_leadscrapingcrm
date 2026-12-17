import {useMediaQuery} from '@astryxdesign/core/hooks';

/**
 * Below the theme's md breakpoint (768px) pages show a List instead of a wide Table (Astryx Table guidance).
 * ponytail: useMediaQuery, not a StyleX @media rule: this is a client-only SPA, so the first render already
 * has the real match, only one layout is in the DOM, and doctor stays free of custom styling.
 */
export const useIsNarrow = () => useMediaQuery('(max-width: 767px)');
