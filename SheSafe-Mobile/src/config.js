/**
 * Environment-based API configuration for SheSafe Mobile.
 *
 * Set EXPO_PUBLIC_API_URL in `SheSafe-Mobile/.env` (see `.env.example`)
 * or in your EAS Build profile environment variables.
 *
 * Examples:
 *   Android Emulator:  EXPO_PUBLIC_API_URL=http://10.0.2.2:8000
 *   iOS Simulator:     EXPO_PUBLIC_API_URL=http://127.0.0.1:8000
 *   Physical Device:   EXPO_PUBLIC_API_URL=http://<YOUR_PC_LAN_IP>:8000
 *   Production:        EXPO_PUBLIC_API_URL=https://api.yourdomain.com
 */

const rawUrl = (process.env.EXPO_PUBLIC_API_URL || '').trim().replace(/\/+$/, '');

export const IS_PRODUCTION = !__DEV__;

export const API_BASE = rawUrl;

export const API_TIMEOUT_MS = 15000;

export function getApiConfigError() {
  if (!API_BASE) {
    return (
      'Backend API URL is not configured. Set EXPO_PUBLIC_API_URL in SheSafe-Mobile/.env ' +
      '(see SheSafe-Mobile/.env.example) and restart Expo.'
    );
  }
  if (!/^https?:\/\/.+/i.test(API_BASE)) {
    return `Invalid EXPO_PUBLIC_API_URL "${API_BASE}". It must start with https:// (or http:// in development).`;
  }
  if (IS_PRODUCTION && !API_BASE.startsWith('https://')) {
    return 'Production builds require an HTTPS backend URL (EXPO_PUBLIC_API_URL must start with https://).';
  }
  return null;
}
