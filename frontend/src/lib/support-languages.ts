export const DRAFT_LANGUAGES = { en: 'English', fr: 'French' } as const;
export type DraftLanguage = keyof typeof DRAFT_LANGUAGES;
export type DetectedLanguage = DraftLanguage | 'und';

export function isDraftLanguage(value: unknown): value is DraftLanguage {
  return value === 'en' || value === 'fr';
}

export function draftLanguageLabel(language: DraftLanguage | null | undefined): string {
  return language ? DRAFT_LANGUAGES[language] : 'Not recorded';
}
