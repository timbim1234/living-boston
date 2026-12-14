declare module '*.css';
declare module 'virtual:city-theme';
declare module 'virtual:city-locale' { const locale: import('./ui/i18n.ts').Locale | null; export default locale; }
