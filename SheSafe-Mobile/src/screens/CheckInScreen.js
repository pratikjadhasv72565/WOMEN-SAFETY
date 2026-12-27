import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  AppState,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { api } from '../services/api';
import { CHECKIN_DURATIONS } from '../constants/choices';
import { COLORS, SHADOW } from '../constants/theme';

function formatSeconds(total) {
  const safe = Math.max(0, Math.floor(total));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = safe % 60;
  const pad = (n) => String(n).padStart(2, '0');
  return hrs > 0 ? `${pad(hrs)}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

const STATUS_STYLE = {
  active: { bg: COLORS.successLight, text: COLORS.success, label: 'Active' },
  completed: { bg: COLORS.infoLight, text: COLORS.info, label: 'Completed' },
  expired: { bg: COLORS.dangerLight, text: COLORS.danger, label: 'Expired' },
  cancelled: { bg: COLORS.surfaceMuted, text: COLORS.textMuted, label: 'Cancelled' },
};

export default function CheckInScreen() {
  const [active, setActive] = useState(null);
  const [history, setHistory] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [duration, setDuration] = useState(30);
  const [selectedContactId, setSelectedContactId] = useState(null);
  const [customContact, setCustomContact] = useState('');
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [remaining, setRemaining] = useState(0);

  // Offset between server clock and device clock for accurate countdown sync
  const serverOffsetMsRef = useRef(0);

  const loadData = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError('');
    try {
      const [ciData, cData] = await Promise.all([api.listCheckIns(), api.listContacts()]);
      if (ciData.server_time) {
        serverOffsetMsRef.current = Date.parse(ciData.server_time) - Date.now();
      }
      setActive(ciData.active_checkin || null);
      setHistory(ciData.history || []);

      const list = cData.contacts || [];
      setContacts(list);
      if (list.length > 0 && !selectedContactId && !customContact) {
        const primary = list.find((c) => c.is_primary) || list[0];
        setSelectedContactId(primary.id);
        setCustomContact(primary.name);
      }
    } catch (err) {
      setError(err.message || 'Unable to load check-in status.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [selectedContactId, customContact]);

  useFocusEffect(
    useCallback(() => {
      loadData(false);
    }, [loadData])
  );

  // Re-sync with server whenever the app returns from background
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') {
        loadData(true);
      }
    });
    return () => sub.remove();
  }, [loadData]);

  // Live countdown synchronized with server expires_at
  useEffect(() => {
    if (!active || !active.expires_at || active.status !== 'active') {
      setRemaining(0);
      return undefined;
    }

    const expiresMs = Date.parse(active.expires_at);
    const update = () => {
      const nowServerMs = Date.now() + serverOffsetMsRef.current;
      const secs = Math.max(0, Math.floor((expiresMs - nowServerMs) / 1000));
      setRemaining(secs);
      if (secs === 0) {
        loadData(true);
      }
    };

    update();
    const id = setInterval(update, 1000);
    return () => clearInterval(id);
  }, [active, loadData]);

  async function handleStart() {
    setError('');
    const contactName = customContact.trim();
    if (!contactName) {
      setError('Please enter or select a trusted contact name.');
      return;
    }
    setSubmitting(true);
    try {
      await api.createCheckIn({
        duration_minutes: duration,
        trusted_contact: contactName,
        contact_id: selectedContactId,
        message: message.trim(),
      });
      setMessage('');
      await loadData(true);
    } catch (err) {
      setError(err.message || 'Could not start safety check-in.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleComplete() {
    if (!active) return;
    setSubmitting(true);
    try {
      await api.completeCheckIn(active.id);
      Alert.alert("Marked Safe", 'Glad you arrived safely! Your check-in is complete.');
      await loadData(true);
    } catch (err) {
      Alert.alert('Error', err.message || 'Could not complete check-in.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancel() {
    if (!active) return;
    setSubmitting(true);
    try {
      await api.cancelCheckIn(active.id);
      await loadData(true);
    } catch (err) {
      Alert.alert('Error', err.message || 'Could not cancel check-in.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <SafeAreaView style={styles.safe}>
      <ScrollView
        contentContainerStyle={styles.container}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => loadData(true)} tintColor={COLORS.primary} />
        }
      >
        <Text style={styles.title}>Safety Check-In</Text>
        <Text style={styles.sub}>
          Track your expected arrival time on the server while commuting or traveling alone.
        </Text>

        <View style={styles.noticeBox}>
          <Text style={styles.noticeText}>
            Honest note: Missed check-ins are flagged as Expired on the server. Automatic SMS/call dispatch is NOT enabled without an external gateway.
          </Text>
        </View>

        {error ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{error}</Text>
          </View>
        ) : null}

        {loading && !active && history.length === 0 ? (
          <ActivityIndicator style={{ marginTop: 24 }} color={COLORS.primary} />
        ) : null}

        {active ? (
          <View style={[styles.activeCard, SHADOW]}>
            <Text style={styles.activeBadge}>CHECK-IN ACTIVE</Text>
            <Text style={styles.timer}>{remaining > 0 ? formatSeconds(remaining) : 'EXPIRED'}</Text>
            <Text style={styles.activeContact}>With: {active.trusted_contact}</Text>
            {active.message ? <Text style={styles.activeMsg}>&quot;{active.message}&quot;</Text> : null}
            <Text style={styles.expiryMeta}>Duration: {active.duration_minutes} min</Text>

            <TouchableOpacity
              style={[styles.safeBtn, submitting && { opacity: 0.7 }]}
              onPress={handleComplete}
              disabled={submitting}
            >
              <Text style={styles.safeBtnText}>I&apos;m Safe (Complete)</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.cancelBtn}
              onPress={handleCancel}
              disabled={submitting}
            >
              <Text style={styles.cancelBtnText}>Cancel Check-In</Text>
            </TouchableOpacity>
          </View>
        ) : null}

        {/* Start New Check-In */}
        <View style={[styles.card, SHADOW]}>
          <Text style={styles.cardTitle}>
            {active ? 'Start New Check-In (replaces active)' : 'Start a Safety Check-In'}
          </Text>

          <Text style={styles.label}>Duration</Text>
          <View style={styles.chipRow}>
            {CHECKIN_DURATIONS.map((opt) => (
              <TouchableOpacity
                key={opt.minutes}
                style={[styles.chip, duration === opt.minutes && styles.chipActive]}
                onPress={() => setDuration(opt.minutes)}
              >
                <Text style={[styles.chipText, duration === opt.minutes && styles.chipTextActive]}>
                  {opt.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {contacts.length > 0 ? (
            <>
              <Text style={styles.label}>Choose Guardian</Text>
              <View style={styles.chipRow}>
                {contacts.map((c) => (
                  <TouchableOpacity
                    key={c.id}
                    style={[styles.chip, selectedContactId === c.id && styles.chipActive]}
                    onPress={() => {
                      setSelectedContactId(c.id);
                      setCustomContact(c.name);
                    }}
                  >
                    <Text style={[styles.chipText, selectedContactId === c.id && styles.chipTextActive]}>
                      {c.name}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            </>
          ) : null}

          <Text style={styles.label}>Trusted Contact Name</Text>
          <TextInput
            style={styles.input}
            placeholder="Enter contact name"
            placeholderTextColor={COLORS.textLight}
            value={customContact}
            onChangeText={(txt) => {
              setCustomContact(txt);
              setSelectedContactId(null);
            }}
          />

          <Text style={styles.label}>Optional Note</Text>
          <TextInput
            style={[styles.input, { height: 76, textAlignVertical: 'top' }]}
            placeholder="e.g. Heading home via metro, arriving in 30 mins."
            placeholderTextColor={COLORS.textLight}
            multiline
            maxLength={500}
            value={message}
            onChangeText={setMessage}
          />

          <TouchableOpacity
            style={[styles.primaryBtn, submitting && { opacity: 0.7 }]}
            onPress={handleStart}
            disabled={submitting}
          >
            {submitting ? (
              <ActivityIndicator color={COLORS.white} />
            ) : (
              <Text style={styles.primaryBtnText}>Start Check-In Timer</Text>
            )}
          </TouchableOpacity>
        </View>

        {/* History */}
        {history.length > 0 ? (
          <View style={[styles.card, SHADOW]}>
            <Text style={styles.cardTitle}>Recent Check-In History</Text>
            {history.map((item) => {
              const st = STATUS_STYLE[item.status] || STATUS_STYLE.cancelled;
              return (
                <View key={item.id} style={styles.historyRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.historyName}>{item.trusted_contact}</Text>
                    <Text style={styles.historyMeta}>
                      {item.duration_minutes} min • {new Date(item.started_at).toLocaleString()}
                    </Text>
                  </View>
                  <View style={[styles.badge, { backgroundColor: st.bg }]}>
                    <Text style={[styles.badgeText, { color: st.text }]}>{st.label}</Text>
                  </View>
                </View>
              );
            })}
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: COLORS.bg },
  container: { padding: 16, paddingBottom: 32 },
  title: { fontSize: 22, fontWeight: '800', color: COLORS.text },
  sub: { fontSize: 13, color: COLORS.textMuted, marginTop: 2, marginBottom: 12 },
  noticeBox: {
    backgroundColor: COLORS.warningLight,
    borderWidth: 1,
    borderColor: COLORS.warningBorder,
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
  },
  noticeText: { fontSize: 12, color: COLORS.warning, fontWeight: '600', lineHeight: 17 },
  errorBox: {
    backgroundColor: COLORS.dangerLight,
    borderWidth: 1,
    borderColor: COLORS.dangerBorder,
    borderRadius: 10,
    padding: 12,
    marginBottom: 12,
  },
  errorText: { color: COLORS.danger, fontSize: 13, fontWeight: '600' },
  activeCard: {
    backgroundColor: COLORS.surface,
    borderRadius: 20,
    padding: 22,
    alignItems: 'center',
    borderWidth: 1.5,
    borderColor: COLORS.successBorder,
    marginBottom: 16,
  },
  activeBadge: { fontSize: 11, fontWeight: '800', color: COLORS.success, letterSpacing: 1.2 },
  timer: { fontSize: 44, fontWeight: '900', color: COLORS.primaryDark, marginVertical: 8 },
  activeContact: { fontSize: 15, fontWeight: '700', color: COLORS.text },
  activeMsg: { fontSize: 13, color: COLORS.textMuted, fontStyle: 'italic', marginTop: 4, textAlign: 'center' },
  expiryMeta: { fontSize: 12, color: COLORS.textMuted, marginTop: 4, marginBottom: 16 },
  safeBtn: {
    width: '100%',
    backgroundColor: COLORS.success,
    paddingVertical: 13,
    borderRadius: 12,
    alignItems: 'center',
    marginBottom: 8,
  },
  safeBtnText: { color: COLORS.white, fontSize: 15, fontWeight: '800' },
  cancelBtn: {
    width: '100%',
    backgroundColor: COLORS.surfaceMuted,
    paddingVertical: 11,
    borderRadius: 12,
    alignItems: 'center',
  },
  cancelBtnText: { color: COLORS.textMuted, fontSize: 14, fontWeight: '700' },
  card: {
    backgroundColor: COLORS.surface,
    borderRadius: 18,
    padding: 18,
    borderWidth: 1,
    borderColor: COLORS.border,
    marginBottom: 16,
  },
  cardTitle: { fontSize: 16, fontWeight: '800', color: COLORS.text, marginBottom: 14 },
  label: { fontSize: 13, fontWeight: '700', color: COLORS.text, marginBottom: 6 },
  chipRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 14 },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 99,
    borderWidth: 1,
    borderColor: COLORS.border,
    backgroundColor: COLORS.bg,
  },
  chipActive: { backgroundColor: COLORS.primary, borderColor: COLORS.primary },
  chipText: { fontSize: 12, fontWeight: '700', color: COLORS.textMuted },
  chipTextActive: { color: COLORS.white },
  input: {
    backgroundColor: COLORS.bg,
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 12,
    paddingHorizontal: 14,
    paddingVertical: 11,
    fontSize: 14,
    color: COLORS.text,
    marginBottom: 14,
  },
  primaryBtn: {
    backgroundColor: COLORS.primary,
    borderRadius: 12,
    paddingVertical: 14,
    alignItems: 'center',
  },
  primaryBtnText: { color: COLORS.white, fontSize: 15, fontWeight: '800' },
  historyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  historyName: { fontSize: 14, fontWeight: '700', color: COLORS.text },
  historyMeta: { fontSize: 12, color: COLORS.textMuted, marginTop: 2 },
  badge: { paddingHorizontal: 10, paddingVertical: 4, borderRadius: 99 },
  badgeText: { fontSize: 11, fontWeight: '800' },
});
