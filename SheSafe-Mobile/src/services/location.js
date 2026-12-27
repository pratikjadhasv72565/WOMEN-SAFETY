/**
 * Safe GPS location helper using expo-location.
 * - Never silently collects location without user permission.
 * - Never returns fake coordinates on failure.
 * - Clearly distinguishes permission denied, GPS disabled, timeout, and low accuracy.
 */
import * as Location from 'expo-location';

export async function getCurrentLocationSafe({ timeoutMs = 8000 } = {}) {
  try {
    const existing = await Location.getForegroundPermissionsAsync();
    let status = existing.status;

    if (status !== 'granted') {
      const requested = await Location.requestForegroundPermissionsAsync();
      status = requested.status;
    }

    if (status !== 'granted') {
      return {
        ok: false,
        reason: 'permission_denied',
        message: 'Location permission was denied. Enable location access in device settings to attach GPS coordinates.',
        coords: null,
      };
    }

    const servicesEnabled = await Location.hasServicesEnabledAsync();
    if (!servicesEnabled) {
      return {
        ok: false,
        reason: 'gps_disabled',
        message: 'GPS / Location services are turned off on your device.',
        coords: null,
      };
    }

    const position = await Promise.race([
      Location.getCurrentPositionAsync({
        accuracy: Location.Accuracy.High,
      }),
      new Promise((_, reject) =>
        setTimeout(() => reject(new Error('GPS_TIMEOUT')), timeoutMs)
      ),
    ]);

    const { latitude, longitude, accuracy } = position.coords || {};
    if (
      typeof latitude !== 'number' ||
      typeof longitude !== 'number' ||
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude)
    ) {
      return {
        ok: false,
        reason: 'invalid_coords',
        message: 'Device returned invalid GPS coordinates.',
        coords: null,
      };
    }

    const lowAccuracy = typeof accuracy === 'number' && accuracy > 100;
    return {
      ok: true,
      reason: lowAccuracy ? 'low_accuracy' : 'ok',
      message: lowAccuracy
        ? `Location retrieved with low accuracy (±${Math.round(accuracy)}m).`
        : `Location retrieved (±${Math.round(accuracy || 0)}m).`,
      coords: {
        latitude,
        longitude,
        accuracy: typeof accuracy === 'number' ? accuracy : null,
      },
    };
  } catch (err) {
    if (err && err.message === 'GPS_TIMEOUT') {
      return {
        ok: false,
        reason: 'timeout',
        message: 'GPS signal timed out. Continuing without coordinates.',
        coords: null,
      };
    }
    return {
      ok: false,
      reason: 'error',
      message: 'Could not retrieve GPS location right now.',
      coords: null,
    };
  }
}
