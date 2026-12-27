/**
 * Secure token storage using Expo SecureStore (Keychain on iOS, Keystore on Android).
 * Never stores plaintext passwords.
 */
import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import AsyncStorage from '@react-native-async-storage/async-storage';

const TOKEN_KEY = 'shesafe_auth_token';
const USER_KEY = 'shesafe_user_profile';

async function canUseSecureStore() {
  if (Platform.OS === 'web') return false;
  try {
    return await SecureStore.isAvailableAsync();
  } catch {
    return false;
  }
}

export async function saveAuthSession(token, user) {
  const useSecure = await canUseSecureStore();
  if (useSecure) {
    await SecureStore.setItemAsync(TOKEN_KEY, token, {
      keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
    });
  } else {
    // Web fallback (SecureStore is native-only).
    await AsyncStorage.setItem(TOKEN_KEY, token);
  }
  if (user) {
    await AsyncStorage.setItem(USER_KEY, JSON.stringify(user));
  }
}

export async function getAuthToken() {
  const useSecure = await canUseSecureStore();
  if (useSecure) {
    return await SecureStore.getItemAsync(TOKEN_KEY);
  }
  return await AsyncStorage.getItem(TOKEN_KEY);
}

export async function getCachedUser() {
  try {
    const raw = await AsyncStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export async function clearAuthSession() {
  const useSecure = await canUseSecureStore();
  if (useSecure) {
    await SecureStore.deleteItemAsync(TOKEN_KEY);
  } else {
    await AsyncStorage.removeItem(TOKEN_KEY);
  }
  await AsyncStorage.removeItem(USER_KEY);
  // Clean up legacy insecure key if present from earlier versions
  await AsyncStorage.removeItem('username');
}
