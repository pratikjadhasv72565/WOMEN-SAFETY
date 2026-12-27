// Shared client-side validation helpers synchronized with SheSafe/validators.py

export function normalizePhone(phone) {
  const stripped = String(phone || '').trim();
  const hasPlus = stripped.startsWith('+');
  const digits = stripped.replace(/\D/g, '');
  return hasPlus && digits ? `+${digits}` : digits;
}

export function validatePhone(phone) {
  const raw = String(phone || '').trim();
  if (!raw) return 'Phone number is required.';
  if (/[^\d\s\-\(\)\+]/.test(raw)) {
    return 'Phone number can only contain digits, spaces, +, -, and parentheses.';
  }
  if (raw.slice(1).includes('+')) {
    return "The '+' sign is only allowed at the beginning.";
  }
  const digits = raw.replace(/\D/g, '');
  if (!/^[0-9]{10,15}$/.test(digits)) {
    return 'Enter a valid 10 to 15 digit phone number.';
  }
  return null;
}

export function validateUsername(username) {
  const value = String(username || '').trim();
  if (!value) return 'Username is required.';
  if (value.length < 3 || value.length > 30) {
    return 'Username must be between 3 and 30 characters.';
  }
  if (!/^[a-zA-Z0-9_]+$/.test(value)) {
    return 'Username can only contain letters, numbers, and underscores.';
  }
  if (!/[a-zA-Z]/.test(value)) {
    return 'Username must contain at least one letter.';
  }
  return null;
}

export function validateEmail(email) {
  const value = String(email || '').trim().toLowerCase();
  if (!value) return 'Email address is required.';
  if (!/^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(value)) {
    return 'Enter a valid email address.';
  }
  return null;
}

export function validatePassword(password, confirmPassword, username = '', email = '') {
  if (!password) return 'Password is required.';
  if (password.length < 8) return 'Password must be at least 8 characters long.';
  if (!/[A-Z]/.test(password)) return 'Password must include an uppercase letter (A-Z).';
  if (!/[a-z]/.test(password)) return 'Password must include a lowercase letter (a-z).';
  if (!/[0-9]/.test(password)) return 'Password must include a number (0-9).';
  if (!/[!@#$%^&*(),.?":{}|<>\-_+=]/.test(password)) {
    return 'Password must include a special character (!@#$%^&* etc.).';
  }
  if (username && password.toLowerCase() === username.toLowerCase()) {
    return 'Password cannot match your username.';
  }
  if (email && password.toLowerCase() === email.toLowerCase()) {
    return 'Password cannot match your email.';
  }
  if (confirmPassword !== undefined && password !== confirmPassword) {
    return 'Passwords do not match.';
  }
  return null;
}

export function validateDateString(dateStr) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(dateStr || '').trim())) {
    return 'Use YYYY-MM-DD format for incident date.';
  }
  const d = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(d.getTime())) return 'Invalid incident date.';
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (d > tomorrow) return 'Incident date cannot be in the future.';
  return null;
}

export function validateTimeString(timeStr) {
  const match = /^(\d{2}):(\d{2})$/.exec(String(timeStr || '').trim());
  if (!match) return 'Use 24-hour HH:MM format for incident time.';
  const h = Number(match[1]);
  const m = Number(match[2]);
  if (h < 0 || h > 23 || m < 0 || m > 59) return 'Invalid incident time.';
  return null;
}

export function getTodayDateString() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function getCurrentTimeString() {
  const now = new Date();
  const h = String(now.getHours()).padStart(2, '0');
  const m = String(now.getMinutes()).padStart(2, '0');
  return `${h}:${m}`;
}
