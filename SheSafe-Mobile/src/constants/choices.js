// Fallback constants synchronized with Django backend models and /api/config/
// Screens fetch live values from /api/config/ and fall back to these only if offline.

export const RELATIONSHIP_CHOICES = [
  { value: 'parent', label: 'Parent' },
  { value: 'sibling', label: 'Sibling' },
  { value: 'friend', label: 'Friend' },
  { value: 'relative', label: 'Relative' },
  { value: 'guardian', label: 'Guardian' },
  { value: 'other', label: 'Other' },
];

export const REPORT_TYPES = [
  { value: 'harassment', label: 'Harassment' },
  { value: 'unsafe_location', label: 'Unsafe Location' },
  { value: 'cyber_safety', label: 'Cyber Safety' },
  { value: 'transport', label: 'Transportation Safety' },
  { value: 'domestic', label: 'Domestic Safety' },
  { value: 'other', label: 'Other' },
];

export const CHECKIN_DURATIONS = [
  { minutes: 15, label: '15 Min' },
  { minutes: 30, label: '30 Min' },
  { minutes: 60, label: '1 Hour' },
  { minutes: 120, label: '2 Hours' },
  { minutes: 240, label: '4 Hours' },
];

export const HELPLINES = [
  {
    number: '112',
    name: 'National Emergency',
    description: 'Police, ambulance, fire & disaster relief.',
    color: '#dc2626',
  },
  {
    number: '181',
    name: 'Women Helpline',
    description: '24/7 support for women in distress.',
    color: '#7c3aed',
  },
  {
    number: '100',
    name: 'Police Emergency',
    description: 'Direct local police control room.',
    color: '#2563eb',
  },
  {
    number: '1091',
    name: 'Women Police Helpline',
    description: 'Dedicated police assistance for women.',
    color: '#0d9488',
  },
];

export const ALLOWED_EVIDENCE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp', '.pdf', '.txt'];
export const MAX_EVIDENCE_SIZE_BYTES = 5 * 1024 * 1024;
export const MAX_DESCRIPTION_LENGTH = 1000;
