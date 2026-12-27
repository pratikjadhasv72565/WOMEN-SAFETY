import React, { useCallback, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import * as SMS from 'expo-sms';
import { api } from '../services/api';
import { getCurrentLocationSafe } from '../services/location';
import { HELPLINES } from '../constants/choices';
import { COLORS, SHADOW } from '../constants/theme';

function makeRequestId() {
  return `mob-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export default function HomeScreen({ navigation, user, onLogout }) {
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const [sosBusy, setSosBusy] = useState(false);
  const [sosResult, setSosResult] = useState(null);
  const [locationStatus, setLocationStatus] = useState('');
  const sosLockRef = useRef(false);

  const loadDashboard = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError('');
    try {
      const data = await api.dashboard();
      setDashboard(data);
    } catch (err) {
      setError(err.message || 'Unable to load dashboard.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      loadDashboard(false);
    }, [loadDashboard])
  );

  async function dialNumber(phone, label) {
    const clean = String(phone || '').replace(/[^\d+]/g, '');
    if (!clean) {
      Alert.alert('Invalid Number', 'No valid phone number is available to dial.');
      return;
    }
    const url = `tel:${clean}`;
    try {
      const supported = await Linking.canOpenURL(url);
      if (!supported) {
        Alert.alert('Dialer Unavailable', `Please dial ${clean} (${label || 'Emergency'}) manually.`);
        return;
      }
      await Linking.openURL(url);
    } catch {
      Alert.alert('Call Failed', `Could not open the dialer. Please dial ${clean} manually.`);
    }
  }

  async function openSmsComposer(phone, message) {
    if (!phone) {
      Alert.alert('No Phone Number', 'Add a trusted contact first to draft an emergency SMS.');
      return;
    }
    try {
      const available = await SMS.isAvailableAsync();
      if (!available) {
        Alert.alert(
          'SMS Composer Unavailable',
          'This device cannot open the SMS composer. Please call your contact or dial 112 directly.'
        );
        return;
      }
      const { result } = await SMS.sendSMSAsync([phone], message);
      // Expo SMS reports 'sent', 'cancelled', or 'unknown'. Even 'sent' on Android only means
      // handed off to the OS messaging app — never falsely guarantee recipient delivery.
      if (result === 'cancelled') {
        Alert.alert('SMS Cancelled', 'The SMS was NOT sent. You can try again or place a phone call.');
      } else {
        Alert.alert(
          'SMS Composer Closed',
          result === 'sent'
            ? 'Your messaging app handled the SMS request. Delivery to the recipient is NOT confirmed by Nari Suraksha & Sahayata Portal.'
            : 'The SMS app was opened. Please verify inside your Messages app that the message was actually sent.'
        );
      }
    } catch {
      Alert.alert('SMS Error', 'Could not open the SMS composer. Please call your contact or 112 directly.');
    }
  }

  async function handleTriggerSOS() {
    if (sosLockRef.current) return;
    sosLockRef.current = true;
    setSosBusy(true);
    setError('');
    setSosResult(null);
    setLocationStatus('Requesting location permission and GPS fix...');

    try {
      const loc = await getCurrentLocationSafe({ timeoutMs: 8000 });
      setLocationStatus(loc.message);

      const payload = {
        client_request_id: makeRequestId(),
      };
      if (loc.ok && loc.coords) {
        payload.latitude = loc.coords.latitude;
        payload.longitude = loc.coords.longitude;
        if (loc.coords.accuracy !== null) {
          payload.accuracy = loc.coords.accuracy;
        }
      }

      const res = await api.triggerSOS(payload);
      setSosResult(res);
      loadDashboard(true);
    } catch (err) {
      setLocationStatus('');
      Alert.alert(
        'Could Not Log SOS',
        `${err.message || 'Network error.'}\n\nYou can still call 112 or your primary contact immediately.`,
        [
          { text: 'Call 112', style: 'destructive', onPress: () => dialNumber('112', 'National Emergency') },
          { text: 'Dismiss', style: 'cancel' },
        ]
      );
    } finally {
      setSosBusy(false);
      // Short cooldown prevents accidental double-tap duplicates
      setTimeout(() => {
        sosLockRef.current = false;
      }, 2000);
    }
  }

  async function handleResolveActiveSOS(alertId) {
    try {
      await api.resolveSOS(alertId);
      setSosResult(null);
      loadDashboard(true);
      Alert.alert('SOS Resolved', 'Your active SOS alert has been marked resolved.');
    } catch (err) {
      Alert.alert('Error', err.message || 'Could not resolve SOS alert.');
    }
  }

  const displayName = (dashboard && dashboard.user && dashboard.user.username) || (user && user.username) || 'User';
  const primaryContact = dashboard ? dashboard.primary_contact : null;
  const activeCheckIn = dashboard ? dashboard.active_checkin : null;
  const activeSos = dashboard ? dashboard.active_sos : null;
  const helplines = (dashboard && dashboard.helplines) || HELPLINES;

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView
        contentContainerStyle={styles.container}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => loadDashboard(true)} tintColor={COLORS.primary} />
        }
      >
        {/* Header */}
        <View style={styles.header}>
          <View style={{ flex: 1, paddingRight: 12 }}>
            <Text style={styles.greeting}>Hello, {displayName}</Text>
            <Text style={styles.subtitle}>Nari Suraksha &amp; Sahayata Portal</Text>
          </View>
          <TouchableOpacity style={styles.logoutBtn} onPress={onLogout}>
            <Text style={styles.logoutText}>Logout</Text>
          </TouchableOpacity>
        </View>

        {error ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{error}</Text>
            <TouchableOpacity onPress={() => loadDashboard(false)}>
              <Text style={styles.retryText}>Tap to retry</Text>
            </TouchableOpacity>
          </View>
        ) : null}

        {/* Active Check-In Banner */}
        {activeCheckIn ? (
          <TouchableOpacity
            style={styles.checkinBanner}
            onPress={() => navigation.navigate('CheckIn')}
          >
            <Text style={styles.checkinBannerTitle}>
              ⏱️ Check-In Active • {activeCheckIn.trusted_contact}
            </Text>
            <Text style={styles.checkinBannerSub}>
              Tap to view countdown or mark yourself safe.
            </Text>
          </TouchableOpacity>
        ) : null}

        {/* SOS Card */}
        <View style={[styles.sosCard, SHADOW]}>
          <Text style={styles.sosLabel}>EMERGENCY SOS</Text>
          <Text style={styles.sosHeading}>Need immediate help?</Text>
          <Text style={styles.sosSub}>
            Logs an SOS event with your current GPS location (with permission) and prepares call &amp; SMS options.
          </Text>

          <TouchableOpacity
            style={[styles.sosButton, sosBusy && { opacity: 0.75 }]}
            onPress={handleTriggerSOS}
            disabled={sosBusy}
            accessibilityLabel="Trigger Emergency SOS"
          >
            {sosBusy ? (
              <ActivityIndicator size="large" color={COLORS.white} />
            ) : (
              <>
                <Text style={styles.sosButtonText}>SOS</Text>
                <Text style={styles.sosButtonSub}>Tap to Log Alert</Text>
              </>
            )}
          </TouchableOpacity>

          {locationStatus ? <Text style={styles.gpsText}>{locationStatus}</Text> : null}

          {sosResult ? (
            <View style={styles.sosResultBox}>
              <Text style={styles.sosResultTitle}>
                SOS #{sosResult.alert_id} Logged on Server
                {sosResult.deduplicated ? ' (Duplicate prevented)' : ''}
              </Text>
              <Text style={styles.sosResultNote}>
                {sosResult.location_available
                  ? `GPS attached: ${sosResult.latitude.toFixed(5)}, ${sosResult.longitude.toFixed(5)}`
                  : 'GPS was unavailable — no map link included.'}
              </Text>
              <Text style={styles.honestNote}>
                Opening SMS only drafts a message — Nari Suraksha &amp; Sahayata Portal cannot confirm SMS delivery.
              </Text>
              <View style={styles.sosActionRow}>
                <TouchableOpacity
                  style={[styles.actionBtn, { backgroundColor: COLORS.danger }]}
                  onPress={() => dialNumber(sosResult.phone, sosResult.contact_name)}
                >
                  <Text style={styles.actionBtnText}>Call {sosResult.contact_name}</Text>
                </TouchableOpacity>
                {sosResult.has_primary ? (
                  <TouchableOpacity
                    style={[styles.actionBtn, { backgroundColor: COLORS.primary }]}
                    onPress={() => openSmsComposer(sosResult.phone, sosResult.message)}
                  >
                    <Text style={styles.actionBtnText}>Open SMS Composer</Text>
                  </TouchableOpacity>
                ) : null}
              </View>
            </View>
          ) : null}

          {activeSos && !sosResult ? (
            <View style={styles.activeSosRow}>
              <Text style={styles.activeSosText}>Active SOS #{activeSos.id} on record</Text>
              <TouchableOpacity onPress={() => handleResolveActiveSOS(activeSos.id)}>
                <Text style={styles.resolveLink}>Mark Resolved</Text>
              </TouchableOpacity>
            </View>
          ) : null}
        </View>

        {/* Stats Grid */}
        {loading && !dashboard ? (
          <ActivityIndicator style={{ marginVertical: 20 }} color={COLORS.primary} />
        ) : (
          <View style={styles.statsRow}>
            <TouchableOpacity style={[styles.statCard, SHADOW]} onPress={() => navigation.navigate('Contacts')}>
              <Text style={styles.statValue}>{dashboard ? dashboard.contacts_count : 0}</Text>
              <Text style={styles.statLabel}>Guardians</Text>
            </TouchableOpacity>
            <TouchableOpacity style={[styles.statCard, SHADOW]} onPress={() => navigation.navigate('Reports')}>
              <Text style={styles.statValue}>{dashboard ? dashboard.reports_count : 0}</Text>
              <Text style={styles.statLabel}>Reports</Text>
            </TouchableOpacity>
            <View style={[styles.statCard, SHADOW]}>
              <Text style={styles.statValue}>{dashboard ? dashboard.sos_count : 0}</Text>
              <Text style={styles.statLabel}>SOS Logged</Text>
            </View>
          </View>
        )}

        {/* Primary Contact Card */}
        <View style={[styles.card, SHADOW]}>
          <Text style={styles.cardTitle}>Primary Guardian</Text>
          {primaryContact ? (
            <View style={styles.primaryRow}>
              <View style={{ flex: 1 }}>
                <Text style={styles.contactName}>{primaryContact.name}</Text>
                <Text style={styles.contactMeta}>
                  {primaryContact.relationship_label} • {primaryContact.phone}
                </Text>
              </View>
              <TouchableOpacity
                style={styles.quickCallBtn}
                onPress={() => dialNumber(primaryContact.phone, primaryContact.name)}
              >
                <Text style={styles.quickCallText}>Call</Text>
              </TouchableOpacity>
            </View>
          ) : (
            <TouchableOpacity onPress={() => navigation.navigate('Contacts')}>
              <Text style={styles.emptyText}>
                No trusted contacts yet. Tap here to add a primary guardian.
              </Text>
            </TouchableOpacity>
          )}
        </View>

        {/* Quick Helplines */}
        <Text style={styles.sectionTitle}>Official Emergency Helplines</Text>
        <View style={styles.helplineGrid}>
          {helplines.slice(0, 4).map((hl) => (
            <TouchableOpacity
              key={hl.number}
              style={[styles.hlCard, SHADOW]}
              onPress={() => dialNumber(hl.number, hl.name)}
            >
              <Text style={styles.hlNumber}>{hl.number}</Text>
              <Text style={styles.hlName}>{hl.name}</Text>
              <Text style={styles.hlTap}>Tap to dial</Text>
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 16, paddingBottom: 32 },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 16,
  },
  greeting: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  subtitle: { fontSize: 12, color: COLORS.textMuted, marginTop: 2, lineHeight: 17 },
  logoutBtn: {
    backgroundColor: COLORS.surface,
    borderWidth: 1,
    borderColor: COLORS.border,
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 10,
  },
  logoutText: { fontSize: 13, fontWeight: '700', color: COLORS.textMuted },
  errorBox: {
    backgroundColor: COLORS.dangerLight,
    borderWidth: 1,
    borderColor: COLORS.dangerBorder,
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
  },
  errorText: { color: COLORS.danger, fontSize: 13, fontWeight: '600' },
  retryText: { color: COLORS.primary, fontSize: 13, fontWeight: '700', marginTop: 4 },
  checkinBanner: {
    backgroundColor: COLORS.successLight,
    borderWidth: 1,
    borderColor: COLORS.successBorder,
    borderRadius: 14,
    padding: 12,
    marginBottom: 14,
  },
  checkinBannerTitle: { color: COLORS.success, fontWeight: '800', fontSize: 14 },
  checkinBannerSub: { color: COLORS.success, fontSize: 12, marginTop: 2 },
  sosCard: {
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    padding: 20,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: COLORS.dangerBorder,
    marginBottom: 16,
  },
  sosLabel: {
    fontSize: 11,
    fontWeight: '800',
    color: COLORS.danger,
    letterSpacing: 1.2,
    marginBottom: 4,
  },
  sosHeading: { fontSize: 20, fontWeight: '800', color: COLORS.text },
  sosSub: { fontSize: 12, color: COLORS.textMuted, textAlign: 'center', marginTop: 4, marginBottom: 16 },
  sosButton: {
    width: 142,
    height: 142,
    borderRadius: 71,
    backgroundColor: COLORS.danger,
    justifyContent: 'center',
    alignItems: 'center',
    shadowColor: COLORS.danger,
    shadowOpacity: 0.4,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 8 },
    elevation: 8,
  },
  sosButtonText: { fontSize: 38, fontWeight: '900', color: COLORS.white, letterSpacing: 2 },
  sosButtonSub: { fontSize: 12, fontWeight: '700', color: '#fee2e2', marginTop: 2 },
  gpsText: { fontSize: 12, color: COLORS.textMuted, marginTop: 12, textAlign: 'center' },
  sosResultBox: {
    width: '100%',
    backgroundColor: COLORS.bg,
    borderRadius: 14,
    padding: 14,
    marginTop: 14,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  sosResultTitle: { fontSize: 14, fontWeight: '800', color: COLORS.text },
  sosResultNote: { fontSize: 12, color: COLORS.textMuted, marginTop: 4 },
  honestNote: { fontSize: 11, color: COLORS.warning, marginTop: 6, fontWeight: '600' },
  sosActionRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 },
  actionBtn: { flex: 1, minWidth: 120, paddingVertical: 10, paddingHorizontal: 12, borderRadius: 10, alignItems: 'center' },
  actionBtnText: { color: COLORS.white, fontSize: 13, fontWeight: '700' },
  activeSosRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    width: '100%',
    marginTop: 14,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: COLORS.border,
  },
  activeSosText: { fontSize: 13, fontWeight: '700', color: COLORS.danger },
  resolveLink: { fontSize: 13, fontWeight: '700', color: COLORS.primary },
  statsRow: { flexDirection: 'row', gap: 10, marginBottom: 16 },
  statCard: {
    flex: 1,
    backgroundColor: COLORS.surface,
    borderRadius: 14,
    padding: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  statValue: { fontSize: 24, fontWeight: '800', color: COLORS.primary },
  statLabel: { fontSize: 12, color: COLORS.textMuted, marginTop: 2, fontWeight: '600' },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 18,
  },
  cardTitle: { fontSize: 15, fontWeight: '800', color: COLORS.text, marginBottom: 10 },
  primaryRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  contactName: { fontSize: 16, fontWeight: '700', color: COLORS.text },
  contactMeta: { fontSize: 13, color: COLORS.textMuted, marginTop: 2 },
  quickCallBtn: {
    backgroundColor: COLORS.primary,
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: 10,
  },
  quickCallText: { color: COLORS.white, fontWeight: '700', fontSize: 13 },
  emptyText: { fontSize: 13, color: COLORS.primary, fontWeight: '600' },
  sectionTitle: { fontSize: 16, fontWeight: '800', color: COLORS.text, marginBottom: 10 },
  helplineGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  hlCard: {
    width: '48%',
    backgroundColor: COLORS.surface,
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: COLORS.border,
  },
  hlNumber: { fontSize: 24, fontWeight: '900', color: COLORS.danger },
  hlName: { fontSize: 13, fontWeight: '700', color: COLORS.text, marginTop: 2 },
  hlTap: { fontSize: 11, color: COLORS.textMuted, marginTop: 4 },
});
