import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { api } from '../services/api';
import { getApiConfigError } from '../config';
import { COLORS, SHADOW } from '../constants/theme';

export default function LoginScreen({ navigation, route, onLogin }) {
  const [username, setUsername] = useState(route?.params?.registeredUsername || '');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState(route?.params?.successMessage || '');

  const configError = getApiConfigError();

  useEffect(() => {
    if (route?.params?.successMessage) {
      setSuccessMessage(route.params.successMessage);
      setError('');
      setPassword('');
    }
    if (route?.params?.registeredUsername) {
      setUsername(route.params.registeredUsername);
    }
  }, [route?.params?.successMessage, route?.params?.registeredUsername]);

  async function handleSubmit() {
    setError('');
    setSuccessMessage('');
    if (configError) {
      setError(configError);
      return;
    }
    const cleanUser = username.trim();
    if (!cleanUser || !password) {
      setError('Please enter both your username/email and password.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.login(cleanUser, password, `Nari Suraksha & Sahayata Portal ${Platform.OS}`);
      await onLogin(res.token, res.user);
    } catch (err) {
      setError(err.message || 'Unable to sign in. Please try again.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe}>
      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
          <View style={styles.brand}>
            <View style={styles.logoBox}>
              <Text style={{ fontSize: 32 }}>🛡️</Text>
            </View>
            <Text style={styles.brandTitle}>
              Nari Suraksha &amp; <Text style={{ color: COLORS.primary }}>Sahayata Portal</Text>
            </Text>
            <Text style={styles.brandSub}>Women&apos;s Safety &amp; Empowerment</Text>
          </View>

          <View style={[styles.card, SHADOW]}>
            <Text style={styles.heading}>Welcome Back</Text>
            <Text style={styles.sub}>Sign in to access your safety circle, check-ins, and SOS tools.</Text>

            {configError ? (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>{configError}</Text>
              </View>
            ) : null}

            {successMessage ? (
              <View style={styles.successBox}>
                <Text style={styles.successText}>{successMessage}</Text>
              </View>
            ) : null}

            {error ? (
              <View style={styles.errorBox}>
                <Text style={styles.errorText}>{error}</Text>
              </View>
            ) : null}

            <Text style={styles.label}>Username or Email</Text>
            <TextInput
              style={styles.input}
              placeholder="Enter your username or email"
              placeholderTextColor={COLORS.textLight}
              autoCapitalize="none"
              autoCorrect={false}
              value={username}
              onChangeText={setUsername}
            />

            <Text style={styles.label}>Password</Text>
            <View style={styles.passwordRow}>
              <TextInput
                style={[styles.input, { flex: 1, marginBottom: 0, borderWidth: 0 }]}
                placeholder="Enter your password"
                placeholderTextColor={COLORS.textLight}
                secureTextEntry={!showPassword}
                autoCapitalize="none"
                value={password}
                onChangeText={setPassword}
              />
              <TouchableOpacity
                onPress={() => setShowPassword((prev) => !prev)}
                style={styles.eyeBtn}
                accessibilityLabel={showPassword ? 'Hide password' : 'Show password'}
              >
                <Text style={{ fontSize: 13, fontWeight: '700', color: COLORS.primary }}>
                  {showPassword ? 'Hide' : 'Show'}
                </Text>
              </TouchableOpacity>
            </View>

            <TouchableOpacity
              style={[styles.primaryBtn, loading && { opacity: 0.7 }]}
              onPress={handleSubmit}
              disabled={loading}
            >
              {loading ? (
                <ActivityIndicator color={COLORS.white} />
              ) : (
                <Text style={styles.primaryBtnText}>Sign In</Text>
              )}
            </TouchableOpacity>

            <View style={styles.footerRow}>
              <Text style={styles.footerText}>Don&apos;t have an account? </Text>
              <TouchableOpacity
                onPress={() => {
                  setSuccessMessage('');
                  navigation.navigate('Register');
                }}
              >
                <Text style={styles.link}>Create Account</Text>
              </TouchableOpacity>
            </View>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { flexGrow: 1, justifyContent: 'center', padding: 20 },
  brand: { alignItems: 'center', marginBottom: 24 },
  logoBox: {
    width: 68,
    height: 68,
    borderRadius: 20,
    backgroundColor: COLORS.primaryLight,
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 10,
  },
  brandTitle: {
    fontSize: 21,
    fontWeight: '800',
    color: COLORS.text,
    textAlign: 'center',
    lineHeight: 28,
    paddingHorizontal: 8,
  },
  brandSub: { fontSize: 13, color: COLORS.textMuted, marginTop: 4, textAlign: 'center' },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    padding: 22,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  heading: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textMuted, marginTop: 4, marginBottom: 18, lineHeight: 19 },
  errorBox: {
    backgroundColor: COLORS.dangerLight,
    borderColor: COLORS.dangerBorder,
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
    marginBottom: 14,
  },
  errorText: { color: COLORS.danger, fontSize: 13, fontWeight: '600' },
  successBox: {
    backgroundColor: COLORS.successLight,
    borderColor: COLORS.successBorder,
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
    marginBottom: 14,
  },
  successText: { color: COLORS.success, fontSize: 13, fontWeight: '600' },
  label: { fontSize: 13, fontWeight: '700', color: COLORS.text, marginBottom: 6 },
  input: {
    backgroundColor: COLORS.bg,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
    color: COLORS.text,
    marginBottom: 14,
  },
  passwordRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: COLORS.bg,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    marginBottom: 18,
  },
  eyeBtn: { paddingHorizontal: 14, paddingVertical: 12 },
  primaryBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
  },
  primaryBtnText: { color: COLORS.white, fontSize: 16, fontWeight: '800' },
  footerRow: { flexDirection: 'row', justifyContent: 'center', marginTop: 18 },
  footerText: { fontSize: 14, color: COLORS.textMuted },
  link: { fontSize: 14, fontWeight: '700', color: COLORS.primary },
});
